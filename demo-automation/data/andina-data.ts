/**
 * Datos del plan de mantenimiento Minera Andina Demo, División Norte (MAD)
 * extraídos de la pauta MAD-MNT-CHANC-2025-01 Rev. 3.0 (Abril 2025).
 *
 * Todas las strings españolas aquí deben coincidir con las opciones que
 * Sentinel muestra en su UI (dropdowns, labels, etc.), porque el script de
 * Playwright seleccionará por texto visible.
 */

// ─────────────────────────────────────────────────────────────────────────────
// FASE 1 — Tenant wizard: empresa + división + áreas + admin
// ─────────────────────────────────────────────────────────────────────────────

export const tenantWizard = {
  company: {
    code: 'MAD',
    name: 'División Norte',
    industry: 'MINING',
    profile: 'Minería — Chancado',
    timezone: 'America/Santiago',
    language: 'es',
  },
  division: {
    code: 'MAD-DN',
    name: 'División Norte – Planta Demo',
  },
  // Áreas pre-creadas por el botón "Plantilla Chancado" del wizard:
  //   CHP, CHS, CHT, CIN (4 áreas)
  // + áreas extra que el script agrega con "Agregar":
  extraAreas: [
    { code: 'HAR', name: 'Harneros y Clasificación' },
  ],
  // Superintendente del tenant MAD. Se usa un username distinto al del
  // seed `seed_chancado_demo` (que crea carlos.munoz en la empresa MDN),
  // porque los usernames son globales en Django: si coinciden, el wizard
  // falla al intentar crear un duplicado.
  admin: {
    username: 'marcos.vidal',
    email: 'marcos.vidal@andina-demo.example.com',
    firstName: 'Marcos',
    lastName: 'Vidal',
    password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!'),
  },
} as const

// ─────────────────────────────────────────────────────────────────────────────
// FASE 2 — Equipos (flota real MAD según pauta)
// ─────────────────────────────────────────────────────────────────────────────

export type EquipmentInput = {
  code: string
  name: string
  areaCode: string
  brand: string
  model: string
  manufacturer: string
  criticality: 'A - Crítico' | 'B - Importante' | 'C - General'
  status: 'Operacional'
  ratedPower: string
  ratedCapacity: string
  description: string
}

