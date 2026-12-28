// What connects the parts of the Book tab: the preflight follows the book info, accepted suggestions
// and the review; review and export block each other; the English edition.
// The cover is in 36-covers, the fix queue after a review in 03-book, saving on leaving in 27-leaving-forms.
import type { Page } from '@playwright/test'
import { type Api, expect, hold, SCRIPT, t, tPattern, test } from './fixtures.ts'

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
  await page.goto(`/projects/${slug}/book`)
  const info = card(page, 'book.info')
  const save = info.getByRole('button', { name: t('common.save'), exact: true })
  await expect(page.getByText(t('errors.export.no_author'))).toBeVisible()

  await field(page, 'book.author').fill('Ada Autorin')
  const held = await hold(page, 'PATCH', `/projects/${slug}`)
  await save.click()
  await held.arrived
  await expect(save).toBeDisabled()
  await held.fail()
  await expect(info.getByText(t('errors.llm.empty'))).toBeVisible()
  await expect(field(page, 'book.author')).toHaveValue('Ada Autorin')
  await expect(page.getByText(t('errors.export.no_author'))).toBeVisible()

  await save.click()
  await expect(info.getByText(t('common.saved'), { exact: true })).toBeVisible()
  await expect(info.getByText(t('errors.llm.empty'))).toBeHidden()
  await expect(page.getByText(t('errors.export.no_author'))).toBeHidden()
})

test('leaving does not save book info without the required author', async ({ page, api }) => {
  const slug = await api.newProject('Buch-Tab')
  await page.goto(`/projects/${slug}/book`)
  await field(page, 'book.subtitle').fill('Ungespeichert')
  await page.getByRole('complementary').getByRole('link', { name: t('nav.library'), exact: true }).click()
  const question = page.getByRole('alertdialog', { name: t('leave.title') })
  await question.getByRole('button', { name: t('leave.save'), exact: true }).click()
  await expect(question.getByRole('alert')).toHaveText(t('errors.leave.invalid', { field: t('book.author') }))
  await question.getByRole('button', { name: t('leave.stay'), exact: true }).click()
  await expect(page).toHaveURL(`/projects/${slug}/book`)
  await expect(field(page, 'book.subtitle')).toHaveValue('Ungespeichert')
})

test('an accepted suggestion renews the preflight and keeps what was typed into other fields', async ({ page, api }) => {
  const slug = await api.newProject('Buch-Tab', `${SCRIPT}\n# Impressum\n\nAda Autorin, Hafenweg 1, Skarvik\n`)
  await expect
    .poll(async () => (await api.call<{ fields: { imprint?: string } } | null>('GET', `/projects/${slug}/prefill`))?.fields.imprint)
    .toContain('Hafenweg 1')
  await page.goto(`/projects/${slug}/book`)
  await expect(page.getByText(t('errors.export.no_imprint'))).toBeVisible()
  await field(page, 'book.subtitle').fill('Ungespeichert')
  await field(page, 'book.imprint').fill('Wird ersetzt')

  const suggestion = page.locator('.prefill-list').getByRole('listitem').filter({ hasText: 'Hafenweg 1' })
  await suggestion.getByRole('button', { name: t('prefill.accept'), exact: true }).click()
  await expect(field(page, 'book.imprint')).toHaveValue(/Hafenweg 1/)
  await expect(field(page, 'book.subtitle')).toHaveValue('Ungespeichert')
  await expect(page.getByText(t('errors.export.no_imprint'))).toBeHidden()
  const { book } = await api.call<{ book: { subtitle: string } }>('GET', `/projects/${slug}`)
  expect(book.subtitle).toBe('')
})

test('review and export block each other, and a finished review renews the preflight', async ({ page, api }) => {
  const slug = await readyBook(api)
  await page.goto(`/projects/${slug}/book`)
  const exports = ['book.exportDocx', 'book.exportEpub', 'book.exportMd'].map((key) => button(page, key))
  const review = button(page, 'book.runReview')
  for (const format of exports) await expect(format).toBeEnabled()

  const exporting = await hold(page, 'POST', `/projects/${slug}/book/export/docx`)
  await exports[0].click()
  await exporting.arrived
  await expect(review).toBeDisabled()
  await expect(button(page, 'book.exporting')).toBeDisabled()
  for (const format of exports.slice(1)) await expect(format).toBeDisabled()
  const download = page.waitForEvent('download')
  await exporting.release()
  await download
  await expect(review).toBeEnabled()

  await expect(page.getByText(tPattern('errors.export.review_findings'))).toBeHidden()
  await page.getByRole('checkbox', { name: t('book.withClaude') }).check()
  await page.getByRole('checkbox', { name: t('book.reviewBatch') }).uncheck()
  const reviewing = await hold(page, 'POST', `/projects/${slug}/book/review/job`)
  await review.click()
  await reviewing.arrived
  for (const format of exports) await expect(format).toBeDisabled()
  await reviewing.release()
  await expect(page.getByText(tPattern('errors.export.review_findings'))).toBeVisible({ timeout: 30_000 })
  for (const format of exports) await expect(format).toBeEnabled()
})

test('create the English edition and open it again from the book', async ({ page, api }) => {
  const slug = await api.newProject('Buch-Tab')
  await page.goto(`/projects/${slug}/book`)
  await button(page, 'translation.create').click()
  await expect(page).toHaveURL(/\/translation$/)
  const edition = new URL(page.url()).pathname
  expect(edition).not.toContain(`/${slug}/`)
  await page.goto(`/projects/${slug}/book`)
  await card(page, 'translation.englishEdition').getByRole('link', { name: t('translation.open'), exact: true }).click()
  await expect(page).toHaveURL(edition)
})
