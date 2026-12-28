// Live: the whole-book review of two hand-written chapters finds the planted contradiction (eye
// colour), a fix proposal locates the real passage, accepting it changes the chapter and the
// verification runs ("Erneut prüfen" when it was skipped). Then the KDP texts.
// Replaces TD-020 (#152), the immediate path of TD-010 (#118) and TD-004 (#112); covers the
// offline gap #246.
import { CHAPTER_1, CHAPTER_2, OUTLINE, SCRIPT } from './story.ts'
import { GERMAN, countWords, expect, t, tPattern, test } from './fixtures.ts'

test.describe.configure({ mode: 'serial' })

let slug = ''

type Queue = { items: { issue_id: number; chapters: number[]; explanation: string }[] }
type Fix = { edits: unknown[] } | null

test('review the book, accept a located fix and verify it', async ({ page, api }) => {
  test.setTimeout(75 * 60_000) // Five findings or more are proposed through the Batch API
  slug = await api.liveProject('Live: Gesamtprüfung', SCRIPT)
  await api.prepareScript(slug)
  await api.plan(slug, OUTLINE)
  await api.writeAndApprove(slug, 1, CHAPTER_1)
  await api.writeAndApprove(slug, 2, CHAPTER_2)

  await page.goto(`/projects/${slug}/book`)
  await page.getByRole('checkbox', { name: t('book.withClaude') }).check()
  // The review is a batch by default, which may take an hour: here Claude answers right away.
  await page.getByRole('checkbox', { name: t('book.reviewBatch') }).uncheck()
  await page.getByRole('button', { name: t('book.runReview') }).click()
  await expect(page.getByText(tPattern('book.reviewedAt'))).toBeVisible({ timeout: 10 * 60_000 })

  // Fewer than five findings are proposed right away, more of them as a batch.
  const proposeAll = page.getByRole('button', { name: tPattern('autofix.queue.proposeAll') })
  await expect(proposeAll, 'the review has findings').toBeVisible()
  await proposeAll.click()
  const proposed = page.getByText(tPattern('autofix.queue.proposed'))
  const batchRunning = page.getByText(tPattern('autofix.queue.batchRunning'))
  await expect(proposed.or(batchRunning)).toBeVisible({ timeout: 10 * 60_000 })
  if (await batchRunning.isVisible()) {
    await expect(page.getByText(tPattern('autofix.queue.batchEnded'))).toBeVisible({
      timeout: 50 * 60_000,
    })
  }

  // The planted contradiction is among the findings, and a proposal for it has located edits.
  const { items } = await api.call<Queue>('GET', `/projects/${slug}/autofix/queue`)
  const planted = items.filter((item) => /auge/i.test(item.explanation))
  expect(planted.length, 'the review finds the two eye colours').toBeGreaterThan(0)
  let finding: Queue['items'][number] | undefined
  for (const item of planted) {
    const fix = await api.call<Fix>('GET', `/projects/${slug}/autofix/issues/${item.issue_id}`)
    if (fix?.edits.length) {
      finding = item
      break
    }
  }
  if (!finding) throw new Error('No proposal for the eye colours has a located edit')

  // Its card is in the check panel of each chapter it concerns; accept the fix there.
  const both = async () => [await api.content(slug, 1), await api.content(slug, 2)].join('\n')
  const before = await both()
  await page.goto(`/projects/${slug}/chapters/${finding.chapters[0]}?panel=check`)
  const card = page.getByRole('listitem').filter({ hasText: finding.explanation })
  const accept = card.getByRole('button', { name: t('autofix.accept') })
  await expect(accept).toBeEnabled()
  await accept.click()

  // Verification runs after accepting; if it was skipped, "Erneut prüfen" runs it (TD-020).
  const verdict = page
    .getByText(t('autofix.verify.resolved'), { exact: true })
    .or(page.getByText(t('autofix.verify.unresolved'), { exact: true }))
  const again = page.getByRole('button', { name: t('autofix.verify.again') })
  await expect(verdict.or(again).first()).toBeVisible({ timeout: 5 * 60_000 })
  if (await again.isVisible()) {
    await again.click()
    await expect(verdict.first()).toBeVisible({ timeout: 5 * 60_000 })
  }
  // An unresolved finding is open again instead.
  await expect(
    page.getByRole('heading', { name: t('autofix.fixedIssues') }),
    'the finding counts as fixed',
  ).toBeVisible()
  const texts = await both()
  expect(texts, 'the fix changes the text').not.toBe(before)
  // The planted contradiction is gone: the book no longer gives Mara two eye colours.
  const colours = ['blau', 'grün'].filter((c) => new RegExp(`${c}e[nm]? Augen`).test(texts))
  expect(colours.length, 'eye colours left after the fix').toBeLessThan(2)
})

test('generate the KDP texts', async ({ page, api }) => {
  test.skip(!slug, 'needs the reviewed project')
  await page.goto(`/projects/${slug}/marketing`)
  const copy = page.getByRole('button', { name: t('marketing.copy') })
  await page.getByRole('button', { name: t('marketing.generateAll') }).click()
  await expect(copy.first()).toBeEnabled({ timeout: 5 * 60_000 })

  type Texts = { texts: { blurb: string; tagline: string; keywords: string[] } }
  const { texts } = await api.call<Texts>('GET', `/projects/${slug}/marketing`)
  expect(texts.blurb.length).toBeGreaterThan(300)
  expect(countWords(texts.blurb, GERMAN), 'blurb in the book language').toBeGreaterThan(5)
  expect(texts.blurb).toContain('Mara')
  expect(texts.tagline.length).toBeGreaterThan(10)
  expect(texts.keywords.length).toBeGreaterThanOrEqual(5)
})