export const equipment: EquipmentInput[] = [
  {
    code: 'CH-PRI-001',
    name: 'Chancador Primario Giratorio',
    areaCode: 'CHP',
    brand: 'Metso',
    model: 'Superior MKIII 60-89',
    manufacturer: 'Metso Outotec',
    criticality: 'A - Crítico',
    status: 'Operacional',
    ratedPower: '600 kW',
    ratedCapacity: '4500 t/h',
    description:
      'Chancador giratorio primario de alto rendimiento. Alimentación directa desde camiones AHS Komatsu 930E. Abertura ~1370 mm, CSS 130-160 mm. Lubricación centralizada presurizada.',
  },
  {
    code: 'CH-SEC-001',
    name: 'Chancador Secundario Cono MP1000 #1',
    areaCode: 'CHS',
    brand: 'Metso',
    model: 'Nordberg MP1000',
    manufacturer: 'Metso Outotec',
    criticality: 'A - Crítico',
    status: 'Operacional',
    ratedPower: '750 kW',
    ratedCapacity: '1800 t/h',
    description:
      'Chancador de cono secundario. CSS ajustable 25-45 mm. Bowl giratorio, sistema hidráulico de limpieza y liberación de trampas automático.',
  },
  {
    code: 'CH-SEC-002',
    name: 'Chancador Secundario Cono MP1000 #2',
    areaCode: 'CHS',
    brand: 'Metso',
    model: 'Nordberg MP1000',
    manufacturer: 'Metso Outotec',
    criticality: 'A - Crítico',
    status: 'Operacional',
    ratedPower: '750 kW',
    ratedCapacity: '1800 t/h',
    description: 'Chancador de cono secundario gemelo a CH-SEC-001.',
  },
  {
    code: 'CH-SEC-003',
    name: 'Chancador Secundario Cono MP1000 #3',
    areaCode: 'CHS',
    brand: 'Metso',
    model: 'Nordberg MP1000',
    manufacturer: 'Metso Outotec',
    criticality: 'A - Crítico',
    status: 'Operacional',
    ratedPower: '750 kW',
    ratedCapacity: '1800 t/h',
    description: 'Chancador de cono secundario gemelo a CH-SEC-001.',
  },
  {
    code: 'CH-TER-001',
    name: 'Chancador Terciario Cono MP1000 #1',
    areaCode: 'CHT',
    brand: 'Metso',
    model: 'Nordberg MP1000',
    manufacturer: 'Metso Outotec',
    criticality: 'A - Crítico',
    status: 'Operacional',
    ratedPower: '600 kW',
    ratedCapacity: '1200 t/h',
    description:
      'Chancador terciario en circuito cerrado con harneros vibratorios. CSS 10-20 mm. Revestimientos de manganeso alto cromo (18-22% Mn). Automatización Metso IC50/MCP.',
  },
  {
    code: 'CH-TER-002',
    name: 'Chancador Terciario Cono MP1000 #2',
    areaCode: 'CHT',
    brand: 'Metso',
    model: 'Nordberg MP1000',
    manufacturer: 'Metso Outotec',
    criticality: 'A - Crítico',
    status: 'Operacional',
    ratedPower: '600 kW',
    ratedCapacity: '1200 t/h',
    description: 'Chancador terciario gemelo a CH-TER-001.',
  },
  {
    code: 'CH-TER-003',
    name: 'Chancador Terciario Cono HP800 #3',
    areaCode: 'CHT',
    brand: 'Metso',
    model: 'Nordberg HP800',
    manufacturer: 'Metso Outotec',
    criticality: 'A - Crítico',
    status: 'Operacional',
    ratedPower: '600 kW',
    ratedCapacity: '1200 t/h',
    description: 'Chancador terciario HP800 en circuito cerrado con harneros.',
  },
  {
    code: 'CH-TER-004',
    name: 'Chancador Terciario Cono HP800 #4',
    areaCode: 'CHT',
    brand: 'Metso',
    model: 'Nordberg HP800',
    manufacturer: 'Metso Outotec',
    criticality: 'A - Crítico',
    status: 'Operacional',
    ratedPower: '600 kW',
    ratedCapacity: '1200 t/h',
    description: 'Chancador terciario HP800 gemelo a CH-TER-003.',
  },
  {
    code: 'HAR-001',
    name: 'Harnero Vibratorio Terciario #1',
    areaCode: 'HAR',
    brand: 'Metso',
    model: 'MF Series',
    manufacturer: 'Metso Outotec',
    criticality: 'B - Importante',
    status: 'Operacional',
    ratedPower: '55 kW',
    ratedCapacity: '2500 t/h',
    description:
      'Harnero vibratorio de clasificación. Mantas de poliuretano 12 y 19 mm. Monitoreo de vibración en línea.',
  },
  {
    code: 'CI-001',
    name: 'Cinta Transportadora Alimentación Secundario',
    areaCode: 'CIN',
    brand: 'Fenner Dunlop',
    model: 'CV-201',
    manufacturer: 'Fenner Dunlop',
    criticality: 'B - Importante',
    status: 'Operacional',
    ratedPower: '350 kW',
    ratedCapacity: '5500 t/h',
    description:
      'Cinta transportadora de alimentación al chancado secundario. Ancho 1800 mm, velocidad 3,5 m/s. Monitoreo de desalineación y temperatura de rodamiento.',
  },
]

// ─────────────────────────────────────────────────────────────────────────────
// FASE 3 — Planes de mantenimiento (5)
// ─────────────────────────────────────────────────────────────────────────────

export type PlanInput = {
  code: string
  name: string
  description: string
  maintenanceType: string // opción exacta del dropdown
  trigger: {
    type: 'Calendario'
    intervalDays: number
    toleranceBefore?: number
    toleranceAfter?: number
  }
  equipmentCodes: string[] // códigos a asociar (multi-select)
}

