import contextvars
import hashlib
import json
import logging
import sys
import time
import uuid
from logging.handlers import RotatingFileHandler

from dotenv import load_dotenv
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableBranch, RunnableLambda, RunnablePassthrough
from langchain_google_genai import ChatGoogleGenerativeAI

from rag_indexer import cargar_vectorstore, formatear_contexto

UMBRAL_DISTANCIA = 0.45
MENSAJE_SIN_RESPUESTA = "No encontré información sobre eso en los manuales cargados."

RUTA_LOG = "rag_logs.jsonl"
MENSAJE_FALLA = "No pude consultar los manuales en este momento. Intenta de nuevo más tarde."

# Variable de contexto: como una global, pero aislada por hilo/tarea.
# Cada consulta tiene su propio trace_id y sus logs no se mezclan con los de otra.
trace_id_var = contextvars.ContextVar("trace_id", default=None)


# ---------- Formato del log: un JSON por línea ----------
class JsonFormatter(logging.Formatter):
    def format(self, record):
        payload = {
            "ts": self.formatTime(record, "%Y-%m-%dT%H:%M:%S"),
            "level": record.levelname,
            "msg": record.getMessage(),
            "trace_id": trace_id_var.get(),      # se toma solo de la consulta activa
        }
        if hasattr(record, "extra_data"):
            payload.update(record.extra_data)
        return json.dumps(payload, ensure_ascii=False)


logger = logging.getLogger("rag_pipeline")


def configurar_logger(ruta=RUTA_LOG, consola=True):
    """Consola + archivo rotativo (1 MB, 3 respaldos). Se puede reconfigurar sin duplicar."""
    logger.setLevel(logging.INFO)
    for h in list(logger.handlers):
        h.close()
        logger.removeHandler(h)
    handlers = []
    if consola:
        handlers.append(logging.StreamHandler(sys.stdout))
    handlers.append(RotatingFileHandler(
        ruta, maxBytes=1_000_000, backupCount=3, encoding="utf-8", delay=True
    ))
    for h in handlers:
        h.setFormatter(JsonFormatter())
        logger.addHandler(h)
    logger.propagate = False                     # evita que los logs salgan duplicados


configurar_logger()


# No se guarda el texto en crudo (preguntas ni manuales): solo una huella.
# Sirve para detectar repetidos o cambios sin exponer el contenido.
def generar_huella(texto: str) -> str:
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:12]


# ---------- Callback: escucha los eventos de LangChain y los registra ----------
class HandlerDeTrazabilidad(BaseCallbackHandler):
    def __init__(self):
        self._inicio = {}          # run_id -> instante de inicio, para medir latencia
        self._raiz = None          # run_id de la cadena principal

    def _marcar(self, run_id):
        self._inicio[run_id] = time.perf_counter()

    def _ms(self, run_id):
        inicio = self._inicio.pop(run_id, None)
        return None if inicio is None else round((time.perf_counter() - inicio) * 1000)

    # 1. Cadena principal
    def on_chain_start(self, serialized, inputs, *, run_id, parent_run_id=None, **kwargs):
        if parent_run_id is None:
            self._raiz = run_id
            self._marcar(run_id)
            logger.info("inicio_cadena", extra={"extra_data": {"root_run_id": str(run_id)}})

    def on_chain_end(self, outputs, *, run_id, parent_run_id=None, **kwargs):
        if run_id == self._raiz:
            logger.info("fin_cadena", extra={"extra_data": {"ms_total": self._ms(run_id)}})

    def on_chain_error(self, error, *, run_id, parent_run_id=None, **kwargs):
        if run_id == self._raiz:
            logger.error("error_cadena", extra={"extra_data": {
                "error_tipo": type(error).__name__, "ms_total": self._ms(run_id)}})

    # 2. Retriever: la búsqueda en los manuales
    def on_retriever_start(self, serialized, query, *, run_id, parent_run_id=None,
                           metadata=None, **kwargs):
        self._marcar(run_id)
        logger.info("retriever_start", extra={"extra_data": {
            "run_id": str(run_id),
            "parent_run_id": str(parent_run_id),
            "query_len": len(query),
            "query_hash": generar_huella(query),
            "meta_trace": (metadata or {}).get("trace_id"),
        }})

    def on_retriever_end(self, documents, *, run_id, parent_run_id=None, **kwargs):
        logger.info("retriever_end", extra={"extra_data": {
            "n_documents": len(documents),
            "huellas_docs": [generar_huella(d.page_content) for d in documents],
            "ms": self._ms(run_id),
        }})

    def on_retriever_error(self, error, *, run_id, parent_run_id=None, **kwargs):
        logger.error("retriever_error", extra={"extra_data": {
            "error_tipo": type(error).__name__, "ms": self._ms(run_id)}})

    # 3. Modelo (Gemini)
    def on_chat_model_start(self, serialized, messages, *, run_id, parent_run_id=None, **kwargs):
        self._marcar(run_id)
        logger.info("llm_start", extra={"extra_data": {
            "run_id": str(run_id),
            "parent_run_id": str(parent_run_id),
            "n_prompts": len(messages),
        }})

    def on_llm_end(self, response, *, run_id, parent_run_id=None, **kwargs):
        generacion = response.generations[0][0]
        texto_salida = generacion.text
        uso = getattr(getattr(generacion, "message", None), "usage_metadata", None) or {}
        logger.info("llm_end", extra={"extra_data": {
            "chars_respuesta": len(texto_salida),
            "respuesta_hash": generar_huella(texto_salida),
            "ms": self._ms(run_id),
            "tokens_entrada": uso.get("input_tokens"),      # base para calcular el costo
            "tokens_salida": uso.get("output_tokens"),
            "tokens_total": uso.get("total_tokens"),
        }})

    def on_llm_error(self, error, *, run_id, parent_run_id=None, **kwargs):
        logger.error("llm_error", extra={"extra_data": {
            "error_tipo": type(error).__name__, "ms": self._ms(run_id)}})


