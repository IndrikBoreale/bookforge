// Unsaved text in the chapter view: it survives actions that only reload the chapter, gives way to
// text that was really replaced, and never moves to another chapter or project.
import type { Page } from '@playwright/test'
import { type Api, expect, t, test } from './fixtures.ts'

const TYPED = 'Ungespeicherter Satz der Autorin.'

type Chapter = {
  title: string
  brief: string
  beats: string
  content: string
  versions: unknown[]
}

const url = (slug: string, number: number) => `/projects/${slug}/chapters/${number}`
const load = (api: Api, slug: string, number = 1) => api.call<Chapter>('GET', url(slug, number))
const editor = (page: Page) => page.getByRole('textbox', { name: t('chapter.text') })
const titleField = (page: Page, number: number) =>
  page.getByRole('textbox', { name: `${t('chapters.label', { number })} · ${t('chapters.title')}` })
const saveText = (page: Page) => page.getByRole('button', { name: t('chapter.saveText') })

/** The texts of one chapter, all different per `label`, so a mix-up is visible in every field. */
const texts = (label: string) => ({
  title: `Titel ${label}`,
  brief: `Notizen ${label}`,
  beats: `Szenenplan ${label}`,
  content: `Der erste Satz aus ${label}.\n\nDer zweite Satz aus ${label}.`,
})

/** Adds a chapter with its own texts; without `written` it stays planned and has no text. */
async function addChapter(api: Api, slug: string, number: number, label: string, written = true) {
  const { title, brief, beats, content } = texts(label)
  await api.call('POST', `/projects/${slug}/chapters`, { title, brief })
  await api.call('PATCH', url(slug, number), { beats })
  if (written) await api.call('PUT', `${url(slug, number)}/content`, { content })
}

/** A logic finding of chapter 1, shown in the check panel. */
const addIssue = (api: Api, slug: string, quote: string) =>
  api.call('POST', `/projects/${slug}/autofix/state-conflicts/1`, {
    category: 'other',
    severity: 'medium',
    entity: 'Mara',
    quote,
    explanation: 'Widerspruch zum Zustand der Figur.',
    suggestion: '',
  })

async function typeText(page: Page, text = TYPED) {
  await editor(page).press('Control+End')
  await editor(page).pressSequentially(` ${text}`)
  await expect(editor(page)).toHaveValue(new RegExp(`${text}$`))
}

/** Waits until the backend has stored `expected`: the save buttons are disabled while it still saves. */
const expectStored = (api: Api, slug: string, number: number, expected: Partial<Chapter>) =>
  expect.poll(() => load(api, slug, number)).toMatchObject(expected)

/** The typed text is still there and counts as unsaved; saving stores it. */
async function expectKeptAndSaved(page: Page, api: Api, slug: string, content: string) {
  const expected = `${content} ${TYPED}`
  await expect(editor(page)).toHaveValue(expected)
  await expect(saveText(page)).toBeEnabled()
  await saveText(page).click()
  await expectStored(api, slug, 1, { content: expected })
  await expect(saveText(page)).toBeDisabled()
}

test('typed text stays when an issue is dismissed', async ({ page, api }) => {
  const slug = await api.newProject('Hinweis verwerfen')
  await addChapter(api, slug, 1, 'Hinweis')
  await addIssue(api, slug, 'Der erste Satz aus Hinweis.')
  await page.goto(`${url(slug, 1)}?panel=check`)
  await typeText(page)
  const dismiss = page.getByRole('button', { name: t('chapter.dismissIssue') })
  await dismiss.click()
  await expect(dismiss).toBeHidden()
  await expectKeptAndSaved(page, api, slug, texts('Hinweis').content)
})

test('typed text stays when a Bible proposal is rejected', async ({ page, api }) => {
  const slug = await api.newProject('Vorschlag ablehnen')
  await addChapter(api, slug, 1, 'Vorschlag')
  await api.call('POST', `/projects/${slug}/bible`, {
    type: 'place',
    name: 'Skarvik',
    description: 'Ein Hafen.',
    status: 'proposed',
    first_chapter: 1,
  })
  await page.goto(`${url(slug, 1)}?panel=proposals`)
  await typeText(page)
  const reject = page.getByRole('button', { name: t('chapter.reject') })
  await reject.click()
  await expect(reject).toBeHidden()
  await expectKeptAndSaved(page, api, slug, texts('Vorschlag').content)
})

