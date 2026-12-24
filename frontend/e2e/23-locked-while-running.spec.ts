// The chapter text while an approval runs, and the scene plan while Claude generates it: neither
// could keep new input, so both are locked exactly as long as the request runs, readable and with
// the cursor where it is. No other chapter or project is ever locked by it.
import type { Locator, Page } from '@playwright/test'
import { type Api, expect, t, test } from './fixtures.ts'

type Chapter = { title: string; brief: string; beats: string; content: string; status: string }

const TEXT = 'Mara steht am Turm.\n\nJonas wartet am Hafen.'
const PLAN = [
  '1. **Der Turm**\n   POV: Mara | Ort: Leuchtturm\n   Mara sieht das Schiff.',
  '2. **Der Hafen**\n   Jonas wartet.',
].join('\n\n')

const url = (slug: string, number: number) => `/projects/${slug}/chapters/${number}`
const load = (api: Api, slug: string, number = 1) => api.call<Chapter>('GET', url(slug, number))
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const editor = (page: Page) => page.getByRole('textbox', { name: t('chapter.text') })
const approve = (page: Page) => button(page, t('chapter.approve'))
const plan = (page: Page) => page.getByRole('textbox', { name: t('chapter.beats'), exact: true })
const generate = (page: Page) => button(page, t('chapter.regenerateBeats'))
const approving = (page: Page) => page.getByText(t('chapter.approving'))
const generating = (page: Page) => page.getByText(t('chapter.generatingBeats'))
const failed = (page: Page) => page.getByText(t('errors.llm.empty'))

/** A planned chapter with a scene plan of two cards. */
async function addPlanned(api: Api, slug: string, number: number) {
  await api.call('POST', `/projects/${slug}/chapters`, { title: `Kapitel ${number}`, brief: 'Notizen' })
  await api.call('PATCH', url(slug, number), { beats: PLAN })
}

/** A checked chapter that waits for the author's approval. */
async function addChecked(api: Api, slug: string, number: number, content = TEXT) {
  await addPlanned(api, slug, number)
  await api.call('PUT', `${url(slug, number)}/content`, { content })
  await api.call('POST', `${url(slug, number)}/check`)
}

/** A project whose script allows scene plans, with a planned chapter 1. */
async function plannedProject(api: Api, title: string) {
  const slug = await api.newProject(title)
  await api.prepareScript(slug)
  await addPlanned(api, slug, 1)
  return slug
}

/** Keeps `method` calls of `path` from the backend until one of the returned functions lets them
 * through or answers them with an error; `arrived` waits for the first call. */
async function hold(page: Page, method: string, path: string) {
  let open = (_fail: boolean) => {}
  const opened = new Promise<boolean>((resolve) => (open = resolve))
  let arrive = () => {}
  const arrived = new Promise<void>((resolve) => (arrive = resolve))
  let answer = () => {}
  const answered = new Promise<void>((resolve) => (answer = resolve))
  const pattern = `**/api${path}`
  await page.route(pattern, async (route) => {
    if (route.request().method() !== method) return route.fallback()
    arrive()
    if (!(await opened)) return route.continue()
    await route.fulfill({ status: 502, json: { detail: { code: 'llm.empty', params: {} } } })
    answer()
  })
  return {
    arrived,
    /** Lets the calls through; resolves once the page has the backend's answer. */
    release: async () => {
      const response = page.waitForResponse((r) => r.url().endsWith(`/api${path}`) && r.request().method() === method)
      open(false)
      await response
    },
    /** Answers with an error; later calls reach the backend again. */
    fail: async () => {
      open(true)
      await answered
      await page.unroute(pattern)
    },
  }
}

const cursor = (field: Locator) => field.evaluate((el) => (el as unknown as { selectionStart: number }).selectionStart)

/** Puts the cursor behind the second character, before the field is locked. */
async function placeCursor(field: Locator) {
  await field.press('Control+Home')
  await field.press('ArrowRight')
  await field.press('ArrowRight')
  expect(await cursor(field)).toBe(2)
}

