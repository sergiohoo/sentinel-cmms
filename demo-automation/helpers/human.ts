import type { Locator, Page } from 'playwright'

import { config } from '../config'

// ─────────────────────────────────────────────────────────────────────────────
// Utilidades de aleatoriedad / timing
// ─────────────────────────────────────────────────────────────────────────────

export function randBetween(min: number, max: number): number {
  return Math.floor(Math.random() * (max - min + 1)) + min
}

export function randRange(range: [number, number]): number {
  return randBetween(range[0], range[1])
}

export async function sleep(ms: number): Promise<void> {
  return new Promise(resolve => setTimeout(resolve, ms))
}

// ─────────────────────────────────────────────────────────────────────────────
// humanPause — simula tiempo de lectura / decisión
// ─────────────────────────────────────────────────────────────────────────────

export type PauseType = 'short' | 'medium' | 'long'

export async function humanPause(type: PauseType = 'short'): Promise<void> {
  const range =
    type === 'long'
      ? config.timing.pauseLong
      : type === 'medium'
        ? config.timing.pauseMedium
        : config.timing.pauseShort
  await sleep(randRange(range))
}

// ─────────────────────────────────────────────────────────────────────────────
// humanType — escribe un texto carácter por carácter con ritmo variable,
// pausas tras puntuación, y un typo ocasional que se corrige.
// ─────────────────────────────────────────────────────────────────────────────

const NEIGHBORS: Record<string, string> = {
  a: 's', s: 'd', d: 'f', f: 'g', g: 'h', h: 'j', j: 'k', k: 'l',
  l: 'ñ', q: 'w', w: 'e', e: 'r', r: 't', t: 'y', y: 'u', u: 'i',
  i: 'o', o: 'p', z: 'x', x: 'c', c: 'v', v: 'b', b: 'n', n: 'm',
  ' ': ' ',
}

