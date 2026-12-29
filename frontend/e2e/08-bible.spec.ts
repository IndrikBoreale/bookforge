// Story Bible of a book and of a series: one form at the top for adding and editing (#268).
import { DEMO, expect, t, test, unfold } from './fixtures.ts'
import type { Locator, Page } from '@playwright/test'

/** The add/edit form above the list. */
const entityForm = (page: Page) => page.locator('form.entity-form')

async function fill(form: Locator, fields: { name?: string; aliases?: string; description?: string }) {
  if (fields.name !== undefined) await form.getByRole('textbox', { name: t('bible.name'), exact: true }).fill(fields.name)
  if (fields.aliases !== undefined) await form.getByRole('textbox', { name: t('bible.aliases'), exact: true }).fill(fields.aliases)
  if (fields.description !== undefined)
    await form.getByRole('textbox', { name: t('bible.description'), exact: true }).fill(fields.description)
}

const entry = (page: Page, name: string) =>
  page.locator('ul.entity-list > li').filter({ has: page.getByText(name, { exact: true }) })

test('add, edit, confirm and delete entries of a book Bible', async ({ page, api }) => {
  const slug = await api.newProject('Bible')
  await api.call('POST', `/projects/${slug}/bible`, {
    type: 'place',
    name: 'Skarvik',
    description: 'Ein Hafen.',
    status: 'proposed',
  })
  await page.goto(`/projects/${slug}/bible`)

  // A new entry takes the type of the filter.
  await page.getByRole('combobox', { name: t('bible.filter') }).selectOption('character')
  await page.getByRole('button', { name: t('bible.add') }).click()
  const form = entityForm(page)
  await expect(form.getByRole('combobox', { name: t('bible.type'), exact: true })).toHaveValue('character')
  await fill(form, { name: 'Mara Lindqvist', aliases: 'Mara, die Wärterin', description: 'Hütet den Leuchtturm.' })
  await form.getByRole('textbox', { name: t('bible.attributes'), exact: true }).fill('Alter: 34')
  await form.getByRole('button', { name: t('common.save') }).click()
  await expect(form).toBeHidden()
  const mara = entry(page, 'Mara Lindqvist')
  await expect(mara).toContainText('(Mara, die Wärterin)')
  await expect(mara).toContainText('34')

  // Editing fills the form with the entry, aliases and attributes as text.
  await mara.getByRole('button', { name: t('common.edit') }).click()
  await expect(form.getByRole('textbox', { name: t('bible.aliases'), exact: true })).toHaveValue('Mara, die Wärterin')
  await expect(form.getByRole('textbox', { name: t('bible.attributes'), exact: true })).toHaveValue('Alter: 34')
  await fill(form, { name: 'Mara Lind' })
  await form.getByRole('button', { name: t('common.save') }).click()
  await expect(form).toBeHidden()
  await expect(entry(page, 'Mara Lind')).toBeVisible()

  // The proposed place shows under all types and can be confirmed.
  await page.getByRole('combobox', { name: t('bible.filter') }).selectOption('all')
  const place = entry(page, 'Skarvik')
  await expect(place.getByText(t('common.proposed'))).toBeVisible()
  await place.getByRole('button', { name: t('common.confirm'), exact: true }).click()
  await expect(place.getByText(t('common.proposed'))).toBeHidden()

  // Deleting the entry that is open in the form closes the form.
  await entry(page, 'Mara Lind').getByRole('button', { name: t('common.edit') }).click()
  await expect(form).toBeVisible()
  await entry(page, 'Mara Lind').getByRole('button', { name: t('common.delete') }).click()
  await expect(entry(page, 'Mara Lind')).toHaveCount(0)
  await expect(form).toBeHidden()
})

test('add, edit and delete entries of a series Bible', async ({ page }) => {
  const name = `Orden ${Date.now().toString(36)}`
  await page.goto(`/series/${DEMO.series}`)
  await unfold(page, 'series.bibleHeading')
  await page.getByRole('button', { name: t('bible.add') }).click()
  const form = entityForm(page)
  await form.getByRole('combobox', { name: t('bible.type'), exact: true }).selectOption('organization')
  await fill(form, { name, aliases: 'Die Wächter', description: 'Ein alter Orden.' })
  await form.getByRole('spinbutton', { name: t('series.firstVolume'), exact: true }).fill('2')
  await form.getByRole('button', { name: t('common.save') }).click()
  await expect(form).toBeHidden()
  const item = entry(page, name)
  await expect(item).toContainText('(Die Wächter)')
  await expect(item).toContainText(t('series.fromVolume', { number: 2 }))

  await item.getByRole('button', { name: t('common.edit') }).click()
  await expect(form.getByRole('textbox', { name: t('bible.aliases'), exact: true })).toHaveValue('Die Wächter')
  await fill(form, { description: 'Ein sehr alter Orden.' })
  await form.getByRole('button', { name: t('common.save') }).click()
  await expect(form).toBeHidden()
  await expect(item).toContainText('Ein sehr alter Orden.')

  await item.getByRole('button', { name: t('common.delete') }).click()
  await expect(entry(page, name)).toHaveCount(0)
})