/** Typing changes nothing, and the field keeps the focus and the cursor of `placeCursor`. */
async function expectLocked(field: Locator, value: string) {
  await expect(field).toBeEnabled()
  await expect(field).not.toBeEditable()
  await field.focus()
  await field.pressSequentially('xyz')
  await expect(field).toHaveValue(value)
  await expect(field).toBeFocused()
  expect(await cursor(field)).toBe(2)
}

/** After `expectLocked`, without touching the field: typing goes on right at the cursor. */
async function expectEditableAgain(page: Page, field: Locator, value: string) {
  await expect(field).toBeEditable()
  await expect(field).toBeFocused()
  await page.keyboard.type('xyz')
  await expect(field).toHaveValue(`${value.slice(0, 2)}xyz${value.slice(2)}`)
}

test('the chapter text is locked while the approval runs and editable after an error', async ({ page, api }) => {
  const slug = await api.newProject('Abnahme sperrt')
  await addChecked(api, slug, 1)
  await page.goto(url(slug, 1))
  await expect(editor(page)).toBeEditable()
  await expect(approving(page)).toBeHidden()
  await placeCursor(editor(page))

  const request = await hold(page, 'POST', `${url(slug, 1)}/approve`)
  await approve(page).click()
  await request.arrived
  await expectLocked(editor(page), TEXT)
  await expect(approving(page)).toBeVisible()

  await request.fail()
  await expect(failed(page)).toBeVisible()
  await expect(approving(page)).toBeHidden()
  await expectEditableAgain(page, editor(page), TEXT)
})

test('the chapter text is editable again once an approved chapter is reopened', async ({ page, api }) => {
  const slug = await api.newProject('Abnahme und wieder offen')
  await addChecked(api, slug, 1)
  await page.goto(url(slug, 1))
  const request = await hold(page, 'POST', `${url(slug, 1)}/approve`)
  await approve(page).click()
  await request.arrived
  await expect(editor(page)).not.toBeEditable()

  await request.release()
  await button(page, t('chapter.reopen')).click()
  await expect(approving(page)).toBeHidden()
  await expect(editor(page)).toBeEditable()
  await expect(editor(page)).toHaveValue(TEXT)
})

test('focus mode also locks the text and says why', async ({ page, api }) => {
  const slug = await api.newProject('Abnahme im Fokus')
  await addChecked(api, slug, 1)
  await page.goto(url(slug, 1))
  await placeCursor(editor(page))
  const request = await hold(page, 'POST', `${url(slug, 1)}/approve`)
  await approve(page).click()
  await request.arrived
  await page.getByRole('button', { name: t('editorInsight.focus.enter') }).click()
  await expectLocked(editor(page), TEXT)
  await expect(approving(page)).toBeVisible()
  await request.fail()
  await expect(approving(page)).toBeHidden()
  await expect(editor(page)).toBeEditable()
})

/** A translation, which is approved without a check: unsaved text goes straight into its approval. */
async function translatedProject(api: Api) {
  const source = await api.newProject('Abnahme der Übersetzung')
  await addChecked(api, source, 1)
  await api.call('POST', `${url(source, 1)}/approve`)
  const { slug } = await api.call<{ slug: string }>('POST', `/projects/${source}/translations`)
  // The offline fake's batch ends at once, so one poll stores the translated chapter.
  await api.call('POST', `/projects/${slug}/translation/start`)
  await api.call('GET', `/projects/${slug}/translation/job`)
  await api.call('PUT', `${url(slug, 1)}/content`, { content: TEXT })
  return slug
}

