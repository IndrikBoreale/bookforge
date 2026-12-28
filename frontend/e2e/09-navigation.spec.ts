// Flatter navigation (M30): the project header leads back up, the Ctrl+K palette lists actions of the open
// project and chapter; settings are in the project header, costs behind the sidebar's cost display.
import type { Page } from '@playwright/test'
import { areas, areaPages, DEMO, expect, openTab, t, test } from './fixtures.ts'

async function runAction(page: Page, labelKey: string) {
  await page.keyboard.press('Control+k')
  // Scoped to the palette: pages have their own select boxes (comboboxes) too
  const palette = page.getByRole('dialog', { name: t('palette.open') })
  const input = palette.getByRole('combobox')
  await input.fill(t(labelKey))
  await expect(palette.getByRole('option').first()).toContainText(t(labelKey))
  await input.press('Enter')
}

test('the header leads from a chapter back to the chapter list, the overview and the series', async ({ page }) => {
  await page.goto(`/projects/${DEMO.project}/chapters/2`)
  const header = page.locator('header.hero')
  await expect(header.locator('.tab-desc [aria-current="page"]')).toHaveText(`${t('chapters.label', { number: 2 })}: Fremde Segel`)
  await expect(areaPages(page).locator('.active')).toHaveText(t('tabs.chapters'))
  await openTab(page, 'chapters')
  await expect(page).toHaveURL(`/projects/${DEMO.project}/chapters`)

  await page.goto(`/projects/${DEMO.volume}/chapters`)
  await header.getByRole('heading', { level: 1 }).getByRole('link').click()
  await expect(page).toHaveURL(`/projects/${DEMO.volume}/overview`)
  await page.getByRole('main').locator(`a[href="/series/${DEMO.series}"]`).click()
  await expect(page).toHaveURL(`/series/${DEMO.series}`)
})

test('settings open from the project header, costs from the cost display', async ({ page }) => {
  await page.goto(`/projects/${DEMO.project}/chapters`)
  await areas(page).getByRole('link', { name: t('tabs.settings'), exact: true }).click()
  await expect(page).toHaveURL(/\/settings$/)
  await page.getByRole('complementary').getByRole('link', { name: new RegExp(`^${t('shell.cost.book')}`) }).click()
  await expect(page).toHaveURL(/\/costs$/)
})

test('palette actions open a chapter panel and the export card', async ({ page }) => {
  await page.goto(`/projects/${DEMO.project}/chapters/1`)
  // Before that the page may not listen for the shortcut yet
  await expect(page.getByRole('textbox', { name: t('chapter.text') })).not.toBeEmpty()
  await runAction(page, 'check.action')
  await expect(page).toHaveURL(/panel=check/)
  await expect(page.getByRole('tab', { name: new RegExp(t('check.heading')) })).toHaveAttribute('aria-selected', 'true')

  await runAction(page, 'book.exportAction')
  await expect(page).toHaveURL(/\/export#export$/)
  await expect(page.getByRole('heading', { name: t('book.export') })).toBeInViewport()

  await runAction(page, 'chapters.newAction')
  await expect(page.locator('#new-chapter input').first()).toBeFocused()
})
