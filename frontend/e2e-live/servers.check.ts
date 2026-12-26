// Not a live spec: checks with the offline fake that both servers of the live suite start
// (`npm run check:live-servers`). Playwright has waited for both and stops them afterwards.
import { expect, test } from '@playwright/test'

test('both live servers answer, with the offline fake of Claude', async ({ request }) => {
  const page = await request.get('/')
  expect(await page.text(), 'served by the dev server').toContain('/@vite/client')
  // Through the dev server's proxy, so this is the backend that the check started
  const health = await request.get('/api/health')
  expect(await health.json()).toMatchObject({ status: 'ok', fake_llm: true })
})
