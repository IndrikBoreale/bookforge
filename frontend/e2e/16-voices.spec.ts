// Voice profiles: suggest one in the Story Bible, save it, and check a chapter's dialogue with
// it (offline fake); on the seeded demo.
import { DEMO, expect, t, tPattern, test } from './fixtures.ts'

const NAME = 'Mara Lindqvist'
type Entry = { id: number; name: string }

test.beforeEach(async ({ api }) => {
  // Suggestions read approved chapters only
  await api.approveChapter(DEMO.project, 1)
})

test('suggest and save a voice profile, then check the dialogue', async ({ page, api }) => {
  await page.goto(`/projects/${DEMO.project}/bible`)
  const entry = page
    .locator('ul.entity-list > li')
    .filter({ has: page.getByText(NAME, { exact: true }) })
  await entry.getByRole('button', { name: t('voices.add') }).click()
  const form = page.getByRole('form', { name: t('voices.formLabel', { name: NAME }) })
  await form.getByRole('button', { name: t('voices.suggest') }).click()
  const style = form.getByRole('textbox', { name: t('voices.style') })
  await expect(style).not.toHaveValue('')
  await style.fill('Knapp und trocken.')
  await form.getByRole('button', { name: t('common.save') }).click()
  await expect(form).toBeHidden()
  await expect(entry).toContainText('Knapp und trocken.')

  await page.goto(`/projects/${DEMO.project}/chapters/1?panel=check`)
  await page.getByRole('button', { name: t('voices.check') }).click()
  await expect(
    page.getByText(tPattern('voices.found', 'one')).or(page.getByText(tPattern('voices.found', 'other'))),
  ).toBeVisible()
  // The findings are listed with the chapter's open issues
  await expect(page.getByText(t('autofix.source.voice'), { exact: true }).first()).toBeVisible()

  // Leave the demo as it was for the other specs
  const bible = await api.call<Entry[]>('GET', `/projects/${DEMO.project}/bible`)
  const id = bible.find((e) => e.name === NAME)!.id
  await api.call('PATCH', `/projects/${DEMO.project}/bible/${id}`, { voice: {} })
})
