// Fails if a source file grows over the size limit, so a one-line change never
// costs a full read of a huge file. Files on the allowlist only warn; split them
// in their own mechanical PR and remove them from the list.
// Usage: node scripts/check-size.mjs  (run by `npm run lint`)
import { readdirSync, readFileSync } from 'node:fs'
import { join, relative, sep } from 'node:path'

const LIMIT = 15_000 // bytes with LF line endings, about 400 lines
const REPO = join(import.meta.dirname, '..', '..')
const ROOTS = ['backend/app', 'backend/tests', 'backend/scripts', 'frontend/src', 'frontend/scripts', 'finetune']
const EXTENSIONS = ['.py', '.ts', '.tsx', '.css', '.mjs']
const SKIP_DIRS = new Set(['node_modules', '.venv', '__pycache__', 'dist', '.pytest_cache', '.ruff_cache'])
const SKIP_FILES = new Set(['frontend/src/api.gen.ts'])

// Existing files over the limit. Remove an entry once its file is split.
const ALLOWLIST = new Set([
  'backend/app/backup/archive.py',
  'backend/app/script_review/service.py',
  'backend/tests/test_chapters.py',
  'backend/tests/test_outline.py',
  'backend/tests/test_series.py',
  'frontend/src/components/ChapterView.tsx',
  'frontend/src/styles/base.css',
])

function* walk(dir) {
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    if (entry.isDirectory()) {
      if (!SKIP_DIRS.has(entry.name)) yield* walk(join(dir, entry.name))
    } else if (EXTENSIONS.some((ext) => entry.name.endsWith(ext))) {
      yield join(dir, entry.name)
    }
  }
}

// Count without \r so Windows checkouts measure the same as CI.
function size(path) {
  const data = readFileSync(path)
  let cr = 0
  for (const byte of data) if (byte === 13) cr++
  return data.length - cr
}

const errors = []
const warnings = []
const seen = new Set()
for (const root of ROOTS) {
  for (const path of walk(join(REPO, root))) {
    const file = relative(REPO, path).split(sep).join('/')
    if (SKIP_FILES.has(file)) continue
    seen.add(file)
    const bytes = size(path)
    const kb = (bytes / 1000).toFixed(1)
    if (bytes <= LIMIT) {
      if (ALLOWLIST.has(file)) warnings.push(`${file}: now ${kb} KB, remove it from the allowlist`)
    } else if (ALLOWLIST.has(file)) {
      warnings.push(`${file}: ${kb} KB (allowlisted, split it in its own PR)`)
    } else {
      errors.push(`${file}: ${kb} KB`)
    }
  }
}
for (const file of ALLOWLIST) if (!seen.has(file)) warnings.push(`${file}: not found, remove it from the allowlist`)

if (warnings.length) console.warn(`File size warnings (limit ${LIMIT / 1000} KB):\n  ${warnings.join('\n  ')}`)
if (errors.length) {
  console.error(
    `File size check failed, over ${LIMIT / 1000} KB:\n  ${errors.join('\n  ')}\n` +
      'Split the file along existing seams in its own mechanical PR first (see "Splitting pull requests" in CLAUDE.md).',
  )
  process.exit(1)
}
console.log(`File size check passed (${seen.size} files).`)
