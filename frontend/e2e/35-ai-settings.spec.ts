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
  await effort.selectOption('xhigh')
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

test('a preset replaces the settings and asks before it drops own ones', async ({ page, api }) => {
  await api.call('DELETE', '/costs/ai-profiles')
  await page.goto('/costs')
  await page.getByRole('button', { name: t('costs.advanced') }).click()
  const card = page.locator('section', { has: page.getByRole('heading', { name: t('costs.advanced') }) })
  const preset = (name: string) => card.getByRole('button', { name: t(`costs.presets.${name}`), exact: true })
  const effort = card.getByRole('combobox', { name: t('costs.aiEffortLabel', { name: t('costs.profiles.draft') }) })
  const own = card.getByText(t('costs.presetOwn'))
  await expect(preset('balanced')).toHaveAttribute('aria-pressed', 'true')

  // Between presets nothing of one's own is lost, so nothing is asked
  await preset('economical').click()
  await expect(preset('economical')).toHaveAttribute('aria-pressed', 'true')
  await expect(effort).toHaveValue('medium')

  await effort.selectOption('low')
  await card.getByRole('button', { name: t('common.save') }).click()
  await expect(own).toBeVisible()

  // Declined first, then confirmed (instead of the fixture, which accepts every question)
  page.removeAllListeners('dialog')
  const questions: string[] = []
  page.on('dialog', (dialog) => {
    questions.push(dialog.message())
    void (questions.length === 1 ? dialog.dismiss() : dialog.accept())
  })
  await preset('balanced').click()
  await expect.poll(() => questions).toEqual([t('costs.presetConfirm')])
  await expect(effort).toHaveValue('low')
  await expect(own).toBeVisible()

  await preset('balanced').click()
  await expect(preset('balanced')).toHaveAttribute('aria-pressed', 'true')
  await expect(effort).toHaveValue('')
  await expect(own).toBeHidden()
})

test('a preset asks about settings made elsewhere and keeps focus and errors at its buttons', async ({ page, api }) => {
  await api.call('DELETE', '/costs/ai-profiles')
  await page.goto('/costs')
  await page.getByRole('button', { name: t('costs.advanced') }).click()
  const presets = page.getByRole('group', { name: t('costs.presetTitle') })
  const preset = (name: string) => presets.getByRole('button', { name: t(`costs.presets.${name}`), exact: true })
  await expect(preset('balanced')).toHaveAttribute('aria-pressed', 'true')

  // Chosen with the keyboard, the button keeps the focus
  await preset('best').press('Enter')
  await expect(preset('best')).toHaveAttribute('aria-pressed', 'true')
  await expect(preset('best')).toBeFocused()

  // Changed by another page after this one was loaded: asked, and declined
  await api.call('PATCH', '/costs/ai-profiles', { profiles: { clarify: { effort: 'low' } } })
  page.removeAllListeners('dialog')
  const questions: string[] = []
  page.on('dialog', (dialog) => {
    questions.push(dialog.message())
    void (questions.length === 1 ? dialog.dismiss() : dialog.accept())
  })
  await preset('economical').click()
  await expect(presets.getByText(t('costs.presetOwn'))).toBeVisible()
  expect(questions).toEqual([t('costs.presetConfirm')])
  await preset('economical').click()
  await expect(preset('economical')).toHaveAttribute('aria-pressed', 'true')

  await page.route('**/api/costs/ai-preset', (route) =>
    route.fulfill({ status: 502, json: { detail: { code: 'llm.empty', params: {} } } }),
  )
  await preset('balanced').click()
  await expect(presets.getByRole('alert')).toBeVisible()
})
