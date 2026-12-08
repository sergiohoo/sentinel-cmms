import i18n from '@/i18n'
import type {
    OfflineChecklistTemplateRecord,
    OfflineEquipmentRecord,
    OfflineWorkOrderRecord
} from '@/types/offline'

import Fuse from 'fuse.js'

import db from './db'
import { normalizeMiningSynonyms } from './miningSynonyms'

type GenericRecord = Record<string, any>
type HandlerName =
  | 'handleListTasks'
  | 'handleTaskDetail'
  | 'handleStartTask'
  | 'handleCompleteCheck'
  | 'handlePauseTask'
  | 'handleCompleteTask'
  | 'handleRecordReading'
  | 'handleReportIssue'
  | 'handleEquipmentInfo'
  | 'handleLubricationRoute'
  | 'handleOilCondition'
  | 'handleEquipmentHealth'
  | 'handleShutdownStatus'
  | 'handleHelp'

type EquipmentRef = {
  type: 'code' | 'wo_number' | 'keyword'
  value: string
}

export type AiAction = {
  label: string
  action?: string
  route?: {
    name: string
    params?: Record<string, string | number>
  }
  data?: Record<string, any>
}

export type AiResponse = {
  text: string
  actions: AiAction[]
}

type IntentDefinition = {
  name: string
  patterns: RegExp[]
  requiresEntity?: boolean
  handler: HandlerName
}

const tr = (key: string, params: Record<string, unknown> = {}) => i18n.global.t(key, params)
const hasKey = (key: string) => i18n.global.te(key)

function translateEnum(group: string, value?: string | null) {
  if (!value) return ''
  const key = `${group}.${value}`
  return hasKey(key) ? tr(key) : value
}

function formatStatus(value?: string | null) {
  return translateEnum('status', value)
}

function formatPriority(value?: string | null) {
  return translateEnum('priority', value)
}

function formatCondition(value?: string | null) {
  return translateEnum('predictive.conditions', value)
}

function formatCriticality(value?: string | null) {
  return translateEnum('equipment', value)
}

