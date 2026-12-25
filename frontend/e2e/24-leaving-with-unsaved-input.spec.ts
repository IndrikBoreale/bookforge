// Leaving a chapter with unsaved input: BookForge asks inside the app, the browser asks on reload
// and close. Nothing is asked without unsaved input, and never twice.
import type { APIRequestContext, Page } from '@playwright/test'
import { type Api, expect, hold, t, test } from './fixtures.ts'

type Chapter = { title: string; brief: string; beats: string; content: string; status: string; versions: unknown[] }
type Projects = { slug: string; other: string }

const TYPED = 'Ungespeicherter Satz der Autorin.'
const TEXT = 'Mara steht am Turm.\n\nJonas wartet am Hafen.'
const PLAN = '1. **Der Turm**\n   POV: Mara | Ort: Leuchtturm\n   Mara sieht das Schiff.'

const url = (slug: string, number = 2) => `/projects/${slug}/chapters/${number}`
const load = (api: Api, slug: string, number = 2) => api.call<Chapter>('GET', url(slug, number))
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const field = (page: Page, name: string) => page.getByRole('textbox', { name, exact: true })
const editor = (page: Page) => field(page, t('chapter.text'))
const titleField = (page: Page, number = 2) => field(page, `${t('chapters.label', { number })} · ${t('chapters.title')}`)
const saveText = (page: Page) => button(page, t('chapter.saveText'))

const question = (page: Page) => page.getByRole('alertdialog', { name: t('leave.title') })
const answer = (page: Page, key: 'save' | 'discard' | 'stay') =>
  question(page).getByRole('button', { name: t(`leave.${key}`), exact: true })

async function addChapter(api: Api, slug: string, number: number, content = '') {
  await api.call('POST', `/projects/${slug}/chapters`, { title: `Kapitel ${number}`, brief: 'Notizen' })
  await api.call('PATCH', url(slug, number), { beats: PLAN })
  if (content) await api.call('PUT', `${url(slug, number)}/content`, { content })
}

/** Opens chapter 2 of a new project from the chapter list, so "back" stays inside the app. */
async function openChapter(page: Page, api: Api, title: string, content = TEXT): Promise<Projects> {
  const other = await api.newProject(`${title} (anderes)`)
  const slug = await api.newProject(title)
  await addChapter(api, slug, 1, TEXT)
  await addChapter(api, slug, 2, content)
  await page.goto(`/projects/${slug}/chapters`)
  await page.locator('main').getByRole('link', { name: 'Kapitel 2', exact: true }).click()
  await expect(page.locator('.chapter-plan-name')).toHaveText('Kapitel 2')
  return { slug, other }
}

async function typeText(page: Page) {
  await editor(page).press('Control+End')
  await editor(page).pressSequentially(` ${TYPED}`)
  await expect(saveText(page)).toBeEnabled()
}

/** Questions of the browser itself, answered with "stay" (the shared fixture would leave). */
function browserQuestions(page: Page) {
  const asked: string[] = []
  page.removeAllListeners('dialog')
  page.on('dialog', (dialog) => {
    if (dialog.type() !== 'beforeunload') return void dialog.accept()
    asked.push(dialog.type())
    void dialog.dismiss()
  })
  return asked
}

/** Counts how often the text of chapter `number` is sent. */
function countSaves(page: Page, slug: string, number = 2) {
  const saves: string[] = []
  page.on('request', (r) => {
    if (r.method() === 'PUT' && r.url().endsWith(`${url(slug, number)}/content`)) saves.push(r.url())
  })
  return saves
}

const toBible = (page: Page, slug: string) => page.locator(`.tabs a[href="/projects/${slug}/bible"]`)
const atBible = (page: Page, slug: string) => expect(page).toHaveURL(`/projects/${slug}/bible`)

// Scripts as strings, because the specs are type-checked without the browser's types.
const INSIDE: Record<string, { leave: (page: Page, projects: Projects) => Promise<unknown>; target: (projects: Projects) => string }> = {
  'to another chapter': {
    leave: (page) => page.getByRole('link', { name: t('shell.continue') }).click(),
    target: ({ slug }) => url(slug, 1),
  },
  'to another tab': {
    leave: (page, { slug }) => toBible(page, slug).click(),
    target: ({ slug }) => `/projects/${slug}/bible`,
  },
  'to another project': {
    leave: (page, { other }) => page.locator(`.side-recent a[href="/projects/${other}"]`).click(),
    target: ({ other }) => `/projects/${other}/chapters`,
  },
  'with the browser back button': {
    leave: (page) => page.evaluate('window.history.back()'),
    target: ({ slug }) => `/projects/${slug}/chapters`,
  },
}

