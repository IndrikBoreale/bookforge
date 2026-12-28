// Every genre has a local style model; related genres share one of six families.
import { expect, t, test } from './fixtures.ts'

const FAMILIES = ['fantasy', 'scifi', 'suspense', 'romance', 'literary', 'light']

test('the system status lists only running style models', async ({ page }) => {
  await page.goto('/settings')
  const row = page.locator('dt', { hasText: t('status.styleModel') }).locator('xpath=following-sibling::dd[1]')
  // No style model server runs offline: one short note instead of a list per family
  await expect(row).toHaveText(t('status.styleModelOff'))
})

test('the style model page offers every family', async ({ page }) => {
  await page.goto('/style-model')
  const select = page.getByRole('combobox', { name: t('styleModel.genre') })
  await expect(select.locator('option')).toHaveText(FAMILIES.map((f) => t(`styleFamily.${f}`)))
  await select.selectOption('suspense')
  // The training command names the family and its own data folder
  await expect(page.getByText('--genre suspense --data ../data/finetune/de-suspense')).toBeVisible()
})
