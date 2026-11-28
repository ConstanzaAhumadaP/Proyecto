import argparse
import hashlib
import time
from pathlib import Path

from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from prueba_embeddings import crear_embedding, construir_vector_store, DIRECTORIO

CARPETA_MANUALES = "data/manuales"
EXTENSIONES = {".txt", ".md", ".pdf", ".docx"}
TAMANO_CHUNK = 800            # punto de partida: se ajusta mirando los chunks (--simular)
SOLAPAMIENTO = 120            # ~15 % del tamaño
TAMANO_LOTE = 50


# =====================================================================
# 1. Auditoría local (no gasta tokens)
# =====================================================================
def _texto(elemento):
    return elemento.page_content if isinstance(elemento, Document) else elemento


def verificar_integridad(chunks, corpus_original):
    """Sin chunks vacíos (error) y avisa de duplicados, antes de pagar embeddings."""
    vacios = [i for i, c in enumerate(chunks) if not c.page_content.strip()]
    textos = [c.page_content for c in chunks]
    hay_duplicados = len(textos) != len(set(textos))

    if vacios:
        raise ValueError(f"Se detectaron chunks vacíos en los índices: {vacios}")
    if hay_duplicados:
        print("Advertencia: Se detectaron chunks duplicados en el corpus.")

    # Con solapamiento, los chunks suman más caracteres que el original: es normal.
    total_chunks = sum(len(t) for t in textos)
    total_corpus = sum(len(_texto(d)) for d in corpus_original)
    print(f"Integridad OK | Chunks: {len(chunks)} | "
          f"Caracteres (corpus/chunks): {total_corpus}/{total_chunks}")


# =====================================================================
# 2. Lectura de manuales: cada formato devuelve una lista de Documents
# =====================================================================
def leer_texto(ruta):
    texto = ruta.read_text(encoding="utf-8")
    return [Document(page_content=texto)] if texto.strip() else []


def leer_pdf(ruta):
    """Un Document por página, para poder citar la página de origen."""
    from pypdf import PdfReader
    paginas = []
    for numero, pagina in enumerate(PdfReader(str(ruta)).pages, start=1):
        texto = (pagina.extract_text() or "").strip()
        if texto:
            paginas.append(Document(page_content=texto, metadata={"pagina": numero}))
    return paginas          # vacío = PDF escaneado (imágenes): requeriría OCR


def leer_docx(ruta):
    """Párrafos y tablas en orden. Un título queda pegado al párrafo que sigue."""
    from docx import Document as DocumentoWord
    from docx.table import Table

    partes, titulo_pendiente = [], ""
    for bloque in DocumentoWord(str(ruta)).iter_inner_content():
        if isinstance(bloque, Table):
            texto = "\n".join(
                " | ".join(celda.text.strip() for celda in fila.cells)
                for fila in bloque.rows
            )
        else:
            texto = bloque.text.strip()
            estilo = (bloque.style.name if bloque.style is not None else "").lower()
            if texto and estilo.startswith(("heading", "title")):
                titulo_pendiente = (titulo_pendiente + "\n" + texto).strip()
                continue
        if not texto:
            continue
        if titulo_pendiente:
            texto = titulo_pendiente + "\n" + texto
            titulo_pendiente = ""
        partes.append(texto)
    if titulo_pendiente:
        partes.append(titulo_pendiente)

    texto_final = "\n\n".join(partes)
    return [Document(page_content=texto_final)] if texto_final.strip() else []


LECTORES = {".txt": leer_texto, ".md": leer_texto, ".pdf": leer_pdf, ".docx": leer_docx}


# =====================================================================
# 3. Chunking con metadatos
# =====================================================================
def huella_archivo(ruta):
    return hashlib.sha256(Path(ruta).read_bytes()).hexdigest()[:16]


def partir_documentos(documentos, chunk_size=TAMANO_CHUNK, chunk_overlap=SOLAPAMIENTO):
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size, chunk_overlap=chunk_overlap, add_start_index=True
    )
    return splitter.split_documents(documentos)


def partir_archivo(ruta, chunk_size=TAMANO_CHUNK, chunk_overlap=SOLAPAMIENTO):
    ruta = Path(ruta)
    paginas = LECTORES[ruta.suffix.lower()](ruta)
    if not paginas:
        return []

    huella = huella_archivo(ruta)
    for pagina in paginas:
        pagina.metadata.update({"fuente": ruta.name, "huella": huella})

    chunks = partir_documentos(paginas, chunk_size, chunk_overlap)
    verificar_integridad(chunks, paginas)
    for chunk in chunks:
        chunk.metadata["total_chunks"] = len(chunks)    # detecta indexaciones incompletas
    return chunks