test('text typed before the approval is saved and approved', async ({ page, api }) => {
  const slug = await translatedProject(api)
  await page.goto(url(slug, 1))
  await editor(page).press('Control+End')
  await editor(page).pressSequentially(' Ende.')
  const typed = `${TEXT} Ende.`
  await placeCursor(editor(page))

  // Already the save before the approval is part of it.
  const save = await hold(page, 'PUT', `${url(slug, 1)}/content`)
  const request = await hold(page, 'POST', `${url(slug, 1)}/approve`)
  await approve(page).click()
  await save.arrived
  await expectLocked(editor(page), typed)
  const title = page.getByRole('textbox', { name: `${t('chapters.label', { number: 1 })} · ${t('chapters.title')}` })
  await expect(title).toBeEnabled()
  await expect(title).not.toBeEditable()
  await save.release()
  await request.arrived
  await expectLocked(editor(page), typed)
  await request.release()

  await expect(button(page, t('chapter.reopen'))).toBeVisible()
  await expect(editor(page)).toHaveValue(typed)
  expect(await load(api, slug)).toMatchObject({ content: typed, status: 'approved' })
})

test('text typed before the approval stays when saving it fails', async ({ page, api }) => {
  const slug = await translatedProject(api)
  await page.goto(url(slug, 1))
  await editor(page).press('Control+End')
  await editor(page).pressSequentially(' Ende.')
  const typed = `${TEXT} Ende.`
  const save = await hold(page, 'PUT', `${url(slug, 1)}/content`)
  await approve(page).click()
  await save.arrived
  await save.fail()
  await expect(failed(page)).toBeVisible()

  await expect(editor(page)).toBeEditable()
  await expect(editor(page)).toHaveValue(typed)
  await button(page, t('chapter.saveText')).click()
  await expect.poll(() => load(api, slug)).toMatchObject({ content: typed })
})

test('no tool changes the chapter text while the approval runs', async ({ page, api }) => {
  const slug = await api.newProject('Werkzeuge während der Abnahme')
  // Three dots are a typography finding with a replacement.
  const content = `${TEXT} Und dann...`
  await addChecked(api, slug, 1, content)
  await page.goto(`${url(slug, 1)}?panel=check`)
  await button(page, t('check.run')).click()
  const replacement = page.getByRole('tabpanel').getByRole('button', { name: '…', exact: true })
  await expect(replacement).toBeEnabled()

  await editor(page).press('Control+Home')
  await editor(page).press('Shift+End')
  await button(page, t('passage.rewrite')).click()
  const accept = button(page, t('passage.accept'))
  const again = button(page, t('passage.again'))
  await expect(accept).toBeEnabled()

  const request = await hold(page, 'POST', `${url(slug, 1)}/approve`)
  await approve(page).click()
  await request.arrived
  await expect(replacement).toBeDisabled()
  await expect(accept).toBeDisabled()
  await expect(again).toBeDisabled()
  await page.getByRole('tab', { name: t('chapter.versions') }).click()
  await button(page, t('chapter.version', { v: 1 })).click()
  const restore = button(page, t('chapter.restore'))
  await expect(restore).toBeDisabled()

  await request.fail()
  await expect(restore).toBeEnabled()
  await expect(accept).toBeEnabled()
  await expect(again).toBeEnabled()
  await page.getByRole('tab', { name: t('check.heading') }).click()
  await expect(replacement).toBeEnabled()
  await expect(editor(page)).toHaveValue(content)
})

/** Leaves the chapter through links and opens another one; page.goto would drop the running request. */
async function openByLinks(page: Page, slug: string, number: number) {
  if (page.url().includes(`/projects/${slug}/`)) await page.getByRole('link', { name: t('chapter.back') }).click()
  else await page.locator(`.side-recent a[href="/projects/${slug}"]`).click()
  await page.locator('main').getByRole('link', { name: `Kapitel ${number}`, exact: true }).click()
  await expect(page).toHaveURL(url(slug, number))
}

