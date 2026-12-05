// Starts the backend for the end-to-end tests: a fresh temporary data folder seeded with the
// demo project (backend/scripts/seed_demo.py) and the offline fake of Claude. Never touches data/.
// With --live (the opt-in live suite, e2e-live/): no seed and no fake; the backend calls the real
// Claude with ANTHROPIC_API_KEY from the environment or the repository's .env.
// Usage (Playwright's webServer runs it): node e2e/backend.mjs <port> [--live]
import { spawn, spawnSync } from 'node:child_process'
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'

const port = process.argv[2] ?? '8100'
const live = process.argv.includes('--live')
const backend = resolve(import.meta.dirname, '..', '..', 'backend')
const data = mkdtempSync(join(tmpdir(), 'bookforge-e2e-'))
const env = {
  ...process.env,
  BOOKFORGE_DATA: data,
  BOOKFORGE_FAKE_LLM: live ? 'false' : 'true',
  // No real Claude (unless live), sync, spell check or style model in the tests.
  ...(live ? {} : { ANTHROPIC_API_KEY: '' }),
  BOOKFORGE_SYNC_REPO: '',
  LANGUAGETOOL_URL: 'http://127.0.0.1:9',
  STYLE_MODEL_URL: 'http://127.0.0.1:9',
}

const seed = live
  ? { status: 0 }
  : spawnSync('uv', ['run', 'python', 'scripts/seed_demo.py', data], {
      cwd: backend,
      env,
      stdio: 'inherit',
      shell: process.platform === 'win32',
    })
if (seed.status !== 0) {
  rmSync(data, { recursive: true, force: true })
  process.exit(seed.status ?? 1)
}

const server = spawn('uv', ['run', 'uvicorn', 'app.main:app', '--port', port], {
  cwd: backend,
  env,
  stdio: 'inherit',
  shell: process.platform === 'win32',
})
const cleanUp = () => {
  server.kill()
  rmSync(data, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
}
for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => (cleanUp(), process.exit(0)))
server.on('exit', (code) => {
  rmSync(data, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
  process.exit(code ?? 0)
})
