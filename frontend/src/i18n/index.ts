import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'

// Texts are split per feature (i18n/<lang>/<feature>.json). Each file holds whole top-level
// sections, so merging them gives one flat resource per language and every `t('section.key')`
// works unchanged. `npm run check:i18n` makes sure de and en have the same keys.
type Messages = Record<string, unknown>
const merge = (files: Record<string, Messages>): Messages => Object.assign({}, ...Object.values(files))
const de = merge(import.meta.glob<Messages>('./de/*.json', { eager: true, import: 'default' }))
const en = merge(import.meta.glob<Messages>('./en/*.json', { eager: true, import: 'default' }))

export const SUPPORTED_LANGUAGES = ['de', 'en'] as const
export type UiLanguage = (typeof SUPPORTED_LANGUAGES)[number]

const STORAGE_KEY = 'bookforge.uiLanguage'

function initialLanguage(): UiLanguage {
  try {
    const stored = localStorage.getItem(STORAGE_KEY)
    if (stored === 'de' || stored === 'en') return stored
  } catch {
    // localStorage not available
  }
  return 'de'
}

export function setUiLanguage(lang: UiLanguage) {
  void i18n.changeLanguage(lang)
  try {
    localStorage.setItem(STORAGE_KEY, lang)
  } catch {
    // ignore
  }
}

void i18n.use(initReactI18next).init({
  resources: { de: { translation: de }, en: { translation: en } },
  lng: initialLanguage(),
  fallbackLng: 'de',
  interpolation: { escapeValue: false },
})

export default i18n
