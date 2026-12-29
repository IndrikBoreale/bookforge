// The first page of a book (M33): the next step from an empty book on, the same step as the chapter's
// own bar shows, what waits for the author, and that the open page follows what ends elsewhere.
import type { Page } from '@playwright/test'
import { type Api, areas, DEMO, expect, hold, openArea, openNew, openTab, SCRIPT, t, test } from './fixtures.ts'

type Overview = { step: { code: string; chapter: number | null }; waiting: { kind: string; count: number }[] }
type Codes = [status: string, code: string][]

const TEXT = 'Mara hielt das Licht am Brennen.'
let counter = 0

const overview = (api: Api, slug: string) => api.call<Overview>('GET', `/projects/${slug}/overview`)
const step = (page: Page) => page.locator('.overview-step')
const stepTitle = (page: Page, code: string, params = {}) => expect(step(page).getByRole('heading')).toHaveText(t(`overview.step.${code}.title`, params))
const waiting = (page: Page) => page.getByRole('region', { name: t('overview.waiting.heading') })

/** A project without a script, so nothing comes before its chapters. */
async function newBook(api: Api, title: string): Promise<string> {
  const slug = `uebersicht-${Date.now().toString(36)}-${++counter}`
  await api.call('POST', '/projects', { title, genre: 'fantasy', slug })
  return slug
}

async function addChapter(api: Api, slug: string, number: number, status = 'approved') {
  const path = `/projects/${slug}/chapters/${number}`
  await api.call('POST', `/projects/${slug}/chapters`, { title: `Kapitel ${number}`, brief: 'Notiz' })
  if (status === 'planned') return
  await api.call('POST', `${path}/plan/approve`)
  if (status === 'plan_approved') return
  await api.call('PUT', `${path}/content`, { content: TEXT })
  if (status === 'review_pending') return
  await api.call('POST', `${path}/check`)
  if (status === 'approved') await api.call('POST', `${path}/approve`)
}

test('from a new book to its uploaded script without knowing any page', async ({ page }) => {
  await page.goto('/')
  await openNew(page, 'home.new.book')
  const form = page.locator('form').filter({ has: page.getByRole('button', { name: t('projects.create'), exact: true }) })
  // A title of its own: when CI repeats a failed test, the book of the first try is still there
  await form.getByRole('textbox', { name: t('projects.title') }).fill(`Mein erstes Buch ${Date.now().toString(36)}`)
  await form.getByRole('combobox', { name: t('projects.genre') }).selectOption('fantasy')
  await form.getByRole('button', { name: t('projects.create'), exact: true }).click()

  await expect(page).toHaveURL(/\/overview$/)
  await stepTitle(page, 'upload_script')
  await expect(page.getByRole('main').locator('a.button')).toHaveCount(1)
  const way = page.getByRole('region', { name: t('overview.way') })
  await expect(way.getByRole('listitem')).toHaveCount(4)
  await expect(way.locator('[aria-current="step"] strong')).toHaveText(t('areas.plan'))
  await expect(waiting(page)).toHaveCount(0)

  await step(page).getByRole('link', { name: t('overview.step.upload_script.action') }).click()
  await page.getByLabel(t('script.upload')).setInputFiles({ name: 'plot.md', mimeType: 'text/markdown', buffer: Buffer.from(SCRIPT) })
  // The upload analyses it at once; the fake finds contradictions
  await expect(page.getByRole('button', { name: t('scriptReview.reanalyze') })).toBeEnabled()
  await openArea(page, 'overview')
  await stepTitle(page, 'resolve_script')
  await step(page).getByRole('link', { name: t('overview.step.resolve_script.action') }).click()
  await expect(page).toHaveURL(/\/script$/)
})

test('without a script the book starts with the form for chapter 1', async ({ page, api }) => {
  const slug = await newBook(api, 'Ohne Script')
  await page.goto(`/projects/${slug}`)
  await page.getByRole('link', { name: t('overview.withoutScript') }).click()
  await expect(page).toHaveURL(`/projects/${slug}/chapters#new-chapter`)
  const title = page.locator('#new-chapter input').first()
  await expect(title).toBeFocused()
  await title.fill('Der Anfang')
  await page.getByRole('textbox', { name: t('chapters.brief') }).fill('Mara am Turm.')
  await page.getByRole('button', { name: t('chapters.create'), exact: true }).click()
  await expect(page).toHaveURL(`/projects/${slug}/chapters/1`)
  await openArea(page, 'overview')
  await stepTitle(page, 'chapter_plan', { number: 1 })
  await expect(page.getByRole('region', { name: t('tabs.chapters') }).getByRole('listitem')).toHaveCount(1)
})

/** The step on the overview and in the bar of the chapter it leads to are the same. */
async function sameStep(page: Page, api: Api, slug: string, code: string, title = code) {
  const { step: next } = await overview(api, slug)
  expect(next).toMatchObject({ code, chapter: 1 })
  await page.goto(`/projects/${slug}/overview`)
  await stepTitle(page, title, { number: 1 })
  await step(page).locator('a.button').click()
  await expect(page).toHaveURL(`/projects/${slug}/chapters/1`)
  await expect(page.locator('.chapter-steps [aria-current="step"]')).toHaveText(t(`workspace.steps.${code.replace('chapter_', '')}`))
}

