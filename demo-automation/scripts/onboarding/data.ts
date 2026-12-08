/**
 * Dataset completo para el onboarding demo de "Minera Demo Andina S.A."
 *
 * Reutiliza los mismos códigos del seed `seed_chancado_demo` (tenant MDN)
 * para coherencia visual con los manuales ya publicados, pero el tenant
 * es independiente (company_code=ANDINA). Cuando el script corre, crea
 * estas entidades vía UI mientras graba el video.
 */

// ─────────────────────────────────────────────────────────────────────────────
// Empresa / División / Áreas
// ─────────────────────────────────────────────────────────────────────────────

export const TENANT = {
  companyName: 'Minera Demo Andina S.A.',
  companyCode: 'ANDINA',
  companyTaxId: '76.543.210-K',
  companyIndustryProfile: 'MINING_CRUSHING' as const,
  divisionName: 'Faena Demo Andina',
  divisionCode: 'FDA',
}

export const AREAS = [
  { code: 'CHP', name: 'Chancado Primario' },
  { code: 'CHS', name: 'Chancado Secundario' },
  { code: 'CHT', name: 'Chancado Terciario' },
  { code: 'HCC', name: 'Harneros Centro Chancado' },
  { code: 'CIN', name: 'Cintas Transportadoras' },
]

// ─────────────────────────────────────────────────────────────────────────────
// Usuarios (creados en V1 después del wizard)
// ─────────────────────────────────────────────────────────────────────────────

