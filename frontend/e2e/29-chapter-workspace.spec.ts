// The layout of the chapter view with a tool open, and the question before a scene plan is replaced.
import type { Page } from '@playwright/test'
import { type Api, expect, t, test } from './fixtures.ts'

const url = (slug: string) => `/projects/${slug}/chapters/1`
const editor = (page: Page) => page.getByRole('textbox', { name: t('chapter.text') })
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })

async function newChapter(api: Api, title: string) {
  const slug = await api.newProject(title)
  await api.prepareScript(slug)
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Kapitel 1', brief: 'Notizen' })
  return slug
}

test('an open tool leaves the text wide enough and hides neither the cursor nor the sidebar', async ({ page, api }) => {
  const slug = await newChapter(api, 'Schmales Fenster')
  const content = Array.from({ length: 60 }, (_, i) => `Absatz ${i + 1} am Turm.`).join('\n\n')
  await api.call('PUT', `${url(slug)}/content`, { content })
  const box = async (selector: string) => (await page.locator(selector).boundingBox())!
  for (const width of [1200, 1100, 900, 600]) {
    await page.setViewportSize({ width, height: 800 })
    await page.goto(url(slug))
    // The cursor is in the last visible line when the tool opens
    await editor(page).press('Control+End')
    await page.getByRole('tab', { name: t('chapter.versions') }).click()
    await expect(page.locator('.chapter-rail-panels')).toBeVisible()
    const [sidebar, bar, sheet] = [await box('.sidebar'), await box('.chapter-rail-tabs'), await box('.chapter-rail-panels')]
    for (const { x } of [bar, sheet]) expect(x).toBeGreaterThanOrEqual(sidebar.x + sidebar.width)
    expect((await box('textarea.editor')).width).toBeGreaterThan(width > 900 ? 600 : 400)
    // The end of the text, where the cursor is, stays above the sheet
    const visible = async () => {
      const { y, height } = await box('textarea.editor')
      return y >= 0 && y + height <= 800 - bar.height - sheet.height
    }
    await expect.poll(visible).toBe(true)
    const atEnd = '(() => { const el = document.querySelector("textarea.editor"); return el.scrollTop + el.clientHeight >= el.scrollHeight - 40 })()'
    await expect.poll(() => page.evaluate(atEnd)).toBe(true)
  }
})

test('a scene plan is replaced only after a question, and one that is missing is created without', async ({ page, api }) => {
  const slug = await newChapter(api, 'Szenenplan ersetzen')
  const load = () => api.call<{ beats: string }>('GET', url(slug))
  const asked: string[] = []
  let accept = false
  page.removeAllListeners('dialog')
  page.on('dialog', (dialog) => {
    asked.push(dialog.message())
    void (accept ? dialog.accept() : dialog.dismiss())
  })
  await page.goto(url(slug))
  await button(page, t('chapter.generateBeats')).click()
  await expect(button(page, t('chapter.regenerateBeats'))).toBeEnabled()
  expect(asked).toEqual([])

  // A plan written by hand, not saved yet
  const { beats } = await load()
  await button(page, t('storyOverview.board.text')).click()
  const plan = page.getByRole('textbox', { name: t('chapter.beats'), exact: true })
  await plan.fill('Von Hand.')
  await button(page, t('chapter.regenerateBeats')).click()
  await expect.poll(() => asked).toEqual([t('chapter.confirmRegenerateBeats', { number: 1 })])
  await expect(button(page, t('chapter.regenerateBeats'))).toBeEnabled()
  await expect(plan).toHaveValue('Von Hand.')
  expect((await load()).beats).toBe(beats)

  accept = true
  await button(page, t('chapter.regenerateBeats')).click()
  await expect(plan).not.toHaveValue('Von Hand.')
  expect(asked).toHaveLength(2)
})

test('the page does not move when the author makes the editor lower by hand', async ({ page, api }) => {
  const slug = await newChapter(api, 'Ziehen')
  await api.call('PUT', `${url(slug)}/content`, { content: 'Absatz am Turm.\n\n'.repeat(60) })
  await page.setViewportSize({ width: 1440, height: 800 })
  await page.goto(url(slug))
  await editor(page).click()
  const position = await page.evaluate<number>(
    '(() => { const el = document.querySelector("textarea.editor"); scrollBy(0, el.getBoundingClientRect().top + 60); return scrollY })()',
  )
  const { x, y, width, height } = (await page.locator('textarea.editor').boundingBox())!
  await page.mouse.move(x + width - 5, y + height - 5)
  await page.mouse.down()
  await page.mouse.move(x + width - 5, y + height - 45, { steps: 4 })
  await page.mouse.up()
  expect((await page.locator('textarea.editor').boundingBox())!.height).toBeLessThan(height - 20)
  expect(await page.evaluate<number>('scrollY')).toBe(position)
})