export const plans: PlanInput[] = [
  {
    code: 'PLAN-MAD-DIARIO',
    name: 'Inspección Diaria – Planta Chancado MAD',
    description:
      'Inspección de turno (8/12 h) ejecutada por Operador de Planta + Técnico de Turno. Cubre sellos, niveles de aceite, temperaturas, presiones, correas, raspadores, alarmas SCADA y pernos de platos de desgaste. Ref. MAD-MNT-CHANC-2025-01 §3.1.',
    maintenanceType: 'Preventivo - Tiempo',
    trigger: { type: 'Calendario', intervalDays: 1 },
    equipmentCodes: [
      'CH-PRI-001',
      'CH-SEC-001',
      'CH-SEC-002',
      'CH-SEC-003',
      'CH-TER-001',
      'CH-TER-002',
      'CH-TER-003',
      'CH-TER-004',
      'HAR-001',
      'CI-001',
    ],
  },
  {
    code: 'PLAN-MAD-SEMANAL',
    name: 'Mantenimiento Semanal – Planta Chancado MAD',
    description:
      'Tareas semanales ejecutadas por Técnico Mecánico + Supervisor: muestreo de aceite para análisis de laboratorio, limpieza de filtros, lubricación de contraeje, inspección de manto y cóncavos, verificación de CSS, revisión de mangueras hidráulicas. Ref. §3.2.',
    maintenanceType: 'Preventivo - Tiempo',
    trigger: { type: 'Calendario', intervalDays: 7, toleranceBefore: 1, toleranceAfter: 1 },
    equipmentCodes: [
      'CH-PRI-001',
      'CH-SEC-001',
      'CH-SEC-002',
      'CH-SEC-003',
      'CH-TER-001',
      'CH-TER-002',
      'CH-TER-003',
      'CH-TER-004',
    ],
  },
  {
    code: 'PLAN-MAD-MENSUAL',
    name: 'Mantenimiento Mensual – Planta Chancado MAD',
    description:
      'Cuadrilla de Mantenimiento + Inspector: cambio de aceite si análisis indica degradación (TAN >2,5 mg KOH/g), medición de espesor de revestimientos, holgura manto-cóncavo, inspección de excéntrica, análisis de vibraciones, termografía IR. Ref. §3.3.',
    maintenanceType: 'Preventivo - Tiempo',
    trigger: { type: 'Calendario', intervalDays: 30, toleranceBefore: 2, toleranceAfter: 3 },
    equipmentCodes: [
      'CH-PRI-001',
      'CH-SEC-001',
      'CH-SEC-002',
      'CH-SEC-003',
      'CH-TER-001',
      'CH-TER-002',
      'CH-TER-003',
      'CH-TER-004',
    ],
  },
  {
    code: 'PLAN-MAD-SEMESTRAL',
    name: 'Parada Programada Semestral – Chancado MAD',
    description:
      'Parada total mínimo 48 h. Cuadrilla especializada + OEM Metso. Incluye cambio de revestimientos, medición de holguras del conjunto excéntrico, END por ultrasonido en carcasa, reemplazo de bujes de bronce, alineación láser contraeje–motor. Coordinar con 30 días de anticipación. Ref. §3.4.',
    maintenanceType: 'Preventivo - Tiempo',
    trigger: { type: 'Calendario', intervalDays: 180, toleranceBefore: 15, toleranceAfter: 15 },
    equipmentCodes: [
      'CH-PRI-001',
      'CH-SEC-001',
      'CH-SEC-002',
      'CH-SEC-003',
      'CH-TER-001',
      'CH-TER-002',
      'CH-TER-003',
      'CH-TER-004',
    ],
  },
  {
    code: 'PLAN-MAD-ANUAL',
    name: 'Gran Parada Anual (Overhaul) – Chancado MAD',
    description:
      'Parada mayor 5-7 días por equipo. OEM Metso + cuadrilla MAD + grúa ≥100 t. Desmontaje completo, posible reemplazo de eje principal, reemplazo de todos los bujes de bronce, END en araña del primario, actualización de firmware MCP/IC50. Planificación con 60 días de anticipación. Ref. §3.5.',
    maintenanceType: 'Preventivo - Tiempo',
    trigger: { type: 'Calendario', intervalDays: 365, toleranceBefore: 30, toleranceAfter: 30 },
    equipmentCodes: ['CH-PRI-001', 'CH-SEC-001', 'CH-TER-001'],
  },
]