# =====================================================================
# 4. Indexación en Chroma (gasta tokens: embeddings)
# =====================================================================
def agregar_en_lotes(vectorstore, chunks, ids, lote=TAMANO_LOTE, espera=30, intentos=3):
    """Envía por lotes y reintenta si la API responde con límite de peticiones (429)."""
    for inicio in range(0, len(chunks), lote):
        for intento in range(1, intentos + 1):
            try:
                vectorstore.add_documents(
                    chunks[inicio:inicio + lote], ids=ids[inicio:inicio + lote]
                )
                break
            except Exception as error:
                mensaje = str(error)
                limite = "429" in mensaje or "RESOURCE_EXHAUSTED" in mensaje
                if not limite or intento == intentos:
                    raise
                print(f"  Límite de peticiones: reintento {intento}/{intentos - 1} "
                      f"en {espera * intento} s...")
                time.sleep(espera * intento)


def indexar_corpus(corpus, persist_directory=DIRECTORIO, chunk_size=TAMANO_CHUNK,
                   chunk_overlap=SOLAPAMIENTO, es_documento=False, prefijo_id="corpus",
                   embedding=None):
    """Divide un corpus (lista de textos o de Documents), lo vectoriza y lo guarda.
    Los IDs son fijos: ejecutarlo dos veces actualiza los chunks, no los duplica."""
    if es_documento:
        chunks = partir_documentos(corpus, chunk_size, chunk_overlap)
    else:
        splitter = RecursiveCharacterTextSplitter(
            chunk_size=chunk_size, chunk_overlap=chunk_overlap
        )
        chunks = splitter.create_documents(corpus)

    verificar_integridad(chunks, corpus)

    ids = [f"{prefijo_id}_{i}" for i in range(len(chunks))]
    vectorstore = construir_vector_store(embedding or crear_embedding(), persist_directory)
    agregar_en_lotes(vectorstore, chunks, ids)
    return vectorstore


def indexar_manual(vectorstore, ruta, chunk_size=TAMANO_CHUNK, chunk_overlap=SOLAPAMIENTO,
                   espera=30):
    """Devuelve (estado, cantidad_de_chunks). Solo reindexa si el archivo cambió."""
    ruta = Path(ruta)
    existentes = vectorstore.get(where={"fuente": ruta.name}, include=["metadatas"])
    ids_existentes = existentes["ids"]

    if ids_existentes:
        meta = existentes["metadatas"][0]
        al_dia = (meta.get("huella") == huella_archivo(ruta)
                  and meta.get("total_chunks") == len(ids_existentes))
        if al_dia:
            return "sin cambios", 0

    chunks = partir_archivo(ruta, chunk_size, chunk_overlap)
    if not chunks:
        return "sin texto (¿PDF escaneado?)", 0

    if ids_existentes:                                   # el archivo cambió: se reemplaza
        vectorstore.delete(ids=ids_existentes)
    ids = [f"{ruta.name}-{i:04d}" for i in range(len(chunks))]
    agregar_en_lotes(vectorstore, chunks, ids, espera=espera)
    return "indexado", len(chunks)


def listar_manuales(carpeta):
    return sorted(p for p in Path(carpeta).iterdir()
                  if p.is_file() and p.suffix.lower() in EXTENSIONES)


def indexar_carpeta(vectorstore, carpeta=CARPETA_MANUALES, chunk_size=TAMANO_CHUNK,
                    chunk_overlap=SOLAPAMIENTO):
    resultados = []
    for ruta in listar_manuales(carpeta):
        estado, cantidad = indexar_manual(vectorstore, ruta, chunk_size, chunk_overlap)
        resultados.append((ruta.name, estado, cantidad))
        print(f"  {ruta.name}: {estado}" + (f" ({cantidad} chunks)" if cantidad else ""))
    return resultados


# =====================================================================
# 5. Abrir y mantener el vector store (abrir NO gasta tokens)
# =====================================================================
def cargar_vectorstore(persist_directory=DIRECTORIO, embedding=None):
    return construir_vector_store(embedding or crear_embedding(), persist_directory)


def eliminar_por_ids(vectorstore, ids_a_borrar):
    vectorstore.delete(ids=ids_a_borrar)


def reiniciar_coleccion(vectorstore, embedding=None, persist_directory=DIRECTORIO):
    """Borra la colección completa (incluye los fragmentos de ejemplo) y la recrea."""
    vectorstore.delete_collection()
    return construir_vector_store(embedding or crear_embedding(), persist_directory)


