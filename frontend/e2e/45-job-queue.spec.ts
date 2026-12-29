// Claude tasks of all books wait in one queue (M35): they go on when the page changes, and what
// waits can change places or leave. "[denkt nach]" in a script keeps the fake silent for a while.
import type { Page } from '@playwright/test'
import { type Api, expect, t, test } from './fixtures.ts'

const button = (page: Page, key: string) => page.getByRole('button', { name: t(key), exact: true })
const next = (page: Page) => page.getByRole('list', { name: t('queue.next') }).getByRole('listitem')
const tray = (page: Page) => page.locator('.job-tray-toggle')
const review = (api: Api, slug: string) =>
  api.call<{ status: string }>('GET', `/projects/${slug}/script-review`).then((r) => r.status)

/** A book whose analysis takes a few seconds. */
const slowBook = (api: Api, title: string) => api.newProject(title, 'Mara hütet das Licht. [denkt nach]')

async function analyze(page: Page, slug: string) {
  await page.goto(`/projects/${slug}/script`)
  await button(page, 'scriptReview.analyze').click()
}

test('scripts of several books are read one after the other while the author goes on', async ({ page, api }) => {
  const first = await slowBook(api, 'Queue Eins')
  const second = await api.newProject('Queue Zwei')
  await analyze(page, first)
  await expect(page.getByText(t('queue.running'))).toBeVisible()
  await analyze(page, second)
  await expect(page.getByText(t('queue.waiting', { place: 1 }))).toBeVisible()

  // Another page and back: the state is still there, and then the result
  await page.goto('/')
  await page.goto(`/projects/${second}/script`)
  await expect(page.getByText(t('queue.waiting', { place: 1 }))).toBeVisible()
  await expect(button(page, 'scriptReview.reanalyze')).toBeEnabled({ timeout: 25_000 })
  await expect(page.locator('.contradiction.open').first()).toBeVisible()
  expect(await review(api, first)).toBe('needs_resolution')
})

test('waiting tasks change places by arrow and by dragging, and one leaves', async ({ page, api }) => {
  const running = await slowBook(api, 'Reihe Null')
  const books: string[] = []
  for (const name of ['Reihe A', 'Reihe B', 'Reihe C']) books.push(await api.newProject(name))
  await page.goto('/')
  for (const slug of [running, ...books]) await api.call('POST', `/projects/${slug}/script-review/analyze`)
  await page.reload()
  await tray(page).click()
  await expect(next(page)).toContainText(['Reihe A', 'Reihe B', 'Reihe C'])

  await next(page).filter({ hasText: 'Reihe C' }).getByRole('button', { name: t('queue.up') }).click()
  await expect(next(page)).toContainText(['Reihe A', 'Reihe C', 'Reihe B'])
  await next(page).filter({ hasText: 'Reihe B' }).dragTo(next(page).filter({ hasText: 'Reihe A' }))
  await expect(next(page)).toContainText(['Reihe B', 'Reihe A', 'Reihe C'])
  await next(page).filter({ hasText: 'Reihe A' }).getByRole('button', { name: t('queue.remove') }).click()
  await expect(next(page)).toHaveCount(2)

  await expect.poll(() => review(api, books[2]), { timeout: 25_000 }).toBe('needs_resolution')
  expect(await review(api, books[1])).toBe('needs_resolution')
  expect(await review(api, books[0])).toBe('not_analyzed')
})

test('a task taken out on its page gives the page back', async ({ page, api }) => {
  const running = await slowBook(api, 'Vorher')
  const slug = await api.newProject('Doch nicht')
  await api.call('POST', `/projects/${running}/script-review/analyze`)
  await analyze(page, slug)
  await page.locator('.queue-status').getByRole('button', { name: t('queue.removeButton') }).click()
  await expect(button(page, 'scriptReview.analyze')).toBeEnabled()
  await expect.poll(() => review(api, running), { timeout: 25_000 }).toBe('needs_resolution')
  expect(await review(api, slug)).toBe('not_analyzed')
})

test('a result that cannot be loaded keeps the page locked and comes with the next try', async ({ page, api }) => {
  const slug = await api.newProject('Nicht geladen')
  await api.call('PUT', `/projects/${slug}/script-timeline`, { events: [{ event: 'Alt', status: 'confirmed' }] })
  await page.goto(`/projects/${slug}/timeline`)
  const list = page.locator('ol.entity-list')
  await expect(list).toBeVisible()
  let failed = 0
  await page.route(`**/api/projects/${slug}/script-timeline`, (route) =>
    failed++ ? route.fallback() : route.fulfill({ status: 500, json: {} }),
  )
  await button(page, 'scriptTimeline.generate').click()
  await expect(page.getByRole('alert')).toBeVisible()
  await expect(list).toHaveAttribute('inert')
  await expect(button(page, 'scriptTimeline.regenerate')).toBeEnabled({ timeout: 15_000 })
  await expect(list).not.toHaveAttribute('inert')
  await expect(page.getByRole('alert')).toBeHidden()
})

