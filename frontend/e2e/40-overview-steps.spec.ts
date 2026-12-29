// Where each step of the overview leads (src/overviewSteps.ts), and what the page says about parts of
// a book that cannot be read. The answer of the backend is replaced: its rules have their own tests.
import { readFileSync } from 'node:fs'
import { join } from 'node:path'
import type { Page } from '@playwright/test'
import { type Api, expect, t, test } from './fixtures.ts'

const CHAPTER = 'chapters/1'
const TARGETS: Record<string, string> = {
  finished: 'export',
  writing: CHAPTER,
  upload_script: 'script',
  analyze_script: 'script',
  resolve_script: 'script',
  chapter_plan: CHAPTER,
  chapter_draft: CHAPTER,
  chapter_check: CHAPTER,
  chapter_approval: CHAPTER,
  create_outline: 'outline',
  add_script: 'script',
  fill_bible: 'bible',
  fill_timeline: 'timeline',
  plan_chapters: 'chapters',
  adopt_variant: 'variants?compare=<slug>',
  review_book: 'book',
  review_running: 'book',
  fix_findings: 'book#fixes',
  translate: 'translation',
  translation_running: 'translation',
  translation_failed: 'translation',
  unreadable: 'settings',
  original_unreadable: 'settings',
  export: 'export',
}

async function newBook(api: Api): Promise<string> {
  const slug = `schritte-${Date.now().toString(36)}`
  await api.call('POST', '/projects', { title: 'Schritte', genre: 'fantasy', slug })
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Eins', brief: 'Notiz' })
  return slug
}

/** The overview shows this step; everything else of the answer stays. The backend is asked only once:
 * a request it still answers when the page or the test has moved on would fail the test. */
async function answer(page: Page, api: Api, slug: string, change: () => object) {
  const found = await api.call<object>('GET', `/projects/${slug}/overview`)
  await page.route(`**/api/projects/${slug}/overview`, (route) => route.fulfill({ json: { ...found, ...change() } }))
}