const intents: IntentDefinition[] = [
  {
    name: 'LIST_MY_TASKS',
    patterns: [
      /(?:qué|cuáles?|mis|show|list|what|ver|mostrar|quais|minhas|minhas\s+ordens?|ordens?\s+de\s+serviço)\s*(?:tareas?|pendientes?|trabajos?|tasks?|assignments?|órdenes?|tarefas|ordens?)/i,
      /(?:tengo|hay)\s*(?:para\s+)?(?:hoy|mañana|esta semana|today|tomorrow)/i,
      /(?:mis\s+)?(?:tareas?|ots?)\s*(?:del\s+día|de\s+hoy|pendientes?)/i,
    ],
    handler: 'handleListTasks',
  },
  {
    name: 'TASK_DETAIL',
    patterns: [
      /(?:detalle|detail|info|información|qué\s+debo\s+hacer|what\s+(?:should|do)\s+I\s+do)\s*(?:en|on|for|de|del)?\s*/i,
      /(?:procedimiento|procedure|checklist)\s*(?:de|del|for|para)?\s*/i,
    ],
    requiresEntity: true,
    handler: 'handleTaskDetail',
  },
  {
    name: 'START_TASK',
    patterns: [
      /(?:voy\s+a\s+empezar|iniciar?|start|comenzar|arranco)\s*(?:la\s+)?(?:tarea|trabajo|work|ot)/i,
      /(?:empezar|start|iniciar)\s*(?:con|en|el|la)?\s*/i,
    ],
    requiresEntity: true,
    handler: 'handleStartTask',
  },
  {
    name: 'COMPLETE_CHECK',
    patterns: [
      /(?:ya|listo|done|checked|completed?|revisé|apreté|verifiqué|marqué|hice|terminé)\s/i,
      /(?:paso|step)\s*(?:número\s*)?\d+\s*(?:listo|ok|done|completado)/i,
    ],
    requiresEntity: true,
    handler: 'handleCompleteCheck',
  },
  {
    name: 'PAUSE_TASK',
    patterns: [
      /(?:pausar?|parar?|detener|stop|pause|hold)\s*(?:la\s+)?(?:tarea|trabajo|work|ot)/i,
      /(?:necesito\s+parar|no\s+(?:hay|tengo)\s+repuesto|falta\s+(?:repuesto|material|herramienta))/i,
    ],
    handler: 'handlePauseTask',
  },
  {
    name: 'COMPLETE_TASK',
    patterns: [
      /(?:terminé|finalicé|completé|finished|completed|done)\s*(?:con\s+)?(?:el|la|the)?\s*(?:tarea|trabajo|work|ot|equipo|generador|bomba|chancador)/i,
      /(?:tarea|trabajo|ot)\s*(?:terminad[ao]|completad[ao]|list[ao])/i,
    ],
    requiresEntity: true,
    handler: 'handleCompleteTask',
  },
  {
    name: 'RECORD_READING',
    patterns: [
      /(?:horómetro|odómetro|medidor|meter|reading|lectura)\s*(?:marca|dice|reads?|es|indica|=)?\s*[\d.,]+/i,
      /(?:registrar?|record|anotar)\s*(?:lectura|reading|medición)/i,
      /[\d.,]+\s*(?:horas?|hrs?|km|ciclos?|cycles?)/i,
    ],
    handler: 'handleRecordReading',
  },
  {
    name: 'REPORT_ISSUE',
    patterns: [
      /(?:reportar?|report|informar|relatar)\s*(?:falla|problema|issue|fuga|ruido|vibración|falha|vazamento)/i,
      /(?:tiene|hay|detecté|encontré|there\s+is|tem|achei)\s*(?:una?\s+)?(?:falla|fuga|problema|ruido|vibración|issue|leak|noise|falha|vazamento)/i,
    ],
    handler: 'handleReportIssue',
  },
  {
    name: 'EQUIPMENT_INFO',
    patterns: [
      /(?:cuál|cual|what|qué)\s*(?:es|is)\s*(?:el\s+)?(?:modelo|model|marca|brand|serie|serial|código|code)/i,
      /(?:información|info|datos?|data)\s*(?:del?\s+)?(?:equipo|equipment|máquina|machine)/i,
    ],
    requiresEntity: true,
    handler: 'handleEquipmentInfo',
  },
  {
    name: 'LUBRICATION_ROUTE',
    patterns: [
      /(?:ruta|route)\s*(?:de\s+)?(?:lubricación|lubrication|engrase)/i,
      /(?:lubricar|lubricate|engrasar|grease)/i,
      /(?:mi\s+)?(?:ruta|route)\s*(?:de\s+)?(?:hoy|today)/i,
    ],
    handler: 'handleLubricationRoute',
  },
  {
    name: 'OIL_CONDITION',
    patterns: [
      /(?:aceite|oil|óleo)\s*(?:del?|of|da)?\s*(?:chancador|molino|generador|bomba|compresor)/i,
      /(?:cómo|how|como)\s+(?:está|is|esta)\s+(?:el\s+)?(?:aceite|oil)/i,
      /(?:análisis|analysis|analise)\s*(?:de\s+)?(?:aceite|oil)/i,
    ],
    requiresEntity: true,
    handler: 'handleOilCondition',
  },
  {
    name: 'EQUIPMENT_HEALTH',
    patterns: [
      /(?:estado|health|salud|condición)\s*(?:predictiv[oa]|de\s+salud)/i,
      /(?:vibración|vibration|termografía|thermography)\s*(?:del?|of)?\s/i,
      /(?:cómo|how|como)\s+(?:está|is|anda)\s+(?:el\s+)?(?:equipo|equipment|máquina)/i,
    ],
    requiresEntity: true,
    handler: 'handleEquipmentHealth',
  },
  {
    name: 'SHUTDOWN_STATUS',
    patterns: [
      /(?:parada|shutdown|parada\s+programada)\s*(?:próxima|next|cuando|when)/i,
      /(?:próxima|next|cuándo|when)\s*(?:es\s+)?(?:la\s+)?(?:parada|shutdown)/i,
    ],
    handler: 'handleShutdownStatus',
  },
  {
    name: 'HELP',
    patterns: [
      /(?:ayuda|help|qué\s+puedo|what\s+can|comandos?|commands?)/i,
      /(?:cómo|how)\s+(?:funciona|te\s+uso|do\s+I\s+use)/i,
    ],
    handler: 'handleHelp',
  },
]

