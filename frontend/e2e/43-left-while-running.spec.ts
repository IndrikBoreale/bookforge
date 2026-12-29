// Requests go on when their page is left: whoever comes back sees that an export or the whole-book
// review still runs, how it ended, and why it failed.
import type { Page } from '@playwright/test'
import { type Api, expect, hold, openArea, openTab, t, tPattern, test } from './fixtures.ts'

const button = (page: Page, key: string) => page.getByRole('button', { name: t(key), exact: true })

/** A book that can be exported: an author and one accepted chapter. */
async function readyBook(api: Api, title: string): Promise<string> {
  const slug = await api.newProject(title)
  await api.call('PATCH', `/projects/${slug}`, { book: { author: 'Ada Autorin' } })
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Das Feuer', brief: 'Mara am Turm.' })
  await api.call('POST', `/projects/${slug}/chapters/1/plan/approve`)
  await api.call('PUT', `/projects/${slug}/chapters/1/content`, { content: 'Mara hielt das Licht am Brennen.' })
  await api.approveChapter(slug, 1)
  return slug
}

const EXPORTS = {
  book: { page: 'export', call: 'book/export/docx', start: 'book.exportDocx', running: 'book.exporting' },
  paperback: { page: 'export', call: 'book/export/pdf', start: 'print.export', running: 'print.building' },
  audiobook: { page: 'export', call: 'audiobook/export/text', start: 'audiobook.export.text', running: 'audiobook.export.text' },
  project: { page: 'settings', call: 'backup/export', start: 'backup.export', running: 'backup.export' },
}

for (const [name, { page: path, call, start, running }] of Object.entries(EXPORTS)) {
  test(`the ${name} export still runs for a returning author, who also sees its error`, async ({ page, api }) => {
    const slug = await readyBook(api, `Export verlassen: ${name}`)
    const away = async () => {
      await openArea(page, 'check')
      await expect(button(page, 'book.runReview')).toBeVisible()
    }
    const back = () => page.locator(`header a[href="/projects/${slug}/${path}"]`).first().click()
    const enter = async () => {
      if (path === 'export') await openArea(page, 'publish')
      await back()
    }
    await page.addInitScript(() => localStorage.setItem('bookforge.panel.audiobook', '1'))
    await page.goto(`/projects/${slug}/${path}`)
    const error = page.getByText(t('errors.llm.empty'))

    const held = await hold(page, 'POST', `/projects/${slug}/${call}`)
    await button(page, start).click()
    await held.arrived
    await away()
    await enter()
    await expect(button(page, running)).toBeDisabled()
    await away()
    await held.fail()
    await enter()
    await expect(error).toBeVisible()
    await expect(button(page, start)).toBeEnabled()
    // Seen: it does not come back with every visit
    await away()
    await enter()
    await expect(button(page, start)).toBeEnabled()
    await expect(error).toBeHidden()

    const again = await hold(page, 'POST', `/projects/${slug}/${call}`)
    await button(page, start).click()
    await again.arrived
    await away()
    await enter()
    await expect(button(page, running)).toBeDisabled()
    const download = page.waitForEvent('download')
    await again.release()
    await download
    await expect(button(page, start)).toBeEnabled()
    if (name === 'paperback') await expect(page.getByText(tPattern('print.builtAt'))).toBeVisible()
  })
}

for (const outcome of ['report', 'error'] as const) {
  test(`a review whose start is answered after the author came back shows its ${outcome}`, async ({ page, api }) => {
    const slug = await readyBook(api, `Prüfung verlassen: ${outcome}`)
    await page.goto(`/projects/${slug}/book`)
    await page.getByRole('checkbox', { name: t('book.reviewBatch') }).uncheck()
    const held = await hold(page, 'POST', `/projects/${slug}/book/review/job`)
    await button(page, 'book.runReview').click()
    await held.arrived
    await openArea(page, 'publish')
    await openTab(page, 'export')
    await openArea(page, 'check')
    await expect(button(page, 'book.reviewing')).toBeDisabled()
    if (outcome === 'error') {
      await held.fail()
      await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
    } else {
      await held.release()
      await expect(page.getByText(tPattern('book.reviewedAt'))).toBeVisible({ timeout: 30_000 })
    }
    await expect(button(page, 'book.runReview')).toBeEnabled()
  })
}
