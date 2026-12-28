// Appendices of the export: switch on the character list, write an own line, let Claude write
// spoiler-free lines (offline fake), go back to the Bible text; on the seeded demo.
import { DEMO, expect, t, test } from './fixtures.ts'

const appendix = `/projects/${DEMO.project}/appendix`
const OFF = { settings: { characters: false, places: false, glossary: false, previously: false } }

test.beforeEach(async ({ api }) => {
  await api.approveChapter(DEMO.project, 1)
})

test.afterEach(async ({ api }) => {
  // Other specs export the demo: leave the appendices off
  await api.call('PUT', appendix, OFF)
})

test('choose appendices, edit an entry and let Claude write spoiler-free', async ({ page }) => {
  await page.goto(`/projects/${DEMO.project}/book-info`)
  const card = page.locator('.appendix-card')
  if (!(await card.isVisible())) await page.getByRole('button', { name: t('appendix.title') }).click()

  await card.getByRole('checkbox', { name: t('appendix.section.characters') }).check()
  await expect(card.getByRole('heading', { name: t('appendix.section.characters') })).toBeVisible()

  const text = card.getByRole('textbox', { name: t('appendix.text', { name: 'Mara Lindqvist' }) })
  await text.fill('Hütet den Leuchtturm von Skarvik.')
  await text.blur()
  await expect(card.getByRole('button', { name: t('appendix.reset') }).first()).toBeVisible()

  await card.getByRole('button', { name: t('appendix.generate') }).click()
  await expect(card.getByRole('button', { name: t('appendix.generate') })).toBeEnabled()
  await expect(card.locator('.error')).toHaveCount(0)

  await card.getByRole('button', { name: t('appendix.reset') }).first().click()
  await expect(card.getByText(t('appendix.fromBible')).first()).toBeVisible()
})