function extractEquipmentRef(text: string): EquipmentRef | null {
  const codeMatch = text.match(/\b([A-Z]{2,3}-\d{2,3})\b/i)
  if (codeMatch) return { type: 'code', value: codeMatch[1].toUpperCase() }

  const woMatch = text.match(/\b(WO-\d{4}-\d{4,6})\b/i)
  if (woMatch) return { type: 'wo_number', value: woMatch[1].toUpperCase() }

  const equipmentKeywords = [
    'chancador', 'crusher', 'britador', 'triturador', 'molino', 'mill', 'moinho',
    'correa', 'conveyor', 'belt', 'correia', 'esteira',
    'generador', 'generator', 'gerador', 'bomba', 'pump', 'compresor', 'compressor',
    'transformador', 'transformer', 'camión', 'truck', 'caminhão', 'pala', 'shovel', 'escavadeira',
    'grúa', 'crane', 'celda', 'cell', 'espesador', 'thickener',
    'ventilador', 'fan', 'filtro', 'filter', 'motor', 'redutor', 'reductor', 'esteira', 'correia', 'rolamento', 'bearing',
  ]

  for (const kw of equipmentKeywords) {
    if (text.toLowerCase().includes(kw)) {
      return { type: 'keyword', value: kw }
    }
  }

  return null
}

function extractNumericValue(text: string) {
  const match = text.match(/([\d.,]+)\s*(?:horas?|hrs?|km|°C|mm\/s|bar|MΩ|Nm|A)?/i)
  if (match) {
    return parseFloat(match[1].replace(',', '.'))
  }
  return null
}

function extractStepNumber(text: string) {
  const match = text.match(/(?:paso|step)\s*(?:número\s*)?(\d+)/i)
  if (match) return parseInt(match[1], 10)
  return null
}

async function findEquipment(ref: EquipmentRef | null) {
  if (!ref) return null

  if (ref.type === 'code') {
    return (await db.equipment.where('code').equalsIgnoreCase(ref.value).first()) as OfflineEquipmentRecord | undefined
  }

  if (ref.type === 'keyword') {
    const all = await db.equipment.toArray()
    const kw = ref.value.toLowerCase()

    // Exact substring match first (fast path)
    const exact = all.find(eq =>
      eq.name?.toLowerCase().includes(kw) ||
      eq.brand?.toLowerCase().includes(kw) ||
      eq.code?.toLowerCase().includes(kw),
    )
    if (exact) return exact

    // Fuzzy match with Fuse.js (handles typos and partial matches)
    const fuse = new Fuse(all, {
      keys: ['name', 'code', 'brand', 'model'],
      threshold: 0.4,
      ignoreLocation: true,
    })
    const fuzzyResult = fuse.search(kw)
    return fuzzyResult.length > 0 ? fuzzyResult[0].item : undefined
  }

  return null
}

async function findWorkOrder(ref: EquipmentRef | null) {
  if (!ref) return null

  if (ref.type === 'wo_number') {
    return (await db.workOrders.where('number').equalsIgnoreCase(ref.value).first()) as OfflineWorkOrderRecord | undefined
  }

  if (ref.type === 'code') {
    return (await db.workOrders.where('equipment_code').equalsIgnoreCase(ref.value).first()) as OfflineWorkOrderRecord | undefined
  }

  if (ref.type === 'keyword') {
    const all = await db.workOrders.toArray()
    const kw = ref.value.toLowerCase()
    return all.find(wo =>
      wo.equipment_name?.toLowerCase().includes(kw) ||
      wo.equipment_code?.toLowerCase().includes(kw) ||
      wo.title?.toLowerCase().includes(kw),
    )
  }

  return null
}

function classifyIntent(text: string) {
  for (const intent of intents) {
    for (const pattern of intent.patterns) {
      if (pattern.test(text)) {
        return intent
      }
    }
  }
  return null
}

