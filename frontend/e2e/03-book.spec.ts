// Whole-book review with the fix queue (TD-010), proposing, accepting and verifying a fix (TD-020,
// issue #246), the batch path of "propose all", the KDP texts (TD-004) and the logic review as a
// batch, on the seeded demo.
import { DEMO, expect, t, tPattern, test } from './fixtures.ts'

test.beforeEach(async ({ api }) => {
  await api.approveChapter(DEMO.project, 1)
})

// The fake quotes sentences of the chapter text it is given (app/llm/fake.py QUOTE_FIELDS), so
// its findings can be located and proposed like real ones (issue #246).
const QUOTES = [
  'Der Wind trug den Geruch von Salz und Tang über die Klippen.',
  'Mara Lindqvist stieg die Wendeltreppe hinauf und zählte die Stufen.',
  'Unten im Hafen von Skarvik schaukelten die Boote im letzten Licht.',
  'Sie legte die Hand auf das kalte Glas der Lampe und wartete.',
  'Irgendwo jenseits des Nebels antwortete ein Horn, tief und fremd.',
]

// The fix flow builds on the review's findings, so the tests run in order.
test.describe.configure({ mode: 'serial' })

test('review the whole book and let Claude propose fixes', async ({ page }) => {
  await page.goto(`/projects/${DEMO.project}/book`)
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
  const budget = `/projects/${DEMO.project}/costs/budget`
  // A used-up budget skips the check on accept; the card then offers to run it again.
  await api.call('PUT', budget, { limit_usd: 0 })
  try {
    // Whole-book issues are listed in the chapter's check panel (M30)
    await page.goto(`/projects/${DEMO.project}/chapters/1?panel=check`)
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
    await api.call('POST', `/projects/${DEMO.project}/autofix/state-conflicts/1`, {
      category: 'other',
      severity: 'medium',
      entity: 'Mara Lindqvist',
      quote,
      explanation: `Widerspruch ${i + 1} zum Zustand der Figur.`,
      suggestion: '',
    })
  }
  await page.goto(`/projects/${DEMO.project}/book`)
  await page.getByRole('button', { name: tPattern('autofix.queue.proposeAll') }).click()
  await expect(page.getByText(tPattern('autofix.queue.batchRunning'))).toBeVisible()
  // The page polls every 30 seconds; poll once through the API (the fake batch ends at once).
  await api.call('GET', `/projects/${DEMO.project}/autofix/job`)
  await page.reload()
  await expect(page.getByText(tPattern('autofix.queue.batchEnded'))).toBeVisible()
  await expect(page.getByText(t('autofix.queue.queued'))).toBeHidden()
})

test('generate the KDP texts and save them', async ({ page }) => {
  await page.goto(`/projects/${DEMO.project}/marketing`)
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

test('run the logic review as a batch at half price', async ({ page }) => {
  await page.goto(`/projects/${DEMO.project}/book`)
  await page.getByRole('checkbox', { name: t('book.withClaude') }).check()
  await page.getByRole('checkbox', { name: t('book.reviewBatch') }).check()
  await page.getByRole('button', { name: t('book.runReview') }).click()
  // The offline fake ends every batch on the first poll; the job polls it in the background
  await expect(page.getByRole('button', { name: t('book.runReview') })).toBeEnabled({ timeout: 60_000 })
  await expect(page.getByText(tPattern('book.reviewedAt'))).toBeVisible()
  await expect(page.getByRole('heading', { name: t('book.continuity') })).toBeVisible()
})
