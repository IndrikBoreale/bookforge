// A request that fails is shown as an error, never as "nothing there" (#384, #385).
import type { Page } from '@playwright/test'
import { DEMO, expect, hold, t, test, tPattern, unfold } from './fixtures.ts'

/** Answers the calls of `path` with an unexpected error; returns the way back to the backend. */
async function fail(page: Page, path: string) {
  const pattern = `**/api${path}`
  await page.route(pattern, (route) => route.fulfill({ status: 500, body: 'Internal Server Error' }))
  return () => page.unroute(pattern)
}

for (const [what, part] of [['chapters', 'chapters'], ['issues', 'chapters/issues?status=open']]) {
  test(`the home page marks a book whose ${what} cannot be loaded`, async ({ page, api }) => {
    const title = `Ohne Zahlen: ${what}`
    const slug = await api.newProject(title)
    const repair = await fail(page, `/projects/${slug}/${part}`)
    await page.goto('/')
    const home = page.getByRole('main')
    const alert = home.getByRole('alert')
    await expect(alert).toContainText(title)
    await expect(alert).toContainText(t('errors.unknown'))
    // The book edited last is the large one
    const book = home.getByRole('region', { name: t('ui.lastProject') })
    await expect(book).toContainText(title)
    await expect(book).toContainText(t('ui.statsFailed'))
    // The other projects keep their numbers, and the totals say what they cover
    await expect(home.locator(`.book-shelf a[href="/projects/${DEMO.project}"]`)).toContainText(tPattern('ui.chaptersApproved'))
    await unfold(page, 'home.totals')
    await expect(home.locator('.kpi-row')).toContainText(tPattern('ui.inProjectsOf'))

    await repair()
    await alert.getByRole('button', { name: t('ui.statsRetry') }).click()
    await expect(alert).toBeHidden()
    await expect(book).toContainText(t('home.state.noChapters'))
  })
}

test('the home page shows no totals before every project has answered', async ({ page, api }) => {
  const slug = await api.newProject('Lädt noch')
  const chapters = await hold(page, 'GET', `/projects/${slug}/chapters`)
  await page.goto('/')
  await chapters.arrived
  // One slow book does not hide the others
  await expect(page.locator(`.book-shelf a[href="/projects/${DEMO.project}"]`)).toBeVisible()
  await unfold(page, 'home.totals')
  const totals = page.locator('.kpi-row')
  await expect(totals).toContainText(t('ui.kpiWords'))
  await expect(totals).not.toContainText(t('ui.issuesNone'))
  await expect(totals).not.toContainText('0 / 0')
  await chapters.release()
  // The demo has chapters, so a share of them is approved
  await expect(totals).toContainText(tPattern('ui.share'))
})

test('the beta reader panel of a chapter shows a failed request', async ({ page }) => {
  await fail(page, `/projects/${DEMO.project}/beta-readers/chapters/1`)
  await page.goto(`/projects/${DEMO.project}/chapters/1?panel=beta`)
  const panel = page.getByRole('tabpanel', { name: t('betaReaders.chapter.heading') })
  await expect(panel.getByRole('alert')).toHaveText(t('errors.unknown'))
  await expect(panel.getByText(t('betaReaders.chapter.none'))).toBeHidden()
})

const budget = { spent: 5.12, limit: 5 }
const reports = [
  { why: 'after an unexpected error', report: 'beta.report_failed', text: t('errors.beta.report_failed') },
  {
    why: 'because of the budget',
    report: { code: 'costs.budget_exceeded', params: budget },
    text: t('errors.costs.budget_exceeded', budget),
  },
]
for (const { why, report, text } of reports) test(`a beta run without its overall report ${why} says so`, async ({ page }) => {
  await page.route(`**/api/projects/${DEMO.project}/beta-readers/run`, (route) =>
    route.fulfill({
      json: {
        id: 1,
        status: 'failed',
        phase: 'report',
        scope: 'all',
        model: 'm',
        chapters: [1, 2],
        personas: [1],
        states: { 1: 'done', 2: 'failed' },
        errors: { 2: 'llm.empty', report },
        counts: {},
        created_at: '2026-01-01T00:00:00Z',
        finished_at: '2026-01-01T00:01:00Z',
      },
    }),
  )
  await page.goto(`/projects/${DEMO.project}/beta-readers`)
  await expect(page.getByRole('alert').filter({ hasText: text })).toBeVisible()
  await expect(page.getByText(t('betaReaders.run.failed', { list: '2' }), { exact: true })).toBeVisible()
  // No step is ticked as if it had worked
  await expect(page.getByRole('listitem').filter({ hasText: t('betaReaders.phase.reactions') })).toHaveCount(0)
})

test('an outline that could not be loaded cannot be overwritten with an empty one', async ({ page, api }) => {
  const slug = await api.newProject('Buchplan nicht geladen')
  await page.route(`**/api/projects/${slug}/outline`, (route) => route.abort())
  await page.goto(`/projects/${slug}/outline`)
  await expect(page.getByRole('alert').first()).toBeVisible()
  await expect(page.getByRole('button', { name: t('outline.generate') })).toBeDisabled()
  await expect(page.getByRole('spinbutton', { name: t('outline.targetChapters'), exact: true })).toBeDisabled()
  await expect(page.getByRole('button', { name: t('outline.add') })).toBeDisabled()
})