# ---------- La cadena: recuperar -> (si hay contexto) generar ----------
prompt_rag = ChatPromptTemplate.from_messages([
    ("system",
     "Eres un asistente de operaciones mina. Responde usando SOLO el contexto de los "
     "manuales. Cita la fuente de cada afirmación con su número entre corchetes, como [1]. "
     "Si el contexto no alcanza para responder, dilo explícitamente en vez de inventar."),
    ("human", "Contexto:\n{contexto}\n\nPregunta: {pregunta}"),
])


def construir_cadena_trazada(modelo, vectorstore, k=3, umbral_distancia=UMBRAL_DISTANCIA):
    """Se arma sin ejecutar. Si ningún fragmento es relevante, NO llama al modelo."""
    retriever = vectorstore.as_retriever(
        search_type="similarity_score_threshold",
        # colección con distancia coseno: relevancia = 1 - distancia
        search_kwargs={"k": k, "score_threshold": 1 - umbral_distancia},
    )
    recuperar = RunnablePassthrough.assign(
        chunks=RunnableLambda(lambda x: x["pregunta"]) | retriever
    )
    generar = (
        RunnablePassthrough.assign(contexto=lambda x: formatear_contexto(x["chunks"])[0])
        | RunnablePassthrough.assign(respuesta=prompt_rag | modelo | StrOutputParser())
    )
    sin_contexto = RunnableLambda(lambda x: {**x, "respuesta": MENSAJE_SIN_RESPUESTA})
    return recuperar | RunnableBranch((lambda x: not x["chunks"], sin_contexto), generar)


def ejecutar_consulta(vectorstore, pregunta, k=3, modelo=None,
                      umbral_distancia=UMBRAL_DISTANCIA):
    """Responde con fuentes y deja la traza de la consulta. Nunca lanza excepción."""
    token = trace_id_var.set(f"trace-{uuid.uuid4().hex[:8]}")
    trace_id = trace_id_var.get()
    try:
        if modelo is None:
            modelo = ChatGoogleGenerativeAI(model="gemini-3.5-flash-lite")
        cadena = construir_cadena_trazada(modelo, vectorstore, k, umbral_distancia)
        resultado = cadena.invoke(
            {"pregunta": pregunta},
            config={"callbacks": [HandlerDeTrazabilidad()],
                    "metadata": {"trace_id": trace_id}},
        )
        _, citas = formatear_contexto(resultado["chunks"])
        return {"respuesta": resultado["respuesta"], "citas": citas, "trace_id": trace_id}
    except Exception as error:
        logger.error("consulta_fallida", extra={"extra_data": {
            "error_tipo": type(error).__name__}})
        return {"respuesta": MENSAJE_FALLA, "citas": {}, "trace_id": trace_id}
    finally:
        trace_id_var.reset(token)          # limpia el trace_id para la próxima consulta


if __name__ == "__main__":
    load_dotenv()
    vectorstore = cargar_vectorstore()
    for pregunta in [
        "¿Qué hace el despachador si falla el sistema de comunicación?",
        "¿Cómo se hace el mantenimiento preventivo de los camiones?",
        "¿Cuál es la ley de cobre de enero?",
        "¿Cuál es el procedimiento de tronadura?",
    ]:
        resultado = ejecutar_consulta(vectorstore, pregunta)
        print(f"\n> {pregunta}")
        print(resultado["respuesta"])
        print("Fuentes:", resultado["citas"], "| trace_id:", resultado["trace_id"])