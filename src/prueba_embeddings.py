import numpy as np
from dotenv import load_dotenv
from langchain_google_genai import GoogleGenerativeAIEmbeddings
from langchain_chroma import Chroma

NOMBRE_COLECCION = "manuales_mina"      # colección propia del proyecto
DIRECTORIO = "./chroma_db"

# Fragmentos de EJEMPLO, inventados solo para probar el flujo.
# Se reemplazan por chunks reales de tus manuales (procedimiento de despacho, plan minero).
FRAGMENTOS = {
    "desp-001": "Si un camión queda sin asignación, el despachador debe asignarlo "
                "a la pala con menor cola de espera.",
    "desp-002": "Si falla el sistema de comunicación con los equipos, el despachador "
                "pasa a asignación manual por radio hasta que se restablezca.",
    "plan-001": "El plan minero mensual define las toneladas objetivo por fase "
                "y por turno.",
    "seg-001": "En el cambio de turno, los operadores deben informar al relevo "
               "las condiciones del frente de trabajo.",
}


def crear_embedding():
    return GoogleGenerativeAIEmbeddings(model="models/gemini-embedding-001")


def similitud_coseno(a, b):
    a, b = np.array(a), np.array(b)
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))


def probar_embedding(embedding):
    """Un embedding es una lista de números que representa el significado del texto."""
    base = embedding.embed_query("¿Qué hago si falla el sistema de despacho?")
    parecida = embedding.embed_query("¿Qué pasa si se cae el sistema de asignación de camiones?")
    distinta = embedding.embed_query("Receta de pan amasado")

    print("Dimensión:", len(base))
    print("Primeros valores:", base[:5])
    print("Similitud con frase parecida:", round(similitud_coseno(base, parecida), 3))
    print("Similitud con frase distinta:", round(similitud_coseno(base, distinta), 3))


def construir_vector_store(embedding, directorio=DIRECTORIO):
    return Chroma(
        collection_name=NOMBRE_COLECCION,
        embedding_function=embedding,
        persist_directory=directorio,
        collection_metadata={"hnsw:space": "cosine"},   # distancia coseno: 0 = idéntico
    )


def cargar_fragmentos(vector_store, fragmentos=FRAGMENTOS):
    """IDs fijos: si se corre dos veces, actualiza en vez de duplicar."""
    vector_store.add_texts(
        texts=list(fragmentos.values()),
        ids=list(fragmentos.keys()),
        metadatas=[{"fuente": "ejemplo"} for _ in fragmentos],
    )


def buscar(vector_store, consulta, k=2):
    return vector_store.similarity_search_with_score(consulta, k=k)


if __name__ == "__main__":
    load_dotenv()
    embedding = crear_embedding()

    try:
        probar_embedding(embedding)
        vector_store = construir_vector_store(embedding)
        cargar_fragmentos(vector_store)
    except Exception as error:
        mensaje = str(error)
        if "429" in mensaje or "RESOURCE_EXHAUSTED" in mensaje:
            print("Límite de peticiones alcanzado. Intenta de nuevo en unos minutos.")
        else:
            print("No se pudo generar el embedding:", mensaje)
        raise SystemExit(1)           # sin embedding no tiene sentido seguir

    datos = vector_store.get()
    print("\nIDs almacenados:", datos["ids"])

    consulta = "¿Qué ocurre si mi red falla?"
    print(f"\nConsulta: {consulta}")
    for doc, distancia in buscar(vector_store, consulta, k=2):
        print(f"  [{distancia:.3f}] ({doc.metadata.get('fuente')}) {doc.page_content}")