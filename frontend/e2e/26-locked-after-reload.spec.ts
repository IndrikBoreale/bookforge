// An approval or a scene plan that still runs in the backend locks the chapter in every page that
// shows it, not only in the one that started it: after a reload and in a second tab. The offline
// fake thinks for some seconds about any text with the mark (`THINK_MARK` in app/llm/fake.py).
import type { Page } from '@playwright/test'
import { type Api, expect, t, test } from './fixtures.ts'

type Chapter = { brief: string; beats: string; content: string; status: string; running: string | null }

const THINK = '[denkt nach]'
const TEXT = `Mara steht am Turm. ${THINK}`
const PLAN = '1. **Der Turm**\n   POV: Mara | Ort: Leuchtturm\n   Mara sieht das Schiff.'

const url = (slug: string) => `/projects/${slug}/chapters/1`
const load = (api: Api, slug: string) => api.call<Chapter>('GET', url(slug))
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const editor = (page: Page) => page.getByRole('textbox', { name: t('chapter.text') })
const approving = (page: Page) => page.getByText(t('chapter.approving'))
const generating = (page: Page) => page.getByText(t('chapter.generatingBeats'))
const runs = (api: Api, slug: string, request: string) =>
  expect.poll(async () => (await load(api, slug)).running).toBe(request)

/** A project with one checked chapter that waits for the author's approval. */
async function checkedProject(api: Api, title: string) {
  const slug = await api.newProject(title)
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Kapitel 1', brief: 'Notizen' })
  await api.call('PUT', `${url(slug)}/content`, { content: TEXT })
  await api.call('POST', `${url(slug)}/check`)
  return slug
}

test('a page reloaded during an approval, and a second tab, lock the text until it is accepted', async ({ page, api, context }) => {
  const slug = await checkedProject(api, 'Abnahme neu geladen')
  await page.goto(url(slug))
  await button(page, t('chapter.approve')).click()
  await runs(api, slug, 'approve')

  const tab = await context.newPage()
  await Promise.all([page.reload(), tab.goto(url(slug))])
  for (const view of [page, tab]) {
    await expect(approving(view)).toBeVisible()
    await expect(editor(view)).not.toBeEditable()
    await expect(button(view, t('chapter.delete'))).toBeDisabled()
  }
  // Both show the accepted chapter without being loaded again
  for (const view of [page, tab]) {
    await expect(button(view, t('chapter.reopen'))).toBeEnabled()
    await expect(approving(view)).toBeHidden()
    await expect(editor(view)).toHaveValue(TEXT)
  }
  expect(await load(api, slug)).toMatchObject({ status: 'approved', running: null })
})

test('a page reloaded while a scene plan is generated locks the plan and then shows the new one', async ({ page, api }) => {
  const slug = await api.newProject('Szenenplan neu geladen')
  await api.prepareScript(slug)
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Kapitel 1', brief: THINK })
  await api.call('PATCH', url(slug), { beats: PLAN })
  await page.goto(url(slug))
  await button(page, t('chapter.regenerateBeats')).click()
  await runs(api, slug, 'beats')

  await page.reload()
  await expect(generating(page)).toBeVisible()
  await button(page, t('storyOverview.board.text')).click()
  const plan = page.getByRole('textbox', { name: t('chapter.beats'), exact: true })
  await expect(plan).toHaveValue(PLAN)
  await expect(plan).not.toBeEditable()
  // The notes stay open, and what is typed there survives the new plan
  const notes = page.getByRole('textbox', { name: t('chapters.brief'), exact: true })
  await notes.fill('Neue Notizen')

  await expect(plan).toBeEditable()
  await expect(generating(page)).toBeHidden()
  const { beats } = await load(api, slug)
  expect(beats).not.toBe(PLAN)
  await expect(plan).toHaveValue(beats)
  await expect(notes).toHaveValue('Neue Notizen')
  await button(page, t('common.save')).click()
  await expect.poll(() => load(api, slug)).toMatchObject({ brief: 'Neue Notizen', beats })
})

test('text that was unsaved when another tab had the chapter accepted is still there', async ({ page, api }) => {
  const slug = await checkedProject(api, 'Abnahme im anderen Tab')
  const entry = { type: 'place', name: 'Skarvik', description: 'Ein Hafen.', status: 'proposed', first_chapter: 1 }
  await api.call('POST', `/projects/${slug}/bible`, entry)
  await page.goto(`${url(slug)}?panel=proposals`)
  await editor(page).press('Control+End')
  await editor(page).pressSequentially(' Ende.')
  const typed = `${TEXT} Ende.`

  const approval = api.call('POST', `${url(slug)}/approve`)
  await runs(api, slug, 'approve')
  // This page learns of it when it loads the chapter the next time
  await button(page, t('chapter.reject')).click()
  await expect(approving(page)).toBeVisible()
  await expect(editor(page)).not.toBeEditable()
  await approval

  await expect(page.getByText(t('errors.chapter.locked', { number: 1 }))).toBeVisible()
  await expect(editor(page)).toHaveValue(typed)
  await button(page, t('chapter.reopen')).click()
  await expect(editor(page)).toBeEditable()
  await expect(editor(page)).toHaveValue(typed)
  await button(page, t('chapter.saveText')).click()
  await expect.poll(() => load(api, slug)).toMatchObject({ content: typed })
})

test('a page that was open before learns of the approval when the backend refuses its own', async ({ page, api }) => {
  const slug = await checkedProject(api, 'Abnahme schon offen')
  await page.goto(url(slug))
  await expect(editor(page)).toBeEditable()
  const approval = api.call('POST', `${url(slug)}/approve`)
  await runs(api, slug, 'approve')
  await expect(editor(page)).toBeEditable()

  await button(page, t('chapter.approve')).click()
  await expect(approving(page)).toBeVisible()
  await expect(editor(page)).not.toBeEditable()
  await approval
  await expect(button(page, t('chapter.reopen'))).toBeEnabled()
  await expect(page.getByText(t('errors.chapter.busy', { number: 1 }))).toBeHidden()
})

test('a waiting page leaves the cursor alone and says that the approval was not completed', async ({ page, api }) => {
  const slug = await checkedProject(api, 'Abnahme abgelehnt')
  const approval = page.request.post(`/api${url(slug)}/approve`)
  await runs(api, slug, 'approve')
  // Opened from a search hit, which is selected in the text once
  await page.goto(`${url(slug)}?q=Turm`)
  await expect(approving(page)).toBeVisible()
  const cursor = () => editor(page).evaluate((el) => (el as unknown as { selectionStart: number }).selectionStart)
  await expect.poll(cursor).toBe(TEXT.indexOf('Turm'))
  await editor(page).press('Control+Home')
  await page.waitForResponse((response) => response.url().endsWith(`/api${url(slug)}`))
  await page.waitForTimeout(300)
  expect(await cursor()).toBe(0)

  // A text saved meanwhile is not the one the approval read, so the backend refuses it
  await api.call('PUT', `${url(slug)}/content`, { content: 'Ein neuer Text.' })
  expect((await approval).status()).toBe(409)
  await expect(page.getByText(t('chapter.notCompleted.approve'))).toBeVisible()
  await expect(editor(page)).toBeEditable()
  await expect(editor(page)).toHaveValue('Ein neuer Text.')
})