const reload = async (page: Page) => {
  await page.evaluate('window.sameDocument = true')
  await page.evaluate('setTimeout(() => window.location.reload())')
}
const OUTSIDE: Record<string, { leave: (page: Page) => Promise<unknown>; left: (page: Page) => Promise<boolean> }> = {
  'by reloading the page': {
    leave: reload,
    // While the new document loads there is nothing to ask yet
    left: (page) => page.evaluate<boolean>('!window.sameDocument').catch(() => false),
  },
  'by closing the page': {
    leave: (page) => page.close({ runBeforeUnload: true }),
    left: (page) => Promise.resolve(page.isClosed()),
  },
}

for (const [name, { leave, target }] of Object.entries(INSIDE)) {
  test(`leaving ${name} asks: stay, discard`, async ({ page, api }) => {
    const projects = await openChapter(page, api, 'Verlassen')
    const asked = browserQuestions(page)
    await typeText(page)

    await leave(page, projects)
    await answer(page, 'stay').click()
    await expect(question(page)).toBeHidden()
    await expect(page).toHaveURL(url(projects.slug))
    await expect(editor(page)).toHaveValue(`${TEXT} ${TYPED}`)
    await expect(saveText(page)).toBeEnabled()

    await leave(page, projects)
    await answer(page, 'discard').click()
    await expect(page).toHaveURL(target(projects))
    await expect(question(page)).toBeHidden()
    expect((await load(api, projects.slug)).content).toBe(TEXT)
    expect(asked).toEqual([])
  })

  test(`leaving ${name} asks: save and leave`, async ({ page, api }) => {
    const projects = await openChapter(page, api, 'Speichern und verlassen')
    const asked = browserQuestions(page)
    const saves = countSaves(page, projects.slug)
    await typeText(page)
    await leave(page, projects)
    await answer(page, 'save').click()
    await expect(page).toHaveURL(target(projects))
    await expect(question(page)).toBeHidden()
    expect((await load(api, projects.slug)).content).toBe(`${TEXT} ${TYPED}`)
    expect(saves).toHaveLength(1)
    expect(asked).toEqual([])
  })

  test(`nothing is asked ${name} with only whitespace typed at the end`, async ({ page, api }) => {
    const projects = await openChapter(page, api, 'Leerzeichen')
    await editor(page).press('Control+End')
    await editor(page).press('Space')
    await editor(page).press('Enter')
    await expect(editor(page)).toHaveValue(`${TEXT} \n`)
    await leave(page, projects)
    await expect(page).toHaveURL(target(projects))
    await expect(question(page)).toBeHidden()
    expect((await load(api, projects.slug)).content).toBe(TEXT)
  })
}

for (const [name, { leave, left }] of Object.entries(OUTSIDE)) {
  test(`the browser asks ${name}`, async ({ page, api }) => {
    await openChapter(page, api, 'Browserfrage')
    const asked = browserQuestions(page)
    await typeText(page)
    await leave(page)
    await expect.poll(() => asked).toHaveLength(1)
    await expect(editor(page)).toHaveValue(`${TEXT} ${TYPED}`)
    await expect(question(page)).toBeHidden()
  })

  test(`the browser asks nothing ${name} with only whitespace typed at the end`, async ({ page, api }) => {
    await openChapter(page, api, 'Keine Browserfrage')
    const asked = browserQuestions(page)
    await editor(page).press('Control+End')
    await editor(page).press('Space')
    await expect(editor(page)).toHaveValue(`${TEXT} `)
    await leave(page)
    await expect.poll(() => left(page)).toBe(true)
    expect(asked).toEqual([])
  })
}

const FIELDS: { name: 'title' | 'brief' | 'beats'; type: (page: Page) => Promise<unknown> }[] = [
  { name: 'title', type: (page) => titleField(page).fill(TYPED) },
  { name: 'brief', type: (page) => field(page, t('chapters.brief')).fill(TYPED) },
  {
    name: 'beats',
    type: async (page) => {
      await button(page, t('storyOverview.board.edit', { n: 1 })).click()
      await field(page, t('storyOverview.scene.summary')).fill(TYPED)
    },
  },
]

for (const { name, type } of FIELDS) {
  test(`unsaved ${name} counts too`, async ({ page, api }) => {
    const { slug } = await openChapter(page, api, 'Plan verlassen', '')
    const asked = browserQuestions(page)
    await type(page)
    await reload(page)
    await expect.poll(() => asked).toHaveLength(1)
    await toBible(page, slug).click()
    await answer(page, 'save').click()
    await atBible(page, slug)
    expect((await load(api, slug))[name]).toContain(TYPED)
  })

  test(`unsaved ${name} can be discarded`, async ({ page, api }) => {
    const { slug } = await openChapter(page, api, 'Plan verwerfen', '')
    const before = await load(api, slug)
    await type(page)
    await toBible(page, slug).click()
    await answer(page, 'discard').click()
    await atBible(page, slug)
    expect(await load(api, slug)).toEqual(before)
  })
}

