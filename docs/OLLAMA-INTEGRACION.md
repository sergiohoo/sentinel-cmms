# Prompt — Reemplazar Claude con Ollama + RAG en Sentinel CMMS

> Este documento es un **prompt completo** para una sesión futura con un agente de codificación. El objetivo es reemplazar (o coexistir con) la integración actual de Claude por un stack 100% on-premise basado en Ollama, embeddings locales y RAG, manteniendo toda la capacidad offline de Sentinel CMMS.

---

## Por qué hacer esto

El conector actual con Claude API es funcional pero tiene tres problemas de cara al cliente minero:

1. **Datos salen de la red del cliente**. Los técnicos describen fallas, equipos críticos, OTs en lenguaje natural. Cada query a Claude envía esa información a servidores de Anthropic en EE.UU. Las mineras grandes lo prohíben por política. Las medianas lo cuestionan en TI.
2. **Costo recurrente impredecible**. ~USD 3-5/día/planta a escala razonable, pero crece con la adopción. Es CAPEX vs OPEX, y los compradores industriales prefieren comprar hardware una vez.
3. **No funciona offline-real**. Si la mina pierde conexión satelital (común en remoto), el "asistente IA" se cae. La promesa offline-first del producto se rompe.

Ollama + RAG sobre datos locales resuelve los tres. El trade-off es **calidad de razonamiento** (modelos 8-14B vs Claude Sonnet) y **complejidad de despliegue**. Para los 7 casos de uso del CMMS minero (listar tareas, reportar falla, registrar lectura, consultar histórico, redactar informe corto, sugerir failure code, ejecutar checklist por voz) un modelo de 12-14B con RAG bien hecho es **suficiente**.

---

## Estado actual del agente IA (lo que existe)

- **Backend**: [maintenance/ai_service.py](../maintenance/ai_service.py) implementa `MiningAssistant` con `process_with_claude(text, user)`. Llama a `anthropic.Anthropic` directamente. Hay system prompt minero, context injection (OTs activas, alertas, correctivos), cache Django, rate limit por usuario.
- **Backend endpoint**: [maintenance/ai_views.py](../maintenance/ai_views.py) `process_command_view` con routing inteligente (`_should_use_claude`) que decide entre Claude o el motor regex local.
- **Frontend**: [frontend/src/components/ai/AIAssistant.vue](../frontend/src/components/ai/AIAssistant.vue) ya soporta indicador de fuente (`'claude' | 'local' | 'offline'`). Solo hay que agregar `'ollama'` al union type.
- **Motor offline puro**: [frontend/src/offline/aiEngine.ts](../frontend/src/offline/aiEngine.ts) con regex + Fuse.js + diccionario de sinónimos mineros. **Este motor se mantiene** como capa más rápida y siempre disponible. Ollama es la capa intermedia entre regex y Claude.

---

## Arquitectura propuesta

### Tres capas, una decisión por query

```
Usuario escribe / dicta una pregunta
        │
        ▼
┌─────────────────────────────────────────────┐
│  CAPA 1 — Motor regex offline (existente)   │
│  frontend/src/offline/aiEngine.ts           │
│                                             │
│  Casos: "mis tareas", "iniciar X",          │
│         "completar paso 3", "horómetro N"   │
│  Latencia: <50ms | Costo: 0                 │
└─────────────────┬───────────────────────────┘
                  │ no match → escala
                  ▼
┌─────────────────────────────────────────────┐
│  CAPA 2 — Ollama + RAG (nuevo, on-premise)  │
│  Backend: maintenance/ai_service_ollama.py  │
│                                             │
│  Casos: análisis, redacción de informes,    │
│         consultas históricas, sugerencias   │
│         de failure code, ISO references     │
│  Latencia: 2-5s | Costo: 0 (post hardware)  │
│  Requiere: Ollama corriendo local           │
└─────────────────┬───────────────────────────┘
                  │ opcionalmente escala
                  ▼
┌─────────────────────────────────────────────┐
│  CAPA 3 — Claude API (existente, opcional)  │
│  maintenance/ai_service.py                  │
│                                             │
│  Casos: solo si Ollama no está disponible   │
│         Y el cliente acepta enviar datos    │
│  Latencia: 1-3s | Costo: USD 3-5/día        │
└─────────────────────────────────────────────┘
```

