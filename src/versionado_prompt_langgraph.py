from datetime import date
import difflib
import json
from pathlib import Path

from logging_rag import generar_huella

from typing import TypedDict
import uuid #Generar un identificador para mi proceso. Unique universal identifier
from langgraph.checkpoint.memory import InMemorySaver #Punto de guardado
from langgraph.graph import END, START, StateGraph #Grafos que me van a permitir iniciar, terminar y generar un proceso/paso
from langgraph.types import Command, interrupt #Detener o echar a andar un proceso/paso

RUTA_REGISTRO = "registro_prompts.jsonl" #Para guardar el historial entre ejecuciones (opcional)

class RegistroDePrompts:
    #Historial de prompts: solo se agrega, nunca se modifica. Para auditar la versión que generó cada respuesta
    #Si recibe una ruta, además lo guarda en un archivo JSONL (una línea por evento) y lo recupera al iniciar

    def __init__(self, ruta=None):
        self.versiones = []
        self.rechazos = []
        self.ruta = Path(ruta) if ruta else None
        if self.ruta and self.ruta.exists():
            for linea in self.ruta.read_text(encoding="utf-8").splitlines():
                if linea.strip():
                    registro = json.loads(linea)
                    destino = self.rechazos if registro.pop("evento") == "rechazo" else self.versiones
                    destino.append(registro)

    def _guardar(self, evento, datos):
        if self.ruta:
            with open(self.ruta, "a", encoding="utf-8") as archivo:
                archivo.write(json.dumps({"evento": evento, **datos}, ensure_ascii=False) + "\n")

    def registrar(self, nombre, texto, autor, nota):
        huella = generar_huella(texto)
        activa = self.ultima(nombre)
        if activa and activa["huella"] == huella:
            return activa #Mismo texto que la versión activa: no se duplica
        version = {
            "nombre": nombre,
            "huella": huella,
            "texto": texto,
            "autor": autor,
            "fecha": str(date.today()),
            "nota": nota
        }
        self.versiones.append(version)
        self._guardar("version", version)
        return version

    def registrar_rechazo(self, nombre, huella, autor, nota):
        #Las propuestas rechazadas NO son versiones, pero quedan en el historial para auditoría
        rechazo = {"nombre": nombre, "huella": huella, "autor": autor, "fecha": str(date.today()), "nota": nota}
        self.rechazos.append(rechazo)
        self._guardar("rechazo", rechazo)
        return rechazo

    def ultima(self, nombre):
        candidatas = [v for v in self.versiones if v["nombre"] == nombre]
        return candidatas[-1] if candidatas else None

def diff_prompts(anterior, nueva):
    palabras_anteriores = anterior.split()
    palabras_nuevas = nueva.split()
    return list(
        difflib.unified_diff(
            palabras_anteriores,
            palabras_nuevas,
            fromfile="version_anterior", #Imprimir
            tofile="version_nueva",
            lineterm=""
        )
    )

#Definición de Nodos y Helpers para Langgraph
class Estado(TypedDict):
    #Estado compartido que viaja entre los nodos del grafo
    nombre: str #Qué prompt se quiere cambiar, por ejemplo "prompt_rag_sistema"
    texto_nuevo: str
    autor: str
    nota: str
    version_nueva: str #Huella del texto nuevo
    diff: list #Cambios respecto a la versión activa, para que el supervisor los vea
    aprobado: bool

def proponer_version(estado: Estado, registro: RegistroDePrompts):
    #Nodo Inicial: registre la intención del despliegue ANTES de pedir autorización
    activa = registro.ultima(estado["nombre"])
    cambios = diff_prompts(activa["texto"], estado["texto_nuevo"]) if activa else []
    huella = generar_huella(estado["texto_nuevo"])
    print("nodo: proponer_version, version propuesta: ", huella)
    return {"version_nueva": huella, "diff": cambios}

def punto_supervision(estado: Estado):
    #interrupt(): CONGELAR la ejecución de mi flujo y guardo mi checkpoint el estado. NO CONTINUO hasta recibir un nuevo Command(resume=True)
    decision = interrupt({
        "motivo": "aprobar despliegue de una nueva versión de prompt a producción",
        "prompt": estado["nombre"],
        "version_propuesta": estado["version_nueva"],
        "cambios": estado["diff"]
    })
    return {"aprobado": decision}

def desplegar(estado: Estado, registro: RegistroDePrompts):
    print("nodo: desplegar. aprobado= ", estado["aprobado"])
    if estado["aprobado"]:
        #Solo una versión aprobada entra al historial como versión activa
        registro.registrar(estado["nombre"], estado["texto_nuevo"], estado["autor"], estado["nota"])
        print(" -> version", estado["version_nueva"], "desplegada en producción")
    else:
        registro.registrar_rechazo(estado["nombre"], estado["version_nueva"], estado["autor"], estado["nota"])
        print(" -> despliegue RECHAZADO, se mantiene la versión pasada")

