# MINAI — Asistente de Operaciones Mina
### Gate 2: Integración RAG, Gobernanza y Evaluación

**Programa:** Especialización en Desarrollo con IA Generativa — Accenture  
**Proyecto:** MINAI  
**Estado:** Gate 2 — Implementación e integración

---

## 1. Descripción del proyecto

MINAI es un asistente de inteligencia artificial orientado a apoyar las operaciones mina mediante la consulta de manuales, procedimientos y documentos operativos.

El proyecto utiliza una arquitectura RAG (Retrieval-Augmented Generation), que permite recuperar información relevante desde documentos propios antes de generar una respuesta.

El objetivo es entregar respuestas fundamentadas en información documental, incorporando mecanismos de seguridad, trazabilidad, evaluación de recuperación y supervisión humana.

Este repositorio corresponde a la evolución del proyecto iniciado en Gate 1 e incorpora los componentes desarrollados durante el Módulo 2.

## 2. Objetivos del Gate 2

En esta etapa se implementan e integran los siguientes componentes:

- Pipeline de indexación y recuperación RAG.
- Persistencia y actualización incremental del índice vectorial.
- Recuperación de información con citas de fuentes.
- Evaluación de precisión, exhaustividad y F1.
- Instrumentación de latencia y consumo de tokens.
- Justificación de la estrategia de personalización.
- Prevención de ataques de prompt injection.
- Registro y versionado de prompts.
- Supervisión humana mediante LangGraph.
- Matriz de riesgos y controles de mitigación.
- Logging estructurado y trazabilidad de consultas.

## 3. Entregables del proyecto

| Entregable | Archivo | Descripción |
|---|---|---|
| Pipeline RAG e indexación incremental | `src/rag_indexer.py` | Procesa documentos TXT, MD, PDF y DOCX, genera fragmentos, incorpora metadatos y los almacena en Chroma. Permite actualizar el índice sin reconstruirlo completamente. |
| Consulta RAG con logging y trazabilidad | `src/logs_rag.py` | Ejecuta una consulta de principio a fin: recupera fragmentos, aplica la prevención de prompt injection, genera la respuesta con citas de fuentes y registra cada etapa en `rag_logs.jsonl` con un `trace_id`, latencia por etapa y tokens. |
| Evaluación de recuperación | `src/evaluador_rag.py` | Calcula precision@k, recall@k y F1 sobre el corpus del proyecto. |
| Registro de latencia y consumo | `registro_rag.py` | Ejecuta preguntas de prueba y registra tiempos de recuperación y generación, además del consumo de tokens. |
| Decisión de personalización | `docs/decision_personalizacion.md` | Justifica la elección de RAG frente a PEFT y fine-tuning completo. |
| Prevención de prompt injection | `src/prevencion_prompt_inyection.py` | Detecta y bloquea instrucciones maliciosas en consultas y documentos. |
| Registro de prompts | `src/registro_prompts.py` | Gestiona versiones de prompts, huellas SHA-256 e historial de cambios. |
| Supervisión humana | `src/grafo_supervision.py` | Implementa un flujo de revisión, aprobación o rechazo de nuevas versiones mediante LangGraph. |
| Matriz de riesgos | `src/matriz_riesgos.py` | Identifica, clasifica y propone controles para los riesgos del sistema. |

### Archivos de apoyo

| Archivo | Función |
|---|---|
| `src/prueba_embeddings.py` | Crea el vector store persistido: Chroma en `./chroma_db`, colección `manuales_mina` y distancia coseno. Lo usan `rag_indexer.py` y `logs_rag.py`. |
| `src/configuracion.py` | Rutas compartidas (`docs/` y `local/`) y la función `guardar_json`. Lo usan `registro_prompts.py`, `grafo_supervision.py` y `matriz_riesgos.py`. |
| `src/calibrar_umbral.py` | Mide qué distancia tiene el mejor fragmento de preguntas con y sin respuesta en los manuales, y sugiere el valor de `UMBRAL_DISTANCIA`. |

### Archivos y evidencias generadas

