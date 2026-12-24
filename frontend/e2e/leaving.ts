// Shared by the specs about leaving a chapter: a project with two chapters, its fields and the question.
import type { Page } from '@playwright/test'
import { type Api, expect, t } from './fixtures.ts'

type Chapter = { title: string; brief: string; beats: string; content: string; status: string; versions: unknown[] }
export type Projects = { slug: string; other: string }

export const TYPED = 'Ungespeicherter Satz der Autorin.'
export const TEXT = 'Mara steht am Turm.\n\nJonas wartet am Hafen.'
export const PLAN = '1. **Der Turm**\n   POV: Mara | Ort: Leuchtturm\n   Mara sieht das Schiff.'

export const url = (slug: string, number = 2) => `/projects/${slug}/chapters/${number}`
export const load = (api: Api, slug: string, number = 2) => api.call<Chapter>('GET', url(slug, number))
export const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
export const field = (page: Page, name: string) => page.getByRole('textbox', { name, exact: true })
export const editor = (page: Page) => field(page, t('chapter.text'))
export const titleField = (page: Page, number = 2) => field(page, `${t('chapters.label', { number })} · ${t('chapters.title')}`)
export const saveText = (page: Page) => button(page, t('chapter.saveText'))

export const question = (page: Page) => page.getByRole('alertdialog', { name: t('leave.title') })
export const answer = (page: Page, key: 'save' | 'discard' | 'stay') =>
  question(page).getByRole('button', { name: t(`leave.${key}`), exact: true })

export async function addChapter(api: Api, slug: string, number: number, content = '') {
  await api.call('POST', `/projects/${slug}/chapters`, { title: `Kapitel ${number}`, brief: 'Notizen' })
  await api.call('PATCH', url(slug, number), { beats: PLAN })
  if (content) await api.call('PUT', `${url(slug, number)}/content`, { content })
}

/** Opens chapter 2 of a new project from the chapter list, so "back" stays inside the app. */
export async function openChapter(page: Page, api: Api, title: string, content = TEXT): Promise<Projects> {
  const other = await api.newProject(`${title} (anderes)`)
  const slug = await api.newProject(title)
  await addChapter(api, slug, 1, TEXT)
  await addChapter(api, slug, 2, content)
  await page.goto(`/projects/${slug}/chapters`)
  await page.locator('main').getByRole('link', { name: 'Kapitel 2', exact: true }).click()
  await expect(page.locator('.chapter-plan-name')).toHaveText('Kapitel 2')
  return { slug, other }
}

export async function typeText(page: Page) {
  await editor(page).press('Control+End')
  await editor(page).pressSequentially(` ${TYPED}`)
  await expect(saveText(page)).toBeEnabled()
}

/** Questions of the browser itself, answered with "stay" (the shared fixture would leave). */
export function browserQuestions(page: Page) {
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
export function countSaves(page: Page, slug: string, number = 2) {
  const saves: string[] = []
  page.on('request', (r) => {
    if (r.method() === 'PUT' && r.url().endsWith(`${url(slug, number)}/content`)) saves.push(r.url())
  })
  return saves
}

export const toBible = (page: Page, slug: string) => page.locator(`.tabs a[href="/projects/${slug}/bible"]`)
export const atBible = (page: Page, slug: string) => expect(page).toHaveURL(`/projects/${slug}/bible`)

/** Chapter 2, ready to be rewritten; the fake writes slowly for this feedback (`app/llm/fake.py`). */
export async function openForRewrite(page: Page, api: Api, title: string) {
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