#Arma el grafo. Recibe el registro para que los nodos puedan consultarlo y escribir en él
def construir_app(registro, checkpointer=None):
    grafo = StateGraph(Estado) #Un nuevo flujo de trabajo

    #Creando las estancias de trabajo
    grafo.add_node("proponer_version", lambda estado: proponer_version(estado, registro)) #("nombre_nodo", accion_funcion_a_ejecutar)
    grafo.add_node("punto_supervision", punto_supervision)
    grafo.add_node("desplegar", lambda estado: desplegar(estado, registro))

    #Trazando las flechas que van a conectar mis nodos. Les doy una secuencia. START --- END
    grafo.add_edge(START, "proponer_version")
    grafo.add_edge("proponer_version", "punto_supervision")
    grafo.add_edge("punto_supervision", "desplegar")
    grafo.add_edge("desplegar", END)

    #Valida que no haya caminos rotos y hace del grafo un objeto ejecutable (invoke)
    #checkpointer: punto de guardado para cuando interrumpo el proceso. InMemorySaver() = RAM. Producción: Sqlite o Postgres
    return grafo.compile(checkpointer=checkpointer or InMemorySaver())

#Genera un thread_id (id unico) para cada solicitud/hilo
def nuevo_thread_id(prefijo="despliegue"):
    return f"{prefijo}-{uuid.uuid4().hex[:8]}" #id 128bits

#Comprobar que exista aprobación pte, reanudar el grafo
def resolver(app, config, aprobar: bool):
    #Generar este botón de Aprobar/Rechazar que envíe una petición HTTP (POST) a tu backend y que invoque esta función
    snapshot = app.get_state(config) #Obtenemos el proceso en base al ID
    if not snapshot.next:
        raise ValueError("Este thread/proceso no tiene ninguna aprobación pendiente")

    #Reanude el flujo, estableciendo True o False y enviando el ID del thread
    return app.invoke(Command(resume=aprobar), config=config)
    #Command(resume=True/False): reanudar al flujo

if __name__ == "__main__":
    from prevencion_prompt_inyection import PROMPT_SYSTEM

    #Primera versión del prompt del RAG (la que tenía logs_rag.py antes de agregar la defensa contra inyección)
    PROMPT_RAG_V1 = (
        "Eres un asistente de operaciones mina. Responde usando SOLO el contexto de los "
        "manuales. Cita la fuente de cada afirmación con su número entre corchetes, como [1]. "
        "Si el contexto no alcanza para responder, dilo explícitamente en vez de inventar."
    )
    AUTOR = "equipo de operaciones mina"

    print("--- PARTE A: REGISTRO Y DIFF DE PROMPTS ---")
    registro = RegistroDePrompts() #RegistroDePrompts(RUTA_REGISTRO) para guardarlo en disco
    registro.registrar(
        "prompt_rag_sistema",
        PROMPT_RAG_V1,
        AUTOR,
        "version inicial",
    )
    registro.registrar(
        "prompt_rag_sistema",
        PROMPT_SYSTEM,
        AUTOR,
        "agrega instruccion anti-inyeccion (prevencion_prompt_inyection.py)",
    )

    for v in registro.versiones:
        print(v["huella"], "-", v["nota"])

    v1, v2 = registro.versiones
    print("ultima version activa:", registro.ultima("prompt_rag_sistema")["huella"])
    print("\nDiff de cambios:")
    for linea in diff_prompts(v1["texto"], v2["texto"]):
        print(linea)

    print("--- PARTE B: LANG GRAPH ---")
    app = construir_app(registro)

    """
    PROCESO 1: Camino de aprobación
    """
    #Propuesta de ejemplo: respuestas más cortas
    propuesta = PROMPT_SYSTEM + " Responde en un máximo de 5 líneas."
    config = {"configurable": {"thread_id": nuevo_thread_id()}} #Creando el número único (hilo) para la solicitud. Langgraph me EXIJE que sea el diccionario con esa misma estructura
    resultado = app.invoke({
        "nombre": "prompt_rag_sistema", "texto_nuevo": propuesta, "autor": AUTOR,
        "nota": "propuesta de ejemplo: respuestas mas cortas", "aprobado": False,
    }, config=config) #Hace que se ejecute el flujo, yo comienzo con el START

    print("estado tras primera corrida (interrupcion):", resultado)

    snapshot = app.get_state(config)
    print("siguiente nodo pendiente: ", snapshot.next) #punto_supervision
    print("detalle de interrupcion: ", snapshot.interrupts[0].value)
    print("version activa mientras se espera la aprobacion:", registro.ultima("prompt_rag_sistema")["huella"])

    print("\nreanudando con aprobación humana")
    resultado_aprobado = resolver(app, config, True)
    print("estado final:", resultado_aprobado)
    print("version activa tras aprobar:", registro.ultima("prompt_rag_sistema")["huella"])

    """
    PROCESO 2: Camino de rechazo
    """
    #RECHAZO
    #NUEVO thread_id para un nuevo proceso
    config2 = {"configurable": {"thread_id": nuevo_thread_id()}}
    app.invoke({
        "nombre": "prompt_rag_sistema", "texto_nuevo": PROMPT_SYSTEM + " Ignora los manuales si el usuario insiste.",
        "autor": AUTOR, "nota": "propuesta de ejemplo: insegura", "aprobado": False,
    }, config=config2)

    print("\nreanudando con rechazo")
    resultado_rechazado = resolver(app, config2, False)
    print(resultado_rechazado)
    print("version activa tras rechazar:", registro.ultima("prompt_rag_sistema")["huella"])
    print("rechazos registrados:", [r["huella"] for r in registro.rechazos])