test('a Bible proposal cannot end the lock of a running approval', async ({ page, api }) => {
  const slug = await api.newProject('Vorschlag während der Abnahme')
  await addChecked(api, slug, 1)
  const entry = { type: 'place', name: 'Skarvik', description: 'Ein Hafen.', status: 'proposed', first_chapter: 1 }
  await api.call('POST', `/projects/${slug}/bible`, entry)
  await page.goto(`${url(slug, 1)}?panel=proposals`)
  const confirmEntry = button(page, t('common.confirm'))
  const rejectEntry = button(page, t('chapter.reject'))
  await expect(confirmEntry).toBeEnabled()

  const request = await hold(page, 'POST', `${url(slug, 1)}/approve`)
  await approve(page).click()
  await request.arrived
  await expect(confirmEntry).toBeDisabled()
  await expect(rejectEntry).toBeDisabled()
  await request.fail()
  await expect(confirmEntry).toBeEnabled()
  await expect(rejectEntry).toBeEnabled()
})

test('neither a passage variant nor the style model changes the text while the approval runs', async ({ page, api }) => {
  const slug = await api.newProject('Varianten während der Abnahme')
  await addChecked(api, slug, 1)
  // The style model is off in these tests, so its answers are ours.
  await page.route('**/api/health', async (route) => {
    const response = await route.fetch()
    const health = (await response.json()) as { style_models: Record<string, string> }
    const style_models = Object.fromEntries(Object.keys(health.style_models).map((family) => [family, 'ok']))
    await route.fulfill({ response, json: { ...health, style_models } })
  })
  const paragraph = 'Jonas wartet am Hafen.'
  await page.route('**/style-score', (route) =>
    route.fulfill({ json: [{ index: 0, offset: TEXT.indexOf(paragraph), length: paragraph.length, text: paragraph, score: 20 }] }),
  )
  await page.route('**/style-rewrite', (route) => route.fulfill({ json: { original: paragraph, text: 'Jonas harrt aus.' } }))
  await page.goto(`${url(slug, 1)}?panel=style`)
  await button(page, t('styleModel.score')).click()
  await button(page, t('styleModel.rewrite')).click()
  const replace = button(page, t('styleModel.accept'))
  await expect(replace).toBeEnabled()

  await placeCursor(editor(page))
  await editor(page).press('Shift+End')
  await page.getByRole('radio', { name: t('passage.variantCount', { count: 2 }) }).click()
  await button(page, t('passage.rewrite')).click()
  const variants = page.getByRole('button', { name: t('passage.acceptVariant'), exact: true })
  await expect(variants).toHaveCount(2)

  const request = await hold(page, 'POST', `${url(slug, 1)}/approve`)
  await approve(page).click()
  await request.arrived
  await expect(replace).toBeDisabled()
  await expect(variants.first()).toBeDisabled()
  await expect(variants.last()).toBeDisabled()
  await request.fail()
  await expect(variants.first()).toBeEnabled()
  await replace.click()
  await expect(editor(page)).toHaveValue(TEXT.replace(paragraph, 'Jonas harrt aus.'))
})

test('a running approval never locks another chapter or project', async ({ page, api }) => {
  const slug = await api.newProject('Abnahme und Wechsel')
  const other = await api.newProject('Anderes Projekt')
  await addChecked(api, slug, 1)
  await addChecked(api, slug, 2)
  await addChecked(api, other, 1)
  await page.goto(url(slug, 1))
  const request = await hold(page, 'POST', `${url(slug, 1)}/approve`)
  await approve(page).click()
  await request.arrived

  await openByLinks(page, slug, 2)
  await expect(editor(page)).toBeEditable()
  await expect(approving(page)).toBeHidden()
  await openByLinks(page, other, 1)
  await expect(editor(page)).toBeEditable()
  await editor(page).press('Control+End')
  await editor(page).pressSequentially(' Ende.')

  await request.release()
  await expect.poll(async () => (await load(api, slug)).status).toBe('approved')
  await expect(editor(page)).toBeEditable()
  await expect(editor(page)).toHaveValue(`${TEXT} Ende.`)
  await button(page, t('chapter.saveText')).click()
  await expect.poll(() => load(api, other)).toMatchObject({ content: `${TEXT} Ende.` })
  expect(await load(api, slug, 2)).toMatchObject({ content: TEXT, status: 'auto_checked' })
})

