import * as Sentry from '@sentry/vue'
import { createPinia } from 'pinia'
import { Dialog, Loading, Notify, Quasar } from 'quasar'
import { createApp } from 'vue'

import '@quasar/extras/material-icons/material-icons.css'
import 'quasar/src/css/index.sass'
import './styles/global.css'

import App from './App.vue'
import i18n from './i18n'
import router from './router'

const app = createApp(App)

// Sentry error tracking — only active when VITE_SENTRY_DSN is set
const sentryDsn = import.meta.env.VITE_SENTRY_DSN as string | undefined
if (sentryDsn) {
  Sentry.init({
    app,
    dsn: sentryDsn,
    integrations: [Sentry.browserTracingIntegration({ router })],
    tracesSampleRate: 0.1,
    replaysSessionSampleRate: 0,
    replaysOnErrorSampleRate: 0.5,
    environment: import.meta.env.MODE,
  })
}

app.use(createPinia())
app.use(router)
app.use(i18n)
app.use(Quasar, {
  plugins: { Notify, Dialog, Loading },
  config: {
    brand: {
      primary: '#1565C0',
      secondary: '#2E7D32',
      accent: '#F57F17',
      dark: '#263238',
      positive: '#2E7D32',
      negative: '#C62828',
      info: '#1565C0',
      warning: '#F57F17',
    },
  },
})

// Wait for the initial route to resolve before mounting. Otherwise on hard
// reload of /login the layout picker sees an empty route and flashes the
// MainLayout for a frame before the router settles to AuthLayout.
router.isReady().then(() => {
  app.mount('#app')
})
