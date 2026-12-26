import { defineConfig, devices } from '@playwright/test'
import { createRunFolder } from './e2e/runFolder.ts'
import { liveServers, UI_URL } from './e2e-live/servers.ts'

// Opt-in live suite (e2e-live/): a few flows against the real Claude, to judge output quality that
// the offline fake cannot show. Costs real money, so it runs only with BOOKFORGE_LIVE_CLAUDE=1 and
// never in CI or scripts/check (docs/setup.md, "Live Claude tests"). Without the flag no server
// starts and every test is skipped.
const LIVE = process.env.BOOKFORGE_LIVE_CLAUDE === '1'

if (LIVE) createRunFolder()

export default defineConfig({
  testDir: './e2e-live',
  // Each spec builds its own project, but one at a time keeps the spend easy to follow.
  workers: 1,
  fullyParallel: false,
  forbidOnly: true,
  // A retry would pay for the same Claude calls twice.
  retries: 0,
  // Real Claude calls take minutes; the translation waits for the Batch API.
  timeout: 20 * 60_000,
  expect: { timeout: 30_000 },
  reporter: 'list',
  use: {
    baseURL: UI_URL,
    locale: 'de-DE',
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'live', use: { ...devices['Desktop Chrome'] } }],
  webServer: LIVE ? liveServers('real') : undefined,
})