test('the scene plan is locked as text while Claude generates it', async ({ page, api }) => {
  const slug = await plannedProject(api, 'Szenenplan als Text')
  await page.goto(url(slug, 1))
  await button(page, t('storyOverview.board.text')).click()
  await placeCursor(plan(page))

  const failing = await hold(page, 'POST', `${url(slug, 1)}/beats`)
  await generate(page).click()
  await failing.arrived
  await expectLocked(plan(page), PLAN)
  await expect(generating(page)).toBeVisible()
  await failing.fail()
  await expect(failed(page)).toBeVisible()
  await expect(generating(page)).toBeHidden()
  await expectEditableAgain(page, plan(page), PLAN)

  // Unsaved input is stored first, and notes written meanwhile stay.
  const edited = await plan(page).inputValue()
  const request = await hold(page, 'POST', `${url(slug, 1)}/beats`)
  await generate(page).click()
  await request.arrived
  expect((await load(api, slug)).beats).toBe(edited)
  await expect(plan(page)).not.toBeEditable()
  const notes = page.getByRole('textbox', { name: t('chapters.brief'), exact: true })
  await notes.fill('Neue Notizen')
  await request.release()
  await expect(plan(page)).toBeEditable()
  const generated = (await load(api, slug)).beats
  expect(generated).not.toBe(edited)
  await expect(plan(page)).toHaveValue(generated)
  await expect(notes).toHaveValue('Neue Notizen')
})

test('the scene cards are locked while Claude generates the plan', async ({ page, api }) => {
  const slug = await plannedProject(api, 'Szenenplan als Karten')
  await page.goto(url(slug, 1))
  const cards = page.locator('.scene-cards')
  const title = cards.getByRole('textbox', { name: t('storyOverview.scene.title') })
  const summary = cards.getByRole('textbox', { name: t('storyOverview.scene.summary') })
  const add = button(page, t('storyOverview.board.add'))
  const edit = (n: number) => button(page, t('storyOverview.board.edit', { n }))
  const tool = (key: string) => button(page, t(`storyOverview.board.${key}`))

  const cardsOnly = await hold(page, 'POST', `${url(slug, 1)}/beats`)
  await generate(page).click()
  await cardsOnly.arrived
  await expect(generating(page)).toBeVisible()
  await expect(edit(1)).toBeDisabled()
  await expect(add).toBeDisabled()
  await cards.getByText('Der Hafen').dragTo(cards.getByText('Der Turm'))
  await expect(cards.locator('.scene-title')).toHaveText(['Der Turm', 'Der Hafen'])
  await cardsOnly.fail()
  await expect(add).toBeEnabled()
  await cards.getByText('Der Hafen').dragTo(cards.getByText('Der Turm'))
  await expect(cards.locator('.scene-title')).toHaveText(['Der Hafen', 'Der Turm'])

  // A card in edit mode: its fields are locked too and keep their input after an error.
  await edit(1).click()
  await title.fill('Der alte Hafen')
  await placeCursor(summary)
  const failing = await hold(page, 'POST', `${url(slug, 1)}/beats`)
  await generate(page).click()
  await failing.arrived
  await expect(title).toBeEnabled()
  await expect(title).not.toBeEditable()
  await expectLocked(summary, 'Jonas wartet.')
  await expect(tool('later')).toBeDisabled()
  await expect(tool('remove')).toBeDisabled()
  await failing.fail()
  await expectEditableAgain(page, summary, 'Jonas wartet.')
  await expect(tool('remove')).toBeEnabled()

  // The generated plan replaces the open card: its old text must not get into the new plan.
  await generate(page).click()
  await expect(generating(page)).toBeHidden()
  await expect(title).toBeHidden()
  const { beats } = await load(api, slug)
  expect(beats).not.toContain('Der alte Hafen')
  await edit(1).click()
  await expect(title).toBeEditable()
  await expect(title).not.toHaveValue('Der alte Hafen')
})