async function handleListTasks(): Promise<AiResponse> {
  const wos = await db.workOrders
    .where('status')
    .anyOf(['SCHEDULED', 'IN_PROGRESS', 'ON_HOLD', 'PLANNED'])
    .toArray()

  if (wos.length === 0) {
    return {
      text: tr('ai.engine.noTasksPending'),
      actions: [],
    }
  }

  const inProgress = wos.filter(w => w.status === 'IN_PROGRESS')
  const scheduled = wos.filter(w => w.status === 'SCHEDULED')
  const onHold = wos.filter(w => w.status === 'ON_HOLD')
  const planned = wos.filter(w => w.status === 'PLANNED')

  let text = tr('ai.engine.pendingTasksSummary', { count: wos.length })
  if (inProgress.length) text += `\n\n🔧 **${tr('ai.engine.groups.inProgress', { count: inProgress.length })}:**\n${inProgress.map(w => `- ${w.number}: ${w.equipment_name}`).join('\n')}`
  if (scheduled.length) text += `\n\n📋 **${tr('ai.engine.groups.scheduled', { count: scheduled.length })}:**\n${scheduled.map(w => `- ${w.number}: ${w.equipment_name}`).join('\n')}`
  if (onHold.length) text += `\n\n⏸ **${tr('ai.engine.groups.onHold', { count: onHold.length })}:**\n${onHold.map(w => `- ${w.number}: ${w.equipment_name}`).join('\n')}`
  if (planned.length) text += `\n\n📝 **${tr('ai.engine.groups.planned', { count: planned.length })}:**\n${planned.map(w => `- ${w.number}: ${w.equipment_name}`).join('\n')}`

  return {
    text,
    actions: wos.slice(0, 5).map(w => ({
      label: tr('ai.engine.actions.viewItem', { value: w.number || w.id }),
      route: { name: 'work-order-detail', params: { id: w.id } },
    })),
  }
}

async function handleTaskDetail(text: string): Promise<AiResponse> {
  const ref = extractEquipmentRef(text)
  const wo = await findWorkOrder(ref)

  if (!wo) {
    return { text: tr('ai.engine.taskNotFound'), actions: [] }
  }

  const procedureId = String(
    (wo._raw?.procedure_snapshot_detail as { procedure_id?: string } | undefined)?.procedure_id
    || wo._raw?.procedure
    || '',
  )
  const steps = await db.checklistTemplates.where('procedure_id').equals(procedureId).sortBy('order')
  const responses = await db.checklistResponses.where('work_order_id').equals(wo.id).toArray()

  const completedSteps = responses.length
  const totalSteps = steps.length

  let result = `**${wo.number}** — ${wo.equipment_name}\n`
  result += `${tr('common.status')}: ${formatStatus(wo.status)} | ${tr('common.priority')}: ${formatPriority(wo.priority as string)}\n`
  if (totalSteps > 0) {
    result += `${tr('ai.engine.checklistProgress', { completed: completedSteps, total: totalSteps })}\n`
    const pending = steps.filter(s => !responses.find(r => r.template_id === s.id))
    if (pending.length > 0) {
      result += `\n${tr('ai.engine.nextSteps')}\n`
      pending.slice(0, 3).forEach(s => {
        result += `- ${tr('ai.engine.stepNumber', { order: s.order, description: s.description })}\n`
      })
    }
  }

  return {
    text: result,
    actions: [
      { label: tr('ai.engine.actions.viewDetail'), route: { name: 'work-order-detail', params: { id: wo.id } } },
      { label: tr('workOrder.execute'), route: { name: 'work-order-execute', params: { id: wo.id } } },
    ],
  }
}

async function handleStartTask(text: string): Promise<AiResponse> {
  const ref = extractEquipmentRef(text)
  const wo = await findWorkOrder(ref)

  if (!wo) {
    return { text: tr('ai.engine.taskReferenceMissing'), actions: [] }
  }

  if (wo.status !== 'SCHEDULED') {
    return { text: tr('ai.engine.taskStatusBlocked', { number: wo.number, status: formatStatus(wo.status) }), actions: [] }
  }

  return {
    text: tr('ai.engine.startConfirm', { number: wo.number, equipment: wo.equipment_name }),
    actions: [
      {
        label: tr('ai.engine.actions.startNow'),
        action: 'start_wo',
        data: { workOrderId: wo.id },
      },
      { label: tr('ai.engine.actions.viewFirst'), route: { name: 'work-order-execute', params: { id: wo.id } } },
    ],
  }
}

