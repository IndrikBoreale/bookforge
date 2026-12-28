// An approval or a scene plan that still runs in the backend locks the chapter in every page that
// shows it, not only in the one that started it: after a reload and in a second tab. The offline
// fake thinks for some seconds about any text with the mark (`THINK_MARK` in app/llm/fake.py).
import type { Page } from '@playwright/test'
import { type Api, expect, hold, openFromRail, t, test } from './fixtures.ts'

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

const cursorIn = (page: Page) => () => editor(page).evaluate((el) => (el as unknown as { selectionStart: number }).selectionStart)

test('a chapter that arrives after the cursor was moved leaves it where the author put it', async ({ page, api }) => {
  const slug = await checkedProject(api, 'Fundstelle')
  await page.goto(`${url(slug)}?panel=check&q=Turm`)
  const cursor = cursorIn(page)
  await expect.poll(cursor).toBe(TEXT.indexOf('Turm'))
  // The check loads the chapter again
  const chapter = await hold(page, 'GET', url(slug))
  await button(page, t('check.run')).click()
  await chapter.arrived
  await editor(page).press('Control+Home')
  await chapter.release()
  await expect(button(page, t('chapter.approve'))).toBeEnabled()
  await page.waitForTimeout(200)
  expect(await cursor()).toBe(0)
})

/** The author comes back to the tab: the browser tells the page twice. The test browser gives every page the focus. */
const comeBack = (page: Page) =>
  page.evaluate(`document.dispatchEvent(new Event('visibilitychange')); window.dispatchEvent(new Event('focus'))`)

test('a tab that was open before locks the plan and shows the new one once the author comes back to it', async ({ page, api, context }) => {
  const slug = await api.newProject('Szenenplan im anderen Tab')
  await api.prepareScript(slug)
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Kapitel 1', brief: THINK })
  await api.call('PATCH', url(slug), { beats: PLAN })
  const tab = await context.newPage()
  await Promise.all([page.goto(url(slug)), tab.goto(url(slug))])
  await button(tab, t('storyOverview.board.text')).click()
  const plan = tab.getByRole('textbox', { name: t('chapter.beats'), exact: true })
  const title = tab.getByRole('textbox', { name: `${t('chapters.label', { number: 1 })} · ${t('chapters.title')}` })
  await expect(plan).toBeEditable()
  await title.fill('Hier getippt')

  await button(page, t('chapter.regenerateBeats')).click()
  await runs(api, slug, 'beats')
  await comeBack(tab)
  await expect(generating(tab)).toBeVisible()
  await expect(plan).not.toBeEditable()
  await expect(plan).toBeEditable()
  const { beats } = await load(api, slug)
  expect(beats).not.toBe(PLAN)
  await expect(plan).toHaveValue(beats)
  await expect(title).toHaveValue('Hier getippt')
})

test('coming back never brings an old text over a newer one, and many returns load the chapter once', async ({ page, api }) => {
  const slug = await checkedProject(api, 'Zurück im Tab')
  await page.goto(url(slug))
  await editor(page).press('Control+End')
  const loads: string[] = []
  page.on('request', (r) => void (r.method() === 'GET' && r.url().endsWith(`/api${url(slug)}`) && loads.push(r.url())))
  // The answer is from before the save below, but arrives after it
  let answer = () => {}
  const answered = new Promise<void>((resolve) => (answer = resolve))
  let fetched = () => {}
  const old = new Promise<void>((resolve) => (fetched = resolve))
  await page.route(`**/api${url(slug)}`, async (route) => {
    const response = await route.fetch()
    fetched()
    await answered
    await route.fulfill({ response })
  })
  for (let i = 0; i < 10; i++) await comeBack(page)
  await old
  await editor(page).pressSequentially(' Neu.')
  await button(page, t('chapter.saveText')).click()
  await expect(button(page, t('chapter.saveText'))).toBeDisabled()
  const arrived = page.waitForResponse((r) => r.url().endsWith(`/api${url(slug)}`) && r.request().method() === 'GET')
  answer()
  await arrived
  await page.waitForTimeout(200)
  await expect(editor(page)).toHaveValue(`${TEXT} Neu.`)
  expect(loads).toHaveLength(1)

  // A text from another tab is shown, and the passage selected in the old one is none any more
  await editor(page).press('Control+Home')
  await editor(page).press('Shift+End')
  await expect(button(page, t('passage.rewrite'))).toBeEnabled()
  await api.call('PUT', `${url(slug)}/content`, { content: 'Im anderen Tab geschrieben, ein ganz anderer Text.' })
  await comeBack(page)
  await expect(editor(page)).toHaveValue('Im anderen Tab geschrieben, ein ganz anderer Text.')
  await expect(button(page, t('passage.rewrite'))).toBeDisabled()
})

/** The page says that the chapter has moved on elsewhere, and leaves everything as it was. */
const outdated = (page: Page) => page.getByText(t('chapter.outdated'))

