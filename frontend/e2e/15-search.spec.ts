// Book-wide search: a hit opens the chapter at exactly that occurrence, not at the first one.
import { expect, t, test } from './fixtures.ts'

const TEXT = 'Mara stieg hinauf. Jonas rief nach Mara. Dann schwieg Mara.'

test('a search hit opens its own occurrence', async ({ page, api }) => {
  const slug = await api.newProject('Suche: Treffer', '# Skript')
  await api.call('POST', `/projects/${slug}/chapters`, { brief: 'Eins' })
  await api.call('PUT', `/projects/${slug}/chapters/1/content`, { content: TEXT })
  await page.goto(`/projects/${slug}/search`)
  await page.getByRole('textbox', { name: t('search.query') }).fill('Mara')
  await page.getByRole('button', { name: t('search.search'), exact: true }).click()
  const hits = page.locator('.search-results').getByRole('link')
  await expect(hits).toHaveCount(3)
  await hits.nth(2).click()
  const editor = page.getByRole('textbox', { name: t('chapter.text') })
  await expect(editor).toHaveValue(TEXT)
  await expect
    .poll(() => editor.evaluate((el) => (el as unknown as { selectionStart: number }).selectionStart))
    .toBe(TEXT.lastIndexOf('Mara'))
})