async function handleCompleteCheck(text: string): Promise<AiResponse> {
  const activeWOs = await db.workOrders.where('status').equals('IN_PROGRESS').toArray()
  if (activeWOs.length === 0) {
    return { text: tr('ai.engine.noTaskInProgress'), actions: [] }
  }

  const wo = activeWOs[0]
  const stepNum = extractStepNumber(text)
  const procedureId = String(
    (wo._raw?.procedure_snapshot_detail as { procedure_id?: string } | undefined)?.procedure_id
    || wo._raw?.procedure
    || '',
  )

  const steps = await db.checklistTemplates.where('procedure_id').equals(procedureId).sortBy('order')

  if (steps.length === 0) {
    return { text: tr('ai.engine.taskNoChecklist'), actions: [] }
  }

  let step: OfflineChecklistTemplateRecord | undefined
  if (stepNum) {
    step = steps.find(s => s.order === stepNum)
  } else {
    const textLower = text.toLowerCase()
    step = steps.find(s => {
      const words = s.description.toLowerCase().split(/\s+/)
      return words.some(w => w.length > 4 && textLower.includes(w))
    })
  }

  if (!step) {
    const responses = await db.checklistResponses.where('work_order_id').equals(wo.id).toArray()
    const completedIds = responses.map(r => r.template_id)
    step = steps.find(s => !completedIds.includes(s.id))
  }

  if (!step) {
    return { text: tr('ai.engine.allStepsComplete'), actions: [] }
  }

  return {
    text: tr('ai.engine.confirmCompleteStep', { order: step.order, description: step.description }),
    actions: [
      {
        label: tr('ai.engine.actions.completeNow'),
        action: 'complete_check',
        data: { workOrderId: wo.id, templateId: step.id, stepType: step.step_type },
      },
      { label: tr('ai.engine.actions.goToChecklist'), route: { name: 'work-order-execute', params: { id: wo.id } } },
    ],
  }
}

async function handlePauseTask(): Promise<AiResponse> {
  const activeWOs = await db.workOrders.where('status').equals('IN_PROGRESS').toArray()
  if (activeWOs.length === 0) {
    return { text: tr('ai.engine.noTaskToPause'), actions: [] }
  }

  const wo = activeWOs[0]
  const reasons = [
    tr('ai.engine.pauseReasons.noSparePart'),
    tr('ai.engine.pauseReasons.safetyCondition'),
    tr('ai.engine.pauseReasons.shiftEnd'),
    tr('ai.engine.pauseReasons.otherReason'),
  ]

  return {
    text: tr('ai.engine.pauseConfirm', { number: wo.number, equipment: wo.equipment_name }),
    actions: reasons.map(r => ({
      label: r,
      action: 'pause_wo',
      data: { workOrderId: wo.id, reason: r },
    })),
  }
}

async function handleCompleteTask(text: string): Promise<AiResponse> {
  const ref = extractEquipmentRef(text)
  let wo = await findWorkOrder(ref)

  if (!wo) {
    const activeWOs = await db.workOrders.where('status').equals('IN_PROGRESS').toArray()
    wo = activeWOs[0]
  }

  if (!wo) {
    return { text: tr('ai.engine.noTaskToComplete'), actions: [] }
  }

  const procedureId = String(
    (wo._raw?.procedure_snapshot_detail as { procedure_id?: string } | undefined)?.procedure_id
    || wo._raw?.procedure
    || '',
  )
  const steps = await db.checklistTemplates.where('procedure_id').equals(procedureId).toArray()
  const required = steps.filter(s => s.is_required)
  const responses = await db.checklistResponses.where('work_order_id').equals(wo.id).toArray()
  const completedRequired = required.filter(s => responses.find(r => r.template_id === s.id))

  if (required.length > 0 && completedRequired.length < required.length) {
    return {
      text: tr('ai.engine.missingRequiredSteps', {
        count: required.length - completedRequired.length,
        number: wo.number,
      }),
      actions: [
        { label: tr('ai.engine.actions.goToChecklist'), route: { name: 'work-order-execute', params: { id: wo.id } } },
      ],
    }
  }

  return {
    text: tr('ai.engine.completeConfirm', { number: wo.number, equipment: wo.equipment_name }),
    actions: [
      { label: tr('ai.engine.actions.completeNow'), action: 'complete_wo', data: { workOrderId: wo.id } },
    ],
  }
}

