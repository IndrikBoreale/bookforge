// Whole-book review with the fix queue (TD-010) and the KDP texts (TD-004) on the seeded demo.
import { DEMO, expect, t, tPattern, test } from './fixtures.ts'

test.beforeEach(async ({ api }) => {
  await api.approveChapter(DEMO.project, 1)
})

test('review the whole book and let Claude propose fixes', async ({ page }) => {
  await page.goto(`/projects/${DEMO.project}/book`)
  await page.getByRole('checkbox', { name: t('book.withClaude') }).check()
  await page.getByRole('button', { name: t('book.runReview') }).click()
  await expect(page.getByText(tPattern('book.reviewedAt'))).toBeVisible({ timeout: 30_000 })
  await expect(page.getByRole('heading', { name: t('book.continuity') })).toBeVisible()

  // The findings fill the fix queue and "propose all" runs. The fake's answers cannot match a
  // real passage, so the run ends with findings it could not propose (see the PR's follow-ups).
  const proposeAll = page.getByRole('button', { name: tPattern('autofix.queue.proposeAll') })
  await expect(proposeAll).toBeEnabled()
  await proposeAll.click()
  await expect(page.getByText(tPattern('autofix.queue.proposed'))).toBeVisible()
  await expect(proposeAll).toBeEnabled()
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
