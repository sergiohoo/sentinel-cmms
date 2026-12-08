import { createI18n } from 'vue-i18n'

import en from './en.json'
import es from './es.json'
import pt from './pt.json'

const savedLocale = localStorage.getItem('locale') || 'es'

const i18n = createI18n({
  legacy: false,
  locale: savedLocale,
  fallbackLocale: 'es',
  messages: { es, en, pt },
})

export default i18n
