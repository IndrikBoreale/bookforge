// Paperback PDF for KDP Print: choose the trim size, create the PDF and read pages and spine
// width; typeset locally, no Claude call; on the seeded demo.
import { DEMO, expect, t, tPattern, test } from './fixtures.ts'

test.beforeEach(async ({ api }) => {
  await api.approveChapter(DEMO.project, 1)
  // The preflight needs an author name
  const project = await api.call<{ book: Record<string, unknown> }>('GET', `/projects/${DEMO.project}`)
  await api.call('PATCH', `/projects/${DEMO.project}`, { book: { ...project.book, author: 'Ada Autorin' } })
})

test('create the paperback PDF with a chosen trim size', async ({ page }) => {
  await page.goto(`/projects/${DEMO.project}/export`)
  const trim = page.getByRole('combobox', { name: t('print.trim') })
  await trim.selectOption('6x9')
  await expect(trim).toHaveValue('6x9')

  const download = page.waitForEvent('download')
  await page.getByRole('button', { name: t('print.export') }).click()
  expect((await download).suggestedFilename()).toMatch(/\.pdf$/)
  await expect(page.getByText(tPattern('print.result'))).toBeVisible()
  // A one-chapter demo is far below KDP's minimum
  await expect(page.getByText(t('print.warning.too_few_pages'))).toBeVisible()
})
