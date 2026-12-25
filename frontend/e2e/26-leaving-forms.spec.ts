// Leaving a page with unsaved input in one of its forms: all forms of a page share one question
// (`useUnsavedInput`). The question itself is tested with the chapter view (24-…).
import type { Page } from '@playwright/test'
import { type Api, expect, hold, t, test } from './fixtures.ts'

const field = (page: Page, key: string) => page.getByRole('textbox', { name: t(key), exact: true })
const number = (page: Page, name: string) => page.getByRole('spinbutton', { name, exact: true })
const card = (page: Page, heading: string) =>
  page.locator('section').filter({ has: page.getByRole('heading', { name: t(heading), exact: true }) })

const question = (page: Page) => page.getByRole('alertdialog', { name: t('leave.title') })
const answer = (page: Page, key: 'save' | 'discard' | 'stay') =>
  question(page).getByRole('button', { name: t(`leave.${key}`), exact: true })
const openTab = (page: Page, tab: string) =>
  page.locator('header.hero').getByRole('link', { name: t(`tabs.${tab}`), exact: true }).click()

const settingsForm = (page: Page) => page.locator('form').filter({ has: field(page, 'settings.namingRules') })
const chapterMin = `${t('lengthLimits.chapter')} (${t('lengthLimits.min')})`

/** A project with something in every form, so an input can be changed back to what was saved. */
async function newProject(api: Api) {
  const slug = await api.newProject('Formulare')
  const base = `/projects/${slug}`
  await api.call('PATCH', base, {
    description: 'Alt',
    naming_rules: ['Alt'],
    length: { chapter_words_min: 1000 },
    context: { recent_chapters: 3, recap_every: 10 },
  })
  await api.call('PUT', `${base}/outline`, { entries: [{ title: 'Alt' }] })
  await api.call('POST', `${base}/threads`, { title: 'Alt' })
  await api.call('POST', `${base}/setups`, { description: 'Alt' })
  await api.call('PUT', `${base}/marketing`, {
    tagline: 'Alt',
    keywords: ['Alt'],
    cover_brief: { mood: 'Alt' },
    aplus: [{ headline: 'Alt', text: 'Alt', image_idea: 'Alt' }],
  })
  await api.call('PUT', `${base}/style`, { forbidden_words: ['Alt'] })
  return slug
}

type Form = { tab: string; path?: string; type: (page: Page, value: string) => Promise<unknown>; old?: string; typed?: string }
const editItem = async (page: Page, heading: string, label: string, value: string) => {
  const list = card(page, heading).getByRole('list')
  const edit = list.getByRole('button', { name: t('common.edit'), exact: true })
  const input = list.getByRole('textbox', { name: t(label), exact: true })
  await expect(edit.or(input)).toBeVisible()
  if (await edit.isVisible()) await edit.click()
  await input.fill(value)
}

const FORMS: Record<string, Form> = {
  outline: { tab: 'outline', type: (page, v) => card(page, 'outline.heading').getByRole('textbox', { name: t('outline.title'), exact: true }).fill(v) },
  'plot threads': { tab: 'outline', path: '/threads', type: (page, v) => editItem(page, 'outline.threads', 'outline.title', v) },
  setups: { tab: 'outline', path: '/setups', type: (page, v) => editItem(page, 'outline.setups', 'outline.setupDescription', v) },
  'length limits': { tab: 'outline', path: '', type: (page, v) => number(page, chapterMin).fill(v), old: '1000', typed: '1200' },
  'KDP texts': { tab: 'marketing', type: (page, v) => card(page, 'marketing.field.keywords').getByRole('textbox').first().fill(v) },
  'cover briefing': { tab: 'marketing', type: (page, v) => field(page, 'marketing.cover.mood').fill(v) },
  'A+ content': { tab: 'marketing', type: (page, v) => field(page, 'marketing.aplus.image').fill(v) },
  style: { tab: 'style', type: (page, v) => field(page, 'style.forbidden').fill(v) },
  settings: { tab: 'settings', path: '', type: (page, v) => field(page, 'settings.namingRules').fill(v) },
  'context budget': { tab: 'settings', path: '', type: (page, v) => number(page, t('contextBudget.recapEvery')).fill(v), old: '10', typed: '17' },
}

for (const [name, { tab, path = `/${tab}`, type, old = 'Alt', typed = 'Ungespeichert' }] of Object.entries(FORMS)) {
  test(`unsaved input: ${name}`, async ({ page, api }) => {
    const slug = await newProject(api)
    const stored = async () => JSON.stringify(await api.call('GET', `/projects/${slug}${path}`))
    await page.goto(`/projects/${slug}/${tab}`)

    // Changed back to what was saved: nothing to ask
    await type(page, typed)
    await type(page, old)
    await openTab(page, 'timeline')
    await expect(page).toHaveURL(`/projects/${slug}/timeline`)
    await expect(question(page)).toBeHidden()
    await openTab(page, tab)

    await type(page, typed)
    await openTab(page, 'timeline')
    await answer(page, 'save').click()
    await expect(page).toHaveURL(`/projects/${slug}/timeline`)
    await expect(question(page)).toBeHidden()
    expect(await stored()).toContain(typed)
  })
}

