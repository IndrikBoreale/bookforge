// The areas of a book (M33): which pages each kind of project shows, every old address, the unsaved
// input across areas, pages and redirects, and what the pages about the whole book still share.
import type { Page } from '@playwright/test'
import { type Api, areaPages, areas, DEMO, expect, hold, openArea, openTab, t, tPattern, test } from './fixtures.ts'

const question = (page: Page) => page.getByRole('alertdialog', { name: t('leave.title') })
const answer = (page: Page, key: 'save' | 'discard' | 'stay') =>
  question(page).getByRole('button', { name: t(`leave.${key}`), exact: true })
const field = (page: Page, key: string) => page.getByRole('textbox', { name: t(key), exact: true })
const heading = (page: Page, key: string) => page.getByRole('heading', { name: t(key), exact: true })


/** Opens every area and compares its pages; an area with one page has no second row. */
async function expectAreas(page: Page, slug: string, expected: Record<string, string[]>) {
  expected = { overview: ['overview=areas.overview'], ...expected }
  await page.goto(`/projects/${slug}/chapters`)
  const links = areas(page).getByRole('link')
  await expect(links).toHaveText([...Object.keys(expected).map((area) => t(`areas.${area}`)), t('tabs.settings')])
  for (const [area, [first, ...more]] of Object.entries(expected)) {
    await openArea(page, area)
    await expect(page).toHaveURL(`/projects/${slug}/${first.split('=')[0]}`)
    await expect(areas(page).locator('[aria-current]')).toHaveText(t(`areas.${area}`))
    const labels = [first, ...more].map((entry) => t(entry.split('=')[1]))
    if (more.length) await expect(areaPages(page).getByRole('link')).toHaveText(labels)
    else await expect(areaPages(page)).toHaveCount(0)
  }
}

const PLAN = ['script=tabs.script', 'outline=tabs.outline', 'bible=tabs.bible', 'timeline=tabs.timeline', 'style=tabs.style']
const WRITE = ['chapters=tabs.chapters', 'variants=tabs.variants', 'search=tabs.search']
const CHECK = ['book=tabs.book', 'beta-readers=tabs.betaReaders']
const PUBLISH = ['book-info=tabs.bookInfo', 'export=tabs.export', 'marketing=tabs.marketing']

test('the areas and pages of a book', async ({ page }) => {
  await expectAreas(page, DEMO.project, { plan: PLAN, write: WRITE, check: CHECK, publish: PUBLISH })
})

test('the areas and pages of a translation', async ({ page }) => {
  await expectAreas(page, DEMO.translation, {
    plan: ['bible=tabs.bible'],
    write: ['chapters=tabs.chapters', 'search=tabs.search', 'translation=tabs.translation'],
    check: CHECK,
    publish: PUBLISH,
  })
})

test('the areas and pages of a plot variant', async ({ page, api }) => {
  const original = await api.newProject('Bereiche')
  await api.call('POST', `/projects/${original}/chapters`, { title: 'Eins', brief: 'Notiz' })
  const { slug } = await api.call<{ slug: string }>('POST', `/projects/${original}/variants`, { title: 'Andere Wendung', branch_from: 1 })
  await expectAreas(page, slug, { plan: PLAN, write: WRITE, check: CHECK, publish: PUBLISH })
  await expect(page.getByText(t('variants.banner'))).toBeVisible()
})

test('every old address still opens its page', async ({ page }) => {
  const base = `/projects/${DEMO.project}`
  const header = page.locator('header.hero')
  // The link of the open page, or its name if it has none
  const open = header.locator('.area-pages .active, .area-settings.active, .tab-desc strong')
  await page.goto(base)
  await expect(page).toHaveURL(`${base}/overview`)
  const pages: Record<string, string> = { ...Object.fromEntries([...PLAN, ...WRITE, ...CHECK, ...PUBLISH].map((entry) => entry.split('='))), settings: 'tabs.settings', costs: 'costs.tab' }
  for (const [path, label] of Object.entries(pages)) {
    await page.goto(`${base}/${path}`)
    await expect(open.first()).toHaveText(t(label))
    await expect(page).toHaveURL(`${base}/${path}`)
  }
  // Without a link of its own in this kind of project, but still there
  await page.goto(`/projects/${DEMO.translation}/outline`)
  await expect(open).toHaveText(t('tabs.outline'))
  await page.goto(`${base}/chapters/1`)
  await expect(areas(page).locator('[aria-current]')).toHaveText(t('areas.write'))
})

