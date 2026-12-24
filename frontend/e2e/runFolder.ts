// The temporary folder of one test run: backend.mjs puts the data folders of its servers there.
// Playwright ends the servers hard (`taskkill /F`, SIGKILL), so backend.mjs mostly gets no chance to
// remove them. A global teardown would run while the servers still use them, and not at all when one
// of them fails to start. The process that runs the tests exits last, so it removes the folder.
import { mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'

export function createRunFolder(): void {
  // The workers load the config too and inherit the variable: only the creator removes the folder.
  if (process.env.BOOKFORGE_E2E_RUN) return
  const folder = mkdtempSync(join(tmpdir(), 'bookforge-e2e-'))
  process.env.BOOKFORGE_E2E_RUN = folder
  process.on('exit', () => {
    try {
      rmSync(folder, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 })
    } catch (error) {
      console.error(`Could not remove the test data in ${folder}: ${(error as Error).message}`)
    }
  })
}
