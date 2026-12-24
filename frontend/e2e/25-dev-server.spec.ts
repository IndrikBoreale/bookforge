// The other specs load a bundle of the app (playwright.config.ts). Authors run Vite's dev server
// (`npm run dev`), which serves the source files one by one and passes /api on to the backend.
import { join } from 'node:path'
import { createServer } from 'vite'
import { DEMO, expect, t, test } from './fixtures.ts'

test('the dev server that authors start serves the app and reaches the backend', async ({ page, baseURL }) => {
  const errors: string[] = []
  page.on('pageerror', (error) => errors.push(error.message))
  const root = join(import.meta.dirname, '..')
  const server = await createServer({
    root,
    // Apart from a running `npm run dev`
    cacheDir: join(root, 'node_modules', `.vite-e2e-dev-${new URL(baseURL!).port}`),
    server: { host: '127.0.0.1', port: 0, proxy: { '/api': baseURL! } },
    logLevel: 'warn',
  })
  try {
    await server.listen()
    await page.goto(new URL(`/projects/${DEMO.project}/chapters/1`, server.resolvedUrls!.local[0]).href)
    await expect(page.getByRole('textbox', { name: t('chapter.text') })).not.toBeEmpty()
    expect(await page.locator('script[src="/@vite/client"]').count(), 'served by the dev server').toBe(1)
    expect(errors).toEqual([])
  } finally {
    await server.close()
  }
})
