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
  unreadable: 'settings',
  export: 'export',
}

async function newBook(api: Api): Promise<string> {
  const slug = `schritte-${Date.now().toString(36)}`
  await api.call('POST', '/projects', { title: 'Schritte', genre: 'fantasy', slug })
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Eins', brief: 'Notiz' })
  return slug
}

/** The overview shows this step; everything else of the answer stays. */
async function answer(page: Page, slug: string, change: () => object) {
  await page.route(`**/api/projects/${slug}/overview`, async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), ...change() } })
  })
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
  await answer(page, slug, () => ({ step: { code, chapter: 1, count: 2, by_hand: null } }))
  for (const [next, target] of Object.entries(TARGETS)) {
    code = next
    await test.step(code, async () => {
      await page.goto(`/projects/${slug}/overview`)
      const step = page.locator('.overview-step')
      await expect(step.getByRole('heading')).toHaveText(t(`overview.step.${code}.title`, { number: 1, count: 2 }))
      await step.locator('a.button').click()
      // An address without a page would lead back to the overview
      await expect(step).toHaveCount(0)
      await expect(page).toHaveURL(`/projects/${slug}/${target.replace('<slug>', slug)}`)
    })
  }
})

test('what cannot be read is named, never "nothing is waiting"', async ({ page, api }) => {
  const slug = await newBook(api)
  const kinds = ['bible', 'timeline', 'findings', 'book_info']
  const step = { code: 'unreadable', chapter: null, count: 0, by_hand: null }
  await answer(page, slug, () => ({ step, waiting: kinds.map((kind) => ({ kind, count: null })) }))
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