test('every step has a target in this test', () => {
  const source = readFileSync(join(import.meta.dirname, '..', 'src', 'overviewSteps.ts'), 'utf-8')
  const codes = [...source.matchAll(/^ {2}(\w+): \{ area:/gm)].map(([, code]) => code)
  expect(codes.sort()).toEqual(Object.keys(TARGETS).sort())
})

test('the button of every step leads to its page', async ({ page, api }) => {
  test.slow()
  const slug = await newBook(api)
  let code = ''
  const original = { slug, title: 'Das Original', opens: true }
  // Both read every project of the run. Pages follow each other faster than they are answered, and the
  // backend finishes them for the pages left, too: late in the suite each page then waits longer.
  await page.route('**/api/jobs', (route) => route.fulfill({ json: { jobs: [], last_call: 0 } }))
  await page.route('**/api/projects', (route) => route.fulfill({ json: [] }))
  await answer(page, api, slug, () => ({ step: { code, chapter: 1, count: 2, by_hand: null, original } }))
  for (const [next, target] of Object.entries(TARGETS)) {
    code = next
    await test.step(code, async () => {
      await page.goto(`/projects/${slug}/overview`)
      const step = page.locator('.overview-step')
      await expect(step.getByRole('heading')).toHaveText(t(`overview.step.${code}.title`, { number: 1, count: 2, original: original.title }))
      await step.locator('a.button').click()
      // An address without a page would lead back to the overview
      await expect(step).toHaveCount(0)
      await expect(page).toHaveURL(`/projects/${slug}/${target.replace('<slug>', slug)}`)
    })
  }
})

test('an original that cannot be read is named, and the button leads to its settings', async ({ page, api }) => {
  const [slug, original] = [await newBook(api), await newBook(api)]
  const book = { slug: original, title: 'Das Original', opens: true }
  await answer(page, api, slug, () => ({ step: { code: 'original_unreadable', count: 0, original: book } }))
  await page.goto(`/projects/${slug}/overview`)
  const step = page.locator('.overview-step')
  await expect(step.getByRole('heading')).toHaveText(t('overview.step.original_unreadable.title', { original: book.title }))
  await step.locator('a.button').click()
  await expect(page).toHaveURL(`/projects/${original}/settings`)
})

test('an original whose settings do not open leads to the backup folder of this book', async ({ page, api }) => {
  const slug = await newBook(api)
  const original = { slug: 'das-original', title: 'das-original', opens: false }
  await answer(page, api, slug, () => ({ step: { code: 'original_unreadable', count: 0, original } }))
  await page.goto(`/projects/${slug}/overview`)
  const step = page.locator('.overview-step')
  const text = t('overview.step.original_closed.text', { folder: original.slug })
  await expect(step.getByText(text)).toBeVisible()
  await step.locator('a.button').click()
  await expect(page).toHaveURL(`/projects/${slug}/settings#auto-backup`)
  await expect(page.getByText(t('backup.folderNow'))).toBeVisible()
})

test('a review is suggested with the reason if the last report cannot be read', async ({ page, api }) => {
  const slug = await newBook(api)
  await answer(page, api, slug, () => ({ step: { code: 'review_book', count: 0, report_unreadable: true } }))
  await page.goto(`/projects/${slug}/overview`)
  const step = page.locator('.overview-step')
  await expect(step.getByRole('heading')).toHaveText(t('overview.step.review_book.title'))
  await expect(step.getByText(t('overview.reportUnreadable'))).toBeVisible()
})

test('a translation that failed or goes on again says so', async ({ page, api }) => {
  const source = await newBook(api)
  await api.call('POST', `/projects/${source}/chapters/1/plan/approve`)
  await api.call('PUT', `/projects/${source}/chapters/1/content`, { content: 'Mara hielt das Licht am Brennen.' })
  await api.approveChapter(source, 1)
  const { slug } = await api.call<{ slug: string }>('POST', `/projects/${source}/translations`)
  const job: Record<string, unknown> = {
    id: 1, batch_id: 'gone', status: 'failed', chapters: { 1: 'failed' }, errors: {}, counts: {},
    created_at: '2026-01-01T10:00:00Z', finished_at: '2026-02-01T10:00:00Z',
  }
  await page.route(`**/api/projects/${slug}/translation`, async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), job } })
  })
  await page.goto(`/projects/${slug}/translation`)
  await expect(page.getByText(t('translation.failedText'))).toBeVisible()
  await expect(page.getByText(t('translation.ended'))).toHaveCount(0)
  await expect(page.getByRole('button', { name: t('translation.startAgain') })).toBeEnabled()
  await expect(page.getByText(t('translation.resumed'))).toHaveCount(0)

  Object.assign(job, { status: 'ended', chapters: { 1: 'done' }, resumed_at: '2026-02-02T10:00:00Z' })
  await page.reload()
  await expect(page.getByText(t('translation.resumed'))).toBeVisible()
  await expect(page.getByText(t('translation.failedText'))).toHaveCount(0)
})

test('what cannot be read is named, never "nothing is waiting"', async ({ page, api }) => {
  const slug = await newBook(api)
  const kinds = ['bible', 'import_review', 'timeline', 'findings', 'book_info']
  const step = { code: 'unreadable', chapter: null, count: 0, by_hand: null }
  await answer(page, api, slug, () => ({ step, waiting: kinds.map((kind) => ({ kind, count: null })) }))
  await page.goto(`/projects/${slug}/overview`)
  const waiting = page.getByRole('region', { name: t('overview.waiting.heading') })
  await expect(waiting.getByRole('listitem')).toHaveText(kinds.map((kind) => t(`overview.unreadable.${kind}`)))
  await expect(page.getByRole('region', { name: t('tabs.chapters') }).getByRole('listitem')).toHaveCount(1)
})

test('an address that is no chapter names none in the header', async ({ page, api }) => {
  const slug = await newBook(api)
  await page.goto(`/projects/${slug}/chapters/1`)
  const header = page.locator('header.hero')
  await expect(header.locator('[aria-current="page"]').getByText('Eins')).toBeVisible()
  await page.goto(`/projects/${slug}/chapters/abc`)
  await expect(header.getByRole('heading')).toBeVisible()
  await expect(page.locator('body')).not.toContainText('NaN')
})