test('all forms of a page share one question; what cannot be saved stays', async ({ page, api }) => {
  const slug = await newProject(api)
  await page.goto(`/projects/${slug}/outline`)
  await number(page, chapterMin).fill('1200')
  // A new thread needs a title
  const addForm = card(page, 'outline.threads').locator('form').last()
  const description = addForm.getByRole('textbox', { name: t('outline.description'), exact: true })
  await description.fill('Ohne Titel')
  await FORMS.setups.type(page, 'Neue Beschreibung')

  await openTab(page, 'timeline')
  await answer(page, 'save').click()
  await expect(question(page).getByRole('alert')).toHaveText(t('errors.leave.invalid', { field: t('outline.title') }))
  await answer(page, 'stay').click()
  await expect(page).toHaveURL(`/projects/${slug}/outline`)
  await expect(description).toHaveValue('Ohne Titel')
  // The other forms are saved
  expect(await api.call('GET', `/projects/${slug}`)).toMatchObject({ length: { chapter_words_min: 1200 } })
  expect(await api.call('GET', `/projects/${slug}/setups`)).toMatchObject([{ description: 'Neue Beschreibung' }])

  await number(page, chapterMin).fill('4300')
  await openTab(page, 'timeline')
  await answer(page, 'discard').click()
  await expect(page).toHaveURL(`/projects/${slug}/timeline`)
  expect(await api.call('GET', `/projects/${slug}`)).toMatchObject({ length: { chapter_words_min: 1200 } })
  expect(await api.call('GET', `/projects/${slug}/threads`)).toHaveLength(1)
})

test('a form the backend refuses keeps the author on the page', async ({ page, api }) => {
  const slug = await newProject(api)
  await page.goto(`/projects/${slug}/marketing`)
  await FORMS['KDP texts'].type(page, 'Ungespeichert')
  const held = await hold(page, 'PUT', `/projects/${slug}/marketing`)
  await openTab(page, 'timeline')
  await answer(page, 'save').click()
  await expect(answer(page, 'save')).toBeDisabled()
  await held.fail()
  await expect(question(page).getByRole('alert')).toHaveText(t('errors.llm.empty'))
  await expect(page).toHaveURL(`/projects/${slug}/marketing`)
  await answer(page, 'save').click()
  await expect(page).toHaveURL(`/projects/${slug}/timeline`)
  const { texts } = await api.call<{ texts: { keywords: string[] } }>('GET', `/projects/${slug}/marketing`)
  expect(texts.keywords[0]).toBe('Ungespeichert')
})

test('input typed while the form is being saved stays, and counts as unsaved', async ({ page, api }) => {
  const slug = await newProject(api)
  await page.goto(`/projects/${slug}/settings`)
  await field(page, 'settings.namingRules').fill('Gespeichert')
  const held = await hold(page, 'PATCH', `/projects/${slug}`)
  await settingsForm(page).getByRole('button', { name: t('common.save'), exact: true }).click()
  await held.arrived
  await field(page, 'settings.description').fill('Danach getippt')
  await held.release()
  await expect.poll(() => api.call('GET', `/projects/${slug}`)).toMatchObject({ naming_rules: ['Gespeichert'], description: 'Alt' })
  await expect(field(page, 'settings.description')).toHaveValue('Danach getippt')
  await openTab(page, 'timeline')
  await expect(question(page)).toBeVisible()
})

test('genre settings changed and changed back ask nothing', async ({ page, api }) => {
  const slug = await newProject(api)
  await page.goto(`/projects/${slug}/settings`)
  const rules = settingsForm(page).locator('.genre-settings .tip-row input[type=checkbox]')
  // Order must not matter: both off, then on again the other way round
  for (const i of [0, 1]) await rules.nth(i).uncheck()
  await openTab(page, 'timeline')
  await answer(page, 'stay').click()
  for (const i of [0, 1]) await rules.nth(i).check()
  await openTab(page, 'timeline')
  await expect(page).toHaveURL(`/projects/${slug}/timeline`)
  await expect(question(page)).toBeHidden()
})

test('the browser asks on reload, but not after a confirmed restore', async ({ page, api }) => {
  const slug = await newProject(api)
  await api.call('POST', `/projects/${slug}/backups`)
  await page.goto(`/projects/${slug}/settings`)
  const asked: string[] = []
  page.removeAllListeners('dialog')
  page.on('dialog', (dialog) => {
    asked.push(dialog.type())
    void (dialog.type() === 'beforeunload' ? dialog.dismiss() : dialog.accept())
  })
  await field(page, 'settings.namingRules').fill('Ungespeichert')
  await page.evaluate('setTimeout(() => window.location.reload())')
  await expect.poll(() => asked).toEqual(['beforeunload'])
  await expect(field(page, 'settings.namingRules')).toHaveValue('Ungespeichert')

  await page.getByRole('button', { name: t('backup.restore'), exact: true }).click()
  await expect(field(page, 'settings.namingRules')).toHaveValue('Alt')
  expect(asked).toEqual(['beforeunload', 'confirm'])
})