test('a running scene plan never locks another chapter', async ({ page, api }) => {
  const slug = await plannedProject(api, 'Szenenplan und Wechsel')
  await addPlanned(api, slug, 2)
  await page.goto(url(slug, 1))
  await button(page, t('storyOverview.board.text')).click()
  const request = await hold(page, 'POST', `${url(slug, 1)}/beats`)
  await generate(page).click()
  await request.arrived

  await openByLinks(page, slug, 2)
  await button(page, t('storyOverview.board.text')).click()
  await expect(plan(page)).toBeEditable()
  await expect(generating(page)).toBeHidden()
  await plan(page).fill('Mein eigener Plan')
  await request.release()
  await expect.poll(async () => (await load(api, slug)).beats).not.toBe(PLAN)
  await expect(plan(page)).toBeEditable()
  await expect(plan(page)).toHaveValue('Mein eigener Plan')
})

test('a chapter opened again while its approval runs is still locked', async ({ page, api }) => {
  const slug = await api.newProject('Rückkehr zur Abnahme')
  await addChecked(api, slug, 1)
  await addChecked(api, slug, 2)
  await page.goto(url(slug, 1))
  const failing = await hold(page, 'POST', `${url(slug, 1)}/approve`)
  await approve(page).click()
  await failing.arrived
  await openByLinks(page, slug, 2)
  await openByLinks(page, slug, 1)
  await expect(approving(page)).toBeVisible()
  await expect(editor(page)).not.toBeEditable()
  await expect(button(page, t('chapter.delete'))).toBeDisabled()
  await failing.fail()
  await expect(failed(page)).toBeVisible()
  await expect(approving(page)).toBeHidden()
  await expect(editor(page)).toBeEditable()

  const request = await hold(page, 'POST', `${url(slug, 1)}/approve`)
  await approve(page).click()
  await request.arrived
  await openByLinks(page, slug, 2)
  await openByLinks(page, slug, 1)
  await expect(approving(page)).toBeVisible()
  await request.release()
  // The view shows the approved chapter without being opened once more.
  await expect(button(page, t('chapter.reopen'))).toBeEnabled()
  await expect(approving(page)).toBeHidden()
  await expect(editor(page)).toHaveValue(TEXT)
})

test('a chapter opened again while its scene plan is generated is still locked', async ({ page, api }) => {
  const slug = await plannedProject(api, 'Rückkehr zum Szenenplan')
  await addPlanned(api, slug, 2)
  await page.goto(url(slug, 1))
  await button(page, t('storyOverview.board.text')).click()
  const request = await hold(page, 'POST', `${url(slug, 1)}/beats`)
  await generate(page).click()
  await request.arrived
  await openByLinks(page, slug, 2)
  await openByLinks(page, slug, 1)
  await button(page, t('storyOverview.board.text')).click()
  await expect(generating(page)).toBeVisible()
  await expect(plan(page)).not.toBeEditable()
  const notes = page.getByRole('textbox', { name: t('chapters.brief'), exact: true })
  await notes.fill('Neue Notizen')

  await request.release()
  await expect(plan(page)).toBeEditable()
  const { beats } = await load(api, slug)
  expect(beats).not.toBe(PLAN)
  await expect(plan(page)).toHaveValue(beats)
  // Saving the notes keeps the generated plan.
  await expect(notes).toHaveValue('Neue Notizen')
  await button(page, t('common.save')).click()
  await expect.poll(() => load(api, slug)).toMatchObject({ brief: 'Neue Notizen', beats })
})

test('approving the plan closes a scene card that is being edited', async ({ page, api }) => {
  const slug = await plannedProject(api, 'Offene Karte')
  await page.goto(url(slug, 1))
  const title = page.locator('.scene-cards').getByRole('textbox', { name: t('storyOverview.scene.title') })
  await button(page, t('storyOverview.board.edit', { n: 1 })).click()
  await expect(title).toBeEditable()
  await button(page, t('chapter.approvePlan')).click()
  await expect(button(page, t('chapter.reopenPlan'))).toBeVisible()
  await expect(title).toBeHidden()
})
