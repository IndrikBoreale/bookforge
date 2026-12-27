// Whole-book review with the fix queue (TD-010), proposing, accepting and verifying a fix (TD-020,
// issue #246), the batch path of "propose all", the KDP texts (TD-004) and the logic review as a
// batch, each on a book of its own: these tests change what a second attempt would start from.
import type { APIRequestContext } from '@playwright/test'
import { type Api, expect, t, tPattern, test } from './fixtures.ts'

// The fake quotes sentences of the chapter text it is given (app/llm/fake.py QUOTE_FIELDS), so
// its findings can be located and proposed like real ones (issue #246).
const QUOTES = [
  'Der Wind trug den Geruch von Salz und Tang über die Klippen.',
  'Mara Lindqvist stieg die Wendeltreppe hinauf und zählte die Stufen.',
  'Unten im Hafen von Skarvik schaukelten die Boote im letzten Licht.',
  'Sie legte die Hand auf das kalte Glas der Lampe und wartete.',
  'Irgendwo jenseits des Nebels antwortete ein Horn, tief und fremd.',
]

/** A new book whose only chapter is written by the fake, so it holds the QUOTES, and approved. */
async function newBook(api: Api, request: APIRequestContext): Promise<string> {
  const slug = await api.newProject('Buchprüfung')
  await api.prepareScript(slug)
  const chapter = `/projects/${slug}/chapters/1`
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Das Feuer', brief: 'Mara am Turm.' })
  await api.call('PATCH', chapter, { beats: '1. Szene: Mara am Turm.' })
  await api.call('POST', `${chapter}/plan/approve`)
  // A stream, not JSON; its end means that the text is stored
  await request.post(`/api${chapter}/draft`, { data: { feedback: '' } })
  const { content } = await api.call<{ content: string }>('GET', chapter)
  for (const quote of QUOTES) expect(content).toContain(quote)
  await api.approveChapter(slug, 1)
  return slug
}

test.describe('fix flow', () => {
  // The fixes build on the review's findings, so these tests run in order. A retry runs the whole
  // block again, and its first test writes a new book.
  test.describe.configure({ mode: 'serial' })
  let slug: string

  test('review the whole book and let Claude propose fixes', async ({
    page,
    api,
    request,
  }) => {
    slug = await newBook(api, request)
    await page.goto(`/projects/${slug}/book`)
    await page.getByRole('checkbox', { name: t('book.withClaude') }).check()
    await page.getByRole('button', { name: t('book.runReview') }).click()
    await expect(page.getByText(tPattern('book.reviewedAt'))).toBeVisible({ timeout: 30_000 })
    await expect(page.getByRole('heading', { name: t('book.continuity') })).toBeVisible()

    // The findings fill the fix queue; fewer than the batch threshold are proposed right away.
    const proposeAll = page.getByRole('button', { name: tPattern('autofix.queue.proposeAll') })
    await proposeAll.click()
    await expect(page.getByText(tPattern('autofix.queue.proposed'))).toBeVisible()
    await expect(page.getByText(tPattern('autofix.queue.failed'))).toBeHidden()
    await expect(page.getByText(t('autofix.status.ready')).first()).toBeVisible()
  })

  test('accept a proposed fix and verify it again after a skipped check (TD-020)', async ({
    page,
    api,
  }) => {
    const budget = `/projects/${slug}/costs/budget`
    // A used-up budget skips the check on accept; the card then offers to run it again.
    await api.call('PUT', budget, { limit_usd: 0 })
    try {
      // Whole-book issues are listed in the chapter's check panel (M30)
      await page.goto(`/projects/${slug}/chapters/1?panel=check`)
      await page.getByRole('button', { name: t('autofix.accept') }).first().click()
      await expect(page.getByRole('heading', { name: t('autofix.fixedIssues') })).toBeVisible()
      await expect(page.getByText(t('autofix.verify.skipped.budget'))).toBeVisible()
    } finally {
      await api.call('PUT', budget, { limit_usd: null })
    }
    await page.getByRole('button', { name: t('autofix.verify.again') }).click()
    const checked = page
      .getByText(t('autofix.verify.resolved'))
      .or(page.getByText(t('autofix.verify.unresolved')))
    await expect(checked.first()).toBeVisible()
    await expect(page.getByText(t('autofix.verify.skipped.budget'))).toBeHidden()
  })

  test('propose all findings through the Batch API', async ({ page, api }) => {
    // Enough open findings for the batch path: state conflicts quoting chapter 1.
    for (const [i, quote] of QUOTES.entries()) {
      await api.call('POST', `/projects/${slug}/autofix/state-conflicts/1`, {
        category: 'other',
        severity: 'medium',
        entity: 'Mara Lindqvist',
        quote,
        explanation: `Widerspruch ${i + 1} zum Zustand der Figur.`,
        suggestion: '',
      })
    }
    await page.goto(`/projects/${slug}/book`)
    await page.getByRole('button', { name: tPattern('autofix.queue.proposeAll') }).click()
    await expect(page.getByText(tPattern('autofix.queue.batchRunning'))).toBeVisible()
    // The page polls every 30 seconds; poll once through the API (the fake batch ends at once).
    await api.call('GET', `/projects/${slug}/autofix/job`)
    await page.reload()
    await expect(page.getByText(tPattern('autofix.queue.batchEnded'))).toBeVisible()
    await expect(page.getByText(t('autofix.queue.queued'))).toBeHidden()
  })
})

test('generate the KDP texts and save them', async ({ page, api, request }) => {
  const slug = await newBook(api, request)
  await page.goto(`/projects/${slug}/marketing`)
  const copy = page.getByRole('button', { name: t('marketing.copy') })
  await expect(copy.first()).toBeDisabled()
  await page.getByRole('button', { name: t('marketing.generateAll') }).click()
  await expect(copy.first()).toBeEnabled({ timeout: 30_000 })
  await expect(page.getByText(tPattern('marketing.generatedAt')).first()).toBeVisible()
  const save = page.getByRole('button', { name: t('common.save'), exact: true }).last()
  if (await save.isEnabled()) {
    await save.click()
    await expect(save).toBeDisabled()
  }
  await page.reload()
  await expect(copy.first()).toBeEnabled()
})

test('run the logic review as a batch at half price', async ({ page, api, request }) => {
  const slug = await newBook(api, request)
  await page.goto(`/projects/${slug}/book`)
  await page.getByRole('checkbox', { name: t('book.withClaude') }).check()
  // A batch by default; switching it off is remembered in the browser
  const batch = page.getByRole('checkbox', { name: t('book.reviewBatch') })
  await expect(batch).toBeChecked()
  await batch.uncheck()
  await page.reload()
  await page.getByRole('checkbox', { name: t('book.withClaude') }).check()
  await expect(batch).not.toBeChecked()
  await batch.check()
  await page.getByRole('button', { name: t('book.runReview') }).click()
  // The offline fake ends every batch on the first poll; the job polls it in the background
  await expect(page.getByRole('button', { name: t('book.runReview') })).toBeEnabled({ timeout: 60_000 })
  await expect(page.getByText(tPattern('book.reviewedAt'))).toBeVisible()
  await expect(page.getByRole('heading', { name: t('book.continuity') })).toBeVisible()
})
