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
