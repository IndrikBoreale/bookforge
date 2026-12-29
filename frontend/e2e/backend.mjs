// Starts the backends for the end-to-end tests, one per port: each with a fresh temporary data
// folder seeded with the demo project (backend/scripts/seed_demo.py) and the offline fake of
// Claude. Never touches data/.
// With --live (the opt-in live suite, e2e-live/): no seed and no fake; the backend calls the real
// Claude with ANTHROPIC_API_KEY from the environment or the repository's .env.
// Usage (Playwright's webServer runs it): node e2e/backend.mjs <port>... [--live]
import { spawn, spawnSync } from 'node:child_process'
import { mkdtempSync, rmSync } from 'node:fs'
import { createServer } from 'node:net'
import { tmpdir } from 'node:os'
import { join, resolve } from 'node:path'

// Refused at once: a closed port of 127.0.0.1 takes Windows two seconds, for every single check.
const NOWHERE = 'http://0.0.0.0:9'
// Seconds an idle connection stays open, longer than a run: the proxy uses them again (vite.config.ts).
const KEEP_ALIVE = '3600'
const live = process.argv.includes('--live')
const ports = process.argv.slice(2).filter((arg) => arg !== '--live')
const backend = resolve(import.meta.dirname, '..', '..', 'backend')
// The run's folder is removed by the process that runs the tests, see runFolder.ts.
const folder = process.env.BOOKFORGE_E2E_RUN ?? tmpdir()
const instances = ports.map((port) => ({ port, data: mkdtempSync(join(folder, 'bookforge-e2e-')) }))
const children = new Set()

/** Runs `uv run <args>` on the data folder; resolves with the exit code. */
function run(data, ...args) {
  const child = spawn('uv', ['run', ...args], {
    cwd: backend,
    env: {
      ...process.env,
      BOOKFORGE_DATA: data,
      BOOKFORGE_FAKE_LLM: live ? 'false' : 'true',
      // No real Claude (unless live), sync, spell check or style model in the tests.
      // Empty wins over a key in .env; the address keeps even a call past the fake on this computer.
      ...(live ? {} : { ANTHROPIC_API_KEY: '', ANTHROPIC_BASE_URL: NOWHERE }),
      BOOKFORGE_SYNC_REPO: '',
      LANGUAGETOOL_URL: NOWHERE,
      STYLE_MODEL_URL: NOWHERE,
    },
    stdio: 'inherit',
    shell: process.platform === 'win32',
  })
  children.add(child)
  return new Promise((done) => {
    child.on('error', () => done(1))
    child.on('exit', (code) => (children.delete(child), done(code ?? 1)))
  })
}

/** Ends everything: without one of the servers the tests cannot go on. */
function quit(code) {
  for (const child of children) {
    // On Windows kill() ends only the shell, and the server behind it would go on
    if (process.platform === 'win32') spawnSync('taskkill', ['/PID', String(child.pid), '/T', '/F'])
    else child.kill()
  }
  for (const { data } of instances) rmSync(data, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
  process.exit(code)
}
for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => quit(0))

/** Playwright checks only the first port. On the others the tests would use a foreign server. */
async function requireFree(port) {
  const probe = createServer()
  await new Promise((done, failed) => probe.once('error', failed).listen(Number(port), '127.0.0.1', done))
  await new Promise((done) => probe.close(done))
}
try {
  for (const port of ports) await requireFree(port)
} catch (error) {
  console.error(`The end-to-end tests need the ports ${ports.join(' and ')}: ${error.message}`)
  quit(1)
}

for (const { port, data } of instances) {
  void (async () => {
    const seeded = live ? 0 : await run(data, 'python', 'scripts/seed_demo.py', data)
    quit(seeded || (await run(data, 'uvicorn', 'app.main:app', '--port', port, '--timeout-keep-alive', KEEP_ALIVE)))
  })()
}
