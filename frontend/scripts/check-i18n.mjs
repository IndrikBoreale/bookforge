// Fails if the de and en translation files differ in their files or key sets,
// or if two feature files of one language define the same top-level section.
// Usage: node scripts/check-i18n.mjs  (run by `npm run lint`)
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'

const ROOT = join(import.meta.dirname, '..', 'src', 'i18n')
const LANGUAGES = ['de', 'en']
const errors = []

function flatten(value, prefix, out) {
  if (value && typeof value === 'object' && !Array.isArray(value)) {
    for (const [key, child] of Object.entries(value)) flatten(child, prefix ? `${prefix}.${key}` : key, out)
  } else {
    out.add(prefix)
  }
  return out
}

const keys = {}
const files = {}
for (const lang of LANGUAGES) {
  const dir = join(ROOT, lang)
  files[lang] = readdirSync(dir).filter((f) => f.endsWith('.json')).sort()
  const owner = {}
  for (const file of files[lang]) {
    const data = JSON.parse(readFileSync(join(dir, file), 'utf8'))
    for (const section of Object.keys(data)) {
      if (owner[section]) errors.push(`${lang}: section "${section}" in both ${owner[section]} and ${file}`)
      owner[section] = file
    }
    keys[`${lang}/${file}`] = flatten(data, '', new Set())
  }
}

const [base, ...others] = LANGUAGES
for (const lang of others) {
  for (const file of new Set([...files[base], ...files[lang]])) {
    const a = keys[`${base}/${file}`]
    const b = keys[`${lang}/${file}`]
    if (!a || !b) {
      errors.push(`${file}: only in ${a ? base : lang}/`)
      continue
    }
    for (const k of a) if (!b.has(k)) errors.push(`${lang}/${file}: missing "${k}"`)
    for (const k of b) if (!a.has(k)) errors.push(`${base}/${file}: missing "${k}"`)
  }
}

if (errors.length) {
  console.error(`i18n key check failed:\n  ${errors.join('\n  ')}`)
  process.exit(1)
}
console.log(`i18n key check passed (${Object.keys(keys).length} files).`)
