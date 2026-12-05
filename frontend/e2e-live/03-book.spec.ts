// Live: the whole-book review of two hand-written chapters finds the planted contradiction (eye
// colour), a fix proposal locates the real passage, accepting it changes the chapter and the
// verification runs ("Erneut prüfen" when it was skipped). Then the KDP texts.
// Replaces TD-020 (#152), the immediate path of TD-010 (#118) and TD-004 (#112); covers the
// offline gap #246.
import { CHAPTER_1, CHAPTER_2, OUTLINE, SCRIPT } from './story.ts'
import { GERMAN, countWords, expect, t, tPattern, test } from './fixtures.ts'

test.describe.configure({ mode: 'serial' })

let slug = ''

test('review the book, accept a located fix and verify it', async ({ page, api }) => {
  slug = await api.liveProject('Live: Gesamtprüfung', SCRIPT)
  await api.prepareScript(slug)
  await api.plan(slug, OUTLINE)
  await api.writeAndApprove(slug, 1, CHAPTER_1)
  await api.writeAndApprove(slug, 2, CHAPTER_2)

  await page.goto(`/projects/${slug}/book`)
  await page.getByRole('checkbox', { name: t('book.withClaude') }).check()
  await page.getByRole('button', { name: t('book.runReview') }).click()
  await expect(page.getByText(tPattern('book.reviewedAt'))).toBeVisible({ timeout: 10 * 60_000 })

  // Fewer than five findings: the proposals are made right away, not as a batch.
  const proposeAll = page.getByRole('button', { name: tPattern('autofix.queue.proposeAll') })
  await proposeAll.click()
  await expect(page.getByText(tPattern('autofix.queue.proposed'))).toBeVisible({
    timeout: 10 * 60_000,
  })
  await expect(page.getByText(t('autofix.queue.proposed', { n: 0 }))).toBeHidden()

  // Open the chapter whose proposal has edits and accept it.
  const accept = page.getByRole('button', { name: t('autofix.accept') })
  let fixed = 0
  for (const number of [2, 1]) {
    await page.goto(`/projects/${slug}/chapters/${number}`)
    await expect(page.getByRole('textbox', { name: t('chapter.text') })).not.toBeEmpty()
    if ((await accept.count()) > 0) {
      fixed = number
      break
    }
  }
  expect(fixed, 'a proposal with a located edit').toBeGreaterThan(0)
  const before = await api.content(slug, fixed)
  await accept.first().click()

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
  await expect(page.getByText(t('autofix.fixedIssues'))).toBeVisible()
  expect(await api.content(slug, fixed)).not.toBe(before)
  // The planted contradiction is gone: the book no longer gives Mara two eye colours.
  const texts = [await api.content(slug, 1), await api.content(slug, 2)].join('\n')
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