- `rag_logs.jsonl`: trazas estructuradas de cada consulta (una línea JSON por evento). Rota a 1 MB y conserva 3 respaldos (`rag_logs.jsonl.1`, `.2`, `.3`).
- `registros_latencia_costo.jsonl`: registro de latencia y consumo.
- `docs/registro_prompts.json`: historial de versiones de prompts.
- `local/prompt_activo.json`: versión activa del prompt.
- `docs/matriz_riesgos.json`: matriz de riesgos estructurada.
- `docs/matriz_riesgos.md`: matriz de riesgos documentada.
- `docs/diff_prompts.txt`: diferencias entre versiones de prompts.
- `docs/evidencias_simuladas/supervision.json`: evidencia de la verificación automática de la supervisión humana.

## 4. Requisitos e instalación

### 4.1. Requisitos previos

- Python 3.10 o superior.
- Git.
- Acceso a una API de Google Gemini cuando se utilice el modelo real.
- Entorno virtual de Python.

### 4.2. Clonar el repositorio

```bash
git clone https://github.com/ConstanzaAhumadaP/Proyecto.git
cd Proyecto
```

### 4.3. Crear y activar el entorno virtual

En macOS o Linux:

```bash
python3 -m venv venv
source venv/bin/activate
```

En Windows:

```bash
python -m venv venv
venv\Scripts\activate
```

### 4.4. Instalar dependencias

```bash
pip install -r requirements.txt
```

Las principales dependencias utilizadas son:

- python-dotenv
- langchain-core
- langchain-text-splitters
- langchain-google-genai
- langchain-chroma
- chromadb
- langgraph
- pypdf
- python-docx
- pytest

### 4.5. Configurar variables de entorno

Crear un archivo `.env` en la raíz del proyecto y agregar la clave API correspondiente:

```env
GOOGLE_API_KEY=tu_clave_api
```

La clave debe mantenerse privada y nunca debe subirse al repositorio.

El archivo `.env.example` debe contener únicamente la estructura de las variables necesarias, sin credenciales reales.

## 5. Estructura del proyecto

La organización general del repositorio contempla:

```text
Proyecto/
│
├── src/
│   ├── rag_indexer.py
│   ├── logs_rag.py
│   ├── evaluador_rag.py
│   ├── prevencion_prompt_inyection.py
│   ├── registro_prompts.py
│   ├── grafo_supervision.py
│   ├── matriz_riesgos.py
│   ├── prueba_embeddings.py
│   ├── configuracion.py
│   ├── calibrar_umbral.py
│   └── test_*.py
│
├── data/
│   └── manuales/
│       ├── procedimiento_despacho.md
│       ├── plan.docx
│       └── otros_documentos
│
├── docs/
│
├── local/
│
├── tests/
│
├── registro_rag.py
│
├── requirements.txt
├── .env.example
├── .gitignore
└── README.md
```

**Nota:** La estructura representa la organización lógica del proyecto. Las rutas definitivas deben coincidir con las configuradas en los scripts. Los comandos de este documento se ejecutan siempre desde la raíz del repositorio.

## 6. Guía de ejecución y comprobación

### 6.1. Simular el procesamiento de documentos

Permite revisar cómo se dividirán los documentos antes de realizar llamadas a la API de embeddings.

```bash
python3 src/rag_indexer.py --simular
```

También es posible configurar el tamaño de los fragmentos y su solapamiento:

```bash
python3 src/rag_indexer.py --carpeta data/manuales --tamano 800 --solapamiento 120 --simular
```

### 6.2. Indexar documentos

Ejecuta el pipeline de indexación y almacena los documentos en el vector store persistido.

```bash
python3 src/rag_indexer.py
```

Para reiniciar la colección y realizar una indexación desde cero:

```bash
python3 src/rag_indexer.py --reiniciar
```

El mecanismo incremental permite identificar documentos modificados y evitar procesar nuevamente aquellos que no presentan cambios. Una segunda ejecución sin cambios muestra `sin cambios` en cada documento y no consume tokens.

### 6.3. Evaluar la recuperación

Ejecuta la evaluación utilizando preguntas y respuestas de referencia asociadas al corpus del proyecto.

```bash
python3 src/evaluador_rag.py
```

Se obtienen las métricas:

- Precision@k.
- Recall@k.
- F1 Score.

Estas métricas permiten evaluar la calidad de los fragmentos recuperados por el sistema.

### 6.4. Registrar latencia y consumo de tokens

Ejecuta las consultas de prueba y registra los tiempos de procesamiento y consumo del modelo.

```bash
python3 registro_rag.py
```

Los resultados se almacenan en:

`registros_latencia_costo.jsonl`