test('nothing is asked after the input was saved', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Gespeichert')
  await typeText(page)
  await saveText(page).click()
  await expect.poll(async () => (await load(api, slug)).content).toContain(TYPED)
  await expect(saveText(page)).toBeDisabled()
  await toBible(page, slug).click()
  await atBible(page, slug)
  await expect(question(page)).toBeHidden()
})

test('nothing is asked when only the parameters of the address change', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Werkzeug öffnen')
  await typeText(page)
  await page.getByRole('tab', { name: t('chapter.versions') }).click()
  await expect(page).toHaveURL(/panel=versions/)
  await expect(question(page)).toBeHidden()

  // The palette adds a history entry; "back" to the same chapter is no leaving either.
  await page.keyboard.press('Control+k')
  const palette = page.getByRole('dialog', { name: t('palette.open') })
  await palette.getByRole('combobox').fill(t('check.action'))
  await palette.getByRole('option', { name: t('check.action') }).first().click()
  await expect(page).toHaveURL(/panel=check/)
  await expect(question(page)).toBeHidden()
  await page.evaluate('window.history.back()')
  await expect(page).toHaveURL(/panel=versions/)
  await expect(question(page)).toBeHidden()
  await expect(editor(page)).toHaveValue(`${TEXT} ${TYPED}`)

  await toBible(page, slug).click()
  await expect(question(page)).toBeVisible()
})

test('nothing is asked when a chapter with unsaved text is deleted', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Löschen')
  await typeText(page)
  await button(page, t('chapter.delete')).click()
  await expect(page).toHaveURL(`/projects/${slug}/chapters`)
  await expect(question(page)).toBeHidden()
})

test('after "stay" the author types on where they were, and "discard" is marked as risky', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Bleiben')
  let expected = TEXT
  await editor(page).press('Control+Home')
  for (let i = 0; i < 4; i++) await editor(page).press('ArrowRight') // behind "Mara"
  const type = async (key: string) => {
    await page.keyboard.type(key)
    const at = 'Mara'.length + expected.length - TEXT.length
    expected = expected.slice(0, at) + key + expected.slice(at)
    await expect(editor(page)).toHaveValue(expected)
  }
  await type('0')
  const stay: (() => Promise<unknown>)[] = [
    () => page.keyboard.press('Escape'),
    () => page.mouse.click(5, 5),
    () => page.keyboard.press('Enter'), // "stay" has the focus
    () => answer(page, 'stay').click(),
  ]
  for (const [i, act] of stay.entries()) {
    await toBible(page, slug).click()
    await expect(answer(page, 'stay')).toBeFocused()
    await expect(answer(page, 'discard')).toHaveClass(/danger/)
    await act()
    await expect(question(page)).toBeHidden()
    await expect(page).toHaveURL(url(slug))
    await type(String(i + 1))
  }
})

test('after "stay" a scene title is not replaced by the next key', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Szenentitel', '')
  await button(page, t('storyOverview.board.edit', { n: 1 })).click()
  const title = field(page, t('storyOverview.scene.title'))
  await title.press('End')
  await title.pressSequentially('!')
  await toBible(page, slug).click()
  await answer(page, 'stay').click()
  await expect(question(page)).toBeHidden()
  await page.keyboard.type('?')
  await expect(title).toHaveValue('Der Turm!?')
})

test('no shortcut works behind the question, and it comes back after the palette', async ({ page, api }) => {
  await openChapter(page, api, 'Palette')
  await typeText(page)
  await page.keyboard.press('Control+k')
  const palette = page.getByRole('dialog', { name: t('palette.open') })
  await palette.getByRole('combobox').fill(t('nav.library'))
  await palette.getByRole('option', { name: t('nav.library') }).first().click()
  await expect(question(page)).toBeVisible()
  await page.keyboard.press('Control+k')
  await page.keyboard.press('Escape')
  await expect(question(page)).toBeHidden()
  await expect(palette).toBeHidden()
  await page.keyboard.type('!')
  await expect(editor(page)).toHaveValue(`${TEXT} ${TYPED}!`)
})

test('the second click of a double click never answers the question', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Doppelklick')
  await typeText(page)
  await toBible(page, slug).dblclick({ delay: 40 })
  await expect(question(page)).toBeVisible()
  await answer(page, 'stay').click()
  await expect(question(page)).toBeHidden()

  // The same with a link exactly where "discard" appears
  await toBible(page, slug).click()
  const { x, y } = (await answer(page, 'discard').boundingBox())!
  await answer(page, 'stay').click()
  await expect(question(page)).toBeHidden()
  await page.evaluate(
    `document.querySelector('.tabs a[href$="/bible"]').style.cssText = 'position: fixed; left: ${x}px; top: ${y}px; z-index: 99'`,
  )
  await page.mouse.dblclick(x + 20, y + 15, { delay: 40 })
  await expect(question(page)).toBeVisible()
  await expect(page).toHaveURL(url(slug))
  await expect(editor(page)).toHaveValue(`${TEXT} ${TYPED}`)
})