/** A translation of a one-chapter project, with the chapter translated. */
async function translatedProject(api: Api, title: string) {
  const source = await api.newProject(title)
  await addChapter(api, source, 1, 'Original')
  await api.approveChapter(source, 1)
  const { slug } = await api.call<{ slug: string }>('POST', `/projects/${source}/translations`)
  // The offline fake's batch ends at once, so one poll stores the translated chapter.
  await api.call('POST', `/projects/${slug}/translation/start`)
  await api.call('GET', `/projects/${slug}/translation/job`)
  return slug
}

test('typed text stays when the title of a translation is saved', async ({ page, api }) => {
  const slug = await translatedProject(api, 'Übersetzung')
  const { content } = await load(api, slug)

  await page.goto(url(slug, 1))
  await typeText(page)
  await titleField(page, 1).fill('A new title')
  const save = page.getByRole('button', { name: t('common.save'), exact: true })
  await save.click()
  await expect(save).toBeHidden()
  await expect(titleField(page, 1)).toHaveValue('A new title')
  await expectKeptAndSaved(page, api, slug, content)
  expect((await load(api, slug)).title).toBe('A new title')
})

test('a typed space stays when the chapter arrives a second time', async ({ page, api }) => {
  const slug = await api.newProject('Spätes Nachladen')
  await addChapter(api, slug, 1, 'Nachladen')
  // The development server loads the chapter twice (StrictMode): the second answer waits.
  let loads = 0
  let release = () => {}
  const held = new Promise<void>((resolve) => (release = resolve))
  await page.route(`**/api${url(slug, 1)}`, async (route) => {
    if (route.request().method() === 'GET' && ++loads === 2) await held
    await route.continue()
  })
  await page.goto(`${url(slug, 1)}?panel=check`)
  await expect(editor(page)).toHaveValue(texts('Nachladen').content)
  await expect.poll(() => loads).toBe(2)
  await editor(page).press('Control+End')
  await editor(page).press('Space')

  // A finding added now is only part of the late answer: it shows once the view has taken that over.
  await addIssue(api, slug, texts('Nachladen').content)
  release()
  await expect(page.getByRole('button', { name: t('chapter.dismissIssue') })).toBeVisible()
  await editor(page).pressSequentially('Wort')
  await expect(editor(page)).toHaveValue(`${texts('Nachladen').content} Wort`)
})

test('a new translation appears although a space was typed at the end', async ({ page, api }) => {
  const slug = await translatedProject(api, 'Neu übersetzen')
  // The offline fake answers alike each time, so the old text is one of our own.
  const { content } = texts('Alt')
  await api.call('PUT', `${url(slug, 1)}/content`, { content })
  await page.goto(`${url(slug, 1)}?panel=revise`)
  await expect(editor(page)).toHaveValue(content)
  await editor(page).press('Control+End')
  await editor(page).press('Space')
  await page.getByRole('button', { name: t('translation.retranslateFresh') }).click()

  await expect.poll(async () => (await load(api, slug)).content).not.toBe(content)
  await expect(editor(page)).toHaveValue((await load(api, slug)).content)
})

test('the autopilot result appears although a space was typed at the end', async ({ page, api }) => {
  const slug = await api.newProject('Autopilot und Leerzeichen')
  await addChapter(api, slug, 1, 'Autopilot')
  await api.prepareScript(slug)
  // Three dots are a typography fix the autopilot applies itself, whatever the offline fake answers.
  const content = `${texts('Autopilot').content} Und dann...`
  await api.call('PUT', `${url(slug, 1)}/content`, { content })
  await page.goto(`${url(slug, 1)}?panel=autopilot`)
  await expect(editor(page)).toHaveValue(content)
  await editor(page).press('Control+End')
  await editor(page).press('Space')
  await page.getByRole('button', { name: t('autopilot.startRevise') }).click()

  await expect(page.getByText(t('autopilot.approveHint'))).toBeVisible({ timeout: 45_000 })
  const revised = (await load(api, slug)).content
  expect(revised).toBe(content.replace('...', '…'))
  await expect(editor(page)).toHaveValue(revised)
})

test('an accepted passage appears although the editor has unsaved text', async ({ page, api }) => {
  const slug = await api.newProject('Passage')
  await addChapter(api, slug, 1, 'Passage')
  await page.goto(url(slug, 1))
  await typeText(page)
  await editor(page).press('Control+Home')
  await editor(page).press('Shift+End')
  await page.getByRole('button', { name: t('passage.rewrite') }).click()
  await page.getByRole('button', { name: t('passage.accept'), exact: true }).click()
  await expect(editor(page)).not.toHaveValue(/Der erste Satz aus Passage/)
  await expect(editor(page)).toHaveValue(new RegExp(`${TYPED}$`))
  await expect(saveText(page)).toBeDisabled()
  await expect(editor(page)).toHaveValue((await load(api, slug)).content)
})

