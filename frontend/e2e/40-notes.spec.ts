// A note is yellow (`.hint.warn`) when something needs the author, otherwise neutral (M33).
import { expect, t, test } from './fixtures.ts'

const YELLOW = /(^| )warn( |$)/

test('the script note is the next step before the analysis and a warning once the script has changed', async ({ page, api }) => {
  const slug = await api.newProject('Hinweis zum Script')
  const note = page.getByRole('status').filter({ has: page.getByRole('link', { name: t('scriptReview.openScript') }) }).first()
  await page.goto(`/projects/${slug}/chapters`)
  await expect(note).toContainText(t('scriptReview.blocked.not_analyzed'))
  await expect(note).not.toHaveClass(YELLOW)

  await page.route(`**/api/projects/${slug}/script-review`, (route) =>
    route.fulfill({ json: { status: 'stale', open_count: 0, analysis: null, decisions: [] } }),
  )
  await page.reload()
  await expect(note).toContainText(t('scriptReview.blocked.stale'))
  await expect(note).toHaveClass(YELLOW)
})

test('an import is neutral while it runs and a warning once it waits for "resume"', async ({ page, api }) => {
  const slug = await api.newProject('Import')
  const project = await api.call<object>('GET', `/projects/${slug}`)
  let status = { total: 3, done: 1, running: true, error: null, interrupted: false }
  await page.route(`**/api/projects/${slug}`, (route) => route.fulfill({ json: { ...project, series: 'reihe', imported: true } }))
  await page.route(`**/api/projects/${slug}/import`, (route) => route.fulfill({ json: status }))
  await page.goto(`/projects/${slug}/chapters`)
  const note = page.locator('.hint').filter({ hasText: t('bookImport.progress', { done: 1, total: 3 }) }).last()
  await expect(note).toBeVisible()
  await expect(note).not.toHaveClass(YELLOW)

  status = { ...status, running: false, interrupted: true }
  await page.reload()
  await expect(note.getByRole('button', { name: t('bookImport.resume') })).toBeVisible()
  await expect(note).toHaveClass(YELLOW)
})

test('the next step of the overview is yellow only if something cannot be read or has failed', async ({ page, api }) => {
  const slug = await api.newProject('Hinweis zum nächsten Schritt')
  const overview = await api.call<{ step: object }>('GET', `/projects/${slug}/overview`)
  let step: Record<string, unknown> = { code: 'review_book', count: 0 }
  await page.route(`**/api/projects/${slug}/overview`, (route) => route.fulfill({ json: { ...overview, step: { ...overview.step, ...step } } }))
  const text = page.locator('.overview-step h2 + p')
  await page.goto(`/projects/${slug}/overview`)
  await expect(text).toHaveText(t('overview.step.review_book.text'))
  await expect(text).not.toHaveClass(YELLOW)

  const original = { slug: 'original', title: 'Original', opens: true }
  for (const [next, shown] of [
    [{ code: 'review_book', report_unreadable: true }, 'overview.reportUnreadable'],
    [{ code: 'unreadable' }, 'overview.step.unreadable.text'],
    [{ code: 'original_unreadable', original }, 'overview.step.original_unreadable.text'],
    [{ code: 'translation_failed' }, 'overview.step.translation_failed.text'],
  ] as const) {
    step = { count: 0, ...next }
    await page.reload()
    await expect(text).toHaveText(t(shown, { original: original.title }))
    await expect(text).toHaveClass(YELLOW)
  }
})