test('the question can come again after the browser closed the dialog on its own', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Dialog zu')
  await typeText(page)
  await toBible(page, slug).click()
  await expect(question(page)).toBeVisible()
  await page.evaluate(`document.querySelector('.leave-dialog').close()`)
  await expect(question(page)).toBeHidden()
  await toBible(page, slug).click()
  await expect(question(page)).toBeVisible()
  await expect(page).toHaveURL(url(slug))
})

test('address, history, cursor and scroll position survive going back several times', async ({ page, api }) => {
  const long = Array.from({ length: 80 }, (_, i) => `Absatz ${i + 1} am Turm.`).join('\n\n')
  const { slug } = await openChapter(page, api, 'Verlauf', long)
  await editor(page).press('Control+Home')
  await editor(page).pressSequentially('Neu. ')
  await page.evaluate(`document.querySelector('textarea.editor').scrollTop = 300; window.scrollTo(0, 400)`)
  const state = () =>
    page.evaluate(`(() => {
      const el = document.querySelector('textarea.editor')
      return { index: history.state.idx, entries: history.length, path: location.pathname, cursor: el.selectionStart,
        text: el.value, inside: el.scrollTop, scroll: window.scrollY, focused: document.activeElement === el }
    })()`)
  const before = await state()
  expect(before).toMatchObject({ path: url(slug), cursor: 5, inside: 300, focused: true })
  expect((before as { scroll: number }).scroll).toBeGreaterThan(100)

  for (let i = 0; i < 3; i++) {
    await page.evaluate('window.history.back()')
    await expect(question(page)).toBeVisible()
    // Again while the question is open
    if (i === 1) await page.evaluate('window.history.back()')
    await expect.poll(async () => (await state()) as object).toMatchObject({ path: url(slug) })
    await page.keyboard.press('Escape')
    await expect(question(page)).toBeHidden()
    await expect.poll(state).toEqual(before)
  }

  await page.evaluate('window.history.back()')
  await answer(page, 'discard').click()
  await expect(page).toHaveURL(`/projects/${slug}/chapters`)
  await page.evaluate('window.history.forward()')
  await expect(page).toHaveURL(url(slug))
  await expect(editor(page)).toHaveValue(long)
})

test('two quick steps back leave address and history intact', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Schnell zurück')
  await toBible(page, slug).click()
  await page.locator(`.tabs a[href="/projects/${slug}/chapters"]`).click()
  await page.locator('main').getByRole('link', { name: 'Kapitel 2', exact: true }).click()
  await typeText(page)
  const index = await page.evaluate('history.state.idx')
  // The second step comes while the router takes the first one back
  await page.evaluate(`addEventListener('popstate', () => setTimeout(() => history.back(), 1), { once: true }); history.back()`)
  await expect(question(page)).toBeVisible()
  await answer(page, 'stay').click()
  await expect(question(page)).toBeHidden()
  await expect(page).toHaveURL(url(slug))
  expect(await page.evaluate('history.state.idx')).toBe(index)
  await expect(editor(page)).toHaveValue(`${TEXT} ${TYPED}`)
})

/** Discards the text of a chapter for another project that has not loaded yet: the old view is still shown. */
async function discardForSlowProject(page: Page, api: Api, withCheck = false) {
  // From chapter 2 back to chapter 2 of another project: the old view stays until that one has loaded
  const other = await api.newProject('Langsames Laden (anderes)')
  await addChapter(api, other, 1, TEXT)
  await addChapter(api, other, 2, TEXT)
  const slug = await api.newProject('Langsames Laden')
  await addChapter(api, slug, 1, TEXT)
  await addChapter(api, slug, 2, TEXT)
  await page.goto(url(other))
  await expect(editor(page)).toHaveValue(TEXT)
  const start = await page.evaluate<number>('history.state.idx')
  await page.locator(`.side-recent a[href="/projects/${slug}"]`).click()
  await page.locator('main').getByRole('link', { name: 'Kapitel 2', exact: true }).click()
  await expect(page).toHaveURL(url(slug))
  const asked = browserQuestions(page)
  const finish = withCheck ? await holdVoiceCheck(page, slug) : () => {}
  await typeText(page)
  const project = await hold(page, 'GET', `/projects/${other}`)
  await page.evaluate(`history.go(${start} - history.state.idx)`)
  await answer(page, 'discard').click()
  await project.arrived
  await expect(page).toHaveURL(url(other))
  await expect(question(page)).toBeHidden()
  await expect(editor(page)).toHaveValue(TEXT) // discarded, although it is still on the screen
  return { slug, asked, project, finish }
}