async function handleRecordReading(text: string): Promise<AiResponse> {
  const value = extractNumericValue(text)
  if (value === null) {
    return { text: tr('ai.engine.readingValueMissing'), actions: [] }
  }

  const ref = extractEquipmentRef(text)
  const eq = await findEquipment(ref)

  if (!eq) {
    const activeWOs = await db.workOrders.where('status').equals('IN_PROGRESS').toArray()
    if (activeWOs.length > 0) {
      const eqId = activeWOs[0].equipment_id
      const equipment = eqId ? await db.equipment.get(eqId) : null
      return {
        text: tr('ai.engine.readingConfirmCurrent', { value, equipment: equipment?.name || tr('ai.engine.currentEquipment') }),
        actions: [
          { label: tr('ai.engine.actions.recordNow'), action: 'record_reading', data: { equipmentId: eqId, value } },
        ],
      }
    }
    return { text: tr('ai.engine.equipmentCodeRequired'), actions: [] }
  }

  return {
    text: tr('ai.engine.readingConfirm', { value, name: eq.name, code: eq.code }),
    actions: [
      { label: tr('ai.engine.actions.recordNow'), action: 'record_reading', data: { equipmentId: eq.id, value } },
    ],
  }
}

async function handleReportIssue(text: string): Promise<AiResponse> {
  const ref = extractEquipmentRef(text)
  const eq = await findEquipment(ref)

  return {
    text: eq
      ? tr('ai.engine.reportIssueWithEquipment', { name: eq.name, code: eq.code, detail: text })
      : tr('ai.engine.reportIssueGeneric', { detail: text }),
    actions: [
      { label: tr('ai.engine.actions.confirmReport'), action: 'report_issue', data: { equipmentId: eq?.id, description: text } },
    ],
  }
}

async function handleEquipmentInfo(text: string): Promise<AiResponse> {
  const ref = extractEquipmentRef(text)
  const eq = await findEquipment(ref)

  if (!eq) {
    return { text: tr('ai.engine.equipmentNotFound'), actions: [] }
  }

  let info = `**${eq.code}** — ${eq.name}\n`
  info += `${tr('equipment.brand')}: ${eq.brand} | ${tr('equipment.model')}: ${eq.model}\n`
  info += `${tr('common.status')}: ${formatStatus(eq.status)} | ${tr('equipment.criticality')}: ${formatCriticality(eq.criticality as string | null | undefined)}\n`
  if (eq.area_name) info += `${tr('equipment.area')}: ${eq.area_name}\n`

  return {
    text: info,
    actions: [
      { label: tr('ai.engine.actions.viewFullDetail'), route: { name: 'equipment-detail', params: { id: eq.id } } },
    ],
  }
}

async function handleLubricationRoute(): Promise<AiResponse> {
  const routes = await db.lubricationRoutes.toArray() as GenericRecord[]
  if (routes.length === 0) {
    return { text: tr('ai.engine.noLubricationRoutes'), actions: [] }
  }

  let text = tr('ai.engine.lubricationRoutesSummary', { count: routes.length })
  for (const r of routes) {
    text += `\n- **${r.code}**: ${r.name} (${r.point_count || '?'} ${tr('lubrication.points')})`
  }

  return {
    text,
    actions: routes.slice(0, 3).map(r => ({
      label: tr('ai.engine.actions.viewItem', { value: r.code }),
      route: { name: 'lubrication-route', params: { id: r.id } },
    })),
  }
}