def agregar_documentos(vectorstore, nuevos_textos, prefijo_id, chunk_size=TAMANO_CHUNK,
                       chunk_overlap=SOLAPAMIENTO, fuente="agregado_manual"):
    """Agrega textos sueltos (por ejemplo, una instrucción nueva del plan minero)."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size, chunk_overlap=chunk_overlap
    )
    nuevos_chunks = splitter.create_documents(
        nuevos_textos, metadatas=[{"fuente": fuente} for _ in nuevos_textos]
    )
    ids_nuevos = [f"{prefijo_id}_{i}" for i in range(len(nuevos_chunks))]

    verificar_integridad(nuevos_chunks, nuevos_textos)

    try:
        vectorstore.add_documents(ids=ids_nuevos, documents=nuevos_chunks)
        print(f"Agregados {len(nuevos_chunks)} chunks con el prefijo {prefijo_id}")
    except Exception as error:
        print("Error al agregar nuevos documentos: ", error)


# =====================================================================
# 6. Búsqueda y contexto para el LLM
# =====================================================================
def buscar_similares(vectorstore, pregunta, k=3, umbral_distancia=None):
    """Búsqueda por significado. Devuelve [(Document, distancia)].
    La colección usa distancia coseno: 0 = idéntico, más alto = menos parecido.
    Con umbral_distancia se descartan los resultados más lejanos, para poder
    responder «no encontré eso en los manuales» en vez de usar chunks irrelevantes."""
    resultados = vectorstore.similarity_search_with_score(query=pregunta, k=k)
    if umbral_distancia is not None:
        resultados = [(doc, score) for doc, score in resultados if score <= umbral_distancia]

    if not resultados:
        print("Sin resultados dentro del umbral.")
    for i, (doc, score) in enumerate(resultados, start=1):
        print(f"[Resultado {i}] Distancia (score): {score:.4f}")
        print(f"Contenido: {doc.page_content}")
        if doc.metadata:
            print(f"Metadata: {doc.metadata}")
    return resultados


def formatear_contexto(chunks_recuperados):
    """Acepta Documents o tuplas (Document, distancia). Devuelve (contexto, citas)."""
    lineas, citas = [], {}
    for i, item in enumerate(chunks_recuperados, start=1):
        doc = item[0] if isinstance(item, tuple) else item
        fuente = doc.metadata.get("fuente", "desconocida")
        pagina = doc.metadata.get("pagina")
        lineas.append(f"[{i}] {doc.page_content}")
        citas[i] = f"{fuente} (pág. {pagina})" if pagina else fuente
    return "\n\n".join(lineas), citas


# =====================================================================
# 7. Simulación y línea de comandos
# =====================================================================
def simular_carpeta(carpeta=CARPETA_MANUALES, chunk_size=TAMANO_CHUNK,
                    chunk_overlap=SOLAPAMIENTO):
    """Muestra cómo quedarían los chunks sin llamar a la API."""
    for ruta in listar_manuales(carpeta):
        chunks = partir_archivo(ruta, chunk_size, chunk_overlap)
        if not chunks:
            print(f"  {ruta.name}: sin texto (¿PDF escaneado?)")
            continue
        largos = [len(c.page_content) for c in chunks]
        print(f"  {ruta.name}: {len(chunks)} chunks "
              f"(mín {min(largos)}, promedio {sum(largos) // len(largos)}, máx {max(largos)})")
        for c in chunks:
            if len(c.page_content) < 80:
                print(f"     ⚠ chunk muy corto ({len(c.page_content)}): "
                      f"{c.page_content[:60]!r}")


def main():
    parser = argparse.ArgumentParser(description="Indexa los manuales en Chroma.")
    parser.add_argument("--carpeta", default=CARPETA_MANUALES)
    parser.add_argument("--tamano", type=int, default=TAMANO_CHUNK)
    parser.add_argument("--solapamiento", type=int, default=SOLAPAMIENTO)
    parser.add_argument("--simular", action="store_true",
                        help="muestra cómo quedarían los chunks, sin llamar a la API")
    parser.add_argument("--reiniciar", action="store_true",
                        help="borra la colección y reindexa todo desde cero")
    args = parser.parse_args()

    if not Path(args.carpeta).is_dir():
        raise SystemExit(f"No existe la carpeta '{args.carpeta}'. Créala y copia ahí "
                         f"tus manuales (.pdf, .docx, .txt, .md).")
    if not listar_manuales(args.carpeta):
        raise SystemExit(f"No hay manuales en '{args.carpeta}'.")

    if args.simular:
        print("Simulación (no se usa la API):")
        simular_carpeta(args.carpeta, args.tamano, args.solapamiento)
        return

    load_dotenv()
    embedding = crear_embedding()
    vectorstore = cargar_vectorstore(embedding=embedding)
    try:
        if args.reiniciar:
            vectorstore = reiniciar_coleccion(vectorstore, embedding)
            print("Colección reiniciada.")
        print("Indexando:")
        indexar_carpeta(vectorstore, args.carpeta, args.tamano, args.solapamiento)
    except Exception as error:
        print("No se pudo indexar:", error)
        raise SystemExit(1)
    print("Chunks en la colección:", len(vectorstore.get()["ids"]))


if __name__ == "__main__":
    main()