// Moving inside the app: page.goto would reload the page and hide text that is carried over.
// Scripts as strings, because the specs are type-checked without the browser's types.
const historyIndex = (page: Page) => page.evaluate<number>('window.history.state.idx')

/** Goes to a chapter of another project through the sidebar and the chapter list. */
async function followLinks(page: Page, slug: string, chapterTitle: string) {
  await page.locator(`.side-recent a[href="/projects/${slug}"]`).click()
  await page.locator('main').getByRole('link', { name: chapterTitle, exact: true }).click()
}

/** Back to the page with history index `target` in one step, so no other page shows in between;
 * discards the unsaved text. */
async function jumpBack(page: Page, target: number) {
  const current = await historyIndex(page)
  expect(current).toBeGreaterThan(target)
  await page.evaluate(`window.history.go(${target - current})`)
  // The typed text is given up on purpose: these tests are about where it must not turn up.
  await page.getByRole('alertdialog').getByRole('button', { name: t('leave.discard') }).click()
}

test('typed text never reaches the same chapter of another project', async ({ page, api }) => {
  const a = await api.newProject('Projekt Anker')
  const b = await api.newProject('Projekt Boje')
  await addChapter(api, a, 1, 'Anker')
  await addChapter(api, b, 1, 'Boje')
  const beforeA = await load(api, a)

  await page.goto(url(b, 1))
  await expect(editor(page)).toHaveValue(texts('Boje').content)
  const start = await historyIndex(page)
  await followLinks(page, a, texts('Anker').title)
  await expect(editor(page)).toHaveValue(texts('Anker').content)
  await typeText(page, 'Nur für Anker.')

  await jumpBack(page, start)
  await expect(page).toHaveURL(url(b, 1))
  await expect(page.locator('.chapter-plan-name')).toHaveText(texts('Boje').title)
  await expect(editor(page)).toHaveValue(texts('Boje').content)
  await expect(saveText(page)).toBeDisabled()

  await typeText(page)
  await saveText(page).click()
  await expectStored(api, b, 1, {
    ...texts('Boje'),
    content: `${texts('Boje').content} ${TYPED}`,
  })
  expect(await load(api, a)).toEqual(beforeA)
})

test('typed notes never reach the same planned chapter of another project', async ({ page, api }) => {
  const a = await api.newProject('Projekt Dorn')
  const b = await api.newProject('Projekt Esche')
  await addChapter(api, a, 1, 'Dorn', false)
  await addChapter(api, b, 1, 'Esche', false)
  const beforeA = await load(api, a)
  const notes = page.getByRole('textbox', { name: t('chapters.brief'), exact: true })
  const save = page.getByRole('button', { name: t('common.save'), exact: true })

  await page.goto(url(b, 1))
  await expect(notes).toHaveValue(texts('Esche').brief)
  const start = await historyIndex(page)
  await followLinks(page, a, texts('Dorn').title)
  await expect(notes).toHaveValue(texts('Dorn').brief)
  await notes.fill('Nur für Dorn.')
  await titleField(page, 1).fill('Titel nur für Dorn')

  await jumpBack(page, start)
  await expect(page).toHaveURL(url(b, 1))
  await expect(notes).toHaveValue(texts('Esche').brief)
  await expect(titleField(page, 1)).toHaveValue(texts('Esche').title)
  await expect(save).toBeDisabled()

  await notes.fill('Neue Notizen für Esche.')
  await save.click()
  await expectStored(api, b, 1, {
    ...texts('Esche'),
    brief: 'Neue Notizen für Esche.',
    content: '',
  })
  expect(await load(api, a)).toEqual(beforeA)
})

test('typed text never reaches another chapter of the same project', async ({ page, api }) => {
  const slug = await api.newProject('Zwei Kapitel')
  await addChapter(api, slug, 1, 'Eins')
  await addChapter(api, slug, 2, 'Zwei')
  const before = await load(api, slug, 1)

  await page.goto(url(slug, 2))
  await expect(editor(page)).toHaveValue(texts('Zwei').content)
  const start = await historyIndex(page)
  await followLinks(page, slug, texts('Eins').title)
  await expect(editor(page)).toHaveValue(texts('Eins').content)
  await typeText(page, 'Nur für Kapitel eins.')

  await jumpBack(page, start)
  await expect(page).toHaveURL(url(slug, 2))
  await expect(editor(page)).toHaveValue(texts('Zwei').content)
  await expect(saveText(page)).toBeDisabled()
  await typeText(page)
  await saveText(page).click()
  await expectStored(api, slug, 2, { content: `${texts('Zwei').content} ${TYPED}` })
  expect(await load(api, slug, 1)).toEqual(before)
})
