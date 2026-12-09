// Cover briefing and A+ content in the KDP texts tab: generate with the offline fake, edit and
// save; on the seeded demo.
import { DEMO, expect, t, test } from './fixtures.ts'

test.beforeEach(async ({ api }) => {
  // KDP texts need chapter summaries, written on approval
  await api.approveChapter(DEMO.project, 1)
})

test('generate, edit and save the cover briefing and A+ content', async ({ page }) => {
  await page.goto(`/projects/${DEMO.project}/marketing`)

  const cover = page.locator('.marketing-creative').filter({
    has: page.getByRole('heading', { name: t('marketing.field.cover_brief') }),
  })
  await cover.getByRole('button', { name: t('marketing.generate') }).click()
  const prompt = cover.getByRole('textbox', { name: t('marketing.cover.image_prompt') })
  await expect(prompt).not.toHaveValue('')

  const mood = cover.getByRole('textbox', { name: t('marketing.cover.mood') })
  await mood.fill('Kalt und still.')
  await expect(cover.getByText(t('marketing.unsaved'))).toBeVisible()
  await cover.getByRole('button', { name: t('common.save') }).click()
  await expect(cover.getByText(t('marketing.unsaved'))).toBeHidden()
  await page.reload()
  await expect(
    page
      .locator('.marketing-creative')
      .first()
      .getByRole('textbox', { name: t('marketing.cover.mood') }),
  ).toHaveValue('Kalt und still.')

  const aplus = page.locator('.marketing-creative').filter({
    has: page.getByRole('heading', { name: t('marketing.field.aplus') }),
  })
  await aplus.getByRole('button', { name: t('marketing.generate') }).click()
  await expect(aplus.getByText(t('marketing.aplus.module', { n: 1 }))).toBeVisible()
})