const STATES: Codes = [
  ['planned', 'chapter_plan'],
  ['plan_approved', 'chapter_draft'],
  ['review_pending', 'chapter_check'],
  ['auto_checked', 'chapter_approval'],
]
for (const [status, code] of STATES) {
  // `chapter_step` (backend) and `currentStep` (ChapterSteps.tsx) decide it separately: this keeps them together
  test(`overview and chapter show the same step: ${status}`, async ({ page, api }) => {
    const slug = await newBook(api, 'Gleicher Schritt')
    await addChapter(api, slug, 1, status)
    await sameStep(page, api, slug, code)
  })
}

test('overview and chapter show the same step in a translation', async ({ page, api }) => {
  const source = await newBook(api, 'Original')
  await addChapter(api, source, 1)
  const { slug } = await api.call<{ slug: string }>('POST', `/projects/${source}/translations`)
  await page.goto(`/projects/${slug}`)
  await stepTitle(page, 'translate')
  await step(page).locator('a.button').click()
  await expect(page).toHaveURL(`/projects/${slug}/translation`)

  await api.call('POST', `/projects/${slug}/translation/start`)
  await expect
    .poll(async () => {
      await api.call('GET', `/projects/${slug}/translation/job`)
      return (await overview(api, slug)).step.code
    })
    .toBe('chapter_approval')
  await sameStep(page, api, slug, 'chapter_approval')
  // Also after its optional check, which moves the status on
  await api.call('POST', `/projects/${slug}/chapters/1/check`)
  await sameStep(page, api, slug, 'chapter_approval')
})

test('"Waiting for you" lists only what is there and leads to it', async ({ page, api }) => {
  const slug = await newBook(api, 'Wartet')
  await addChapter(api, slug, 1, 'planned')
  await page.goto(`/projects/${slug}/overview`)
  await expect(waiting(page).getByText(t('overview.waiting.none'))).toBeVisible()

  await api.call('POST', `/projects/${slug}/bible`, { type: 'place', name: 'Skarvik', status: 'proposed' })
  await page.reload()
  await expect(waiting(page).getByRole('listitem')).toHaveText([t('overview.waiting.bible', { count: 1 })])
  await waiting(page).getByRole('link').click()
  await expect(page).toHaveURL(`/projects/${slug}/bible`)
  await page.getByRole('button', { name: t('bible.confirmAll', { count: 1 }) }).click()
  await expect(page.locator('.badge.proposed')).toHaveCount(0)
  await openArea(page, 'overview')
  await expect(waiting(page).getByText(t('overview.waiting.none'))).toBeVisible()
})

test('findings lead to the fixes', async ({ page, api }) => {
  const slug = await newBook(api, 'Funde')
  await addChapter(api, slug, 1)
  await api.call('POST', `/projects/${slug}/book/review`, {})
  const { waiting: rows } = await overview(api, slug)
  const count = rows.find((row) => row.kind === 'findings')!.count
  await page.goto(`/projects/${slug}/overview`)
  await stepTitle(page, 'fix_findings')
  await waiting(page).getByRole('link', { name: t('overview.waiting.findings', { count }) }).click()
  await expect(page).toHaveURL(`/projects/${slug}/book#fixes`)
  await expect(page.getByRole('heading', { name: t('autofix.queue.title') })).toBeInViewport()
})

test('a finished book has no next step', async ({ page, api }) => {
  const slug = await newBook(api, 'Fertig')
  await addChapter(api, slug, 1)
  await api.call('PATCH', `/projects/${slug}`, { finished: true })
  await page.goto(`/projects/${slug}`)
  await stepTitle(page, 'finished')
  await expect(page.getByText(t('overview.next'))).toHaveCount(0)
  await step(page).getByRole('link', { name: t('overview.step.finished.action') }).click()
  await expect(page).toHaveURL(`/projects/${slug}/export`)
})

test('the open overview learns of a chapter that is approved late', async ({ page, api }) => {
  const slug = await newBook(api, 'Späte Freigabe')
  await addChapter(api, slug, 1, 'auto_checked')
  await page.goto(`/projects/${slug}/chapters/1`)
  const approving = await hold(page, 'POST', `/projects/${slug}/chapters/1/approve`)
  await page.getByRole('button', { name: t('chapter.approve'), exact: true }).click()
  await approving.arrived
  await openArea(page, 'overview')
  await stepTitle(page, 'chapter_approval', { number: 1 })
  await approving.release()
  await stepTitle(page, 'review_book')
  await expect(page.getByRole('region', { name: t('tabs.chapters') }).getByText(t('chapterStatus.approved'))).toBeVisible()
})

