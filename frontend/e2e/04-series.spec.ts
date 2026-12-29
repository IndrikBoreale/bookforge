// Series pages and the translation project of the seeded demo (TD-008).
import { DEMO, expect, t, tPattern, test, unfold, volumeAction } from './fixtures.ts'

test.beforeEach(async ({ api }) => {
  await api.approveChapter(DEMO.project, 1)
})

test('translate the approved chapters through glossary and batch', async ({ page }) => {
  await page.goto(`/projects/${DEMO.translation}/translation`)
  const start = page.getByRole('button', { name: t('translation.start') })
  await page.getByRole('button', { name: t('translation.generateGlossary') }).click()
  // Open glossary entries block the start until they are confirmed.
  await expect(start).toBeDisabled()
  await page.getByRole('button', { name: tPattern('translation.confirmAll') }).click()
  await expect(page.getByRole('button', { name: tPattern('translation.confirmAll') })).toBeHidden()
  await start.click()
  // The fake's batch ends at once; the status shows it after the next poll.
  const refresh = page.getByRole('button', { name: t('translation.refresh') })
  const ended = page.getByText(t('translation.ended'))
  await expect(refresh.or(ended).first()).toBeVisible()
  if (await refresh.isVisible()) await refresh.click()
  await expect(ended).toBeVisible()

  await page.getByRole('link', { name: t('translation.toChapters') }).click()
  await page.getByRole('link', { name: /Das Feuer|Platzhalter/ }).first().click()
  await expect(page.getByRole('textbox', { name: t('chapter.text') })).not.toBeEmpty()
  await page.getByRole('tab', { name: t('check.heading') }).click()
  await page.getByRole('button', { name: t('check.run') }).click()
  await expect(page.getByRole('button', { name: t('check.again') })).toBeVisible()
  await page.getByRole('button', { name: t('chapter.approve') }).click()
  await expect(page.getByRole('button', { name: t('chapter.reopen') })).toBeVisible()
})

test('write the recap of a volume and reorder the series', async ({ page }) => {
  await page.goto(`/series/${DEMO.series}`)
  const volumes = page.getByRole('listitem').filter({
    has: page.getByRole('button', { name: tPattern('series.volumeMenu') }),
  })
  await expect(volumes).toHaveCount(2)
  await volumeAction(volumes.first(), 'series.recap')
  await volumes.first().getByRole('button', { name: t('series.generateSummary') }).click()
  await expect(volumes.first().getByText(t('series.noSummary'))).toBeHidden()

  // An entry of the Series Bible that begins with the second volume
  await unfold(page, 'series.bibleHeading')
  await page.getByRole('button', { name: t('bible.add') }).click()
  const form = page.locator('form.entity-form')
  await form.getByRole('textbox', { name: t('bible.name') }).fill('Leuchtturm')
  await form.getByRole('spinbutton', { name: t('series.firstVolume') }).fill('2')
  await form.getByRole('button', { name: t('common.save') }).click()
  const lighthouse = page.getByRole('listitem').filter({ hasText: 'Leuchtturm' })
  await expect(lighthouse).toContainText(t('series.fromVolume', { number: 2 }))

  // The second volume moves to the front and stays there, and the entry goes with it.
  const secondTitle = await volumes.nth(1).getByRole('link').first().textContent()
  await volumeAction(volumes.nth(1), 'series.moveUp')
  await expect(volumes.first().getByRole('link').first()).toHaveText(secondTitle ?? '')
  await expect(lighthouse).toContainText(t('series.fromVolume', { number: 1 }))
  await page.reload()
  await expect(volumes.first().getByRole('link').first()).toHaveText(secondTitle ?? '')
})
