import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'

// Texts are split per feature (i18n/<lang>/<feature>.json). The files of a language are merged
// recursively into one resource, so a section may span several files: a feature file can add
// its own `errors.<feature>.*` texts next to its UI section, and every `t('section.key')` works
// unchanged. `npm run check:i18n` makes sure no key is defined twice and de and en match.
type Messages = Record<string, unknown>
const isObject = (value: unknown): value is Messages =>
  typeof value === 'object' && value !== null && !Array.isArray(value)
function deepMerge(target: Messages, source: Messages): Messages {
  for (const [key, value] of Object.entries(source)) {
    // Keys that could reach Object.prototype are never copied (guards against prototype
    // pollution). Written as direct comparisons so CodeQL recognises the guard.
    if (key === '__proto__' || key === 'constructor' || key === 'prototype') continue
    const existing = target[key]
    target[key] = isObject(existing) && isObject(value) ? deepMerge(existing, value) : value
  }
  return target
}
const merge = (files: Record<string, Messages>): Messages =>
  Object.values(files).reduce<Messages>((acc, file) => deepMerge(acc, structuredClone(file)), {})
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
