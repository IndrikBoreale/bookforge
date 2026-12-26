import { defineConfig } from '@playwright/test'
import { createRunFolder } from './e2e/runFolder.ts'
import { liveServers, UI_URL } from './e2e-live/servers.ts'

// Checks that the servers of the live suite start, also while BookForge runs, without calling
// Claude: `npm run check:live-servers`. It never reads BOOKFORGE_LIVE_CLAUDE and always takes the
// offline fake; `testMatch` leaves out every live spec, whatever is named on the command line.
createRunFolder()

export default defineConfig({
  testDir: './e2e-live',
  testMatch: 'servers.check.ts',
  forbidOnly: true,
  reporter: 'list',
  use: { baseURL: UI_URL },
  webServer: liveServers('fake'),
})
