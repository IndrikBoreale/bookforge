import { defineConfig, devices } from '@playwright/test'
import { createRunFolder } from './e2e/runFolder.ts'

// End-to-end tests against the offline fake of Claude (docs/setup.md, "End-to-end tests").
// Ports differ from the normal 8000/5173 so a running BookForge is never touched.
// The variables let a second run work side by side, e.g. in another worktree: a run takes WORKERS
// ports of each kind, so leave that distance.
const API_PORT = Number(process.env.BOOKFORGE_E2E_API_PORT || 8100)
const UI_PORT = Number(process.env.BOOKFORGE_E2E_UI_PORT || 5180)
// Each worker has servers and a seeded data folder of its own, on the next ports up; fixtures.ts
// sends worker n to UI_PORT + n. In CI every part of the suite runs this many workers, too.
const WORKERS = 2
// The app is bundled once instead of being served file by file: every test starts with an empty
// browser cache, and loading some hundred files each time took a quarter of the run. It stays
// React's development build with StrictMode, as authors run it; 25-dev-server.spec.ts covers the
// dev server itself.
const BUNDLE = `node_modules/.e2e-app-${UI_PORT}`
const build = `npx vite build --mode development --logLevel error --outDir ${BUNDLE} --emptyOutDir`
const ports = (first: number) => Array.from({ length: WORKERS }, (_, n) => first + n)

createRunFolder()

export default defineConfig({
  testDir: './e2e',
  workers: WORKERS,
  metadata: { workers: WORKERS }, // for fixtures.ts, as --workers changes the value above
  // Tests are handed out one by one, not file by file: a long file is split between the workers
  // and between the parts in CI. So no test may rely on another one, except in files marked
  // `serial`, which stay together. Those of one worker still run one after another, in file order,
  // and share its demo project: a test that changes it must leave it usable for the next ones.
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: `http://127.0.0.1:${UI_PORT}`,
    locale: 'de-DE',
    // Recording takes about a seventh of the time. In CI a test that fails runs again: that one
    // is recorded, so only a failure that does not come back leaves no trace.
    trace: process.env.CI ? 'on-first-retry' : 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: [
    {
      // One command for all backends, as Playwright starts the entries one after another.
      command: `node e2e/backend.mjs ${ports(API_PORT).join(' ')}`,
      url: `http://127.0.0.1:${API_PORT}/api/health`,
      timeout: 180_000,
      reuseExistingServer: false,
      stdout: 'ignore',
      stderr: 'pipe',
    },
    ...ports(UI_PORT).map((port, n) => ({
      // The first one builds; it is up before the next one starts. `npm run build` would
      // regenerate api.gen.ts first; `npm run e2e` does that once.
      command: `${n ? '' : `${build} && `}npx vite preview --outDir ${BUNDLE} --port ${port} --strictPort --host 127.0.0.1`,
      // Through the proxy, so this also waits for the worker's backend.
      url: `http://127.0.0.1:${port}/api/health`,
      env: {
        BOOKFORGE_API_PROXY: `http://127.0.0.1:${API_PORT + n}`,
        // A cache and lock of its own, apart from the other worker and a running `npm run dev`.
        BOOKFORGE_VITE_CACHE: `node_modules/.vite-e2e-${port}`,
        // Otherwise `vite build` takes React's production build, whatever the mode.
        NODE_ENV: 'development',
      },
      timeout: 60_000,
      reuseExistingServer: false,
    })),
  ],
})