### Configuración por ambiente

```env
# .env
AI_BACKEND=ollama        # 'ollama' | 'claude' | 'local_only'
OLLAMA_BASE_URL=http://ollama:11434
OLLAMA_MODEL=qwen2.5:14b
OLLAMA_EMBEDDING_MODEL=nomic-embed-text
RAG_VECTOR_STORE=pgvector  # 'pgvector' | 'chromadb'
ANTHROPIC_API_KEY=        # solo si AI_BACKEND=claude o como fallback
```

---

## Stack tecnológico recomendado

### Modelo LLM: Qwen 2.5 14B Instruct

**Por qué**:
- Excelente soporte multilingüe (mejor que Llama en español)
- 14B params: corre cómodo en una GPU consumer (RTX 4070 12GB) o un servidor con CPU + 32GB RAM (más lento pero viable)
- Open weights, licencia comercial OK
- Buen razonamiento para su tamaño, comparable a GPT-3.5 en benchmarks de español

**Alternativas**:
- **Llama 3.2 8B**: más liviano, suficiente para casos simples, español aceptable
- **Mistral Nemo 12B**: equilibrio razonable, multilingüe nativo
- **Mixtral 8x7B Instruct**: top de la gama open-source pero pesado (>26GB RAM mínimo)

**Recomendación operativa**: empezar con `qwen2.5:14b` y benchmark contra el dataset de chancado. Si latencia >5s consistentemente, bajar a `qwen2.5:7b`.

### Embeddings: nomic-embed-text

**Por qué**:
- ~140M params, corre en CPU sin problema
- Soporta español aceptablemente
- 768 dimensiones (compatible con pgvector default)
- Disponible directamente en Ollama (`ollama pull nomic-embed-text`)

**Alternativa**: `mxbai-embed-large` (1024 dim, más calidad, más lento).

### Vector store: pgvector

**Por qué pgvector y no ChromaDB**:
- Sentinel ya usa PostgreSQL — no agregar otro servicio
- pgvector es maduro, estable, y permite hacer joins SQL contra las otras tablas (filtrar por company, equipment, fecha)
- Una tabla menos que mantener en producción
- Un solo backup cubre todo

### Framework: LangChain (no LlamaIndex)

**Por qué LangChain sobre LlamaIndex** para este caso:
- LangChain tiene mejor abstracción de **agents con tools** — lo que necesitamos para que el modelo pueda invocar funciones del CMMS (consultar OTs, buscar equipo, etc.)
- LlamaIndex es mejor para RAG puro sobre documentos, pero acá no es solo RAG — es agente con acción
- LangChain tiene integración directa con Ollama (`ChatOllama`, `OllamaEmbeddings`)
- Más documentación en español por madurez

**Componentes específicos a usar**:
- `langchain_ollama.ChatOllama` — wrapper del modelo
- `langchain_ollama.OllamaEmbeddings` — para embeddings
- `langchain_postgres.PGVector` — vector store con pgvector
- `langchain.agents.create_tool_calling_agent` — agente con herramientas
- `langchain.tools.tool` — decorador para definir tools

---

## Casos de uso a soportar (los 7 críticos)

| # | Caso de uso | Capa óptima | Tools necesarias |
|---|---|---|---|
| 1 | "Mis tareas de hoy" | Regex offline | — |
| 2 | "Reportar falla en CHS-202: vibración alta" | Ollama + RAG | `create_work_order_draft`, `suggest_failure_code` |
| 3 | "Iniciar OT del manto chancador primario" | Regex offline | — |
| 4 | "Horómetro CHP-001 son 8520 horas" | Regex offline | — |
| 5 | "¿Cuándo cambiamos los rodamientos del CC-201?" | Ollama + RAG | `query_failure_history` |
| 6 | "Redacta informe de cierre de la OT actual" | Ollama + RAG | `get_work_order_full`, `generate_closing_report` |
| 7 | "¿Qué dice ISO 14224 sobre fallas de manto?" | Ollama + RAG | `search_standards_kb` |

Los casos 1, 3, 4 ya funcionan offline puro. Los casos 2, 5, 6, 7 son los que justifican Ollama+RAG.

---

## Plan de implementación detallado