async function handleOilCondition(text: string): Promise<AiResponse> {
  const ref = extractEquipmentRef(text)
  const eq = await findEquipment(ref)
  if (!eq) {
    return { text: tr('ai.engine.oilSpecifyEquipment'), actions: [] }
  }

  const alerts = await db.alerts.where('category').equals('OIL_ANALYSIS').toArray() as GenericRecord[]
  const eqAlerts = alerts.filter(a => a.equipment_code === eq.code && !a.is_resolved)
  if (eqAlerts.length === 0) {
    return { text: tr('ai.engine.oilNoAlerts', { code: eq.code, name: eq.name }), actions: [] }
  }

  let result = tr('ai.engine.oilAlertsSummary', { code: eq.code, count: eqAlerts.length })
  for (const a of eqAlerts) {
    result += `\n- [${formatCondition(String(a.severity || ''))}] ${a.title}`
  }
  return { text: result, actions: [] }
}

async function handleEquipmentHealth(text: string): Promise<AiResponse> {
  const ref = extractEquipmentRef(text)
  const eq = await findEquipment(ref)
  if (!eq) {
    return { text: tr('ai.engine.healthSpecifyEquipment'), actions: [] }
  }

  const points = await db.measurementPoints.where('equipment_id').equals(eq.id).toArray() as GenericRecord[]
  if (points.length === 0) {
    return { text: tr('ai.engine.healthNoPoints', { code: eq.code }), actions: [] }
  }

  let result = tr('ai.engine.healthSummary', { code: eq.code, name: eq.name, count: points.length })
  for (const p of points) {
    const latest = p.latest_reading
    result += `\n- ${p.code}: ${latest ? `${latest.value} ${p.unit} [${formatCondition(latest.condition)}]` : tr('ai.engine.noReading')}`
  }

  return {
    text: result,
    actions: [
      { label: tr('ai.engine.actions.viewTrends'), route: { name: 'predictive-trends', params: { equipmentId: eq.id } } },
    ],
  }
}

async function handleShutdownStatus(): Promise<AiResponse> {
  const shutdowns = await db.shutdowns.toArray() as GenericRecord[]
  const upcoming = shutdowns.filter(s => !['COMPLETED', 'CANCELLED'].includes(String(s.status || '')))
  if (upcoming.length === 0) {
    return { text: tr('ai.engine.noShutdowns'), actions: [] }
  }

  let text = tr('ai.engine.shutdownsSummary', { count: upcoming.length })
  for (const s of upcoming) {
    text += `\n- **${s.code}**: ${s.name} (${formatStatus(String(s.status || ''))})`
  }

  return {
    text,
    actions: upcoming.slice(0, 2).map(s => ({
      label: tr('ai.engine.actions.viewItem', { value: s.code }),
      route: { name: 'shutdown-detail', params: { id: s.id } },
    })),
  }
}

function handleHelp(): AiResponse {
  return {
    text: tr('ai.engine.helpText'),
    actions: [],
  }
}

const handlers: Record<HandlerName, (text: string) => Promise<AiResponse> | AiResponse> = {
  handleListTasks,
  handleTaskDetail,
  handleStartTask,
  handleCompleteCheck,
  handlePauseTask,
  handleCompleteTask,
  handleRecordReading,
  handleReportIssue,
  handleEquipmentInfo,
  handleLubricationRoute,
  handleOilCondition,
  handleEquipmentHealth,
  handleShutdownStatus,
  handleHelp,
}

export async function processCommand(rawText: string): Promise<AiResponse> {
  if (!rawText || !rawText.trim()) {
    return { text: tr('ai.engine.emptyPrompt'), actions: [] }
  }

  // Normalize mining synonyms before intent classification so that
  // "la trituradora 2 vibra" becomes "el chancador 2 vibra" etc.
  const text = normalizeMiningSynonyms(rawText.trim())

  const intent = classifyIntent(text)

  if (!intent) {
    return {
      text: tr('ai.engine.unknownCommand'),
      actions: [{ label: tr('ai.engine.actions.help'), action: 'show_help' }],
    }
  }

  const handler = handlers[intent.handler]
  if (!handler) {
    return { text: tr('ai.engine.unavailable'), actions: [] }
  }

  return await Promise.resolve(handler(text))
}