export async function humanType(
  locator: Locator,
  text: string,
  opts: { skipTypos?: boolean; fast?: boolean } = {},
): Promise<void> {
  await locator.click()
  await sleep(randBetween(80, 180))

  const baseMs = opts.fast ? config.timing.typingBaseFastMs : config.timing.typingBaseMs
  const jitterMs = opts.fast ? config.timing.typingJitterFastMs : config.timing.typingJitterMs
  // El perfil 'fast' implica skipTypos por default: los videos de
  // onboarding deben verse naturales pero sin errores.
  const skipTypos = opts.skipTypos ?? opts.fast ?? false

  for (let i = 0; i < text.length; i++) {
    const ch = text[i]!

    // Typo ocasional — sólo en caracteres alfabéticos
    if (
      !skipTypos &&
      /[a-záéíóúñ ]/i.test(ch) &&
      Math.random() < config.timing.typoRate
    ) {
      const wrong = NEIGHBORS[ch.toLowerCase()] || ch
      await locator.page().keyboard.type(wrong)
      await sleep(randBetween(150, 350))
      await locator.page().keyboard.press('Backspace')
      await sleep(randBetween(80, 200))
    }

    await locator.page().keyboard.type(ch)

    let delay = baseMs + randBetween(0, jitterMs)
    if (/[.,;:!?]/.test(ch)) delay += randBetween(opts.fast ? 80 : 200, opts.fast ? 180 : 400)
    if (ch === ' ' && Math.random() < 0.25) delay += randBetween(40, 100)

    await sleep(delay)
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// humanClick — click con micro-pausa previa (tiempo de visualización)
// ─────────────────────────────────────────────────────────────────────────────

export async function humanClick(locator: Locator): Promise<void> {
  await locator.scrollIntoViewIfNeeded()
  await sleep(randRange(config.timing.clickDelay))
  await locator.hover()
  await sleep(randBetween(80, 180))
  await locator.click()
}

// ─────────────────────────────────────────────────────────────────────────────
// humanSelectOption — lidia con Quasar q-select (no es <select> nativo):
//   1. Click en el campo (abre popup .q-menu teletransportado al <body>)
//   2. Espera al popup VISIBLE (no a uno cerrado que haya quedado en el DOM)
//   3. Busca la opción por texto visible y click
//
// Opts:
//   scope: limita la búsqueda del FIELD a un Locator (p.ej. dentro de un
//          q-dialog). El menu del q-select sigue buscándose a nivel page
//          porque Quasar lo teletransporta fuera del dialog.
//   typeToSearch: si el q-select usa `use-input`, escribe para filtrar.
// ─────────────────────────────────────────────────────────────────────────────

export async function humanSelectOption(
  page: Page,
  fieldLabel: string,
  optionText: string,
  opts: { scope?: Locator; typeToSearch?: string } = {},
): Promise<void> {
  const root = opts.scope ?? page
  const field = root.getByLabel(fieldLabel, { exact: false }).first()
  await humanClick(field)

  if (opts.typeToSearch) {
    await sleep(randBetween(150, 300))
    await page.keyboard.type(opts.typeToSearch, { delay: 40 })
  }

  // Filtramos a menus VISIBLES (Quasar deja los cerrados en el DOM con
  // display:none). Así evitamos matchear un q-menu residual de otro select.
  const menu = page.locator('.q-menu:visible').filter({ hasText: optionText }).first()
  await menu.waitFor({ state: 'visible', timeout: 5000 })
  await humanPause('short')
  // Target el `.q-item` wrapper directamente — el hijo `.q-item__label` tiene
  // `pointer-events: none` por default en Quasar, lo que hace que click
  // normal falle (especialmente con devtools abiertas y viewport reducido).
  // Fallback: buscar por texto. Fallback final: `force: true` para saltar
  // el check de estabilidad visual de Playwright.
  const qItemByText = menu
    .locator('.q-item')
    .filter({ hasText: optionText })
    .first()
  const option = (await qItemByText.count().catch(() => 0))
    ? qItemByText
    : menu.getByText(optionText, { exact: false }).first()
  try {
    await option.scrollIntoViewIfNeeded({ timeout: 1000 }).catch(() => {})
    await option.click({ timeout: 5000 })
  } catch {
    // Click "forzado": salta los checks de visibilidad/estabilidad. Útil
    // cuando el menu queda off-screen (devtools abiertas, viewport chico).
    await option.click({ force: true }).catch(async () => {
      // Último recurso: flecha+Enter en el teclado para seleccionar la
      // primera opción matcheante del menu abierto.
      await page.keyboard.press('ArrowDown')
      await page.keyboard.press('Enter')
    })
  }
  // Esperar a que el menú se cierre antes de devolver el control
  await menu.waitFor({ state: 'hidden', timeout: 3000 }).catch(() => {})
  await sleep(randBetween(200, 500))
}

// ─────────────────────────────────────────────────────────────────────────────
// fillLabeled — rellena un q-input por label visible con timing humano.
// `scope` permite limitar la búsqueda a un contenedor (p.ej. dentro de un
// q-dialog) y así evitar matchear labels repetidos en la página de fondo.
// ─────────────────────────────────────────────────────────────────────────────

export async function fillLabeled(
  page: Page,
  label: string,
  value: string,
  opts: { clearFirst?: boolean; scope?: Locator; fast?: boolean; direct?: boolean; masked?: boolean } = {},
): Promise<void> {
  const root = opts.scope ?? page
  const field = root.getByLabel(label, { exact: false }).first()
  // Esperar a que el input sea visible antes de scroll. Útil cuando la
  // página tiene un loader/skeleton cubriendo el form mientras carga datos
  // remotos (ej. /maintenance/plans/new al cargar lista de equipos).
  // Sin este waitFor, scrollIntoViewIfNeeded reintentaba 60+ veces y
  // timeouteaba a los 30s con "element is not visible".
  await field.waitFor({ state: 'visible', timeout: 10000 })
  await field.scrollIntoViewIfNeeded()
  // `direct` usa el fill() nativo de Playwright — necesario para algunos
  // inputs con validación cliente. No siempre funciona con `mask="time"`
  // de Quasar (el mask intercepta y descarta).
  if (opts.direct) {
    await field.fill(value)
    return
  }
  // `masked` — para q-input con mask="time" o similar. Triple-click selecciona
  // todo el contenido incluido el mask placeholder, y keyboard.type reemplaza.
  if (opts.masked) {
    await field.click({ clickCount: 3 })
    await sleep(100)
    await page.keyboard.type(value, { delay: 20 })
    return
  }
  if (opts.clearFirst) {
    await field.click()
    await page.keyboard.press('Control+A')
    await page.keyboard.press('Delete')
  }
  await humanType(field, value, { fast: opts.fast })
}

/**
 * Espera a que cualquier q-dialog abierto se cierre por completo (no sólo
 * el dialog sino también el backdrop, que Quasar deja ~500ms después del
 * hide por la animación). Sin esto, un click inmediato sobre la página
 * de fondo rebota contra el backdrop.
 *
 * Además neutraliza backdrops "fantasma": nodos que Quasar deja en el DOM
 * de un dialog ya cerrado, identificados por:
 *   - `aria-hidden="true"` en el backdrop o el wrapper q-dialog padre
 *   - opacity:0 / display:none / visibility:hidden (animación post-hide)
 * Les seteamos pointer-events:none en vez de removerlos para no confundir
 * a Vue. Ver LOG-DEBUG 2026-04-22 "q-dialog__backdrop intercepts pointer events".
 */
export async function waitDialogClosed(page: Page, timeoutMs = 5000): Promise<void> {
  try {
    await page.waitForFunction(
      () => {
        const els = Array.from(document.querySelectorAll('.q-dialog__backdrop')) as HTMLElement[]
        if (!els.length) return true
        return els.every(el => {
          if (el.getAttribute('aria-hidden') === 'true') return true
          const dialog = el.closest('.q-dialog') as HTMLElement | null
          if (dialog?.getAttribute('aria-hidden') === 'true') return true
          const s = window.getComputedStyle(el)
          return s.opacity === '0' || s.display === 'none' || s.visibility === 'hidden'
        })
      },
      { timeout: timeoutMs },
    )
  } catch {
    // Si algún backdrop sigue activo después del timeout, caemos al neutralizador.
  }
  await neutralizeStaleBackdrops(page)
  await sleep(250)
}

/**
 * Neutraliza pointer events en backdrops "fantasma": dialogs ya cerrados
 * (aria-hidden) cuyos backdrops siguen interceptando clicks. Idempotente
 * y barato; puedes llamarlo antes de cualquier click "frágil" después de
 * navegar entre páginas.
 */
export async function neutralizeStaleBackdrops(page: Page): Promise<void> {
  await page
    .evaluate(() => {
      document.querySelectorAll('.q-dialog__backdrop').forEach(el => {
        const node = el as HTMLElement
        const ariaHidden = node.getAttribute('aria-hidden') === 'true'
        const dialog = node.closest('.q-dialog') as HTMLElement | null
        const dialogHidden = dialog?.getAttribute('aria-hidden') === 'true'
        const s = window.getComputedStyle(node)
        const cssHidden = s.opacity === '0' || s.display === 'none' || s.visibility === 'hidden'
        if (ariaHidden || dialogHidden || cssHidden) {
          node.style.pointerEvents = 'none'
        }
      })
    })
    .catch(() => {})
}

/**
 * Versión nuclear: neutraliza TODOS los backdrops de q-dialog en el DOM,
 * sin importar su estado. Solo usar antes de un click crítico cuando
 * sabemos que no hay un dialog "real" abierto que necesite el backdrop.
 * Útil después de un page.goto() entre rutas que arrastra portales.
 */
export async function forceClearAllBackdrops(page: Page): Promise<void> {
  await page
    .evaluate(() => {
      document.querySelectorAll('.q-dialog__backdrop').forEach(el => {
        ;(el as HTMLElement).style.pointerEvents = 'none'
      })
    })
    .catch(() => {})
}

/**
 * Llena un input enmascarado (p.ej. `<q-input mask="time">`) de forma robusta.
 *
 * Por qué hace falta un helper dedicado:
 *   - `locator.fill()` nativo de Playwright setea `.value` y dispara `input`,
 *     pero la directiva de mask de Quasar intercepta y a veces descarta el
 *     valor sin propagar al v-model.
 *   - Triple-click + `keyboard.type(value)` a veces termina escribiendo en
 *     el input del q-popup-proxy (icono de reloj) en lugar del input principal.
 *
 * Estrategia: localizar por `data-testid`, focus → select-all → borrar →
 * `keyboard.type` con delay suficiente para que la directiva procese cada
 * carácter → `Tab` para forzar el blur y commit del v-model.
 *
 * Ver LOG-DEBUG 2026-04-22 "q-time mask ignora fill() y triple-click+type".
 */
export async function fillMaskedTime(
  page: Page,
  testid: string,
  value: string,
  opts: { scope?: Locator } = {},
): Promise<void> {
  const root = opts.scope ?? page
  // Quasar 2 propaga `data-testid` al <input> nativo del q-input, no a un
  // wrapper. El selector `[data-testid="x"] input` (con descendant) no matchea
  // porque el input no tiene un input adentro. Apuntamos directo al elemento.
  const input = root.locator(`[data-testid="${testid}"]`).first()
  await input.waitFor({ state: 'visible', timeout: 5000 })
  await input.scrollIntoViewIfNeeded()
  await input.click()
  await sleep(80)
  await page.keyboard.press('Control+A')
  await page.keyboard.press('Delete')
  await sleep(80)
  await page.keyboard.type(value, { delay: 80 })
  await sleep(120)
  // Blur: saca el foco del input para forzar el commit del v-model en Vue.
  await page.keyboard.press('Tab')
  await sleep(120)
}

// ─────────────────────────────────────────────────────────────────────────────
// clickButton — click en un "botón visual" por su texto.
//
// Quasar q-btn se renderiza como <button> en casos simples, pero si lleva
// prop `to` o `href` se convierte en <a> (router-link). Por eso tenemos que
// aceptar ambos roles. Adicionalmente, algunos componentes se renderizan
// como <div> con role="button" — los cubre el primer locator.
//
// `scope` (opcional): limita la búsqueda a un contenedor. CRÍTICO cuando
// hay un q-dialog abierto: sin scope, podría matchear un botón homónimo
// de la página de fondo ("Guardar" del form detrás del dialog).
// ─────────────────────────────────────────────────────────────────────────────

export async function clickButton(
  page: Page,
  name: string,
  opts: { scope?: Locator; force?: boolean } = {},
): Promise<void> {
  const root = opts.scope ?? page
  const btn = root
    .getByRole('button', { name, exact: false })
    .or(root.getByRole('link', { name, exact: false }))
    .first()
  await btn.waitFor({ state: 'visible', timeout: 10000 })
  if (opts.force) {
    // El FAB del Asistente IA (`.q-btn--fab.ai-fab`) está position:fixed en
    // bottom-right y suele intercepter clicks sobre "Guardar" del card
    // inferior. NO basta con click({force:true}) porque eso clickea EL FAB
    // (mayor z-index) en lugar del botón debajo. Lo ocultamos temporalmente.
    await page
      .evaluate(() => {
        const fab = document.querySelector('.q-btn--fab.ai-fab') as HTMLElement | null
        if (fab) fab.style.display = 'none'
      })
      .catch(() => {})
    await btn.scrollIntoViewIfNeeded().catch(() => {})
    await btn.click({ force: true })
    // Restaurar el FAB para no romper la siguiente acción/captura del demo.
    await page
      .evaluate(() => {
        const fab = document.querySelector('.q-btn--fab.ai-fab') as HTMLElement | null
        if (fab) fab.style.display = ''
      })
      .catch(() => {})
    return
  }
  await humanClick(btn)
}

// ─────────────────────────────────────────────────────────────────────────────
// waitForToast — espera al toast de Quasar (positivo) tras guardar y también
// espera a que DESAPAREZCA antes de devolver el control. Si no lo hiciéramos,
// el toast puede quedarse sobre el próximo botón ("Nuevo equipo", "Siguiente")
// y Playwright bloquea el click porque el overlay intercepta el hit-test.
// ─────────────────────────────────────────────────────────────────────────────

export async function waitForToast(
  page: Page,
  kind: 'positive' | 'negative' | 'any' = 'any',
): Promise<void> {
  const selector =
    kind === 'any'
      ? '.q-notification'
      : `.q-notification--${kind}, .q-notification.bg-${kind === 'positive' ? 'positive' : 'negative'}`
  const toast = page.locator(selector).first()
  try {
    await toast.waitFor({ state: 'visible', timeout: 8000 })
    await sleep(randBetween(500, 1200))
    // Esperamos a que el toast se cierre (timeout por defecto de Quasar ~5s).
    // Si sigue en pantalla, no bloqueamos indefinidamente.
    await toast.waitFor({ state: 'hidden', timeout: 8000 }).catch(() => {})
  } catch {
    // silencio — algunos flujos no emiten toast
  }
}

/**
 * Expande el último `.q-expansion-item` (recién agregado) si no lo está.
 * Quasar agrega los q-expansion-item COLAPSADOS por default — clicks en el
 * botón "Agregar X" no los expanden, y los inputs internos quedan en el DOM
 * pero hidden. Sin este helper, fillLabeled timeoutea con
 * "locator resolved to hidden <input>".
 *
 * Aplicación típica:
 *   await clickButton(page, 'Agregar trigger')
 *   await expandLastExpansionItem(page)
 *   await fillLabeled(page, 'Intervalo', '30', { direct: true })
 */
export async function expandLastExpansionItem(
  page: Page,
  opts: { scope?: Locator } = {},
): Promise<void> {
  const root = opts.scope ?? page
  const item = root.locator('.q-expansion-item').last()
  await item.waitFor({ state: 'visible', timeout: 5000 })
  const isExpanded = await item
    .evaluate(el => el.classList.contains('q-expansion-item--expanded'))
    .catch(() => false)
  if (isExpanded) return
  // El header del q-expansion-item es el primer .q-item interno (es el
  // toggle clickable que dispara la expansión).
  const header = item.locator('.q-item').first()
  await header.click({ timeout: 5000 })
  // Esperar a que la animación de expansión termine y la clase aparezca.
  await item
    .evaluate(el => {
      return new Promise<void>(resolve => {
        const check = () => {
          if (el.classList.contains('q-expansion-item--expanded')) resolve()
          else setTimeout(check, 50)
        }
        check()
      })
    })
    .catch(() => {})
  await sleep(300)
}

/**
 * Variante fail-fast de waitForToast: espera CUALQUIER toast y lanza si es
 * negativo (con el texto del error) o si no aparece ninguno en `timeout`ms.
 * Útil para CRUDs del onboarding donde un guardado fallido debe abortar el
 * flow en vez de seguir con el siguiente registro silenciosamente.
 */
export async function expectToastPositive(
  page: Page,
  opts: { timeout?: number } = {},
): Promise<void> {
  const timeout = opts.timeout ?? 8000
  const toast = page.locator('.q-notification').first()
  try {
    await toast.waitFor({ state: 'visible', timeout })
  } catch {
    throw new Error(`expectToastPositive: ningún toast apareció en ${timeout}ms`)
  }
  const cls = (await toast.getAttribute('class')) ?? ''
  if (cls.includes('bg-negative') || cls.includes('q-notification--negative')) {
    const txt = (await toast.textContent())?.trim() ?? '(sin texto)'
    throw new Error(`expectToastPositive: toast NEGATIVO: ${txt}`)
  }
  // Esperar a que se cierre para no bloquear el siguiente click.
  await toast.waitFor({ state: 'hidden', timeout: 8000 }).catch(() => {})
}

// ─────────────────────────────────────────────────────────────────────────────
// log — pequeño logger con timestamp (útil para troubleshooting del demo)
// ─────────────────────────────────────────────────────────────────────────────

export function log(msg: string): void {
  const ts = new Date().toISOString().slice(11, 19)
  console.log(`[${ts}] ${msg}`)
}
