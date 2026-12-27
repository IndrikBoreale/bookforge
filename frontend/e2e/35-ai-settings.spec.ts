// Model and effort per function (M32) on the Costs page: what a refused and a successful save show.
import { expect, t, test } from './fixtures.ts'

test('a refusal marks its field and goes away with the next change', async ({ page }) => {
  const clarify = t('costs.profiles.clarify')
  const draft = t('costs.profiles.draft')
  await page.goto('/costs')
  await page.getByRole('button', { name: t('costs.advanced') }).click()
  const card = page.locator('section', { has: page.getByRole('heading', { name: t('costs.advanced') }) })
  const effort = card.getByRole('combobox', { name: t('costs.aiEffortLabel', { name: clarify }) })
  const model = card.getByRole('combobox', { name: t('costs.aiModelLabel', { name: draft }) })
  const save = card.getByRole('button', { name: t('common.save') })

  // Too high for this function: the cursor goes to the effort menu
  await effort.selectOption('high')
  await save.click()
  await expect(card.getByRole('alert')).toBeVisible()
  await expect(effort).toBeFocused()
  await effort.selectOption('low')
  await expect(card.getByRole('alert')).toBeHidden()
  await expect(effort).not.toHaveAttribute('aria-invalid')
  await effort.selectOption('')

  // A wrong model: the cursor goes to the model, although the code names the effort too
  await model.fill('claude-haiku-4-5')
  await save.click()
  await expect(model).toBeFocused()
  await model.fill('')
  await expect(card.getByRole('alert')).toBeHidden()

  // "Saved" stands until something else happens
  await effort.selectOption('low')
  await save.click()
  await expect(card.getByText(t('common.saved'))).toBeVisible()
  await card.getByRole('button', { name: t('costs.aiResetLabel', { name: clarify }) }).click()
  await expect(card.getByText(t('common.saved'))).toBeHidden()
  await expect(effort).toHaveValue('')
})