for (const [anchor, target, title] of [
  ['export', 'export', 'book.export'],
  ['cover', 'book-info', 'covers.heading'],
]) {
  test(`book#${anchor} leads to its new page, with its query and without a stop on the way back`, async ({ page }) => {
    const base = `/projects/${DEMO.project}`
    await page.goto(`${base}/chapters`)
    await page.goto(`${base}/book?from=note#${anchor}`)
    await expect(page).toHaveURL(`${base}/${target}?from=note#${anchor}`)
    await expect(heading(page, title)).toBeInViewport()
    await page.goBack()
    await expect(page).toHaveURL(`${base}/chapters`)
  })
}

test('unsaved book info is asked about between the pages of an area, between areas and by an old link', async ({ page, api }) => {
  const slug = await api.newProject('Wechsel')
  await api.call('PATCH', `/projects/${slug}`, { book: { author: 'Ada' } })
  const url = (path: string) => `/projects/${slug}/${path}`
  const now = new Date().toISOString()
  const job = { id: 'alt', kind: 'book_review', project: slug, project_title: 'Alte Adresse', status: 'done', done: 1, total: 1, started_at: now, finished_at: now, link: url('book#export') }
  await page.route('**/api/jobs', (route) => route.fulfill({ json: { jobs: [job], last_call: 0 } }))
  await page.goto(url('chapters'))
  await openArea(page, 'publish')
  await field(page, 'book.subtitle').fill('Getippt')

  await openTab(page, 'export')
  await answer(page, 'stay').click()
  await openArea(page, 'plan')
  await answer(page, 'stay').click()
  // The page it is on: nothing is lost, nothing to ask
  await openArea(page, 'publish')
  await expect(question(page)).toBeHidden()
  await expect(page).toHaveURL(url('book-info'))
  await expect(field(page, 'book.subtitle')).toHaveValue('Getippt')

  // An old link inside the app: the question comes first, then the redirect
  await page.getByRole('button', { name: t('ui.job.tray_zero') }).click()
  await page.getByRole('list', { name: t('ui.job.listLabel') }).getByRole('link', { name: 'Alte Adresse' }).click()
  await answer(page, 'save').click()
  await expect(page).toHaveURL(url('export#export'))
  const { book } = await api.call<{ book: { subtitle: string } }>('GET', `/projects/${slug}`)
  expect(book.subtitle).toBe('Getippt')
})

/** A book that can be exported: an author and one approved chapter. */
async function readyBook(api: Api, text = 'Mara hielt das Licht am Brennen.', approved = true): Promise<string> {
  const slug = await api.newProject('Getrennte Seiten')
  await api.call('PATCH', `/projects/${slug}`, { book: { author: 'Ada Autorin' } })
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Das Feuer', brief: 'Mara am Turm.' })
  await api.call('POST', `/projects/${slug}/chapters/1/plan/approve`)
  await api.call('PUT', `/projects/${slug}/chapters/1/content`, { content: text })
  if (approved) await api.approveChapter(slug, 1)
  return slug
}

test('a finished whole-book review shows up in the preflight of the export page', async ({ page, api }) => {
  const slug = await readyBook(api)
  await page.goto(`/projects/${slug}/export`)
  await expect(docx(page)).toBeEnabled()
  await expect(page.getByText(tPattern('errors.export.review_findings'))).toBeHidden()

  await openArea(page, 'check')
  await page.getByRole('checkbox', { name: t('book.reviewBatch') }).uncheck()
  await page.getByRole('button', { name: t('book.runReview'), exact: true }).click()
  await expect(page.getByText(tPattern('book.reviewedAt'))).toBeVisible({ timeout: 30_000 })
  await openArea(page, 'publish')
  await openTab(page, 'export')
  await expect(page.getByText(tPattern('errors.export.review_findings'))).toBeVisible()
  await expect(docx(page)).toBeEnabled()
})

test('a running whole-book review does not keep the book from being exported', async ({ page, api }) => {
  const slug = await readyBook(api)
  await page.goto(`/projects/${slug}/book`)
  await page.getByRole('checkbox', { name: t('book.reviewBatch') }).uncheck()
  const reviewing = await hold(page, 'POST', `/projects/${slug}/book/review/job`)
  await page.getByRole('button', { name: t('book.runReview'), exact: true }).click()
  await reviewing.arrived
  await openArea(page, 'publish')
  await openTab(page, 'export')
  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: t('book.exportDocx'), exact: true }).click()
  expect((await download).suggestedFilename()).toMatch(/\.docx$/)
  await reviewing.release()
})