### Fase 1 — Infraestructura (1 día)

#### 1.1 Agregar Ollama al docker-compose
```yaml
# docker-compose.yml — agregar nuevo servicio
services:
  ollama:
    image: ollama/ollama:latest
    volumes:
      - ollama_data:/root/.ollama
    ports:
      - "11434:11434"
    deploy:
      resources:
        reservations:
          devices:
            - driver: nvidia
              count: 1
              capabilities: [gpu]
    healthcheck:
      test: ["CMD", "ollama", "list"]
      interval: 30s
      timeout: 10s
      retries: 3

volumes:
  ollama_data:
```

**Nota GPU**: el bloque `deploy.resources` solo aplica si el host tiene NVIDIA Container Toolkit. Para CPU-only, omitirlo (será más lento pero funcionará).

#### 1.2 Habilitar pgvector en PostgreSQL
- Cambiar imagen a `pgvector/pgvector:pg16` en docker-compose
- Crear migración Django que ejecute `CREATE EXTENSION IF NOT EXISTS vector;`
- Agregar `pgvector` y `langchain-postgres` a `requirements.txt`

#### 1.3 Pre-descargar modelos en build
Crear `Dockerfile.ollama-init` que monte el volumen y ejecute:
```bash
ollama pull qwen2.5:14b
ollama pull nomic-embed-text
```

O hacer una task de management Django que se ejecute al primer boot del backend:
```python
# core/management/commands/setup_ollama.py
import requests
class Command(BaseCommand):
    def handle(self, *args, **opts):
        for model in ['qwen2.5:14b', 'nomic-embed-text']:
            requests.post('http://ollama:11434/api/pull', json={'name': model})
```

### Fase 2 — Backend service (2-3 días)

#### 2.1 Nuevo modelo `KnowledgeDocument`

Para almacenar documentos que serán indexados (manuales, ISO refs, histórico de OTs cerradas).

```python
# core/models.py o nueva app knowledge_base/
class KnowledgeDocument(models.Model):
    class DocType(models.TextChoices):
        EQUIPMENT_MANUAL = 'EQUIPMENT_MANUAL', 'Equipment Manual'
        WORK_ORDER_HISTORY = 'WORK_ORDER_HISTORY', 'Work Order History'
        STANDARD_REFERENCE = 'STANDARD_REFERENCE', 'Standard Reference (ISO/DS)'
        FAILURE_CASE = 'FAILURE_CASE', 'Failure Case Study'

    id = models.UUIDField(primary_key=True, default=uuid.uuid4)
    company = models.ForeignKey('core.Company', on_delete=models.CASCADE)
    doc_type = models.CharField(max_length=30, choices=DocType.choices)
    title = models.CharField(max_length=300)
    content = models.TextField()
    metadata = models.JSONField(default=dict)
    equipment = models.ForeignKey('assets.Equipment', null=True, blank=True, on_delete=models.SET_NULL)
    indexed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
```

#### 2.2 Vector store

```python
# knowledge_base/vector_store.py
from langchain_postgres import PGVector
from langchain_ollama import OllamaEmbeddings
from django.conf import settings

embeddings = OllamaEmbeddings(
    model=settings.OLLAMA_EMBEDDING_MODEL,
    base_url=settings.OLLAMA_BASE_URL,
)

vectorstore = PGVector(
    embeddings=embeddings,
    collection_name='sentinel_knowledge',
    connection=f'postgresql+psycopg://{settings.DB_USER}:...@{settings.DB_HOST}/{settings.DB_NAME}',
    use_jsonb=True,
)
```

#### 2.3 Indexación automática de OTs cerradas

Cada vez que una OT se cierra, indexarla en el vector store:

```python
# maintenance/services.py — al final de transition_work_order si new_status == CLOSED
from knowledge_base.tasks import index_work_order_async
transaction.on_commit(lambda: index_work_order_async.delay(str(wo.id)))

# knowledge_base/tasks.py
@shared_task
def index_work_order_async(work_order_id):
    from maintenance.models import WorkOrder
    from .vector_store import vectorstore
    wo = WorkOrder.objects.select_related('equipment', 'failure_code', 'cause_code', 'remedy_code').get(id=work_order_id)

    content = f"""
    OT {wo.number} - {wo.title}
    Equipo: {wo.equipment.code} ({wo.equipment.name})
    Tipo: {wo.get_maintenance_type_display()}
    Falla: {wo.failure_code.description if wo.failure_code else 'N/A'}
    Causa: {wo.cause_code.description if wo.cause_code else 'N/A'}
    Remedio: {wo.remedy_code.description if wo.remedy_code else 'N/A'}
    Horas reales: {wo.actual_hours} | Downtime: {wo.downtime_hours}
    Notas de cierre: {wo.notes or 'Sin notas'}
    """

    vectorstore.add_texts(
        texts=[content],
        metadatas=[{
            'doc_type': 'WORK_ORDER_HISTORY',
            'company_id': str(wo.company_id),
            'equipment_code': wo.equipment.code,
            'wo_number': wo.number,
            'closed_at': wo.closed_at.isoformat() if wo.closed_at else None,
        }],
        ids=[f'wo-{wo.id}'],
    )
```

#### 2.4 Servicio principal `ai_service_ollama.py`

```python
# maintenance/ai_service_ollama.py
import logging
from langchain_ollama import ChatOllama
from langchain.agents import AgentExecutor, create_tool_calling_agent
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.tools import tool
from django.conf import settings

from .models import WorkOrder
from assets.models import Equipment
from knowledge_base.vector_store import vectorstore

logger = logging.getLogger(__name__)


def is_available() -> bool:
    """Check if Ollama is reachable."""
    import requests
    try:
        r = requests.get(f'{settings.OLLAMA_BASE_URL}/api/tags', timeout=2)
        return r.status_code == 200
    except Exception:
        return False


# ---- Tools available to the agent ----

@tool
def query_failure_history(equipment_code: str, failure_keyword: str) -> str:
    """Search past closed work orders for a given equipment matching a failure keyword.
    Returns up to 5 most relevant historical incidents with their resolutions."""
    results = vectorstore.similarity_search(
        f'equipo {equipment_code} falla {failure_keyword}',
        k=5,
        filter={'doc_type': 'WORK_ORDER_HISTORY', 'equipment_code': equipment_code},
    )
    if not results:
        return f'No se encontraron incidentes históricos para {equipment_code} relacionados con "{failure_keyword}".'
    return '\n\n'.join([r.page_content for r in results])


@tool
def get_equipment_info(equipment_code: str) -> str:
    """Get current status and specifications of an equipment by its code."""
    try:
        eq = Equipment.objects.select_related('area').get(code=equipment_code)
    except Equipment.DoesNotExist:
        return f'Equipo {equipment_code} no encontrado.'
    return (
        f'{eq.code} - {eq.name}\n'
        f'Marca: {eq.brand} | Modelo: {eq.model}\n'
        f'Estado: {eq.get_status_display()} | Criticidad: {eq.get_criticality_display()}\n'
        f'Área: {eq.area.name}\n'
        f'Potencia: {eq.rated_power} | Capacidad: {eq.rated_capacity}'
    )


@tool
def list_active_work_orders_for_user(username: str) -> str:
    """List active work orders assigned to a user."""
    wos = WorkOrder.objects.filter(
        assigned_to__username=username,
        status__in=['IN_PROGRESS', 'SCHEDULED', 'ON_HOLD'],
    ).select_related('equipment')[:10]
    if not wos:
        return 'Sin OTs activas.'
    return '\n'.join([f'- {wo.number}: {wo.title} ({wo.equipment.code}) [{wo.get_status_display()}]' for wo in wos])


@tool
def suggest_failure_code(symptom_description: str) -> str:
    """Suggest the most relevant failure code(s) based on a symptom description.
    Returns codes ranked by relevance."""
    from maintenance.models import FailureCode
    # Simple version: search by description LIKE
    candidates = FailureCode.objects.filter(description__icontains=symptom_description.split()[0])[:5]
    if not candidates:
        return f'No hay códigos de falla obvios para: {symptom_description}'
    return '\n'.join([f'- {fc.code}: {fc.description}' for fc in candidates])


# ---- Main entry point ----

def process_with_ollama(text: str, user) -> dict | None:
    """Process a query using Ollama + RAG. Returns dict or None if unavailable."""
    if not is_available():
        return None

    try:
        llm = ChatOllama(
            model=settings.OLLAMA_MODEL,
            base_url=settings.OLLAMA_BASE_URL,
            temperature=0.2,
            num_predict=800,
        )

        system_prompt = _build_system_prompt(user)

        prompt = ChatPromptTemplate.from_messages([
            ('system', system_prompt),
            ('human', '{input}'),
            ('placeholder', '{agent_scratchpad}'),
        ])

        tools = [
            query_failure_history,
            get_equipment_info,
            list_active_work_orders_for_user,
            suggest_failure_code,
        ]

        agent = create_tool_calling_agent(llm, tools, prompt)
        executor = AgentExecutor(agent=agent, tools=tools, max_iterations=5, verbose=False)

        result = executor.invoke({'input': text})

        return {
            'text': result.get('output', ''),
            'actions': [],
            'source': 'ollama',
        }
    except Exception:
        logger.exception('Ollama processing error')
        return None


def _build_system_prompt(user) -> str:
    """Same idea as Claude version but adapted for smaller model."""
    return f"""Eres el asistente de mantenimiento de Sentinel CMMS, especializado en plantas de chancado de cobre en Chile/Perú.

Reglas:
1. Responde en español chileno profesional, conciso (máximo 3 párrafos).
2. NUNCA inventes datos. Usa las herramientas para consultar el CMMS.
3. Prioriza la seguridad. Ante condiciones peligrosas, recomienda parar el equipo y aplicar LOTO.
4. Conoces ISO 10816-3 (vibraciones), ISO 14224 (taxonomía de fallas), DS 132 (seguridad minera Chile).
5. Conoces equipos Metso Superior MKIII, Nordberg MP1000/HP800.

Usuario actual: {user.get_full_name()} ({user.get_role_display()})
Empresa: {user.company.name}

Si necesitas información del CMMS, usa las herramientas disponibles.
"""
```

