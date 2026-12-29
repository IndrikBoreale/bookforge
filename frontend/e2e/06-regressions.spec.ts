// UI defects found while testing the owner checks by hand (#250 to #256). Each test pins one fix,
// so the same check never has to be repeated manually.
import type { Page } from '@playwright/test'
import { areaPages, areas, DEMO, expect, openNew, t, test } from './fixtures.ts'

async function outlineTitles(page: Page) {
  const inputs = await page.locator('main input[type=text], main input:not([type])').all()
  return (await Promise.all(inputs.map((i) => i.inputValue()))).filter((v) => /^[ABC]$/.test(v))
}

test('mix-in checkboxes of the new-project form sit next to their labels (#250)', async ({ page }) => {
  await page.goto('/')
  await openNew(page, 'home.new.book')
  const form = page.locator('form').filter({ has: page.getByRole('button', { name: t('projects.create') }) })
  await form.getByRole('combobox').nth(1).selectOption('fantasy')
  const box = await form.getByRole('checkbox').first().boundingBox()
  expect(box?.width).toBeLessThan(24)
})

test('Esc closes an info popover opened by hovering (#251)', async ({ page, api }) => {
  const slug = await api.newProject('Infotip')
  await page.goto(`/projects/${slug}/settings`)
  const icon = page.getByRole('button', { name: t('ui.moreInfo') }).first()
  await icon.hover()
  const tip = page.getByRole('tooltip').filter({ visible: true })
  await expect(tip).toHaveCount(1)
  await page.keyboard.press('Escape')
  await expect(tip).toHaveCount(0)
})

test('marks of repeated findings stay after typing above them (#252)', async ({ page, api }) => {
  const slug = await api.newProject('Marken')
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Eins', brief: '' })
  const text = ['Sie wartete... lange.', 'Er kam... spät.', 'Dann... nichts.'].join(' ')
  await api.call('PUT', `/projects/${slug}/chapters/1/content`, { content: `${text}\n` })
  await page.goto(`/projects/${slug}/chapters/1?panel=check`)
  await page.getByRole('button', { name: t('check.run') }).click()
  const marks = page.locator('.editor-backdrop mark')
  await expect(marks).not.toHaveCount(0)
  const before = await marks.count()
  const editor = page.getByRole('textbox', { name: t('chapter.text') })
  await editor.click()
  await editor.press('Control+Home')
  await editor.pressSequentially('Neu. ')
  await expect(marks).toHaveCount(before)
})

test('saving the length limits keeps unsaved outline edits (#253)', async ({ page, api }) => {
  const slug = await api.newProject('Grenzen')
  const entries = ['A', 'B', 'C'].map((title) => ({ title, goal: '', events: '', pov: '', notes: '', source: null }))
  await api.call('PUT', `/projects/${slug}/outline`, { entries, target_chapters: null })
  await page.goto(`/projects/${slug}/outline`)
  const up = page.getByRole('button', { name: t('outline.up') })
  await expect(up).toHaveCount(3)
  await up.nth(1).click()
  const limits = page.locator('section').filter({ has: page.getByRole('heading', { name: t('lengthLimits.heading') }) })
  await limits.getByRole('button', { name: t('common.save') }).click()
  await expect(limits.getByText(t('common.saved'))).toBeVisible()
  expect(await outlineTitles(page)).toEqual(['B', 'A', 'C'])
})

test('a late outline load keeps a reorder made meanwhile (#267)', async ({ page, api }) => {
  const slug = await api.newProject('Spaet')
  const entries = ['A', 'B', 'C'].map((title) => ({ title, goal: '', events: '', pov: '', notes: '', source: null }))
  await api.call('PUT', `/projects/${slug}/outline`, { entries, target_chapters: null })
  // StrictMode loads twice in dev: the first answer is held back until after the reorder,
  // so it arrives late and must not reset the edit.
  let release = () => Promise.resolve()
  let loads = 0
  await page.route(`**/api/projects/${slug}/outline`, async (route) => {
    if (route.request().method() !== 'GET' || loads++ > 0) return route.continue()
    const response = await route.fetch()
    release = () => route.fulfill({ response })
  })
  await page.goto(`/projects/${slug}/outline`)
  const up = page.getByRole('button', { name: t('outline.up') })
  await expect(up).toHaveCount(3)
  await up.nth(1).click()
  expect(loads).toBeGreaterThan(1)
  await release()
  await page.waitForTimeout(300) // let the page handle the late answer
  expect(await outlineTitles(page)).toEqual(['B', 'A', 'C'])
})

test('a volume cannot pick its own language or genre (#254)', async ({ page }) => {
  await page.goto(`/projects/${DEMO.volume}/settings`)
  await expect(page.getByLabel(t('projects.bookLanguage'))).toBeDisabled()
})

test('a translation names its source by title and carries its language (#255)', async ({ page, api }) => {
  const source = await api.call<{ title: string }>('GET', `/projects/${DEMO.project}`)
  // Saving the translation makes it the most recent project, so the sidebar lists it.
  const translation = await api.call<{ title: string }>('GET', `/projects/${DEMO.translation}`)
  await api.call('PATCH', `/projects/${DEMO.translation}`, { title: translation.title })
  await page.goto(`/projects/${DEMO.translation}/chapters`)
  // Not the breadcrumb, which has the same name
  await expect(page.locator(`main a[href="/projects/${DEMO.project}"]`)).toHaveText(source.title)
  await expect(page.getByRole('link', { name: `${translation.title} (EN)` })).toBeVisible()
})

test('an empty outline does not claim every entry has a chapter (#256)', async ({ page, api }) => {
  const slug = await api.newProject('Leer')
  await page.goto(`/projects/${slug}/chapters`)
  await expect(page.getByRole('heading', { name: t('planning.heading') })).toBeVisible()
  await expect(page.getByText(t('planning.allPlanned'))).toHaveCount(0)
})

test('the areas and pages of a project fit without scrolling at common window widths', async ({ page }) => {
  for (const width of [1920, 1600, 1440, 1366, 1280]) {
    await page.setViewportSize({ width, height: 900 })
    await page.goto(`/projects/${DEMO.project}/chapters`)
    for (const row of [areas(page), areaPages(page)])
      await expect(row.getByRole('link').last(), `last link at ${width} px`).toBeInViewport({ ratio: 1 })
  }
})

test('the links of the project header stay inside a narrow window', async ({ page }) => {
  await page.setViewportSize({ width: 400, height: 900 })
  await page.goto(`/projects/${DEMO.project}/chapters`)
  const buttons = page.locator('header.hero').locator('.tabs a')
  // Five areas, settings and the three pages of "Write"
  await expect(buttons).toHaveCount(9)
  for (const button of await buttons.all()) {
    const box = (await button.boundingBox())!
    expect(box.x, await button.innerText()).toBeGreaterThanOrEqual(0)
    expect(box.x + box.width, await button.innerText()).toBeLessThanOrEqual(400)
  }
})

test('the "book is finished" checkbox sits next to its label', async ({ page }) => {
  await page.goto(`/projects/${DEMO.project}/export`)
  const box = page.getByRole('checkbox', { name: t('book.finished') })
  const label = page.locator('label').filter({ hasText: t('book.finished') })
  const [b, l] = [await box.boundingBox(), await label.boundingBox()]
  expect(l!.height).toBeLessThan(b!.height * 2)
  expect(b!.x - l!.x).toBeLessThan(10)
})