test('a second link is followed without a question while the next project still loads', async ({ page, api }) => {
  const { project } = await discardForSlowProject(page, api)
  await page.locator('.side-nav').getByRole('link', { name: t('nav.library') }).click()
  await expect(page).toHaveURL('/library')
  await expect(question(page)).toBeHidden()
  await project.release()
})

test('the browser does not ask again while the next project still loads', async ({ page, api }) => {
  const { slug, asked, project } = await discardForSlowProject(page, api)
  await reload(page)
  await expect.poll(() => OUTSIDE['by reloading the page'].left(page)).toBe(true)
  expect(asked).toEqual([])
  expect((await load(api, slug)).content).toBe(TEXT)
  await project.release()
})

test('a failed part keeps the author in the chapter with the rest of the input', async ({ page, api }) => {
  // Only a translation has an editable title and text at the same time
  const source = await api.newProject('Teilfehler')
  await addChapter(api, source, 1, TEXT)
  await api.approveChapter(source, 1)
  const { slug } = await api.call<{ slug: string }>('POST', `/projects/${source}/translations`)
  await api.call('POST', `/projects/${slug}/translation/start`)
  await api.call('GET', `/projects/${slug}/translation/job`)
  const { content } = await load(api, slug, 1)

  await page.goto(url(slug, 1))
  await typeText(page)
  await titleField(page, 1).fill('A new title')
  const text = await hold(page, 'PUT', `${url(slug, 1)}/content`)
  await toBible(page, slug).click()
  await answer(page, 'save').click()
  await text.arrived
  await text.fail()

  await expect(answer(page, 'stay')).toBeFocused()
  await expect(question(page).getByText(t('errors.llm.empty'))).toBeVisible()
  expect(await load(api, slug, 1)).toMatchObject({ title: 'A new title', content })
  await answer(page, 'stay').click()
  await expect(question(page)).toBeHidden()
  await expect(page).toHaveURL(url(slug, 1))
  await expect(page.locator('main').getByText(t('errors.llm.empty'))).toBeVisible()
  await expect(titleField(page, 1)).toHaveValue('A new title')
  await expect(editor(page)).toHaveValue(`${content} ${TYPED}`)

  await toBible(page, slug).click()
  await expect(question(page).getByText(t('errors.llm.empty'))).toBeHidden()
  await answer(page, 'save').click()
  await atBible(page, slug)
  expect((await load(api, slug, 1)).content).toBe(`${content} ${TYPED}`)
})

test('leaving while the text is being saved waits for that save', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Speichern läuft')
  const saves = countSaves(page, slug)
  await typeText(page)
  const text = await hold(page, 'PUT', `${url(slug)}/content`)
  await saveText(page).click()
  await text.arrived
  await toBible(page, slug).click()
  await expect(question(page).getByText(t('leave.busy'))).toBeVisible()
  await expect(answer(page, 'save')).toBeDisabled()
  await text.release()
  await atBible(page, slug)
  await expect(question(page)).toBeHidden()
  expect((await load(api, slug)).content).toBe(`${TEXT} ${TYPED}`)
  expect(saves).toHaveLength(1)
})

test('leaving asks when the running save fails', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Speichern scheitert')
  await typeText(page)
  const text = await hold(page, 'PUT', `${url(slug)}/content`)
  await saveText(page).click()
  await text.arrived
  await toBible(page, slug).click()
  await expect(answer(page, 'save')).toBeDisabled()
  await text.fail()
  await expect(answer(page, 'save')).toBeEnabled()
  await expect(page).toHaveURL(url(slug))
  await answer(page, 'save').click()
  await atBible(page, slug)
  expect((await load(api, slug)).content).toBe(`${TEXT} ${TYPED}`)
})

test('leaving during an approval waits only for the text to be saved', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Abnahme läuft')
  await api.approveChapter(slug, 1)
  await api.call('POST', `${url(slug)}/check`)
  await page.reload()
  const saves = countSaves(page, slug)
  await typeText(page)
  const text = await hold(page, 'PUT', `${url(slug)}/content`)
  const approval = await hold(page, 'POST', `${url(slug)}/approve`)
  await button(page, t('chapter.approve')).click()
  await text.arrived
  await toBible(page, slug).click()
  await expect(answer(page, 'save')).toBeDisabled()
  await text.release()
  await atBible(page, slug)
  await approval.arrived
  expect((await load(api, slug)).content).toBe(`${TEXT} ${TYPED}`)
  expect(saves).toHaveLength(1)
  await approval.release()
})

test('leaving during the scene plan generation cannot overwrite the new plan', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Erzeugung läuft', '')
  await api.prepareScript(slug)
  const beats = await hold(page, 'POST', `${url(slug)}/beats`)
  await button(page, t('chapter.regenerateBeats')).click()
  await beats.arrived
  await titleField(page).fill(TYPED)
  await toBible(page, slug).click()
  await expect(question(page).getByText(t('leave.busy'))).toBeVisible()
  await expect(answer(page, 'save')).toBeDisabled()
  await beats.release()
  await expect(answer(page, 'save')).toBeEnabled()
  const generated = (await load(api, slug)).beats
  expect(generated).not.toBe(PLAN)
  await answer(page, 'save').click()
  await atBible(page, slug)
  expect(await load(api, slug)).toMatchObject({ title: TYPED, beats: generated })
})