Se consideran las etapas de recuperación y generación de respuestas, además del consumo de tokens de entrada y salida.

### 6.5. Consultar el RAG con logging y trazabilidad

Ejecuta consultas de principio a fin: busca en los manuales indexados, genera la respuesta con citas de fuentes y deja la traza de cada consulta.

```bash
python3 src/logs_rag.py
```

Requiere que los manuales ya estén indexados (apartado 6.2) y la clave API configurada. Por cada pregunta se imprime la respuesta, las fuentes consultadas y el `trace_id`, y se agregan los eventos a `rag_logs.jsonl`.

Para ver todos los eventos de una consulta:

```bash
grep "trace-xxxxxxxx" rag_logs.jsonl
```

(reemplazando `trace-xxxxxxxx` por el identificador que imprime la consulta).

Qué hace `logs_rag.py`, en orden:

1. **Revisa la pregunta** con el filtro de prompt injection. Si contiene un ataque, la bloquea **antes** de buscar o llamar al modelo.
2. **Recupera fragmentos** de Chroma, descartando los que superan el umbral de distancia (`UMBRAL_DISTANCIA`, calibrable con `calibrar_umbral.py`).
3. **Descarta los fragmentos sospechosos** y deja constancia en el log.
4. **Si no queda ningún fragmento relevante y seguro, no llama al modelo** y responde que no encontró información.
5. **Genera la respuesta** con el prompt de sistema y el contexto delimitado, citando las fuentes.
6. **Registra** cada etapa con su latencia y los tokens consumidos.

Si falla la API o la búsqueda, la función no lanza una excepción: devuelve un mensaje de respaldo y registra el error.

### 6.6. Ejecutar la protección contra prompt injection

```bash
python3 src/prevencion_prompt_inyection.py
```

Este componente incorpora mecanismos para detectar instrucciones maliciosas tanto en las consultas como en los documentos recuperados. `logs_rag.py` lo utiliza en cada consulta.

### 6.7. Gestionar versiones de prompts

```bash
python3 src/registro_prompts.py
```

Permite registrar versiones, calcular huellas SHA-256, comparar cambios y mantener un historial de prompts.

### 6.8. Ejecutar la supervisión humana

Para verificar automáticamente el mecanismo de supervisión:

```bash
python3 src/grafo_supervision.py --verificar
```

Para ejecutar el flujo interactivo de revisión:

```bash
python3 src/grafo_supervision.py
```

El sistema utiliza LangGraph para detener el flujo mediante `interrupt()` y permitir que una persona apruebe o rechace la nueva versión mediante `Command(resume=...)`.

La activación de una nueva versión queda condicionada a la decisión humana. Mientras no se apruebe una versión nueva, el RAG sigue usando la versión activa registrada en `local/prompt_activo.json`.

### 6.9. Generar la matriz de riesgos

```bash
python3 src/matriz_riesgos.py
```

Genera los archivos de documentación y registro de riesgos, incluyendo sus niveles, justificaciones, mitigaciones y mecanismos de supervisión.

### 6.10. Ejecutar las pruebas automáticas

```bash
pytest src tests -v
```

Las pruebas usan modelos y embeddings simulados: no llaman a la API ni consumen tokens.

## 7. Seguridad y gobernanza

MINAI incorpora mecanismos de seguridad para reducir riesgos asociados al uso de inteligencia artificial sobre documentación operativa.

Entre ellos:

- Protección de credenciales mediante variables de entorno.
- Separación entre instrucciones del sistema y contenido documental: las reglas van en el mensaje de sistema y los documentos, delimitados entre `<contexto>` y `</contexto>`, en el mensaje del usuario.
- Detección de instrucciones maliciosas en la pregunta y en cada fragmento recuperado, con bloqueo o descarte antes de llegar al modelo.
- Neutralización de las etiquetas `<contexto>` que aparezcan dentro de un documento.
- Registro de versiones e integridad de prompts, con la huella del prompt usado en cada consulta.
- Supervisión humana antes de activar cambios.
- Identificación y mitigación de riesgos.
- Logging estructurado sin exposición innecesaria de contenido sensible.

## 8. Observabilidad y trazabilidad

El sistema incorpora registros estructurados (`rag_logs.jsonl`, un JSON por línea) que permiten realizar seguimiento de las etapas de procesamiento de una consulta.

Se utiliza un identificador `trace_id` por consulta para correlacionar todos los eventos de una misma ejecución.