test('the open overview follows a whole-book review until it ends', async ({ page, api }) => {
  const slug = await newBook(api, 'Gesamtprüfung')
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Eins', brief: 'Notiz' })
  await api.call('POST', `/projects/${slug}/chapters/1/plan/approve`)
  // The fake thinks for some seconds about this text
  await api.call('PUT', `/projects/${slug}/chapters/1/content`, { content: `${TEXT} [denkt nach]` })
  await api.approveChapter(slug, 1)
  await page.goto(`/projects/${slug}/book`)
  await page.getByRole('checkbox', { name: t('book.reviewBatch') }).uncheck()
  await page.getByRole('button', { name: t('book.runReview'), exact: true }).click()
  await openArea(page, 'overview')
  await stepTitle(page, 'review_running')
  await expect(step(page).getByRole('heading')).toHaveText(t('overview.step.fix_findings.title'), { timeout: 30_000 })
  await expect(waiting(page).locator(`a[href="/projects/${slug}/book#fixes"]`)).toBeVisible()
})

test('recent activity opens on request', async ({ page }) => {
  await page.goto(`/projects/${DEMO.project}/overview`)
  const toggle = page.getByRole('button', { name: t('overview.activity') })
  await expect(toggle).toHaveAttribute('aria-expanded', 'false')
  await expect(page.locator('.activity-feed')).toHaveCount(0)
  await toggle.focus()
  await page.keyboard.press('Enter')
  await expect(page.locator('.activity-feed').getByRole('listitem').first()).toBeVisible()
})

test('the header is one line without the parts that moved to the overview', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto(`/projects/${DEMO.volume}/overview`)
  await expect(step(page)).toBeVisible()
  const header = page.locator('header.hero')
  expect((await header.boundingBox())!.height).toBeLessThanOrEqual(62)
  const title = (await header.getByRole('heading').boundingBox())!
  const settings = (await areas(page).getByRole('link').last().boundingBox())!
  expect(title.y).toBeLessThan(settings.y + settings.height)
  expect(settings.y).toBeLessThan(title.y + title.height)
  await expect(page.getByRole('main').locator('.labels .badge')).toHaveCount(2)

  await openArea(page, 'write')
  await openTab(page, 'chapters')
  await expect(header.locator('.badge, .book-cover')).toHaveCount(0)
  // The series is named on the overview, no longer on every page
  await expect(page.getByRole('main').locator(`a[href="/series/${DEMO.series}"]`)).toHaveCount(0)
})

test('what a volume changed itself is handled in its settings, and typed input stays', async ({ page, api }) => {
  const first = await newBook(api, 'Band eins')
  const { slug: series } = await api.call<{ slug: string }>('POST', '/series', { title: 'Reihe', slug: `reihe-${first}`, from_project: first })
  const { slug } = await api.call<{ slug: string }>('POST', `/series/${series}/volumes/next`, { title: 'Band zwei' })
  const own = (rules: string[]) => api.call('PATCH', `/projects/${slug}`, { naming_rules: rules })
  const rules = async (project: string) => (await api.call<{ naming_rules: string[] }>('GET', `/projects/${project}`)).naming_rules
  await own(['Nur hier'])
  await page.goto(`/projects/${slug}/settings`)
  const card = page.locator('section').filter({ has: page.getByRole('heading', { name: t('series.settingsHeading'), exact: true }) })
  await expect(card.getByText(t('series.ownSettings', { fields: t('series.field.naming_rules') }))).toBeVisible()

  const description = page.getByRole('textbox', { name: t('settings.description'), exact: true })
  await description.fill('Getippt')
  await card.getByRole('button', { name: t('series.resetOverrides') }).click()
  await expect(card.getByRole('button')).toHaveCount(0)
  await expect(page.getByRole('textbox', { name: t('settings.namingRules') })).toHaveValue('')
  await expect(description).toHaveValue('Getippt')
  await openArea(page, 'overview')
  const question = page.getByRole('alertdialog', { name: t('leave.title') })
  await question.getByRole('button', { name: t('leave.save'), exact: true }).click()
  await expect(page).toHaveURL(`/projects/${slug}/overview`)
  expect(await rules(slug)).toEqual([])

  await own(['Für alle'])
  await page.goto(`/projects/${slug}/settings`)
  const adopt = card.getByRole('button', { name: t('series.adoptOverrides') })
  // It changes every other volume, so it asks; refused, nothing is sent
  const sent: string[] = []
  page.on('request', (request) => request.method() !== 'GET' && sent.push(request.url()))
  const asked: string[] = []
  page.removeAllListeners('dialog')
  page.once('dialog', (dialog) => (asked.push(dialog.message()), void dialog.dismiss()))
  await adopt.click()
  expect(asked).toEqual([t('series.confirmAdopt')])
  await expect(adopt).toBeEnabled()
  expect(sent).toEqual([])
  expect(await rules(first)).toEqual([])

  page.once('dialog', (dialog) => void dialog.accept())
  await adopt.click()
  await expect(card.getByRole('button')).toHaveCount(0)
  expect(await rules(first)).toEqual(['Für alle'])
})
