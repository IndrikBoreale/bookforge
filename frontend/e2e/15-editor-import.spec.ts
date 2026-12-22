// Editor round trip: upload a Word file in the Book tab; a file without tracked changes is
// recognised as such. The placing of changes is covered by backend/tests/test_editor_import.py.
import { DEMO, expect, t, tPattern, test } from './fixtures.ts'

test.beforeEach(async ({ api }) => {
  await api.approveChapter(DEMO.project, 1)
  const project = await api.call<{ book: Record<string, unknown> }>('GET', `/projects/${DEMO.project}`)
  await api.call('PATCH', `/projects/${DEMO.project}`, { book: { ...project.book, author: 'Ada Autorin' } })
})

test('upload a returned Word file without tracked changes', async ({ page, request }) => {
  const exported = await request.post(`/api/projects/${DEMO.project}/book/export/docx`)
  expect(exported.ok()).toBeTruthy()

  await page.goto(`/projects/${DEMO.project}/book`)
  const card = page.locator('.editor-import')
  if (!(await card.isVisible())) await page.getByRole('button', { name: t('editorImport.title') }).click()
  await card.getByLabel(t('editorImport.file')).setInputFiles({
    name: 'lektorat.docx',
    mimeType: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    buffer: await exported.body(),
  })
  await expect(card.getByText(tPattern('editorImport.imported'))).toBeVisible()
  await expect(card.getByText(t('editorImport.noTracked'))).toBeVisible()
})