// ─────────────────────────────────────────────────────────────────────────────
// FASE 4 — Procedimiento: Cambio de Revestimientos (chancador de cono)
// ─────────────────────────────────────────────────────────────────────────────

export type ProcedureStepInput = {
  description: string
  stepType:
    | 'Verificación (sí/no)'
    | 'Medición'
    | 'Foto'
    | 'Texto libre'
    | 'Selección'
    | 'Torque'
  min?: number
  max?: number
  unit?: string
  isRequired: boolean
  safetyNote?: string
}

export const procedureCambioRevestimientos = {
  linkedPlanCode: 'PLAN-MAD-SEMESTRAL',
  name: 'Cambio de Revestimientos (Manto y Cóncavos) – Chancador de Cono',
  estimatedDurationMinutes: 480,
  requiredPersonnelCount: 4,
  requiredTools:
    'Torquímetro hidráulico, herramienta OEM de giro de bowl, grúa puente >50 t, pasta epoxi de zinc, galga calibrada CSS, cámara térmica, kit de medición de espesor.',
  ppe: ['Casco', 'Lentes', 'Guantes', 'Zapatos seguridad', 'Protección auditiva'],
  safetyPermits: ['Bloqueo y etiquetado', 'Izaje'],
  steps: [
    {
      description:
        'Bloqueo y aislamiento (LOTO): desenergizar motor principal, bloquear circuito de alimentación de mineral, colocar tarjetas de bloqueo personal. VERIFICAR AUSENCIA DE ENERGÍA antes de continuar.',
      stepType: 'Verificación (sí/no)',
      isRequired: true,
      safetyNote:
        'CRÍTICO — Sin LOTO confirmado, no se puede continuar. Verificar con telurómetro.',
    },
    {
      description:
        'Vaciado de cámara: operar el chancador en vacío hasta limpiar toda la cámara de material, luego apagar y bloquear.',
      stepType: 'Verificación (sí/no)',
      isRequired: true,
    },
    {
      description:
        'Desmontaje del cóncavo superior: aflojar pernos de corona con torquímetro, usar herramienta especial de giro de bowl, levantar cóncavo con grúa puente (respetar peso del componente).',
      stepType: 'Texto libre',
      isRequired: true,
      safetyNote: 'Operación de izaje — zona despejada, coordinar con rigger certificado.',
    },
    {
      description:
        'Extracción del manto: usar botón hidráulico de desmontaje. Levantar conjunto cabeza-manto con grúa. Desarmar manto de cabeza con herramienta OEM.',
      stepType: 'Texto libre',
      isRequired: true,
    },
    {
      description:
        'Inspección de componentes base (foto): verificar cabeza de trituración, cubo de bloqueo, y plato de desgaste. Medir espesor residual con ultrasonido y fotografiar estado.',
      stepType: 'Foto',
      isRequired: true,
    },
    {
      description:
        'Instalación de nuevos revestimientos: aplicar pasta epoxi de zinc en cara posterior. Instalar manto nuevo en cabeza. Instalar cóncavos superiores. Apretar pernos en cruz al torque especificado.',
      stepType: 'Torque',
      min: 950,
      max: 1050,
      unit: 'Nm',
      isRequired: true,
      safetyNote: 'Torque según plano OEM Metso. Apretar en cruz, tres pasadas.',
    },
    {
      description:
        'Asentamiento de revestimientos: funcionar a carga reducida (50%) durante 4 h. Medir velocidad de vibración RMS en rodamientos.',
      stepType: 'Medición',
      min: 0,
      max: 4.5,
      unit: 'mm/s',
      isRequired: true,
    },
    {
      description:
        'Retorno a producción: verificar parámetros de lubricación, retirar bloqueos LOTO, arranque según procedimiento estándar, monitorear primera hora de operación.',
      stepType: 'Verificación (sí/no)',
      isRequired: true,
    },
  ] satisfies ProcedureStepInput[],
} as const

