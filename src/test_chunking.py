from langchain_text_splitters import CharacterTextSplitter, RecursiveCharacterTextSplitter

# Manual de EJEMPLO, inventado solo para probar el chunking.
# Se reemplaza por el texto real de tus manuales (procedimiento de despacho, plan minero).
TEXTO = (
    "PROCEDIMIENTO DE DESPACHO (EJEMPLO)\n\n"
    "1. Asignación de camiones\n"
    "El despachador asigna cada camión a una pala según la cola de espera. "
    "Si la cola supera los 3 camiones, debe reasignar el equipo a otra pala. "
    "Toda asignación queda registrada en el sistema.\n\n"
    "2. Falla de comunicación\n"
    "Si el sistema de comunicación con los equipos falla por más de 5 minutos, "
    "el despachador pasa a asignación manual por radio. Debe informar al "
    "supervisor de turno y registrar la hora de inicio. Al restablecerse el "
    "sistema, verifica que las asignaciones coincidan con las manuales.\n\n"
    "3. Cambio de turno\n"
    "El despachador saliente informa al relevo el estado de la flota y las "
    "condiciones del frente de trabajo. La velocidad máxima en rampa durante "
    "el relevo es 25.5 km/h."
)


def mostrar(titulo, chunks):
    print(f"\n==== {titulo}: {len(chunks)} chunks ====")
    for i, chunk in enumerate(chunks):
        print(f"--- Chunk {i} ({len(chunk)} caracteres) ---")
        print(chunk)


def chunking_fijo(texto, tamano, solapamiento):
    """Corta por un separador fijo ('.'): no entiende la estructura del documento."""
    splitter = CharacterTextSplitter(
        separator=".", chunk_size=tamano, chunk_overlap=solapamiento
    )
    return splitter.split_text(texto)


def chunking_recursivo(texto, tamano, solapamiento):
    """Prueba separadores en orden: párrafo, línea, frase, palabra."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=tamano, chunk_overlap=solapamiento
    )
    return splitter.split_text(texto)


def partir_en_documentos(texto, fuente, tamano=400, solapamiento=60):
    """Chunks como Documents con metadatos, listos para guardar en Chroma."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=tamano, chunk_overlap=solapamiento, add_start_index=True
    )
    return splitter.create_documents([texto], metadatas=[{"fuente": fuente}])


if __name__ == "__main__":
    print(f"Texto original: {len(TEXTO)} caracteres")

    # overlap ~15 % del tamaño
    mostrar("FIJO (400 / 60)", chunking_fijo(TEXTO, 400, 60))
    mostrar("RECURSIVO (250 / 40): tamaño chico", chunking_recursivo(TEXTO, 250, 40))
    mostrar("RECURSIVO (400 / 60): una sección por chunk", chunking_recursivo(TEXTO, 400, 60))

    print("\n==== DOCUMENTS CON METADATOS ====")
    for doc in partir_en_documentos(TEXTO, fuente="procedimiento_despacho"):
        print(doc.metadata, "->", doc.page_content[:50].replace("\n", " "), "...")