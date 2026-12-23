import { defineConfig, devices } from '@playwright/test'

// End-to-end tests against the offline fake of Claude (docs/setup.md, "End-to-end tests").
// Ports differ from the normal 8000/5173 so a running BookForge is never touched.
// The variables let two runs work side by side (scripts/check runs the suite in two halves).
const API_PORT = Number(process.env.BOOKFORGE_E2E_API_PORT || 8100)
const UI_PORT = Number(process.env.BOOKFORGE_E2E_UI_PORT || 5180)

export default defineConfig({
  testDir: './e2e',
  // The specs share one seeded data folder and change it, so they run one after another.
  workers: 1,
  fullyParallel: false,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: process.env.CI ? [['list'], ['html', { open: 'never' }]] : 'list',
  use: {
    baseURL: `http://127.0.0.1:${UI_PORT}`,
    locale: 'de-DE',
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  webServer: [
    {
      command: `node e2e/backend.mjs ${API_PORT}`,
      url: `http://127.0.0.1:${API_PORT}/api/health`,
      timeout: 180_000,
      reuseExistingServer: false,
      stdout: 'ignore',
      stderr: 'pipe',
    },
    {
      // `npm run dev` would regenerate api.gen.ts first; `npm run e2e` does that once.
      // Vite refuses a second dev server per project (the other half, a running BookForge)
      // unless its lock is bypassed.
      command: `npx vite --port ${UI_PORT} --strictPort --host 127.0.0.1 --bypass-lock`,
      url: `http://127.0.0.1:${UI_PORT}`,
      env: { BOOKFORGE_API_PROXY: `http://127.0.0.1:${API_PORT}` },
      timeout: 60_000,
      reuseExistingServer: false,
    },
  ],
})
