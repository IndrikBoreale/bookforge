// Content notes: rate the chapters over the Batch API (offline fake), read the age
// recommendation and switch the export page on and off; on the seeded demo.
import { DEMO, expect, pollUntil, t, tPattern, test } from './fixtures.ts'

const notes = `/projects/${DEMO.project}/content-notes`

test.afterEach(async ({ api }) => {
  // Other specs export the demo: leave the page off
  await api.call('PUT', notes, { export: false, text: '' })
})

test('rate all chapters and add the content notes page', async ({ page }) => {
  await page.clock.install()
  await page.goto(`/projects/${DEMO.project}/book-info`)
  const card = page.locator('.content-notes')
  if (!(await card.isVisible())) await page.getByRole('button', { name: t('contentNotes.title') }).click()

  // The demo has one drafted chapter, so the button counts one chapter to rate
  const run = page.getByRole('button', { name: tPattern('contentNotes.run', 'one') })
  await expect(run).toBeEnabled()
  await run.click()
  // The offline fake ends every batch on the first poll
  await pollUntil(page, () =>
    expect(card.getByText(tPattern('contentNotes.minAge'))).toBeVisible({ timeout: 1_000 }),
  )
  // Nothing left to rate
  await expect(run).toBeDisabled()
  await expect(card.getByRole('columnheader', { name: t('contentNotes.short.violence') })).toBeVisible()

  await card.getByRole('checkbox', { name: t('contentNotes.export') }).check()
  await expect(card.getByRole('textbox', { name: t('contentNotes.pageText') })).toBeVisible()
  await card.getByRole('checkbox', { name: t('contentNotes.export') }).uncheck()
  await expect(card.getByRole('textbox', { name: t('contentNotes.pageText') })).toBeHidden()

  // The KDP texts tab shows the same recommendation
  await page.goto(`/projects/${DEMO.project}/marketing`)
  const rating = page.locator('.marketing-rating')
  await expect(rating.getByRole('heading', { name: t('marketing.rating.heading') })).toBeVisible()
  await expect(rating.getByText(tPattern('contentNotes.minAge'))).toBeVisible()
})