Eventos que se registran:

| Evento | Qué indica |
|---|---|
| `inicio_cadena` / `fin_cadena` | Comienzo y fin de la consulta, con la latencia total (`ms_total`) |
| `retriever_start` / `retriever_end` | Búsqueda en los manuales: tamaño y huella de la consulta, cantidad de fragmentos recuperados, huellas de los fragmentos y latencia (`ms`) |
| `llm_start` / `llm_end` | Llamada al modelo: huella del prompt de sistema usado, tokens de entrada, salida y total, y latencia (`ms`) |
| `inyeccion_bloqueada` | Se bloqueó una pregunta con un ataque (evento de seguridad) |
| `documento_descartado` | Se descartó un fragmento sospechoso, con su fuente (evento de seguridad) |
| `retriever_error`, `llm_error`, `error_cadena`, `consulta_fallida` | Errores en cada etapa |

La huella del prompt de sistema (`prompt_sistema_huella`) coincide con la que guarda `registro_prompts.py`, por lo que cada respuesta puede asociarse a la versión exacta del prompt que la generó.

Se evita almacenar el contenido crudo: los registros guardan **huellas y longitudes** de las preguntas, de los fragmentos y de las respuestas, no su texto.

## 9. Evaluación y criterios de aceptación del Gate 2

La evaluación del proyecto considera las siguientes dimensiones:

| Dimensión | Ponderación |
|---|---:|
| Pipeline funcional | 25% |
| Recuperación y citación | 15% |
| Costo y latencia | 10% |
| Personalización | 15% |
| Observabilidad | 15% |
| Seguridad y gobernanza | 20% |
| **Total** | **100%** |

Adicionalmente, se consideran cuatro condiciones no compensables:

1. El pipeline debe ejecutarse de principio a fin.
2. Las respuestas deben incluir citas de fuentes.
3. Los registros no deben exponer contenido crudo sensible.
4. El mecanismo de supervisión humana debe funcionar correctamente.

## 10. Checklist de entrega

### Pipeline RAG
- [ ] El corpus se indexa correctamente.
- [ ] El índice vectorial queda persistido.
- [ ] La actualización incremental funciona.
- [ ] El sistema recupera información y genera respuestas.

### Recuperación y evaluación
- [ ] Se calcularon las métricas de precisión y exhaustividad.
- [ ] Las respuestas incluyen referencias a las fuentes utilizadas.

### Observabilidad
- [ ] Se registran las etapas del procesamiento.
- [ ] Se utiliza un `trace_id` por consulta.
- [ ] Se registra el consumo de tokens.
- [ ] Se mide la latencia.

### Seguridad y gobernanza
- [ ] Se probó el filtro contra prompt injection.
- [ ] Se registran las versiones de prompts.
- [ ] La supervisión humana funciona.
- [ ] La matriz de riesgos está documentada.

### Documentación y entrega
- [ ] Las instrucciones de instalación están actualizadas.
- [ ] Se documenta cómo indexar y ejecutar el sistema.
- [ ] Se verificó el funcionamiento completo.
- [ ] Se subieron los cambios al repositorio de GitHub.

## 11. Publicación del proyecto

Para registrar y subir los cambios del Gate 2 al repositorio:

```bash
git add .
git commit -m "entrega Gate 2: integracion y orquestacion"
git push
```

Antes de realizar la entrega, verificar que los archivos necesarios estén incluidos y que no se hayan subido credenciales, archivos `.env` ni información sensible.

Deben estar en el `.gitignore` y no subirse: `.env`, `chroma_db/`, `local/`, `rag_logs.jsonl` y sus respaldos (`rag_logs.jsonl.*`), `trazas_agente.jsonl`, `error.log` y los datos reales de producción. El archivo `registros_latencia_costo.jsonl` puede subirse como evidencia solo si sus preguntas son las de prueba fijas del script.

---

## 12. Evolución del proyecto

El proyecto MINAI se desarrolla progresivamente durante la Especialización en Desarrollo con IA Generativa.

- **Gate 1:** construcción de la base del proyecto y configuración del entorno.
- **Gate 2:** integración del sistema RAG, evaluación, observabilidad, seguridad y gobernanza.
- **Gate 3:** evolución hacia una aplicación completa, incorporando las funcionalidades que correspondan a la siguiente etapa del programa.
