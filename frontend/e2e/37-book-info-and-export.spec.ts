// What connects Book info and Export: the preflight follows the book info and accepted suggestions;
// one export at a time; the English edition. The review and the preflight are in 38-areas.
// The cover is in 36-covers, the fix queue after a review in 03-book, saving on leaving in 27-leaving-forms.
import type { Page } from '@playwright/test'
import { type Api, expect, hold, openTab, SCRIPT, t, test } from './fixtures.ts'

const field = (page: Page, key: string) => page.getByRole('textbox', { name: t(key), exact: true })
const button = (page: Page, key: string) => page.getByRole('button', { name: t(key), exact: true })
const card = (page: Page, heading: string) =>
  page.locator('section').filter({ has: page.getByRole('heading', { name: t(heading), exact: true }) })

/** A book that can be exported: an author and one approved chapter. */
async function readyBook(api: Api): Promise<string> {
  const slug = await api.newProject('Buch-Tab')
  await api.call('PATCH', `/projects/${slug}`, { book: { author: 'Ada Autorin' } })
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Das Feuer', brief: 'Mara am Turm.' })
  await api.call('POST', `/projects/${slug}/chapters/1/plan/approve`)
  await api.call('PUT', `/projects/${slug}/chapters/1/content`, { content: 'Mara hielt das Licht am Brennen.' })
  await api.approveChapter(slug, 1)
  return slug
}

test('saving the book info shows a refusal in the form and renews the preflight', async ({ page, api }) => {
  const slug = await api.newProject('Buch-Tab')
  const noAuthor = page.getByText(t('errors.export.no_author'))
  await page.goto(`/projects/${slug}/export`)
  await expect(noAuthor).toBeVisible()
  await openTab(page, 'bookInfo')
  const info = card(page, 'book.info')
  const save = info.getByRole('button', { name: t('common.save'), exact: true })

  await field(page, 'book.author').fill('Ada Autorin')
  const held = await hold(page, 'PATCH', `/projects/${slug}`)
  await save.click()
  await held.arrived
  await expect(save).toBeDisabled()
  await held.fail()
  await expect(info.getByText(t('errors.llm.empty'))).toBeVisible()
  await expect(field(page, 'book.author')).toHaveValue('Ada Autorin')

  await save.click()
  await expect(info.getByText(t('common.saved'), { exact: true })).toBeVisible()
  await expect(info.getByText(t('errors.llm.empty'))).toBeHidden()
  await openTab(page, 'export')
  await expect(page.getByText(t('errors.export.no_imprint'))).toBeVisible()
  await expect(noAuthor).toBeHidden()
})

test('leaving does not save book info without the required author', async ({ page, api }) => {
  const slug = await api.newProject('Buch-Tab')
  await page.goto(`/projects/${slug}/book-info`)
  await field(page, 'book.subtitle').fill('Ungespeichert')
  await page.getByRole('complementary').getByRole('link', { name: t('nav.library'), exact: true }).click()
  const question = page.getByRole('alertdialog', { name: t('leave.title') })
  await question.getByRole('button', { name: t('leave.save'), exact: true }).click()
  await expect(question.getByRole('alert')).toHaveText(t('errors.leave.invalid', { field: t('book.author') }))
  await question.getByRole('button', { name: t('leave.stay'), exact: true }).click()
  await expect(page).toHaveURL(`/projects/${slug}/book-info`)
  await expect(field(page, 'book.subtitle')).toHaveValue('Ungespeichert')
})

test('an accepted suggestion renews the preflight and keeps what was typed into other fields', async ({ page, api }) => {
  const slug = await api.newProject('Buch-Tab', `${SCRIPT}\n# Impressum\n\nAda Autorin, Hafenweg 1, Skarvik\n`)
  await expect
    .poll(async () => (await api.call<{ fields: { imprint?: string } } | null>('GET', `/projects/${slug}/prefill`))?.fields.imprint)
    .toContain('Hafenweg 1')
  await page.goto(`/projects/${slug}/book-info`)
  await field(page, 'book.subtitle').fill('Ungespeichert')
  await field(page, 'book.imprint').fill('Wird ersetzt')

  const suggestion = page.locator('.prefill-list').getByRole('listitem').filter({ hasText: 'Hafenweg 1' })
  await suggestion.getByRole('button', { name: t('prefill.accept'), exact: true }).click()
  await expect(field(page, 'book.imprint')).toHaveValue(/Hafenweg 1/)
  await expect(field(page, 'book.subtitle')).toHaveValue('Ungespeichert')
  const { book } = await api.call<{ book: { subtitle: string } }>('GET', `/projects/${slug}`)
  expect(book.subtitle).toBe('')

  await openTab(page, 'export')
  await page.getByRole('alertdialog', { name: t('leave.title') }).getByRole('button', { name: t('leave.discard'), exact: true }).click()
  await expect(page.getByText(t('errors.export.no_author'))).toBeVisible()
  await expect(page.getByText(t('errors.export.no_imprint'))).toBeHidden()
})

test('one export at a time', async ({ page, api }) => {
  const slug = await readyBook(api)
  await page.goto(`/projects/${slug}/export`)
  const exports = ['book.exportDocx', 'book.exportEpub', 'book.exportMd'].map((key) => button(page, key))
  for (const format of exports) await expect(format).toBeEnabled()

  const exporting = await hold(page, 'POST', `/projects/${slug}/book/export/docx`)
  await exports[0].click()
  await exporting.arrived
  await expect(button(page, 'book.exporting')).toBeDisabled()
  for (const format of exports.slice(1)) await expect(format).toBeDisabled()
  const download = page.waitForEvent('download')
  await exporting.release()
  await download
  for (const format of exports) await expect(format).toBeEnabled()
})

test('create the English edition and open it again from the book', async ({ page, api }) => {
  const slug = await api.newProject('Buch-Tab')
  await page.goto(`/projects/${slug}/export`)
  await button(page, 'translation.create').click()
  await expect(page).toHaveURL(/\/translation$/)
  const edition = new URL(page.url()).pathname
  expect(edition).not.toContain(`/${slug}/`)
  await page.goto(`/projects/${slug}/export`)
  await card(page, 'translation.englishEdition').getByRole('link', { name: t('translation.open'), exact: true }).click()
  await expect(page).toHaveURL(edition)
})