#### 2.5 Routing en `ai_views.py`

```python
# maintenance/ai_views.py — modificar process_command_view
@api_view(['POST'])
@permission_classes([HasCompanyAccess])
def process_command_view(request):
    text = request.data.get('text', '').strip()
    if not text:
        return Response({'text': '...', 'actions': [], 'source': 'local'})

    user = request.user
    backend = getattr(settings, 'AI_BACKEND', 'local_only')

    # Try Ollama first if configured and query is complex
    if backend == 'ollama' and _should_use_advanced_ai(text):
        from . import ai_service_ollama
        result = ai_service_ollama.process_with_ollama(text, user)
        if result:
            return Response(result)

    # Fallback to Claude if configured
    if backend == 'claude' and _should_use_advanced_ai(text):
        from . import ai_service
        result = ai_service.process_with_claude(text, user)
        if result:
            return Response(result)

    # Final fallback: regex engine
    result = _process(text, user)
    result.setdefault('source', 'local')
    return Response(result)


def _should_use_advanced_ai(text: str) -> bool:
    """Renamed from _should_use_claude — same logic."""
    # ... lógica existente ...
```

### Fase 3 — Frontend (medio día)

Cambios mínimos:

1. En [frontend/src/components/ai/AIAssistant.vue](../frontend/src/components/ai/AIAssistant.vue):
   - Agregar `'ollama'` al type union de `source`
   - Agregar caso visual: ícono `psychology` (cerebro), label "IA local" o "Ollama"
2. Agregar key i18n: `ai.source.ollama: 'IA local'` en `es.json`, `en.json`, `pt.json`

### Fase 4 — Bootstrap del knowledge base (1 día)

Crear comando para indexar OTs cerradas existentes:

```python
# core/management/commands/index_knowledge_base.py
from django.core.management.base import BaseCommand
from maintenance.models import WorkOrder
from knowledge_base.tasks import index_work_order_async

class Command(BaseCommand):
    def handle(self, *args, **opts):
        closed_wos = WorkOrder.objects.filter(status='CLOSED').values_list('id', flat=True)
        self.stdout.write(f'Indexing {closed_wos.count()} closed work orders...')
        for wo_id in closed_wos:
            index_work_order_async.delay(str(wo_id))
        self.stdout.write(self.style.SUCCESS('Done. Wait for Celery to finish.'))
```