test('leaving while a passage is being accepted cannot bring the old text back', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Passage läuft')
  const saves = countSaves(page, slug)
  await typeText(page)
  await editor(page).press('Control+Home')
  await editor(page).press('Shift+End')
  await button(page, t('passage.rewrite')).click()
  const accept = await hold(page, 'POST', `${url(slug)}/passage/accept`)
  await button(page, t('passage.accept')).click()
  await accept.arrived
  await toBible(page, slug).click()
  await expect(answer(page, 'save')).toBeDisabled()
  await accept.release()
  await atBible(page, slug)
  const { content } = await load(api, slug)
  expect(content).toContain(TYPED)
  expect(content).not.toContain('Mara steht am Turm.')
  expect(saves).toEqual([])
})

test('text that can no longer be saved is not dropped by "save and leave"', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Anderswo abgenommen')
  await api.approveChapter(slug, 1)
  const check = await hold(page, 'POST', `${url(slug)}/check`)
  await page.getByRole('tab', { name: t('check.heading') }).click()
  await button(page, t('check.run')).click()
  await check.arrived
  await editor(page).press('Control+End')
  await editor(page).pressSequentially(` ${TYPED}`) // saving is disabled while the check runs
  await api.approveChapter(slug, 2) // e.g. in a second tab
  await check.release()
  await expect(editor(page)).not.toBeEditable()
  await toBible(page, slug).click()
  await answer(page, 'save').click()
  await expect(question(page).getByText(t('errors.chapter.locked', { number: 2 }))).toBeVisible()
  await expect(page).toHaveURL(`${url(slug)}?panel=check`)
  await expect(editor(page)).toHaveValue(`${TEXT} ${TYPED}`)
})

test('notes cannot be typed into a plan that is just being approved', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Plan wird fix', '')
  const notes = field(page, t('chapters.brief'))
  await notes.fill('Neue Notizen')
  const approval = await hold(page, 'POST', `${url(slug)}/plan/approve`)
  await button(page, t('chapter.approvePlan')).click()
  await approval.arrived
  await expect(notes).not.toBeEditable()
  await expect(titleField(page)).not.toBeEditable()
  await expect(button(page, t('storyOverview.board.edit', { n: 1 }))).toBeHidden()
  await approval.fail()
  await expect(notes).toBeEditable()
  await expect(titleField(page)).toBeEditable()
  await expect(notes).toHaveValue('Neue Notizen')
})

/** Holds the dialogue check and answers it without findings; the fake has no voice profiles. */
async function holdVoiceCheck(page: Page, slug: string) {
  let finish = () => {}
  const finished = new Promise<void>((resolve) => (finish = resolve))
  let arrive = () => {}
  const arrived = new Promise<void>((resolve) => (arrive = resolve))
  await page.route(`**/api${url(slug)}/voices/check`, async (route) => {
    arrive()
    await finished
    await route.fulfill({ json: { characters: ['Mara'], findings: 0 } })
  })
  await page.getByRole('tab', { name: t('check.heading') }).click()
  await button(page, t('voices.check')).click()
  await arrived
  return finish
}

test('discarded text is not saved later by a dialogue check', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Dialogprüfung verwerfen')
  const saves = countSaves(page, slug)
  const finish = await holdVoiceCheck(page, slug)
  await typeText(page)
  await toBible(page, slug).click()
  await answer(page, 'discard').click()
  await atBible(page, slug)
  // The panel reloads the chapter at the end of the check: after that no save can follow any more
  const reloaded = page.waitForResponse((res) => res.url().endsWith(`/api${url(slug)}`) && res.request().method() === 'GET')
  finish()
  await reloaded
  expect(saves).toEqual([])
  expect((await load(api, slug)).content).toBe(TEXT)
})

test('leaving during a dialogue check stores the text once', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Dialogprüfung warten')
  const saves = countSaves(page, slug)
  const finish = await holdVoiceCheck(page, slug)
  await typeText(page)
  await toBible(page, slug).click()
  await expect(answer(page, 'save')).toBeDisabled()
  finish()
  await atBible(page, slug)
  expect(saves).toHaveLength(1)
  expect((await load(api, slug)).content).toBe(`${TEXT} ${TYPED}`)
})