test('a result another tab asked for does not replace unsaved input unasked', async ({ page, api }) => {
  const slug = await api.newProject('Zweiter Tab')
  await api.run(`/projects/${slug}/script-review/analyze`)
  await page.clock.install()
  await page.goto(`/projects/${slug}/script`)
  const open = page.locator('.contradiction.open').first()
  await open.getByRole('radio', { name: t('scriptReview.ownResolution'), exact: true }).check()
  const own = open.getByRole('textbox', { name: t('scriptReview.ownResolution'), exact: true })
  await own.fill('Meine Antwort')

  // Long enough for this page to see that it runs: without a job it looks only every 30 s
  await api.call('DELETE', `/projects/${slug}/script/plot.md`)
  const form = { files: { name: 'plot.md', mimeType: 'text/markdown', buffer: Buffer.from('Mara. [denkt nach]') } }
  expect((await page.request.post(`/api/projects/${slug}/script`, { multipart: form })).ok()).toBeTruthy()
  await api.call('POST', `/projects/${slug}/script-review/analyze`)
  await page.clock.fastForward(30_000)
  await expect(page.getByText(t('queue.running'))).toBeVisible()
  await expect(page.getByText(t('queue.offered'))).toBeVisible({ timeout: 20_000 })
  await expect(own).toHaveValue('Meine Antwort')
  await button(page, 'queue.load').click()
  await expect(own).toBeHidden()
  await expect(button(page, 'scriptReview.reanalyze')).toBeEnabled()
})

test('a script the Story Bible has read is not read a second time', async ({ page, api }) => {
  const slug = await slowBook(api, 'Einmal lesen')
  await api.call('POST', `/projects/${slug}/bible/from-script`)
  await page.goto(`/projects/${slug}/script`)
  await expect(page.getByText(t('scriptReview.readByBible'))).toBeVisible()
  await expect(button(page, 'scriptReview.analyzing')).toBeDisabled()
  await expect(button(page, 'scriptReview.reanalyze')).toBeEnabled({ timeout: 20_000 })
})

test('an answer typed while the Story Bible task waits stays when that is done', async ({ page, api }) => {
  const slug = await api.newProject('Antwort bleibt')
  await api.run(`/projects/${slug}/script-review/analyze`)
  const running = await slowBook(api, 'Davor')
  await api.call('POST', `/projects/${running}/script-review/analyze`)
  await api.call('POST', `/projects/${slug}/bible/from-script`)
  await page.goto(`/projects/${slug}/script`)
  const open = page.locator('.contradiction.open').first()
  await open.getByRole('radio', { name: t('scriptReview.ownResolution'), exact: true }).check()
  const own = open.getByRole('textbox', { name: t('scriptReview.ownResolution'), exact: true })
  await own.fill('Meine Antwort')
  await expect
    .poll(async () => (await api.call<unknown[]>('GET', `/projects/${slug}/bible`)).length, { timeout: 25_000 })
    .toBeGreaterThan(0)
  await expect(tray(page)).toContainText(t('ui.job.tray_zero'), { timeout: 15_000 })
  await expect(own).toHaveValue('Meine Antwort')
  await open.getByRole('button', { name: t('scriptReview.resolve'), exact: true }).click()
  await expect(own).toBeHidden()
})

test('a task that ended before the page opened locks nothing, even if the job list comes late', async ({ page, api }) => {
  const slug = await api.newProject('Liste kommt später')
  await api.run(`/projects/${slug}/script-review/analyze`)
  let send = () => {}
  const typed = new Promise<void>((resolve) => (send = resolve))
  await page.route('**/api/jobs', async (route) => {
    await typed
    await route.continue()
  })
  await page.goto(`/projects/${slug}/script`)
  const open = page.locator('.contradiction.open').first()
  await open.getByRole('radio', { name: t('scriptReview.ownResolution'), exact: true }).check()
  const own = open.getByRole('textbox', { name: t('scriptReview.ownResolution'), exact: true })
  await own.fill('Meine Antwort')
  const again = page.waitForResponse((r) => r.url().endsWith(`/projects/${slug}/script-review`))
  send()
  await again
  await expect(button(page, 'scriptReview.reanalyze')).toBeEnabled()
  await expect(page.getByText(t('queue.offered'))).toBeHidden()
  await expect(own).toHaveValue('Meine Antwort')
})