// ─────────────────────────────────────────────────────────────────────────────
// FASE 5 — Puntos de lubricación
// ─────────────────────────────────────────────────────────────────────────────

export type LubricationPointInput = {
  code: string
  name: string
  equipmentCode: string
  lubricantHint: string // texto para buscar en el dropdown de lubricantes
  method: string // opción exacta del dropdown
  quantity: number
  quantityUnit: string
  frequencyType: string // opción exacta del dropdown
  frequencyDays?: number
  accessInstructions: string
  requiresStopped: boolean
  safetyNotes: string
}

// Lubricantes a pre-crear en el catálogo (tenant-scoped).
// Cada punto de lubricación referencia uno por `lubricantHint` (búsqueda
// parcial dentro del q-select del form de punto).
export type LubricantCatalogInput = {
  brand: string
  name: string
  specification: string
  type: 'Aceite' | 'Grasa' | 'Pasta'
  base: 'Mineral' | 'Sintético' | 'Semisintético'
  viscosityGrade: string
  application: string
}

export const lubricantCatalog: LubricantCatalogInput[] = [
  {
    brand: 'Mobil',
    name: 'Aceite mineral parafínico ISO VG 220',
    specification: 'ISO VG 220 API GL-4',
    type: 'Aceite',
    base: 'Mineral',
    viscosityGrade: 'ISO VG 220',
    application: 'Cárter principal / sistema centralizado chancadores',
  },
  {
    brand: 'Shell',
    name: 'Aceite hidráulico ISO VG 68 HLP',
    specification: 'ISO VG 68 HLP DIN 51524 Pt.2',
    type: 'Aceite',
    base: 'Mineral',
    viscosityGrade: 'ISO VG 68',
    application: 'Sistema hidráulico CSS y trampas',
  },
  {
    brand: 'SKF',
    name: 'Grasa de litio EP NLGI 2',
    specification: 'NLGI 2 EP punto de gota >180°C',
    type: 'Grasa',
    base: 'Mineral',
    viscosityGrade: 'NLGI 2',
    application: 'Bujes de araña, contraeje y rodamientos',
  },
  {
    brand: 'Castrol',
    name: 'Grasa polimérica EP NLGI 3',
    specification: 'NLGI 3 alta temperatura',
    type: 'Grasa',
    base: 'Sintético',
    viscosityGrade: 'NLGI 3',
    application: 'Rodamientos de motores eléctricos',
  },
  {
    brand: 'Molykote',
    name: 'Pasta de molibdeno MoS2',
    specification: 'MoS2 base grasa NLGI 1',
    type: 'Pasta',
    base: 'Mineral',
    viscosityGrade: 'NLGI 1',
    application: 'Anillos de ajuste bowl (ring gear)',
  },
]

