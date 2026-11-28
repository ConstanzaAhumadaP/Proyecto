from dotenv import load_dotenv
from rag_indexer import cargar_vectorstore

load_dotenv()


def precision_at_k(ids_recuperados: list[str], ids_relevantes: set[str]) -> float:
    """
    ids_recuperados los que me trajo el retriever
    De los 'k' chunks que me trajo el retriever, ¿qué fracción realmente sirve?
    Devuelve 0.0 si el retriever no devolvió ningún id
    """
    if not ids_recuperados:
        return 0.0
    
    # Recorro uno por uno cada ID que devolvió el retriever, si acaso existe en ids_relevantes lo agrego a la lista de acertados
    acertados = [i for i in ids_recuperados if i in ids_relevantes] 

    return len(acertados) / len(ids_recuperados)


def recall_at_k(ids_recuperados: list[str], ids_relevantes: set[str]) -> float | None:
    """
    Exhaustividad
    De todos los chunks relevantes que existen en mi corpus, ¿qué fracción logré rescatar?
    Devuelve None si la pregunta no tiene respuesta en corpus (ids_relevantes es vacío)
    """
    if not ids_relevantes:
        return None
    
    acertados = [i for i in ids_recuperados if i in ids_relevantes]
    return len(acertados) / len(ids_relevantes)


def f1_score(precision: float, recall: float | None) -> float:
    """
    Media armónica entre precisión y exhaustividad: equilibrio entre ambos para comparar
    configuraciones distintas de k o chunk_size.
    """
    if recall is None or (precision + recall) == 0:
        return 0.0
    
    return 2 * precision * recall / (precision + recall)


def evaluar_recuperacion(retriever, casos: list[dict], k: int = 3):
    """
    Correr cada caso del conjunto de evaluaciones contra el retriever real de Chroma
    y va a calcular precisión, recall y F1
    """
    resultados = []

    for caso in casos:
        # 1.- Consultamos al retriever, cuáles son los chunks que me regresa la invocación. SI GASTA TOKENS
        chunks = retriever.invoke(caso["pregunta"])

        # 2.- Extraer los IDs
        ids_recuperados = [c.id for c in chunks]

        # 3.- Calculamos las métricas
        p = precision_at_k(ids_recuperados, caso["ids_relevantes"])
        r = recall_at_k(ids_recuperados, caso["ids_relevantes"])
        f1 = f1_score(p, r)

        # 4.- Agregar esas métricas a los resultados
        resultados.append({
            "pregunta": caso["pregunta"],
            "ids_recuperados": ids_recuperados,
            "precision": p,
            "recall": r,
            "f1": f1
        })
    
    return resultados


if __name__ == "__main__":
    K = 3
    vs = cargar_vectorstore()  # Abre ./chroma_db automáticamente (DIRECTORIO por defecto)

    print("Total chunks cargados:", len(vs.get()["ids"]))
    print("IDs disponibles:", vs.get()["ids"])

    pregunta = "¿Qué debe hacer el despachador si falla el sistema de comunicación o un equipo?"
    ids_relevantes = {"procedimiento_despacho.md-0001"}

    retriever = vs.as_retriever(search_kwargs={"k": K})
    chunks = retriever.invoke(pregunta)  # Consulta
    print(chunks)
    ids_recuperados = [c.id for c in chunks]

    precision = precision_at_k(ids_recuperados, ids_relevantes)
    print("Precision: ", precision)

    exhaustividad = recall_at_k(ids_recuperados, ids_relevantes)
    print("Exhaustividad: ", exhaustividad)

    f1 = f1_score(precision, exhaustividad)
    print("F1 Score: ", f1)

    casos_evaluacion = [
        {"pregunta": "¿Cuándo debe el despachador reasignar un camión a otra pala?", "ids_relevantes": {"procedimiento_despacho.md-0000"}},
        {"pregunta": "¿Qué ocurre si falla el sistema de comunicación por más de 5 minutos?", "ids_relevantes": {"procedimiento_despacho.md-0001"}},
        {"pregunta": "¿Cuál es la prioridad de descarga y la velocidad máxima en rampa?", "ids_relevantes": {"procedimiento_despacho.md-0002"}},
        {"pregunta": "¿Cuáles son los objetivos y etapas principales del plan?", "ids_relevantes": {"plan.docx-0000"}},
    ]

    resultados = evaluar_recuperacion(retriever, casos_evaluacion, k=K)
    print(resultados)