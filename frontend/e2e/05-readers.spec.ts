// Beta readers on the seeded demo (TD-011): suggested personas read the accepted chapter.
import { DEMO, expect, pollUntil, t, tPattern, test } from './fixtures.ts'

test.beforeEach(async ({ api }) => {
  await api.approveChapter(DEMO.project, 1)
})

test('let suggested beta readers read the book', async ({ page }) => {
  await page.clock.install()
  await page.goto(`/projects/${DEMO.project}/beta-readers`)
  const start = page.getByRole('button', { name: t('betaReaders.run.start') })
  await expect(start).toBeDisabled()
  await page.getByRole('button', { name: t('betaReaders.suggest') }).click()
  await expect(start).toBeEnabled()
  await start.click()
  await pollUntil(page, () =>
    expect(page.getByText(t('betaReaders.status.ended'))).toBeVisible({ timeout: 1_000 }),
  )
  await expect(page.getByText(tPattern('betaReaders.run.read')).first()).toBeVisible()
})
