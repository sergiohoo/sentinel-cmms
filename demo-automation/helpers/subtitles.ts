/**
 * Subtítulos overlay para videos demostrativos.
 *
 * Inyecta un `<div id="demo-subtitle">` fixed-positioned en el fondo de
 * la página via `page.evaluate()`. Playwright graba todo lo que
 * renderiza el navegador, así que los subtítulos quedan **quemados** en
 * el `.webm` sin necesidad de postproducción (ffmpeg, etc.).
 *
 * Uso típico:
 *   await showSubtitle(page, '1/6 · El administrador crea la empresa')
 *   // ... hace cosas ...
 *   await showSubtitle(page, 'Ahora agrega la división Faena Norte')
 *   // ...
 *   await hideSubtitle(page)
 *
 * La navegación SPA (`router.push`) preserva el `<div>`. Un hard-reload
 * (`page.goto()`) lo pierde — el helper re-inyecta automáticamente en
 * cada llamada.
 */
import type { Page } from 'playwright'

const OVERLAY_ID = 'demo-subtitle'

const OVERLAY_CSS = `
position: fixed;
bottom: 28px;
left: 50%;
transform: translateX(-50%);
z-index: 2147483647;
background: rgba(0, 0, 0, 0.82);
color: #ffffff;
padding: 12px 26px;
border-radius: 8px;
font: 500 18px/1.35 system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
max-width: 80vw;
text-align: center;
pointer-events: none;
box-shadow: 0 4px 16px rgba(0, 0, 0, 0.45);
letter-spacing: 0.01em;
`
  .replace(/\s+/g, ' ')
  .trim()

export async function showSubtitle(page: Page, text: string): Promise<void> {
  await page
    .evaluate(
      ({ id, css, content }) => {
        let el = document.getElementById(id) as HTMLDivElement | null
        if (!el) {
          el = document.createElement('div')
          el.id = id
          el.setAttribute('style', css)
          document.body.appendChild(el)
        } else {
          // Aseguramos que el estilo siga bien si algo externo lo tocó.
          el.setAttribute('style', css)
        }
        el.textContent = content
      },
      { id: OVERLAY_ID, css: OVERLAY_CSS, content: text },
    )
    .catch(() => {
      // Si la página aún no tiene document (navegación en curso), el
      // siguiente showSubtitle lo re-intenta.
    })
}

export async function hideSubtitle(page: Page): Promise<void> {
  await page
    .evaluate(id => {
      document.getElementById(id)?.remove()
    }, OVERLAY_ID)
    .catch(() => {})
}

/**
 * Muestra el subtítulo + espera N ms (útil al arranque de una fase para
 * que el espectador alcance a leer antes de que empiece la acción).
 */
export async function subtitleBeat(
  page: Page,
  text: string,
  dwellMs = 2000,
): Promise<void> {
  await showSubtitle(page, text)
  await new Promise(resolve => setTimeout(resolve, dwellMs))
}