test('the text is locked while a located fix is stored, so nothing can overwrite the fix', async ({ page, api }) => {
  const quote = 'Der Wind trug den Geruch von Salz und Tang über die Klippen.' // the fake finds its own sentences
  const { slug } = await openChapter(page, api, 'Fix übernehmen', `${TEXT}\n\n${quote}`)
  const issue = await api.call<{ id: number }>('POST', `/projects/${slug}/autofix/state-conflicts/2`, {
    category: 'other', severity: 'medium', entity: 'Mara', quote, explanation: 'Widerspruch.', suggestion: '',
  })
  const fix = await api.call<{ id: number }>('POST', `/projects/${slug}/autofix/issues/${issue.id}/propose`, { instruction: '' })
  await page.goto(`${url(slug)}?panel=check`)
  await expect(button(page, t('autofix.accept'))).toBeEnabled()
  const accept = await hold(page, 'POST', `/projects/${slug}/autofix/fixes/${fix.id}/accept`)
  const reloaded = await hold(page, 'GET', url(slug))
  await button(page, t('autofix.accept')).click()
  await accept.arrived
  await expect(editor(page)).not.toBeEditable()
  await expect(page.getByText(t('chapter.textLocked'))).toBeVisible()
  // Neither can a tool change the text, e.g. load an old version
  await page.getByRole('tab', { name: t('chapter.versions') }).click()
  await button(page, t('chapter.version', { v: 1 })).click()
  await expect(button(page, t('chapter.restore'))).toBeDisabled()
  await expect(button(page, t('passage.rewrite'))).toBeDisabled()
  await accept.release()
  await reloaded.arrived // the view still shows the old text
  await expect(editor(page)).not.toBeEditable()
  await reloaded.release()
  await expect(editor(page)).toBeEditable()
  await expect(page.getByText(t('chapter.textLocked'))).toBeHidden()
  const { content } = await load(api, slug)
  expect(content).not.toContain(quote)
  await expect(editor(page)).toHaveValue(content)
  await toBible(page, slug).click()
  await atBible(page, slug)
})

test('the text is locked from the start of the autopilot until its result is shown', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Autopilot startet')
  await api.prepareScript(slug)
  await api.approveChapter(slug, 1)
  await page.goto(`${url(slug)}?panel=autopilot`)
  const start = await hold(page, 'POST', `${url(slug)}/autopilot`)
  await button(page, t('autopilot.startRevise')).click()
  await start.arrived
  await expect(editor(page)).not.toBeEditable()
  await start.fail()
  await expect(editor(page)).toBeEditable()

  await button(page, t('autopilot.startRevise')).click()
  await expect(button(page, t('autopilot.cancel'))).toBeVisible()
  const result = await hold(page, 'GET', url(slug))
  await result.arrived // the run has ended, the view still shows the old text
  await expect(button(page, t('autopilot.cancel'))).toBeHidden()
  await expect(editor(page)).not.toBeEditable()
  await result.release()
  await expect(editor(page)).toBeEditable()
  await expect(editor(page)).toHaveValue((await load(api, slug)).content)
})

/** Chapter 2, ready to be rewritten; the fake writes slowly for this feedback (`app/llm/fake.py`). */
async function openForRewrite(page: Page, api: Api, title: string) {
  const { slug } = await openChapter(page, api, title)
  await api.prepareScript(slug)
  await api.approveChapter(slug, 1)
  await page.goto(`${url(slug)}?panel=revise`)
  const calls: string[] = []
  const aborted: string[] = []
  const isDraft = (u: string) => u.endsWith(`${url(slug)}/draft`)
  page.on('request', (r) => void (isDraft(r.url()) && calls.push(r.url())))
  page.on('requestfailed', (r) => void (isDraft(r.url()) && aborted.push(r.url())))
  await page.getByPlaceholder(t('chapter.feedbackPlaceholder')).fill('Mehr Spannung. [langsam]')
  return { slug, calls, aborted }
}

/** Waits until nothing of a cancelled rewrite runs any more. Until then the chapter is taken, so no
 * passage can be rewritten; the answer to that is stored nowhere. */
const rewriteEnded = (request: APIRequestContext, slug: string) =>
  expect
    .poll(async () => {
      const [selection] = TEXT.split('\n')
      const data = { content: TEXT, start: 0, end: selection.length }
      return (await request.post(`/api${url(slug)}/passage`, { data })).text()
    })
    .toContain('"type": "done"')

test('leaving while the text is saved before a rewrite keeps the text and stops the rewrite', async ({ page, api }) => {
  const { slug, calls, aborted } = await openForRewrite(page, api, 'Neuschreiben verlassen')
  const saves = countSaves(page, slug)
  await typeText(page)
  const text = await hold(page, 'PUT', `${url(slug)}/content`)
  await hold(page, 'POST', `${url(slug)}/draft`)
  await button(page, t('chapter.rewrite')).click()
  await text.arrived
  await toBible(page, slug).click()
  await expect(question(page).getByText(t('leave.busy'))).toBeVisible()
  await expect(answer(page, 'save')).toBeDisabled()
  await text.release()
  await atBible(page, slug)

  // Never sent, or sent and cancelled by the page; held back, so the backend never saw it
  await expect.poll(() => aborted.length).toBe(calls.length)
  expect(saves).toHaveLength(1)
  const { content, versions } = await load(api, slug)
  expect(content).toBe(`${TEXT} ${TYPED}`)
  expect(versions).toHaveLength(2)
})

