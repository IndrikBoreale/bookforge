// The two servers of the live suite, shared by playwright.live.config.ts and the check that they
// start (playwright.live-check.config.ts), so the check starts what the suite starts.
import type { PlaywrightTestConfig } from '@playwright/test'

// Ports differ from the normal 8000/5173 and from the offline suite's 8100/5180.
const API_PORT = 8200
const UI_PORT = 5190
export const UI_URL = `http://127.0.0.1:${UI_PORT}`

/** `claude`: 'real' costs money; 'fake' is backend.mjs's offline default (fake, no API key). */
export function liveServers(claude: 'real' | 'fake'): PlaywrightTestConfig['webServer'] {
  return [
    {
      command: `node e2e/backend.mjs ${API_PORT}${claude === 'real' ? ' --live' : ''}`,
      url: `http://127.0.0.1:${API_PORT}/api/health`,
      timeout: 180_000,
      reuseExistingServer: false,
      stdout: 'ignore',
      stderr: 'pipe',
    },
    {
      command: `npx vite --port ${UI_PORT} --strictPort --host 127.0.0.1`,
      url: UI_URL,
      env: {
        BOOKFORGE_API_PROXY: `http://127.0.0.1:${API_PORT}`,
        // Vite allows one dev server per cache folder: this one is apart from `npm run dev`.
        BOOKFORGE_VITE_CACHE: `node_modules/.vite-e2e-${UI_PORT}`,
      },
      timeout: 60_000,
      reuseExistingServer: false,
    },
  ]
}
