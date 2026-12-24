// Editorial comments for all chapters over the Batch API (#304), on the seeded demo.
import { DEMO, expect, pollUntil, t, tPattern, test } from './fixtures.ts'

test('review all chapters as a batch and read the comment in the chapter', async ({ page }) => {
  await page.clock.install()
  await page.goto(`/projects/${DEMO.project}/book`)
  const run = page.getByRole('button', { name: t('craft.batch.run') })
  await run.click()
  // The offline fake ends every batch on the first poll; the job stores the comments
  await pollUntil(page, () =>
    expect(page.getByText(tPattern('craft.batch.done'))).toBeVisible({ timeout: 1_000 }),
  )
  await expect(run).toBeEnabled()

  // Every chapter has a current comment now: a second run has nothing to do
  await run.click()
  await expect(page.getByText(t('errors.craft.nothing_to_review'))).toBeVisible()

  // Measuring the chapter shows the stored comment without a new call
  await page.goto(`/projects/${DEMO.project}/chapters/1?panel=craft`)
  await page.getByRole('button', { name: t('craft.analyze') }).click()
  await expect(page.getByRole('heading', { name: t('craft.reviewHeading') })).toBeVisible()
})
