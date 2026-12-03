// Fails if the de and en translation files differ in their file names or merged key sets,
// or if two feature files of one language define the same key, or if a backend error code
// raised via backend/app/errors.py (`AppError`, `not_found`, `conflict`, `bad_request` with a literal
// code) has no `errors.<code>` text in en/ (plural forms such as `<code>_one` count).
// The files of a language are merged recursively like in src/i18n/index.ts, so a section such as
// `errors` may span several files, as long as every leaf key is defined in exactly one of them.
// Usage: node scripts/check-i18n.mjs  (run by `npm run lint`)
import { readdirSync, readFileSync } from 'node:fs'
import { join, relative } from 'node:path'

const ROOT = join(import.meta.dirname, '..', 'src', 'i18n')
const REPO = join(import.meta.dirname, '..', '..')
const BACKEND = join(REPO, 'backend', 'app')
const LANGUAGES = ['de', 'en']
const errors = []

const isObject = (value) => value !== null && typeof value === 'object' && !Array.isArray(value)

// Collects every leaf key of `value` into `leaves` (key -> file) and every section into
// `sections` (key -> file). A leaf defined twice, or a key that is a text in one file and a
// section in another, is reported.
function collect(value, prefix, file, leaves, sections, lang) {
  if (isObject(value)) {
    if (prefix && leaves.has(prefix)) errors.push(`${lang}: "${prefix}" is a text in ${leaves.get(prefix)} and a section in ${file}`)
    if (prefix && !sections.has(prefix)) sections.set(prefix, file)
    for (const [key, child] of Object.entries(value)) collect(child, prefix ? `${prefix}.${key}` : key, file, leaves, sections, lang)
    return
  }
  if (leaves.has(prefix)) errors.push(`${lang}: "${prefix}" defined in both ${leaves.get(prefix)} and ${file}`)
  else if (sections.has(prefix)) errors.push(`${lang}: "${prefix}" is a text in ${file} and a section in ${sections.get(prefix)}`)
  leaves.set(prefix, file)
}

const keys = {}
const files = {}
for (const lang of LANGUAGES) {
  const dir = join(ROOT, lang)
  files[lang] = readdirSync(dir).filter((f) => f.endsWith('.json')).sort()
  keys[lang] = new Map()
  const sections = new Map()
  for (const file of files[lang]) {
    collect(JSON.parse(readFileSync(join(dir, file), 'utf8')), '', file, keys[lang], sections, lang)
  }
}

const [base, ...others] = LANGUAGES
for (const lang of others) {
  for (const file of files[base]) if (!files[lang].includes(file)) errors.push(`${file}: only in ${base}/`)
  for (const file of files[lang]) if (!files[base].includes(file)) errors.push(`${file}: only in ${lang}/`)
  for (const [k, file] of keys[base]) if (!keys[lang].has(k)) errors.push(`${lang}: missing "${k}" (${base}/${file})`)
  for (const [k, file] of keys[lang]) if (!keys[base].has(k)) errors.push(`${base}: missing "${k}" (${lang}/${file})`)
  for (const [k, file] of keys[base]) {
    const other = keys[lang].get(k)
    if (other && other !== file) errors.push(`"${k}" is in ${base}/${file} but ${lang}/${other}`)
  }
}

// Every error code the backend raises needs an English text (useErrorText looks up `errors.<code>`).
const RAISE = /\b(?:not_found|conflict|bad_request|AppError)\(\s*(?:\d+\s*,\s*)?["']([\w.]+)["']/g
const PLURALS = ['', '_zero', '_one', '_two', '_few', '_many', '_other']
let codeCount = 0
const seen = new Set()
for (const file of readdirSync(BACKEND, { recursive: true })) {
  if (!file.endsWith('.py')) continue
  const path = join(BACKEND, file)
  for (const [, code] of readFileSync(path, 'utf8').matchAll(RAISE)) {
    if (seen.has(code)) continue
    seen.add(code)
    codeCount++
    if (!PLURALS.some((suffix) => keys.en.has(`errors.${code}${suffix}`))) {
      const where = relative(REPO, path).replaceAll('\\', '/')
      errors.push(`en: missing "errors.${code}" for the backend error raised in ${where}`)
    }
  }
}

if (errors.length) {
  console.error(`i18n key check failed:\n  ${errors.join('\n  ')}`)
  process.exit(1)
}
const fileCount = Object.values(files).reduce((n, list) => n + list.length, 0)
console.log(`i18n key check passed (${fileCount} files, ${keys[base].size} keys per language, ${codeCount} backend error codes).`)