// Work started on another page may end only after the export page has loaded its preflight
const docx = (page: Page) => page.getByRole('button', { name: t('book.exportDocx'), exact: true })
const toExport = async (page: Page) => {
  await openArea(page, 'publish')
  await openTab(page, 'export')
}

test('the open export page learns of a review that ends', async ({ page, api }) => {
  // The fake thinks for some seconds about this text
  const slug = await readyBook(api, 'Mara hielt das Licht am Brennen. [denkt nach]')
  await page.goto(`/projects/${slug}/book`)
  await page.getByRole('checkbox', { name: t('book.reviewBatch') }).uncheck()
  await page.getByRole('button', { name: t('book.runReview'), exact: true }).click()
  const job = () => api.call<{ status: string } | null>('GET', `/projects/${slug}/book/review/job`)
  await expect.poll(async () => (await job())?.status).toBe('running')
  await toExport(page)
  await expect(docx(page)).toBeEnabled()
  await expect(page.getByText(tPattern('errors.export.review_findings'))).toBeHidden()
  expect((await job())?.status).toBe('running')
  await expect(page.getByText(tPattern('errors.export.review_findings'))).toBeVisible({ timeout: 30_000 })
})

test('the open export page learns of suggestions that are accepted late', async ({ page, api }) => {
  const slug = await api.newProject('Späte Vorschläge')
  type Prefill = { fields: { author?: string } } | null
  await expect.poll(async () => (await api.call<Prefill>('GET', `/projects/${slug}/prefill`))?.fields.author).toBeTruthy()
  await page.goto(`/projects/${slug}/book-info`)
  const accepting = await hold(page, 'POST', `/projects/${slug}/prefill/accept`)
  await page.getByRole('button', { name: t('prefill.acceptAll'), exact: true }).click()
  await accepting.arrived
  await openTab(page, 'export')
  await expect(page.getByText(t('errors.export.no_author'))).toBeVisible()
  await accepting.release()
  await expect(page.getByText(t('errors.export.no_author'))).toBeHidden()
  await expect(page.getByText(t('errors.export.no_cover'))).toBeVisible()
})

test('the open export page learns of a chapter that is approved late', async ({ page, api }) => {
  const slug = await readyBook(api, undefined, false)
  await api.call('POST', `/projects/${slug}/chapters/1/check`)
  await page.goto(`/projects/${slug}/chapters/1`)
  const approving = await hold(page, 'POST', `/projects/${slug}/chapters/1/approve`)
  await page.getByRole('button', { name: t('chapter.approve'), exact: true }).click()
  await approving.arrived
  await toExport(page)
  await expect(page.locator('.preflight').getByText(t('errors.export.no_chapters'))).toBeVisible()
  await expect(docx(page)).toBeDisabled()
  await approving.release()
  await expect(docx(page)).toBeEnabled()
  await expect(page.locator('.preflight').getByText(t('errors.export.no_chapters'))).toBeHidden()
})

test('Ctrl+K opens the cover, the export, both new pages and the costs', async ({ page }) => {
  const base = `/projects/${DEMO.project}`
  const targets = { 'covers.action': 'book-info#cover', 'book.exportAction': 'export#export', 'tabs.bookInfo': 'book-info', 'tabs.export': 'export', 'tabs.book': 'book', 'costs.tab': 'costs' }
  for (const [key, target] of Object.entries(targets)) {
    await page.goto(`${base}/chapters`)
    await expect(areas(page)).toBeVisible()
    await page.keyboard.press('Control+k')
    const palette = page.getByRole('dialog', { name: t('palette.open') })
    await palette.getByRole('combobox').fill(t(key))
    const option = palette.getByRole('option').filter({ has: page.getByText(t(key), { exact: true }) })
    // There is a page with the costs of all projects, too
    await (key === 'costs.tab' ? option.filter({ hasText: t('costs.tabDesc') }) : option.first()).click()
    await expect(page).toHaveURL(`${base}/${target}`)
  }
})

test('the areas work with the keyboard', async ({ page }) => {
  await page.goto(`/projects/${DEMO.project}/chapters`)
  const plan = areas(page).getByRole('link', { name: t('areas.plan'), exact: true })
  await plan.focus()
  await page.keyboard.press('Enter')
  await expect(page).toHaveURL(/\/script$/)
  await expect(plan).toBeFocused()
})
