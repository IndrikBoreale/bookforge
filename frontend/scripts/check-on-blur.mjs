// Fails if a component handles `onBlur` itself. A field that is stored when it loses the focus
// needs the app's guard for unsaved input as well, or its text is lost when the author goes back,
// reloads or the save fails (#540, #549): `{...form.field(key)}` of `useSavedOnBlur`
// (src/useSavedOnBlur.ts) brings both.
// Usage: node scripts/check-on-blur.mjs  (run by `npm run lint`)
import { readdirSync, readFileSync } from 'node:fs'
import { join, relative, sep } from 'node:path'

const SRC = join(import.meta.dirname, '..', 'src')
// Files that use the event for something else than storing input, with the reason.
const ALLOWED = new Map([
  ['useSavedOnBlur.ts', 'the hook itself'],
  ['components/ui/InfoTip.tsx', 'closes the tip'],
])

const files = readdirSync(SRC, { recursive: true, withFileTypes: true })
  .filter((entry) => entry.isFile() && /\.tsx?$/.test(entry.name) && entry.name !== 'api.gen.ts')
  .map((entry) => join(entry.parentPath, entry.name))
const errors = []
const used = new Set()
for (const path of files) {
  const file = relative(SRC, path).split(sep).join('/')
  readFileSync(path, 'utf8')
    .split('\n')
    .forEach((line, i) => {
      if (!/\bonBlur(Capture)?\b/.test(line) || /^\s*(\/\/|\/?\*)/.test(line)) return
      used.add(file)
      if (!ALLOWED.has(file)) errors.push(`src/${file}:${i + 1}`)
    })
}
for (const file of ALLOWED.keys()) if (!used.has(file)) errors.push(`src/${file}: no onBlur any more, remove it from ALLOWED`)

if (errors.length) {
  console.error(
    `onBlur check failed:\n  ${errors.join('\n  ')}\n` +
      'Store a field that loses the focus with useSavedOnBlur (template components/ContentNotesCard.tsx).',
  )
  process.exit(1)
}
console.log(`onBlur check passed (${files.length} files).`)