test('leaving while Claude writes asks nothing and keeps the last saved version', async ({ page, api, request }) => {
  const { slug, calls, aborted } = await openForRewrite(page, api, 'Schreiben verlassen')
  const asked = browserQuestions(page)
  const before = await load(api, slug)
  await button(page, t('chapter.rewrite')).click()
  await expect(page.locator('.live-text')).toContainText('Der Wind trug den Geruch')
  await toBible(page, slug).click()
  await atBible(page, slug)
  await expect(question(page)).toBeHidden()
  expect(asked).toEqual([])

  await expect.poll(() => aborted.length).toBe(1)
  expect(calls).toHaveLength(1)
  await rewriteEnded(request, slug)
  expect(await load(api, slug)).toEqual(before)
})

test('discarded text is not saved by a dialogue check that ends while the next project loads', async ({ page, api }) => {
  const { slug, project, finish } = await discardForSlowProject(page, api, true)
  const saves = countSaves(page, slug)
  const reloaded = page.waitForResponse((res) => res.url().endsWith(`/api${url(slug)}`) && res.request().method() === 'GET')
  finish()
  await reloaded
  expect(saves).toEqual([])
  expect((await load(api, slug)).content).toBe(TEXT)
  await project.release()
})

test('a dialogue check that ends after a rewrite does not bring the old text back', async ({ page, api }) => {
  const { slug } = await openForRewrite(page, api, 'Prüfung nach Neuschreiben')
  await page.getByPlaceholder(t('chapter.feedbackPlaceholder')).fill('Mehr Spannung.')
  const saves = countSaves(page, slug)
  const finish = await holdVoiceCheck(page, slug)
  await typeText(page)
  await page.getByRole('tab', { name: t('chapter.revise') }).click()
  await button(page, t('chapter.rewrite')).click()
  await expect.poll(async () => (await load(api, slug)).versions).toHaveLength(3)
  await expect(editor(page)).toBeEditable()
  const { content } = await load(api, slug)
  const reloaded = page.waitForResponse((res) => res.url().endsWith(`/api${url(slug)}`) && res.request().method() === 'GET')
  finish()
  await reloaded
  expect(saves).toHaveLength(1) // before the rewrite
  expect((await load(api, slug)).content).toBe(content)
  await expect(editor(page)).toHaveValue(content)
})

test('two steps back at once on a slow computer leave address and history intact', async ({ page, api }) => {
  const { slug } = await openChapter(page, api, 'Langsam zurück')
  await toBible(page, slug).click()
  await page.locator(`.tabs a[href="/projects/${slug}/chapters"]`).click()
  await page.locator('main').getByRole('link', { name: 'Kapitel 2', exact: true }).click()
  await typeText(page)
  const index = await page.evaluate('history.state.idx')
  const cdp = await page.context().newCDPSession(page)
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 })
  // The page hears of the second step before the router has taken back the first one
  await page.evaluate('history.back(); history.back()')
  await answer(page, 'stay').click()
  await expect(question(page)).toBeHidden()
  await expect(page).toHaveURL(url(slug))
  expect(await page.evaluate('history.state.idx')).toBe(index)
  await expect(editor(page)).toHaveValue(`${TEXT} ${TYPED}`)

  // The next step back starts from the right place
  await page.evaluate('history.back()')
  await answer(page, 'discard').click()
  await expect(page).toHaveURL(`/projects/${slug}/chapters`)
})

for (const [direction, key] of [['back', 'discard'], ['forward', 'save']] as const) {
  test(`two steps ${direction} at once lead to the page they were meant for after "${key}"`, async ({ page, api }) => {
    const { slug } = await openChapter(page, api, 'Zwei Schritte')
    await toBible(page, slug).click()
    await page.locator(`.tabs a[href="/projects/${slug}/chapters"]`).click()
    await expect(page).toHaveURL(`/projects/${slug}/chapters`)
    if (direction === 'back') await page.locator('main').getByRole('link', { name: 'Kapitel 2', exact: true }).click()
    else await page.evaluate('history.go(-2)')
    await expect(page).toHaveURL(url(slug))
    await typeText(page)
    const cdp = await page.context().newCDPSession(page)
    await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 })
    await page.evaluate(`history.${direction}(); history.${direction}()`)
    await answer(page, key).click()
    await expect(page).toHaveURL(`/projects/${slug}/${direction === 'back' ? 'bible' : 'chapters'}`)
    await expect(editor(page)).toBeHidden()
    await expect(question(page)).toBeHidden()
  })
}
