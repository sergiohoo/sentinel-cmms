/**
 * Mining equipment synonyms for the offline AI engine.
 *
 * Maps colloquial, abbreviated and multi-language terms to the canonical
 * keywords used in equipment names and codes. This allows a technician
 * to say "la trituradora 2" or "crusher 201" and match "Chancador Cono
 * Secundario CHS-201".
 *
 * Structure: each entry has a `canonical` term (the one most likely to
 * appear in Equipment.name in the DB) and `synonyms` (alternatives that
 * should resolve to the same canonical term).
 */

export type SynonymEntry = {
  canonical: string
  synonyms: string[]
}

const miningSynonyms: SynonymEntry[] = [
  // Crushing equipment
  {
    canonical: 'chancador',
    synonyms: [
      'crusher', 'triturador', 'trituradora', 'britador', 'britadeira',
      'chancadora', 'chanc', 'quebradora',
    ],
  },
  {
    canonical: 'chancador giratorio',
    synonyms: [
      'giratorio', 'gyratory', 'gyratory crusher', 'primario', 'primary',
      'primary crusher', 'chancador primario',
    ],
  },
  {
    canonical: 'chancador cono',
    synonyms: [
      'cono', 'cone', 'cone crusher', 'mp1000', 'nordberg', 'hp800',
      'secundario', 'terciario', 'secondary', 'tertiary',
    ],
  },
  // Screens
  {
    canonical: 'harnero',
    synonyms: [
      'zaranda', 'criba', 'screen', 'vibrating screen', 'peneira',
      'harnero vibratorio', 'clasificador',
    ],
  },
  // Conveyors
  {
    canonical: 'correa',
    synonyms: [
      'cinta', 'conveyor', 'belt', 'correia', 'transportadora',
      'cinta transportadora', 'correa transportadora', 'banda',
    ],
  },
  {
    canonical: 'alimentador',
    synonyms: [
      'apron feeder', 'apron', 'feeder', 'alimentador de placas',
      'vibroalimentador',
    ],
  },
  // Components
  {
    canonical: 'manto',
    synonyms: [
      'mantle', 'revestimiento', 'liner', 'forro', 'manto de trituración',
    ],
  },
  {
    canonical: 'cóncavo',
    synonyms: [
      'concave', 'concavo', 'cóncavos', 'concavos',
    ],
  },
  {
    canonical: 'excéntrica',
    synonyms: [
      'excéntrico', 'eccentric', 'excentrica', 'excentrico', 'buje excéntrico',
    ],
  },
  {
    canonical: 'araña',
    synonyms: [
      'spider', 'aranha', 'spider bush', 'buje araña',
    ],
  },
  {
    canonical: 'contraeje',
    synonyms: [
      'countershaft', 'counter shaft', 'contra-eje', 'eje secundario',
    ],
  },
  {
    canonical: 'sello',
    synonyms: [
      'seal', 'laberinto', 'dust seal', 'sello de polvo', 'sello laberinto',
      'retén', 'reten',
    ],
  },
  // Lubrication
  {
    canonical: 'aceite',
    synonyms: [
      'oil', 'óleo', 'lubricante', 'lubricant', 'lubrificante',
    ],
  },
  {
    canonical: 'grasa',
    synonyms: [
      'grease', 'graxa', 'lubricante', 'engrase',
    ],
  },
  // Predictive / condition
  {
    canonical: 'vibración',
    synonyms: [
      'vibration', 'vibra', 'vibrações', 'vibração', 'rms',
    ],
  },
  {
    canonical: 'temperatura',
    synonyms: [
      'temperature', 'temp', 'caliente', 'hot', 'sobrecalentamiento',
      'overheating', 'superaquecimento',
    ],
  },
  {
    canonical: 'presión',
    synonyms: [
      'pressure', 'pressão', 'baja presión', 'low pressure',
    ],
  },
  // General mining equipment
  {
    canonical: 'molino',
    synonyms: [
      'mill', 'moinho', 'sag', 'molino sag', 'bolas', 'ball mill',
    ],
  },
  {
    canonical: 'bomba',
    synonyms: [
      'pump', 'bomba centrífuga', 'bomba de pulpa', 'slurry pump',
    ],
  },
  {
    canonical: 'motor',
    synonyms: [
      'motor eléctrico', 'electric motor', 'motor principal', 'main motor',
    ],
  },
  {
    canonical: 'hidráulico',
    synonyms: [
      'hydraulic', 'hidraulico', 'sistema hidráulico', 'hydraulic system',
      'trampa', 'tramp release',
    ],
  },
]

/**
 * Build a flat lookup map: synonym → canonical.
 * Includes the canonical itself as a key for easy lookups.
 */
export function buildSynonymMap(): Map<string, string> {
  const map = new Map<string, string>()
  for (const entry of miningSynonyms) {
    map.set(entry.canonical.toLowerCase(), entry.canonical)
    for (const syn of entry.synonyms) {
      map.set(syn.toLowerCase(), entry.canonical)
    }
  }
  return map
}

/**
 * Normalize user text by replacing known synonyms with their canonical form.
 * This runs BEFORE intent matching and equipment lookup to improve recall.
 */
export function normalizeMiningSynonyms(text: string): string {
  const map = buildSynonymMap()
  let normalized = text.toLowerCase()

  // Sort entries by length descending so longer phrases match first
  const entries = [...map.entries()].sort((a, b) => b[0].length - a[0].length)

  for (const [synonym, canonical] of entries) {
    if (normalized.includes(synonym) && synonym !== canonical.toLowerCase()) {
      normalized = normalized.replace(synonym, canonical)
    }
  }

  return normalized
}

export default miningSynonyms