test('coming back drops no input of a chapter that has moved on: notes, an answer, a tool', async ({ page, api }) => {
  const slug = await api.newProject('Eingaben behalten')
  await api.prepareScript(slug)
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Kapitel 1', brief: 'Notizen' })
  await api.call('POST', `${url(slug)}/questions`)
  await page.goto(url(slug))
  const notes = page.getByRole('textbox', { name: t('chapters.brief'), exact: true })
  await notes.fill('Hier getippt')
  await api.call('POST', `${url(slug)}/plan/approve`)
  await comeBack(page)
  await expect(outdated(page)).toBeInViewport()
  await expect(notes).toHaveValue('Hier getippt')

  // The questions go with the first text
  await page.goto(url(slug))
  await openFromRail(page, 'plan')
  const own = page.locator('.clarify-question').first().getByRole('textbox', { name: t('clarify.ownAnswer'), exact: true })
  await own.fill('Meine Antwort')
  await api.call('PUT', `${url(slug)}/content`, { content: 'Mara steht am Turm. [langsam]' })
  await comeBack(page)
  await expect(outdated(page)).toBeVisible()
  await expect(own).toHaveValue('Meine Antwort')
  // Without the input the chapter is shown
  await own.fill('')
  await comeBack(page)
  await expect(editor(page)).toBeVisible()
  await expect(outdated(page)).toBeHidden()

  await page.goto(`${url(slug)}?panel=autopilot`)
  await button(page, t('autopilot.settings.heading')).click()
  const rounds = page.getByRole('spinbutton', { name: t('autopilot.settings.max_iterations'), exact: true })
  await rounds.fill('7')
  const writing = page.request.post(`/api${url(slug)}/expand`)
  await runs(api, slug, 'draft')
  await comeBack(page)
  await expect(outdated(page)).toBeVisible()
  await expect(rounds).toHaveValue('7')
  await api.call('POST', `${url(slug)}/writing/cancel`)
  await writing
  await api.approveChapter(slug, 1)
  await comeBack(page)
  await page.waitForResponse((r) => r.url().endsWith(`/api${url(slug)}`))
  await expect(outdated(page)).toBeVisible()
  await expect(rounds).toHaveValue('7')
})

test('coming back keeps a passage that waits to be accepted, and feedback for a chapter accepted elsewhere', async ({ page, api }) => {
  const slug = await checkedProject(api, 'Passage wartet')
  await page.goto(`${url(slug)}?panel=revise`)
  await editor(page).press('Control+Home')
  await editor(page).press('Shift+End')
  await button(page, t('passage.rewrite')).click()
  await expect(button(page, t('passage.accept'))).toBeEnabled()
  await api.call('PUT', `${url(slug)}/content`, { content: 'Im anderen Tab.' })
  await comeBack(page)
  await expect(outdated(page)).toBeVisible()
  await expect(button(page, t('passage.accept'))).toBeEnabled()
  await expect(editor(page)).toHaveValue(TEXT)
  await button(page, t('passage.reject')).click()

  await page.getByPlaceholder(t('chapter.feedbackPlaceholder')).fill('Mehr Spannung.')
  await api.approveChapter(slug, 1)
  await comeBack(page)
  await expect(button(page, t('chapter.reopen'))).toBeVisible()
  await page.locator(`.tabs a[href="/projects/${slug}/script"]`).click()
  await expect(page.getByRole('alertdialog').getByText(t('leave.notStored'))).toBeVisible()
})

test('notes survive a scene plan that was generated and approved elsewhere', async ({ page, api }) => {
  const slug = await api.newProject('Notizen beim Warten')
  await api.prepareScript(slug)
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Kapitel 1', brief: THINK })
  await page.goto(url(slug))
  const notes = page.getByRole('textbox', { name: t('chapters.brief'), exact: true })
  await notes.fill('Hier getippt')
  const plan = page.request.post(`/api${url(slug)}/beats`)
  await runs(api, slug, 'beats')
  await comeBack(page)
  await expect(generating(page)).toBeVisible()
  // The page asks again only once the plan is approved
  const chapter = await hold(page, 'GET', url(slug))
  await plan
  await api.call('POST', `${url(slug)}/plan/approve`)
  await chapter.release()
  await expect(outdated(page)).toBeVisible()
  await expect(generating(page)).toBeHidden()
  await expect(notes).toHaveValue('Hier getippt')
})

test('a page that is out of date overwrites no scene plan of another tab', async ({ page, api }) => {
  const slug = await api.newProject('Plan im anderen Tab')
  await api.prepareScript(slug)
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Kapitel 1', brief: 'Notizen' })
  await page.goto(url(slug))
  const notes = page.getByRole('textbox', { name: t('chapters.brief'), exact: true })
  await expect(button(page, t('chapter.generateBeats'))).toBeEnabled()
  await api.call('PATCH', url(slug), { beats: 'Von Hand.' })

  // Asked although this page knows of no plan
  const asked: string[] = []
  page.removeAllListeners('dialog')
  page.on('dialog', (dialog) => (asked.push(dialog.message()), void dialog.dismiss()))
  await button(page, t('chapter.generateBeats')).click()
  await expect.poll(() => asked).toEqual([t('chapter.confirmRegenerateBeats', { number: 1 })])

  await notes.fill('Neue Notizen')
  await button(page, t('common.save')).click()
  await expect.poll(() => load(api, slug)).toMatchObject({ brief: 'Neue Notizen', beats: 'Von Hand.' })
})
