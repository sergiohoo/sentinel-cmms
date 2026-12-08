/**
 * Configuración global del script de demo.
 * Las variables se pueden sobrescribir con env vars para cambiar el target.
 */
export const config = {
  baseUrl: process.env.SENTINEL_URL || 'http://localhost:5173',

  // URL del backend Django para llamadas API directas (preflight, lookups
  // de IDs vía page.request, etc.). NO se enruta por Vite, así que no
  // puede usar config.baseUrl. Default = puerto canónico de runserver.
  apiBaseUrl: process.env.API_BASE_URL || 'http://127.0.0.1:8000',

  admin: {
    username: process.env.SENTINEL_ADMIN_USER || 'admin',
    password: process.env.SENTINEL_ADMIN_PASSWORD || process.env.DEMO_PASSWORD || 'DemoLocal2026!',
  },

  // Superintendente creado por el wizard de MAD (distinto a los usuarios
  // que el seed `seed_chancado_demo` siembra en MDN).
  superintendent: {
    username: 'marcos.vidal',
    password: (process.env.DEMO_PASSWORD ?? 'DemoLocal2026!'),
  },

  // Canal del navegador:
  //   'msedge'   → usa tu Microsoft Edge instalado (mismo render que ves a diario)
  //   'chrome'   → usa tu Google Chrome instalado
  //   undefined  → usa el Chromium que descarga Playwright
  // Override: BROWSER_CHANNEL=chrome|msedge|chromium
  browserChannel:
    (process.env.BROWSER_CHANNEL as 'msedge' | 'chrome' | 'chromium' | undefined) ||
    'msedge',

  // viewport: null → la página usa el tamaño real de la ventana del navegador
  // (combinado con --start-maximized, así evitamos que la UI quede "cortada"
  // en pantallas de laptop más chicas que 1920×1080).
  // Si necesitas un tamaño fijo, setea VIEWPORT_WIDTH y VIEWPORT_HEIGHT.
  viewport:
    process.env.VIEWPORT_WIDTH && process.env.VIEWPORT_HEIGHT
      ? {
          width: Number(process.env.VIEWPORT_WIDTH),
          height: Number(process.env.VIEWPORT_HEIGHT),
        }
      : null,

  video: {
    dir: './videos',
    size: { width: 1920, height: 1080 },
  },

  screenshotsDir: './screenshots',

  timing: {
    typingBaseMs: 65,
    typingJitterMs: 55,
    // Perfil rápido para videos de onboarding (humanType opts.fast = true):
    // natural pero sin arrastrar el video a 45+ min. ~85 wpm aprox.
    typingBaseFastMs: 30,
    typingJitterFastMs: 25,
    typoRate: 1 / 35,
    pauseShort: [500, 1500] as [number, number],
    pauseMedium: [1500, 3000] as [number, number],
    pauseLong: [3000, 6000] as [number, number],
    mouseMoveSteps: 25,
    clickDelay: [100, 300] as [number, number],
  },

  locale: 'es-CL',
  headless: process.env.HEADLESS === '1',
  slowMo: Number(process.env.SLOWMO || 50),
} as const