export const PASSWORD = (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!')

export const SUPER_USER = {
  username: 'carlos.andina',
  firstName: 'Carlos',
  lastName: 'Ibáñez',
  email: 'carlos.andina@demo.example.com',
  role: 'SUPERINTENDENT' as const,
}

export const TEAM = [
  {
    username: 'ana.andina',
    firstName: 'Ana',
    lastName: 'Lagos',
    email: 'ana.andina@demo.example.com',
    role: 'SUPERVISOR' as const,
  },
  {
    username: 'patricio.andina',
    firstName: 'Patricio',
    lastName: 'Vidal',
    email: 'patricio.andina@demo.example.com',
    role: 'PLANNER' as const,
  },
  {
    username: 'tec.andina.01',
    firstName: 'Diego',
    lastName: 'Salas',
    email: 'tec01.andina@demo.example.com',
    role: 'TECHNICIAN' as const,
  },
  {
    username: 'tec.andina.02',
    firstName: 'Rodrigo',
    lastName: 'Peña',
    email: 'tec02.andina@demo.example.com',
    role: 'TECHNICIAN' as const,
  },
  {
    username: 'tec.andina.03',
    firstName: 'Camilo',
    lastName: 'Fuentes',
    email: 'tec03.andina@demo.example.com',
    role: 'TECHNICIAN' as const,
  },
  {
    username: 'tec.andina.04',
    firstName: 'Álvaro',
    lastName: 'Torres',
    email: 'tec04.andina@demo.example.com',
    role: 'TECHNICIAN' as const,
  },
]

// ─────────────────────────────────────────────────────────────────────────────
// Turnos y cuadrillas
// ─────────────────────────────────────────────────────────────────────────────

export const SHIFTS = [
  { name: 'Turno Día', startTime: '07:00', endTime: '15:00', daysOn: 7, daysOff: 7 },
  { name: 'Turno Tarde', startTime: '15:00', endTime: '23:00', daysOn: 7, daysOff: 7 },
  { name: 'Turno Noche', startTime: '23:00', endTime: '07:00', daysOn: 7, daysOff: 7 },
]

// Asignaciones: distribuimos 4 técnicos en los 3 turnos, todos bajo la
// supervisora Ana Lagos.
//  - Día (turno de mayor carga): tec01 + tec02
//  - Tarde: tec03
//  - Noche: tec04
export const CREWS = [
  { shiftName: 'Turno Día', supervisor: 'ana.andina', technicians: ['tec.andina.01', 'tec.andina.02'] },
  { shiftName: 'Turno Tarde', supervisor: 'ana.andina', technicians: ['tec.andina.03'] },
  { shiftName: 'Turno Noche', supervisor: 'ana.andina', technicians: ['tec.andina.04'] },
]

// ─────────────────────────────────────────────────────────────────────────────
// SCADA Sources (admin-side, V1)
// ─────────────────────────────────────────────────────────────────────────────

export const SCADA_SOURCES = [
  {
    code: 'METSO_IC50',
    name: 'Metso IC50 / MCP',
    vendor: 'Metso Outotec',
    protocol: 'OPC_UA' as const,
    host: '10.20.0.10',
    inputPort: 4840,
    outputPort: 4841,
    description: 'Sistema maestro de chancadores Metso (HIM + historian).',
  },
  {
    code: 'ABB_800XA',
    name: 'ABB 800xA DCS',
    vendor: 'ABB',
    protocol: 'OPC_UA' as const,
    host: '10.20.0.20',
    inputPort: 4840,
    outputPort: 4841,
    description: 'DCS de planta (cintas, harneros, auxiliares).',
  },
  {
    code: 'SIEMENS_S7',
    name: 'Siemens S7-1500 Lubricación',
    vendor: 'Siemens',
    protocol: 'PROFINET' as const,
    host: '10.20.0.30',
    inputPort: 102,
    outputPort: 102,
    description: 'PLC dedicado a lubricación centralizada y circuitos auxiliares.',
  },
]

// ─────────────────────────────────────────────────────────────────────────────
// Equipos (16) — mismos códigos del seed MDN
// ─────────────────────────────────────────────────────────────────────────────

export interface EquipmentSpec {
  code: string
  name: string
  area: string // código de área (CHP/CHS/CHT/HCC/CIN)
  category: string // label del selector de categoría en el form ("Chancador", "Harnero", "Cinta")
  brand: string
  model: string
  criticality: 'A_CRITICAL' | 'B_IMPORTANT' | 'C_GENERAL'
  ratedPower: string
  ratedCapacity: string
  operating: string
}

export const EQUIPMENT: EquipmentSpec[] = [
  {
    code: 'CHP-001',
    name: 'Chancador Giratorio Primario',
    area: 'CHP',
    category: 'Chancador',
    brand: 'Metso',
    model: 'Superior MKIII 60-89',
    criticality: 'A_CRITICAL',
    ratedPower: '600 kW',
    ratedCapacity: '4500 t/h',
    operating: 'Apertura ~1370 mm. CSS de descarga 130-160 mm.',
  },
  ...[201, 202, 203].map<EquipmentSpec>(n => ({
    code: `CHS-${n}`,
    name: `Chancador Cono Secundario CHS-${n}`,
    area: 'CHS',
    category: 'Chancador',
    brand: 'Metso',
    model: 'Nordberg MP1000',
    criticality: 'A_CRITICAL',
    ratedPower: '750 kW',
    ratedCapacity: '1800 t/h',
    operating: 'CSS ajustable 25-45 mm. Bowl giratorio para alimentación uniforme.',
  })),
  ...[301, 302, 303, 304].map<EquipmentSpec>(n => ({
    code: `CHT-${n}`,
    name: `Chancador Cono Terciario CHT-${n}`,
    area: 'CHT',
    category: 'Chancador',
    brand: 'Metso',
    model: n <= 302 ? 'Nordberg MP1000' : 'Nordberg HP800',
    criticality: 'B_IMPORTANT',
    ratedPower: '600 kW',
    ratedCapacity: '1200 t/h',
    operating: 'CSS 10-20 mm. Circuito cerrado con harneros vibratorios.',
  })),
  ...[401, 402, 403].map<EquipmentSpec>(n => ({
    code: `HRV-${n}`,
    name: `Harnero Vibratorio HRV-${n}`,
    area: 'HCC',
    category: 'Harnero',
    brand: 'Metso',
    model: 'ES-303',
    criticality: 'B_IMPORTANT',
    ratedPower: '75 kW',
    ratedCapacity: 'Mallas 12 y 19 mm',
    operating: 'Mantas de poliuretano. Monitoreo de vibración en línea.',
  })),
  ...(
    [
      ['CIN-501', 'Cinta Alimentación Primario', '1800 mm', '2.5 m/s'],
      ['CIN-502', 'Cinta Descarga Primario', '1800 mm', '3.0 m/s'],
      ['CIN-503', 'Cinta Alimentación Secundario', '1500 mm', '3.0 m/s'],
      ['CIN-504', 'Cinta Oversize Terciario', '1200 mm', '2.5 m/s'],
      ['CIN-505', 'Cinta Producto Final', '1500 mm', '3.5 m/s'],
    ] as const
  ).map<EquipmentSpec>(([code, name, ancho, vel]) => ({
    code,
    name,
    area: 'CIN',
    category: 'Cinta',
    brand: 'Metso',
    model: `Ancho ${ancho}`,
    criticality: 'B_IMPORTANT',
    ratedPower: '90 kW',
    ratedCapacity: `Velocidad ${vel}`,
    operating: `Rodillos cada 1.2 m. Monitoreo de temperatura en rodamientos motriz.`,
  })),
]

// ─────────────────────────────────────────────────────────────────────────────
// Measurement Points (predictivo) — cubre UPPER, LOWER, RANGE
// ─────────────────────────────────────────────────────────────────────────────

export interface MeasurementPointSpec {
  equipmentCode: string
  code: string
  name: string
  technique: string // "Vibración", "Termografía", "Análisis de aceite", "Ultrasonido"
  parameter: string
  unit: string
  alarmType: 'UPPER' | 'LOWER' | 'RANGE'
  frequencyDays: number
  // UPPER / LOWER
  normalMin?: number
  normalMax?: number
  warningValue?: number
  criticalValue?: number
  // RANGE
  warningLow?: number
  warningHigh?: number
  criticalLow?: number
  criticalHigh?: number
}

export const MEASUREMENT_POINTS: MeasurementPointSpec[] = [
  // UPPER — vibración en chancadores críticos (ISO 10816-3)
  {
    equipmentCode: 'CHP-001',
    code: 'VIB-CHP-001',
    name: 'Vibración RMS eje motor',
    technique: 'Vibración',
    parameter: 'Velocidad RMS',
    unit: 'mm/s',
    alarmType: 'UPPER',
    frequencyDays: 30,
    normalMin: 0,
    normalMax: 2.8,
    warningValue: 4.5,
    criticalValue: 7.1,
  },
  {
    equipmentCode: 'CHS-201',
    code: 'VIB-CHS-201',
    name: 'Vibración RMS carcasa',
    technique: 'Vibración',
    parameter: 'Velocidad RMS',
    unit: 'mm/s',
    alarmType: 'UPPER',
    frequencyDays: 30,
    normalMin: 0,
    normalMax: 3.0,
    warningValue: 5.0,
    criticalValue: 7.5,
  },
  {
    equipmentCode: 'CHS-202',
    code: 'VIB-CHS-202',
    name: 'Vibración RMS carcasa',
    technique: 'Vibración',
    parameter: 'Velocidad RMS',
    unit: 'mm/s',
    alarmType: 'UPPER',
    frequencyDays: 30,
    normalMin: 0,
    normalMax: 3.0,
    warningValue: 5.0,
    criticalValue: 7.5,
  },
  {
    equipmentCode: 'CHS-203',
    code: 'VIB-CHS-203',
    name: 'Vibración RMS carcasa',
    technique: 'Vibración',
    parameter: 'Velocidad RMS',
    unit: 'mm/s',
    alarmType: 'UPPER',
    frequencyDays: 30,
    normalMin: 0,
    normalMax: 3.0,
    warningValue: 5.0,
    criticalValue: 7.5,
  },
  // LOWER — presión de lubricación (caída = riesgo)
  {
    equipmentCode: 'CHP-001',
    code: 'PRS-CHP-001',
    name: 'Presión aceite lubricación',
    technique: 'Termografía',
    parameter: 'Presión línea',
    unit: 'bar',
    alarmType: 'LOWER',
    frequencyDays: 7,
    normalMin: 2.5,
    normalMax: 4.5,
    warningValue: 2.0,
    criticalValue: 1.5,
  },
  {
    equipmentCode: 'CHS-201',
    code: 'PRS-CHS-201',
    name: 'Presión aceite lubricación',
    technique: 'Termografía',
    parameter: 'Presión línea',
    unit: 'bar',
    alarmType: 'LOWER',
    frequencyDays: 7,
    normalMin: 2.5,
    normalMax: 4.5,
    warningValue: 2.0,
    criticalValue: 1.5,
  },
  // RANGE — temperatura aceite (banda: muy frío o muy caliente → falla)
  {
    equipmentCode: 'CHP-001',
    code: 'TEMP-CHP-001',
    name: 'Temperatura aceite reductor',
    technique: 'Termografía',
    parameter: 'Temperatura aceite',
    unit: '°C',
    alarmType: 'RANGE',
    frequencyDays: 7,
    warningLow: 35,
    warningHigh: 70,
    criticalLow: 25,
    criticalHigh: 80,
  },
  {
    equipmentCode: 'CHS-201',
    code: 'TEMP-CHS-201',
    name: 'Temperatura aceite reductor',
    technique: 'Termografía',
    parameter: 'Temperatura aceite',
    unit: '°C',
    alarmType: 'RANGE',
    frequencyDays: 7,
    warningLow: 35,
    warningHigh: 70,
    criticalLow: 25,
    criticalHigh: 80,
  },
  {
    equipmentCode: 'CHS-202',
    code: 'TEMP-CHS-202',
    name: 'Temperatura aceite reductor',
    technique: 'Termografía',
    parameter: 'Temperatura aceite',
    unit: '°C',
    alarmType: 'RANGE',
    frequencyDays: 7,
    warningLow: 35,
    warningHigh: 70,
    criticalLow: 25,
    criticalHigh: 80,
  },
  // UPPER — temperatura rodamientos motriz (cintas)
  {
    equipmentCode: 'CIN-501',
    code: 'TEMP-CIN-501',
    name: 'Temperatura rodamientos motriz',
    technique: 'Termografía',
    parameter: 'Temperatura rodamiento',
    unit: '°C',
    alarmType: 'UPPER',
    frequencyDays: 14,
    normalMin: 40,
    normalMax: 65,
    warningValue: 75,
    criticalValue: 90,
  },
]

// ─────────────────────────────────────────────────────────────────────────────
// SCADA Tags (super-side, V2)
// Relación: tag → (equipo, source system, unidad de medida)
// ─────────────────────────────────────────────────────────────────────────────

export interface ScadaTagSpec {
  equipmentCode: string
  sourceCode: string // code del ScadaSourceSystem
  tagName: string
  description: string
  measurementType: 'TEMPERATURE' | 'PRESSURE' | 'VIBRATION' | 'FLOW' | 'LEVEL' | 'CURRENT' | 'VOLTAGE' | 'POWER' | 'SPEED' | 'POSITION' | 'STATUS' | 'OTHER'
  unitSymbol: string // símbolo de UnitOfMeasure para buscar en el dropdown
}

export const SCADA_TAGS: ScadaTagSpec[] = [
  // CHP-001 (crítico)
  { equipmentCode: 'CHP-001', sourceCode: 'SIEMENS_S7', tagName: 'temp_aceite_lub_salida', description: 'Temperatura aceite salida de reductor principal', measurementType: 'TEMPERATURE', unitSymbol: '°C' },
  { equipmentCode: 'CHP-001', sourceCode: 'SIEMENS_S7', tagName: 'presion_aceite_lub', description: 'Presión aceite lubricación línea principal', measurementType: 'PRESSURE', unitSymbol: 'bar' },
  { equipmentCode: 'CHP-001', sourceCode: 'METSO_IC50', tagName: 'vibracion_rms', description: 'Vibración RMS sobre carcasa', measurementType: 'VIBRATION', unitSymbol: 'mm/s' },
  // CHS-201
  { equipmentCode: 'CHS-201', sourceCode: 'SIEMENS_S7', tagName: 'temp_aceite_lub_salida', description: 'Temperatura aceite salida lubricación', measurementType: 'TEMPERATURE', unitSymbol: '°C' },
  { equipmentCode: 'CHS-201', sourceCode: 'METSO_IC50', tagName: 'vibracion_rms', description: 'Vibración RMS carcasa', measurementType: 'VIBRATION', unitSymbol: 'mm/s' },
  // CHS-202
  { equipmentCode: 'CHS-202', sourceCode: 'METSO_IC50', tagName: 'vibracion_rms', description: 'Vibración RMS carcasa', measurementType: 'VIBRATION', unitSymbol: 'mm/s' },
  { equipmentCode: 'CHS-202', sourceCode: 'SIEMENS_S7', tagName: 'temp_aceite_lub_salida', description: 'Temperatura aceite salida lubricación', measurementType: 'TEMPERATURE', unitSymbol: '°C' },
  // CHS-203
  { equipmentCode: 'CHS-203', sourceCode: 'METSO_IC50', tagName: 'vibracion_rms', description: 'Vibración RMS carcasa', measurementType: 'VIBRATION', unitSymbol: 'mm/s' },
  // CIN-501
  { equipmentCode: 'CIN-501', sourceCode: 'ABB_800XA', tagName: 'temp_rodamiento_motor', description: 'Temperatura rodamiento motor cinta', measurementType: 'TEMPERATURE', unitSymbol: '°C' },
  // HRV-401
  { equipmentCode: 'HRV-401', sourceCode: 'ABB_800XA', tagName: 'vibracion_carcasa', description: 'Vibración carcasa harnero', measurementType: 'VIBRATION', unitSymbol: 'mm/s' },
]

// ─────────────────────────────────────────────────────────────────────────────
// Alarmas SCADA (5 total, sobre tags ya creados)
// ─────────────────────────────────────────────────────────────────────────────

export interface ScadaAlarmSpec {
  equipmentCode: string
  tagName: string
  description: string
  alarmValue: number
  tripValue: number
  alarmType: 'HIGH' | 'LOW' | 'HIGH_HIGH' | 'LOW_LOW'
}

export const SCADA_ALARMS: ScadaAlarmSpec[] = [
  { equipmentCode: 'CHP-001', tagName: 'temp_aceite_lub_salida', description: 'Alta temperatura aceite lubricación', alarmValue: 65, tripValue: 75, alarmType: 'HIGH' },
  { equipmentCode: 'CHP-001', tagName: 'presion_aceite_lub', description: 'Baja presión lubricación', alarmValue: 2.0, tripValue: 1.5, alarmType: 'LOW' },
  { equipmentCode: 'CHP-001', tagName: 'vibracion_rms', description: 'Vibración alta en carcasa', alarmValue: 4.5, tripValue: 7.1, alarmType: 'HIGH' },
  { equipmentCode: 'CHS-201', tagName: 'temp_aceite_lub_salida', description: 'Alta temperatura aceite lubricación', alarmValue: 65, tripValue: 75, alarmType: 'HIGH' },
  { equipmentCode: 'CHS-202', tagName: 'vibracion_rms', description: 'Vibración crítica', alarmValue: 5.0, tripValue: 7.5, alarmType: 'HIGH' },
]

// ─────────────────────────────────────────────────────────────────────────────
// Lubricantes + puntos
// ─────────────────────────────────────────────────────────────────────────────

export interface LubricantSpec {
  code: string
  brand: string
  commercialName: string
  viscosityGrade: string
  type: string // "Aceite hidráulico", "Grasa", "Aceite engranajes"
  application: string // backend lo exige (CharField required)
}

export const LUBRICANTS: LubricantSpec[] = [
  { code: 'MOBIL-VG220', brand: 'Mobil', commercialName: 'Mobilgear 600 XP 220', viscosityGrade: 'ISO VG 220', type: 'Aceite engranajes', application: 'Reductores de chancadores y harneros' },
  { code: 'SHELL-VG68', brand: 'Shell', commercialName: 'Tellus S2 M 68', viscosityGrade: 'ISO VG 68', type: 'Aceite hidráulico', application: 'Sistemas hidráulicos de ajuste y posicionamiento' },
  { code: 'SKF-NLGI2', brand: 'SKF', commercialName: 'LGWM 2', viscosityGrade: 'NLGI 2', type: 'Grasa', application: 'Rodamientos de cintas transportadoras' },
]

export interface LubricationPointSpec {
  equipmentCode: string
  code: string
  name: string
  lubricantCode: string
  method: string // "Centralizada", "Manual", "Neblina"
  capacity: string // "5 L", "200 g"
  frequencyDays: number
}

export const LUBRICATION_POINTS: LubricationPointSpec[] = [
  { equipmentCode: 'CHP-001', code: 'LP-CHP-001-REDUC', name: 'Reductor principal', lubricantCode: 'MOBIL-VG220', method: 'Centralizada', capacity: '80 L', frequencyDays: 180 },
  { equipmentCode: 'CHS-201', code: 'LP-CHS-201-REDUC', name: 'Reductor principal', lubricantCode: 'MOBIL-VG220', method: 'Centralizada', capacity: '80 L', frequencyDays: 180 },
  { equipmentCode: 'CIN-501', code: 'LP-CIN-501-ROD', name: 'Rodamientos motriz', lubricantCode: 'SKF-NLGI2', method: 'Manual', capacity: '200 g', frequencyDays: 30 },
]

// ─────────────────────────────────────────────────────────────────────────────
// Umbrales de análisis de aceite (catálogo, V2)
// ─────────────────────────────────────────────────────────────────────────────

// ─────────────────────────────────────────────────────────────────────────────
// Técnicas predictivas (catálogo, V2)
// PredictiveTechnique se referencia desde MeasurementPointSpec.technique.
// El backend exige el FK pero no hay seed automático; las creamos en
// flowPredictiveTechniques antes de los puntos de medición.
// ─────────────────────────────────────────────────────────────────────────────

export interface PredictiveTechniqueSpec {
  code: string  // VIB, TERM, OIL, ULT
  name: string  // matchea el `mp.technique` de MEASUREMENT_POINTS por substring
  description: string
  standardReference: string
}

export const PREDICTIVE_TECHNIQUES: PredictiveTechniqueSpec[] = [
  { code: 'VIB',  name: 'Vibración',          description: 'Análisis de vibración para detectar desbalance, desalineación, daño de rodamientos.', standardReference: 'ISO 10816-3' },
  { code: 'TERM', name: 'Termografía',        description: 'Inspección termográfica infrarroja para detección de puntos calientes y fallas eléctricas.', standardReference: 'ISO 18434-1' },
  { code: 'OIL',  name: 'Análisis de aceite', description: 'Análisis físico-químico de aceite lubricante: TAN, TBN, viscosidad, contenido de agua, conteo de partículas.', standardReference: 'ISO 4406' },
  { code: 'ULT',  name: 'Ultrasonido',        description: 'Detección ultrasónica de fugas, descargas eléctricas y fallas tempranas de rodamientos.', standardReference: 'ASTM E1002' },
]

export interface OilThresholdSpec {
  lubricantCode: string
  parameter: string
  unit: string
  warningMin?: number
  warningMax?: number
  criticalMin?: number
  criticalMax?: number
}

// `parameter` usa el code exacto del enum del backend (Parameter.choices).
// Antes tenía descripciones libres ("TAN (Total Acid Number)", "Viscosidad 40°C")
// que confundían al humanSelectOption con typeToSearch ambiguo (p.ej. "Vis"
// matcheaba VISCOSITY_40 y VISCOSITY_100 → duplicates).
export const OIL_THRESHOLDS: OilThresholdSpec[] = [
  { lubricantCode: 'MOBIL-VG220', parameter: 'TAN',          unit: 'mg KOH/g', warningMax: 2.0, criticalMax: 2.5 },
  { lubricantCode: 'MOBIL-VG220', parameter: 'WATER',        unit: '% vol',    warningMax: 0.1, criticalMax: 0.3 },
  { lubricantCode: 'MOBIL-VG220', parameter: 'VISCOSITY_40', unit: 'cSt',      warningMin: 198, warningMax: 242, criticalMin: 187, criticalMax: 253 },
  { lubricantCode: 'SHELL-VG68',  parameter: 'WATER',        unit: '% vol',    warningMax: 0.05, criticalMax: 0.2 },
]

// ─────────────────────────────────────────────────────────────────────────────
// Planes de mantenimiento (5)
// ─────────────────────────────────────────────────────────────────────────────

export interface PlanSpec {
  code: string
  name: string
  description: string
  maintenanceType: 'PM_TIME' | 'PM_USAGE' | 'PM_CONDITION'
  intervalDays: number
  equipmentCodes: string[] // equipos asociados
}

export const PLANS: PlanSpec[] = [
  {
    code: 'PM-DIA-CHAN',
    name: 'Inspección diaria chancadores',
    description: 'Ronda diaria por chancadores primario y secundarios. Inspección visual, sonora y de temperatura.',
    maintenanceType: 'PM_TIME',
    intervalDays: 1,
    equipmentCodes: ['CHP-001', 'CHS-201', 'CHS-202', 'CHS-203'],
  },
  {
    code: 'PM-SEM-HAR',
    name: 'Mantenimiento semanal harneros y cintas',
    description: 'Engrase y verificación de tensión para harneros y cintas.',
    maintenanceType: 'PM_TIME',
    intervalDays: 7,
    equipmentCodes: ['HRV-401', 'HRV-402', 'HRV-403', 'CIN-501', 'CIN-502', 'CIN-503'],
  },
  {
    code: 'PM-MEN-HID',
    name: 'Mantenimiento mensual sistema hidráulico',
    description: 'Revisión de presiones, filtros y fugas del sistema hidráulico.',
    maintenanceType: 'PM_TIME',
    intervalDays: 30,
    equipmentCodes: ['CHP-001', 'CHS-201', 'CHS-202', 'CHS-203'],
  },
  {
    code: 'PM-SEM-REV',
    name: 'Cambio semestral de revestimientos',
    description: 'Cambio programado de manto y cóncavos en chancadores de cono.',
    maintenanceType: 'PM_TIME',
    intervalDays: 180,
    equipmentCodes: ['CHS-201', 'CHS-202', 'CHS-203'],
  },
  {
    code: 'PM-ANU-OVH',
    name: 'Overhaul anual gran parada',
    description: 'Parada anual mayor con revisión completa de excéntrica, rodamientos y sistemas.',
    maintenanceType: 'PM_TIME',
    intervalDays: 365,
    equipmentCodes: ['CHP-001', 'CHS-201', 'CHS-202', 'CHS-203'],
  },
]

// ─────────────────────────────────────────────────────────────────────────────
// Procedimiento detallado — 8 pasos (2 son PHOTO; V5 evita esta OT)
// ─────────────────────────────────────────────────────────────────────────────

export const PROCEDURE = {
  name: 'Cambio de Revestimientos (Manto y Cóncavos) — Chancador de Cono',
  description: 'Procedimiento estándar Metso para cambio de mantos y cóncavos en MP1000/HP800.',
  requiredPPE: ['Casco', 'Guantes', 'Arnés', 'Lentes de seguridad', 'Botas de seguridad'] as const,
  safetyPermits: ['Bloqueo/Etiquetado (LOTO)', 'Trabajo en caliente'] as const,
  steps: [
    { order: 1, type: 'CHECK' as const, description: 'Verificar bloqueo de energía (LOTO aplicado y verificado).' },
    { order: 2, type: 'CHECK' as const, description: 'Verificar uso de EPP correcto por toda la cuadrilla.' },
    { order: 3, type: 'TEXT' as const, description: 'Inspección visual inicial del manto y cóncavos. Anota observaciones.' },
    { order: 4, type: 'PHOTO' as const, description: 'Fotografía del manto antes de retirar.' },
    { order: 5, type: 'TORQUE' as const, description: 'Aflojar pernos del bowl liner (torque registrado).', unit: 'N·m' },
    { order: 6, type: 'MEASUREMENT' as const, description: 'Medir espesor remanente del cóncavo superior.', unit: 'mm', normalMin: 40, normalMax: 120 },
    { order: 7, type: 'PHOTO' as const, description: 'Fotografía del manto nuevo instalado y asegurado.' },
    { order: 8, type: 'TEXT' as const, description: 'Observaciones finales: torque final aplicado, anomalías, recomendaciones.' },
  ],
}

// Procedimiento corto para V5 (sin PHOTO) — lubricación
export const PROCEDURE_LUBRICATION = {
  name: 'Lubricación rodamientos motriz cinta',
  description: 'Procedimiento breve de engrase para rodamientos motriz de cintas transportadoras.',
  requiredPPE: ['Casco', 'Guantes', 'Lentes de seguridad'] as const,
  safetyPermits: [] as const,
  steps: [
    { order: 1, type: 'CHECK' as const, description: 'Verificar bloqueo de energía (LOTO).' },
    { order: 2, type: 'CHECK' as const, description: 'Limpiar zona del rodamiento y punto de engrase.' },
    { order: 3, type: 'MEASUREMENT' as const, description: 'Cantidad de grasa aplicada.', unit: 'g', normalMin: 150, normalMax: 250 },
    { order: 4, type: 'TEXT' as const, description: 'Observaciones finales (condición rodamiento, ruidos).' },
  ],
}

// Procedimiento corto para V5 correctiva (sin PHOTO)
export const PROCEDURE_CORRECTIVE = {
  name: 'Corrección de fuga hidráulica',
  description: 'Procedimiento breve para atender fugas en central hidráulica.',
  requiredPPE: ['Casco', 'Guantes', 'Lentes de seguridad'] as const,
  safetyPermits: ['Bloqueo/Etiquetado (LOTO)'] as const,
  steps: [
    { order: 1, type: 'CHECK' as const, description: 'Verificar bloqueo de energía y despresurización del circuito.' },
    { order: 2, type: 'CHECK' as const, description: 'Identificar punto exacto de fuga y aislarlo.' },
    { order: 3, type: 'TEXT' as const, description: 'Descripción de la reparación ejecutada.' },
  ],
}

// ─────────────────────────────────────────────────────────────────────────────
// Órdenes de trabajo iniciales (V4) — incluye las 3 para V5 del técnico
// ─────────────────────────────────────────────────────────────────────────────

export interface WorkOrderSpec {
  number: string // human-readable (el backend asigna el real, esto es etiqueta para logs)
  title: string
  description: string
  equipmentCode: string
  maintenanceType: 'PM_TIME' | 'CM_PLANNED' | 'CM_EMERGENCY' | 'PDM'
  priority: 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW'
  estimatedHours: number
  assignedUsername: string // técnico
  crewShift?: string // nombre del turno de la cuadrilla
  planCode?: string // vincula con plan (opcional)
  procedureName?: string // vincula con procedimiento
  // Etiqueta interna para que V5 sepa cuáles abrir
  forTechDemo?: 'preventive' | 'predictive' | 'corrective'
}

export const WORK_ORDERS: WorkOrderSpec[] = [
  // OTs para V4 (visibles en dashboard del super después)
  {
    number: 'WO-V4-01',
    title: 'Inspección diaria CHP-001',
    description: 'Ronda diaria preventiva del chancador primario según plan.',
    equipmentCode: 'CHP-001',
    maintenanceType: 'PM_TIME',
    priority: 'MEDIUM',
    estimatedHours: 2,
    assignedUsername: 'tec.andina.02',
    crewShift: 'Turno Día',
    planCode: 'PM-DIA-CHAN',
  },
  {
    number: 'WO-V4-02',
    title: 'Cambio semestral revestimientos CHS-202',
    description: 'Cambio de manto y cóncavos según plan semestral. Requiere contratista OEM.',
    equipmentCode: 'CHS-202',
    maintenanceType: 'PM_TIME',
    priority: 'HIGH',
    estimatedHours: 48,
    assignedUsername: 'tec.andina.01',
    crewShift: 'Turno Día',
    planCode: 'PM-SEM-REV',
    procedureName: 'Cambio de Revestimientos (Manto y Cóncavos) — Chancador de Cono',
  },
  // OTs para V5 (técnico)
  {
    number: 'WO-V5-LUBE',
    title: 'Lubricación rodamientos CIN-501',
    description: 'Engrase semanal rodamientos motriz según plan.',
    equipmentCode: 'CIN-501',
    maintenanceType: 'PM_TIME',
    priority: 'MEDIUM',
    estimatedHours: 1,
    assignedUsername: 'tec.andina.01',
    crewShift: 'Turno Día',
    procedureName: 'Lubricación rodamientos motriz cinta',
    forTechDemo: 'preventive',
  },
  {
    number: 'WO-V5-PREDICT',
    title: 'Ruta predictiva vibración CHS-201',
    description: 'Ronda mensual de mediciones predictivas (vibración y temperatura).',
    equipmentCode: 'CHS-201',
    maintenanceType: 'PDM',
    priority: 'MEDIUM',
    estimatedHours: 2,
    assignedUsername: 'tec.andina.01',
    crewShift: 'Turno Día',
    forTechDemo: 'predictive',
  },
  {
    number: 'WO-V5-CORR',
    title: 'Fuga hidráulica central lubricación CHS-202',
    description: 'Fuga detectada por operador en turno anterior. Atender urgente.',
    equipmentCode: 'CHS-202',
    maintenanceType: 'CM_EMERGENCY',
    priority: 'HIGH',
    estimatedHours: 3,
    assignedUsername: 'tec.andina.01',
    crewShift: 'Turno Día',
    procedureName: 'Corrección de fuga hidráulica',
    forTechDemo: 'corrective',
  },
]