Después del seed, ejecutar:
```bash
python manage.py index_knowledge_base
```

### Fase 5 — Validación y benchmarks (2 días)

#### 5.1 Tests funcionales
- `maintenance/tests.py::TestOllamaIntegration` con mocks de `is_available()` y respuestas
- Test de fallback: si Ollama está caído, debe caer al motor regex sin error
- Test de seguridad: verificar que el agente no exponga datos de otra empresa via tools

#### 5.2 Benchmark de calidad
Crear `benchmarks/ai_quality.py` con 30 prompts representativos del dominio minero y respuestas esperadas. Comparar:
- Motor regex local
- Ollama qwen2.5:14b
- Ollama qwen2.5:7b
- Claude Sonnet (si hay API key disponible para comparar)

Métricas a medir:
- **Latencia P50, P95**: tiempo de respuesta
- **Intent accuracy**: % de queries donde el agente tomó la acción correcta
- **Hallucination rate**: % de respuestas que mencionan datos que no están en el CMMS
- **Costo por query**: USD (Claude) vs 0 (Ollama) vs costo amortizado de hardware

#### 5.3 Benchmark de hardware
Probar el setup en 3 niveles de hardware para documentar opciones al cliente:

| Hardware | Modelo | Latencia esperada |
|---|---|---|
| Servidor con GPU NVIDIA RTX 4070 (12GB VRAM) | qwen2.5:14b | 1-2s |
| Servidor con GPU NVIDIA RTX 3060 (12GB VRAM) | qwen2.5:14b | 2-4s |
| CPU Intel Xeon 16 cores + 64GB RAM, sin GPU | qwen2.5:7b | 5-10s |
| CPU consumer 8 cores + 32GB RAM, sin GPU | qwen2.5:7b | 10-20s |

---

## Estructura de archivos final esperada

```
maintenance/
  ai_service.py             # existente (Claude)
  ai_service_ollama.py      # nuevo (Ollama + LangChain)
  ai_views.py               # modificado (routing por AI_BACKEND)
knowledge_base/             # nueva app Django
  __init__.py
  apps.py
  models.py                 # KnowledgeDocument
  vector_store.py           # PGVector setup
  tasks.py                  # Celery tasks de indexación
  management/
    commands/
      index_knowledge_base.py
core/
  management/
    commands/
      setup_ollama.py       # pull modelos al arrancar
sentinel_cmms/
  settings.py               # AI_BACKEND, OLLAMA_*
docker-compose.yml          # nuevo servicio ollama
requirements.txt            # langchain, langchain-ollama, langchain-postgres, pgvector
.env.example                # variables nuevas
```

---

## Variables de entorno nuevas

```env
# AI Backend selection
AI_BACKEND=ollama                          # 'ollama' | 'claude' | 'local_only'

# Ollama configuration
OLLAMA_BASE_URL=http://ollama:11434
OLLAMA_MODEL=qwen2.5:14b
OLLAMA_EMBEDDING_MODEL=nomic-embed-text
OLLAMA_TIMEOUT_SECONDS=60

# RAG configuration
RAG_VECTOR_STORE=pgvector                  # 'pgvector' | 'chromadb'
RAG_MAX_RESULTS=5
RAG_SIMILARITY_THRESHOLD=0.7
```

---

## Reglas para el agente que ejecute este prompt

1. **No romper el motor regex offline existente**. Es la capa más rápida y siempre disponible. Solo se agrega Ollama como capa intermedia.
2. **Mantener Claude como fallback opcional**. Si el cliente quiere usar Claude, debe seguir funcionando con `AI_BACKEND=claude`.
3. **Filtrar siempre por company_id en RAG**. Cuando se hace `vectorstore.similarity_search()`, incluir el `company_id` del usuario en el filtro de metadata. Crítico para multi-tenancy.
4. **No exponer texto de OTs de otras empresas en respuestas**. Verificar en cada tool.
5. **Cada Tool debe ser idempotente y de solo lectura**. No crear OTs ni modificar nada desde el agente automáticamente. El agente sugiere; el usuario confirma con un botón en el frontend.
6. **Logging exhaustivo**. Cada llamada a Ollama debe quedar en `AIFeedbackLog` con `source='OLLAMA'`, modelo usado, latencia, tools invocadas.
7. **Tests con mocks**. No correr tests contra Ollama real (es lento). Usar `unittest.mock.patch` sobre `ChatOllama.invoke`.
8. **Documentar el hardware mínimo en el README** después de hacer los benchmarks.