export const lubricationPoints: LubricationPointInput[] = [
  {
    code: 'LUB-CHP-001',
    name: 'Cárter principal / Sistema centralizado – Chancador Primario',
    equipmentCode: 'CH-PRI-001',
    lubricantHint: 'ISO VG 220',
    method: 'Sistema centralizado',
    quantity: 500,
    quantityUnit: 'L',
    frequencyType: 'Semestral',
    frequencyDays: 180,
    accessInstructions:
      'Estanque principal ubicado en sala de lubricación adyacente. Acceso por escalera calificada. Análisis mensual obligatorio.',
    requiresStopped: false,
    safetyNotes: 'Aceite caliente — usar guantes químicos y delantal PVC.',
  },
  {
    code: 'LUB-CHS-001',
    name: 'Sistema hidráulico ajuste CSS – Chancador Secundario #1',
    equipmentCode: 'CH-SEC-001',
    lubricantHint: 'ISO VG 68',
    method: 'Sistema centralizado',
    quantity: 120,
    quantityUnit: 'L',
    frequencyType: 'Anual',
    frequencyDays: 365,
    accessInstructions:
      'Unidad hidráulica lateral al chancador. Cambio anual con análisis trimestral en laboratorio certificado.',
    requiresStopped: true,
    safetyNotes: 'Despresurizar sistema antes de intervenir. Purgar acumuladores.',
  },
  {
    code: 'LUB-CHP-002',
    name: 'Bujes de araña (spider bush) – Chancador Primario',
    equipmentCode: 'CH-PRI-001',
    lubricantHint: 'NLGI 2',
    method: 'Pistola manual',
    quantity: 50,
    quantityUnit: 'g',
    frequencyType: 'Semanal',
    frequencyDays: 7,
    accessInstructions: 'Acceso por plataforma superior. Engrasar hasta rebose por purga.',
    requiresStopped: true,
    safetyNotes: 'Trabajo en altura — arnés y línea de vida obligatorios.',
  },
  {
    code: 'LUB-CHS-002',
    name: 'Rodamientos contraeje – Chancador Secundario #1',
    equipmentCode: 'CH-SEC-001',
    lubricantHint: 'NLGI 2',
    method: 'Pistola manual',
    quantity: 20,
    quantityUnit: 'g',
    frequencyType: 'Semanal',
    frequencyDays: 7,
    accessInstructions: '2 a 4 bombeadas por punto, sin sobrecalentamiento.',
    requiresStopped: false,
    safetyNotes: 'No engrasar en exceso — puede romper retenes.',
  },
  {
    code: 'LUB-CHT-001',
    name: 'Rodamientos motor eléctrico – Chancador Terciario #1',
    equipmentCode: 'CH-TER-001',
    lubricantHint: 'NLGI 3',
    method: 'Pistola automática',
    quantity: 15,
    quantityUnit: 'g',
    frequencyType: 'Mensual',
    frequencyDays: 30,
    accessInstructions: 'Engrasador con purga activa. Cantidad según placa del motor.',
    requiresStopped: false,
    safetyNotes: 'Verificar que no haya fuga de grasa hacia bobinado.',
  },
  {
    code: 'LUB-CIN-001',
    name: 'Rodillos cinta transportadora – CI-001',
    equipmentCode: 'CI-001',
    lubricantHint: 'NLGI 2',
    method: 'Pistola manual',
    quantity: 10,
    quantityUnit: 'g',
    frequencyType: 'Mensual',
    frequencyDays: 30,
    accessInstructions:
      'Recorrer la cinta engrasando rodillos portantes y de retorno. 1-2 bombeadas por rodamiento.',
    requiresStopped: true,
    safetyNotes: 'Bloqueo de cinta obligatorio antes de ingresar al túnel.',
  },
  {
    code: 'LUB-HAR-001',
    name: 'Rodamientos harnero vibratorio – HAR-001',
    equipmentCode: 'HAR-001',
    lubricantHint: 'NLGI 2',
    method: 'Sistema centralizado',
    quantity: 25,
    quantityUnit: 'g',
    frequencyType: 'Semanal',
    frequencyDays: 7,
    accessInstructions:
      'Sistema centralizado automático. Verificar niveles y alarmas en panel local.',
    requiresStopped: false,
    safetyNotes: 'Grasa diseñada para vibraciones intensas.',
  },
  {
    code: 'LUB-CHS-003',
    name: 'Anillos de ajuste bowl (ring gear) – Chancador Secundario #1',
    equipmentCode: 'CH-SEC-001',
    lubricantHint: 'MoS2',
    method: 'Brocha',
    quantity: 100,
    quantityUnit: 'g',
    frequencyType: 'Mensual',
    frequencyDays: 30,
    accessInstructions:
      'Aplicar capa fina uniforme de pasta de molibdeno con brocha o pistola. Limpiar exceso.',
    requiresStopped: true,
    safetyNotes: 'Equipo detenido — nunca intervenir con chancador en operación.',
  },
]
