// Settings of BookForge as a whole (M33): theme, language, sync and system status, and what a fault
// looks like on the home page and in the sidebar.
import { readFileSync, renameSync, writeFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import type { Page } from '@playwright/test'
import { type Api, expect, t, test } from './fixtures.ts'

const main = (page: Page) => page.getByRole('main')
const settingsLink = (page: Page) => page.getByRole('complementary').getByRole('link', { name: new RegExp(`^${t('nav.settings')}`) })

async function withHealth(page: Page, api: Api, changes: object) {
  const health = await api.call<object>('GET', '/health')
  await page.route('**/api/health', (route) => route.fulfill({ json: { ...health, ...changes } }))
}

test('theme, language, sync and status are on the settings page, also by Ctrl+K', async ({ page }) => {
  await page.goto('/')
  await expect(main(page).getByRole('heading').first()).toBeVisible()
  await page.keyboard.press('Control+k')
  const palette = page.getByRole('dialog', { name: t('palette.open') })
  await palette.getByRole('combobox').fill(t('nav.settings'))
  await palette.getByRole('option').filter({ hasText: t('navDesc.settings') }).click()
  await expect(page).toHaveURL('/settings')
  for (const key of ['sync.heading', 'status.heading']) await expect(main(page).getByRole('heading', { name: t(key) })).toBeVisible()

  const theme = main(page).getByRole('combobox', { name: t('theme.label') })
  await theme.selectOption('dark')
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await page.reload()
  await expect(theme).toHaveValue('dark')
  await theme.selectOption('system')
  await expect(page.locator('html')).not.toHaveAttribute('data-theme')
  await main(page).getByRole('combobox', { name: t('language.label') }).selectOption('en')
  await expect(main(page).getByRole('heading', { level: 1 })).toHaveText('Settings')
  await page.reload()
  await expect(main(page).getByRole('combobox', { name: 'Language' })).toHaveValue('en')
})

test('a missing API key is said on the home page and in the settings, the demo needs none', async ({ page, api }) => {
  await page.goto('/')
  await expect(main(page).getByRole('heading').first()).toBeVisible()
  await expect(page.getByText(t('home.keyMissing'))).toHaveCount(0)
  await withHealth(page, api, { api_key_configured: false })
  await page.reload()
  await expect(page.getByText(t('home.keyMissing'))).toBeVisible()
  await main(page).getByRole('link', { name: t('home.toSettings') }).click()
  await expect(page).toHaveURL('/settings')
  await expect(main(page)).toContainText(t('status.missing'))
  await expect(settingsLink(page)).toHaveAccessibleName(new RegExp(t('appSettings.fault')))
})

test('the spell check marks the settings only where it has run before', async ({ page, api }) => {
  await page.goto('/settings')
  await expect(main(page)).toContainText(t('status.ltMissing'))
  await expect(settingsLink(page)).toHaveAccessibleName(t('nav.settings'))
  await withHealth(page, api, { languagetool: 'ok' })
  await page.reload()
  await expect(main(page)).not.toContainText(t('status.ltMissing'))
  await expect(settingsLink(page)).toHaveAccessibleName(t('nav.settings'))
  await page.unroute('**/api/health')
  await page.reload()
  await expect(settingsLink(page)).toHaveAccessibleName(new RegExp(t('appSettings.fault')))
})

test('a book that cannot be read is named and does not take the page down', async ({ page, api }) => {
  const slug = await api.newProject('Beschädigt')
  const { resolved_folder } = await api.call<{ resolved_folder: string }>('GET', '/backup/settings')
  const file = join(dirname(resolved_folder), 'projects', slug, 'project.yaml')
  const text = readFileSync(file)
  writeFileSync(file, 'title: [')
  try {
    await page.goto('/')
    await expect(main(page)).toContainText(t('home.unreadable', { count: 1, folders: slug }))
    // The other books and the sidebar work as usual
    await expect(main(page).locator('a[href="/projects/nebelkueste"]').first()).toBeVisible()
    await expect(settingsLink(page)).toHaveAccessibleName(`${t('nav.settings')}: ${t('appSettings.fault')}`)
    await settingsLink(page).click()
    await expect(main(page)).toContainText(slug)
  } finally {
    writeFileSync(`${file}.whole`, text)
    renameSync(`${file}.whole`, file)
  }
})

test('an old error of a sync that is switched off is no fault', async ({ page, api }) => {
  const sync = await api.call<object>('GET', '/sync')
  let configured = true
  await page.route('**/api/sync', (route) => route.fulfill({ json: { ...sync, configured, last_error: 'sync.git_failed' } }))
  await page.goto('/settings')
  await expect(settingsLink(page)).toHaveAccessibleName(new RegExp(t('appSettings.fault')))
  configured = false
  await page.reload()
  await expect(main(page)).toContainText(t('sync.off'))
  await expect(settingsLink(page)).toHaveAccessibleName(t('nav.settings'))
})

test('the mark keeps the name of the settings in a narrow window', async ({ page, api }) => {
  await page.setViewportSize({ width: 800, height: 900 })
  await withHealth(page, api, { api_key_configured: false })
  await page.goto('/')
  await expect(settingsLink(page)).toHaveAccessibleName(`${t('nav.settings')}: ${t('appSettings.fault')}`)
})

test('the settings fit into a narrow window', async ({ page }) => {
  await page.setViewportSize({ width: 400, height: 900 })
  await page.goto('/settings')
  await expect(main(page)).toContainText(t('status.dataDir'))
  expect(await page.evaluate('document.documentElement.scrollWidth')).toBeLessThanOrEqual(400)
})