---

## Casos límite a manejar

- **Ollama no responde** → caer a Claude si está configurado, sino al motor local
- **Timeout >60s** → cancelar y caer al fallback con mensaje "respuesta tomó demasiado, intenta más específico"
- **Modelo descargando al primer boot** → mostrar mensaje "Inicializando IA local, primer arranque puede tardar varios minutos"
- **GPU no disponible** → Ollama corre en CPU automáticamente, latencia sube pero funciona
- **pgvector no instalado** → migración Django falla con mensaje claro indicando que la imagen Docker debe ser `pgvector/pgvector:pg16`
- **Vector store vacío** (primer deploy sin OTs cerradas) → el agente devuelve respuestas más genéricas pero no falla
- **Tool calling no soportado por el modelo** → no todos los modelos soportan tool calling. Qwen 2.5 sí. Si se usa otro, validar con `llm.bind_tools([...])` antes.

---

## Métricas de éxito del proyecto

Al terminar la implementación, demostrable:

- [ ] `docker compose up` levanta Ollama junto al resto del stack
- [ ] `ollama list` dentro del contenedor muestra qwen2.5:14b descargado
- [ ] Pregunta "¿cuándo cambiamos los rodamientos del CHS-201?" devuelve histórico real desde RAG
- [ ] Pregunta "tengo presión baja en CHP-001" sugiere FM-002 vía `suggest_failure_code` tool
- [ ] Latencia P95 documentada en README
- [ ] El frontend muestra el badge "IA local" para respuestas de Ollama
- [ ] Test de multi-tenancy: usuario de empresa A no puede recuperar OTs de empresa B vía RAG
- [ ] Funciona con `AI_BACKEND=ollama`, con `=claude`, y con `=local_only`
- [ ] `python manage.py index_knowledge_base` indexa todas las OTs cerradas del seed
- [ ] El agente IA se cae graciosamente al motor regex cuando Ollama está down (`docker compose stop ollama`)

---

## Costo estimado

### Hardware (one-time)
- **Opción mínima**: PC torre con i7 13700, 32GB RAM, sin GPU → ~USD 800. Latencia 10-20s con qwen2.5:7b. Suficiente para una mina pequeña con uso esporádico.
- **Opción recomendada**: workstation con i9 + RTX 4070 (12GB) + 64GB RAM → ~USD 2.500. Latencia 1-2s con qwen2.5:14b. Adecuado para 50-100 usuarios concurrentes.
- **Opción enterprise**: servidor 1U con NVIDIA L40S (48GB) → ~USD 12.000. Maneja qwen2.5:32b o llama3.1:70b. Para mineras grandes con cientos de usuarios.

### Costos recurrentes
- **Electricidad**: ~50-200 W extra continuo. ~USD 5-20/mes según país.
- **Mantenimiento**: parte del rol de DevOps habitual.
- **Actualización de modelos**: gratis. Ollama actualiza con `ollama pull <model>`.

### Comparación TCO 2 años (50 usuarios activos, ~30 queries/día/usuario)
- **Claude Sonnet**: ~USD 7.500 acumulado en 2 años
- **Ollama RTX 4070**: USD 2.500 inicial + USD 480 electricidad = ~USD 3.000 acumulado
- **Break-even**: ~10 meses

A 2 años Ollama es 60% más barato y los datos nunca salen de la red del cliente.

---

## Cuando ejecutar este prompt

**No antes de** terminar la prioridad 1 del `NEXT_SESSION_PROMPT.md` (CRUDs esenciales). Razón: sin CRUDs, no hay cliente que quiera Ollama.

**Idealmente** antes del primer piloto pagado, una vez que se sepa qué hardware tiene el cliente disponible. Si la mina ofrece un servidor para hospedar Sentinel, agregar Ollama al mismo deploy es gratis. Si no hay hardware, dejar Ollama para fase 2 del piloto.

**Tiempo estimado**: 5-7 días de trabajo focalizado, asumiendo que ya hay GPU disponible para pruebas locales del desarrollador.
