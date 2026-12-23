// Unsaved text in the chapter view never moves to another chapter or project.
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

async function typeText(page: Page, text = TYPED) {
  await editor(page).press('Control+End')
  await editor(page).pressSequentially(` ${text}`)
  await expect(editor(page)).toHaveValue(new RegExp(`${text}$`))
}

// Moving inside the app: page.goto would reload the page and hide text that is carried over.
// Scripts as strings, because the specs are type-checked without the browser's types.
const historyIndex = (page: Page) => page.evaluate<number>('window.history.state.idx')

/** Goes to a chapter of another project through the sidebar and the chapter list. */
async function followLinks(page: Page, project: string, chapterTitle: string) {
  await page.locator('.side-recent').getByTitle(project, { exact: false }).click()
  await page.locator('main').getByRole('link', { name: chapterTitle, exact: true }).click()
}

/** Back to the page with history index `target` in one step, so no other page shows in between. */
async function jumpBack(page: Page, target: number) {
  const current = await historyIndex(page)
  expect(current).toBeGreaterThan(target)
  await page.evaluate(`window.history.go(${target - current})`)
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
  await followLinks(page, 'Projekt Anker', texts('Anker').title)
  await expect(editor(page)).toHaveValue(texts('Anker').content)
  await typeText(page, 'Nur für Anker.')

  await jumpBack(page, start)
  await expect(page).toHaveURL(url(b, 1))
  await expect(page.locator('.chapter-plan-name')).toHaveText(texts('Boje').title)
  await expect(editor(page)).toHaveValue(texts('Boje').content)
  await expect(saveText(page)).toBeDisabled()

  await typeText(page)
  await saveText(page).click()
  await expect(saveText(page)).toBeDisabled()
  expect(await load(api, b)).toMatchObject({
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
  await followLinks(page, 'Projekt Dorn', texts('Dorn').title)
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
  await expect(save).toBeDisabled()
  expect(await load(api, b)).toMatchObject({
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
  await followLinks(page, 'Zwei Kapitel', texts('Eins').title)
  await expect(editor(page)).toHaveValue(texts('Eins').content)
  await typeText(page, 'Nur für Kapitel eins.')

  await jumpBack(page, start)
  await expect(page).toHaveURL(url(slug, 2))
  await expect(editor(page)).toHaveValue(texts('Zwei').content)
  await expect(saveText(page)).toBeDisabled()
  await typeText(page)
  await saveText(page).click()
  await expect(saveText(page)).toBeDisabled()
  expect((await load(api, slug, 2)).content).toBe(`${texts('Zwei').content} ${TYPED}`)
  expect(await load(api, slug, 1)).toEqual(before)
})
