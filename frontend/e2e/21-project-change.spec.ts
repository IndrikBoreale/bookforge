// Moving from one project straight to another: no tab may carry the input of the first project into
// the second, and a save that is still running may not bring the first project back. The question
// about unsaved input is answered with "discard" here (27-leaving-forms.spec.ts tests it).
import type { Page } from '@playwright/test'
import { type Api, areas, expect, openArea, openTab, t, test } from './fixtures.ts'

type Project = { title: string; description: string; naming_rules: string[]; dictionary: string[] }
type StyleOverview = { profile: { preferred_words: string[]; forbidden_words: string[]; guideline: string } }

const url = (slug: string, tab: string) => `/projects/${slug}/${tab}`
const loadProject = (api: Api, slug: string) => api.call<Project>('GET', `/projects/${slug}`)
const loadStyle = async (api: Api, slug: string) =>
  (await api.call<StyleOverview>('GET', `/projects/${slug}/style`)).profile

/** The settings of one project, all different per `label`, so a mix-up is visible in every field. */
const settings = (label: string) => ({
  title: `Projekt ${label}`,
  description: `Beschreibung ${label}`,
  naming_rules: [`Regel ${label}`],
  dictionary: [`Wort${label}`],
})

/** A project without a script: its upload starts a background job that reads the project meanwhile. */
async function newProject(api: Api, label: string) {
  const slug = `e2e-change-${Date.now().toString(36)}-${label.toLowerCase()}`
  await api.call('POST', '/projects', { title: settings(label).title, genre: 'fantasy', slug })
  await api.call('PATCH', `/projects/${slug}`, settings(label))
  await api.call('PUT', `/projects/${slug}/style`, {
    ...(await loadStyle(api, slug)),
    preferred_words: [`bevorzugt${label}`],
    forbidden_words: [`verboten${label}`],
    guideline: `Leitfaden ${label}`,
  })
  return slug
}

const heading = (page: Page) => page.locator('header.hero h1')
const field = (page: Page, key: string) => page.getByRole('textbox', { name: t(key), exact: true })
const settingsForm = (page: Page) => page.locator('form').filter({ has: field(page, 'settings.namingRules') })
const saveSettings = (page: Page) => settingsForm(page).getByRole('button', { name: t('common.save'), exact: true })
const saveStyle = (page: Page) => page.locator('.sticky-save').getByRole('button', { name: t('common.save'), exact: true })

async function expectSettings(page: Page, expected: ReturnType<typeof settings>) {
  await expect(field(page, 'projects.title')).toHaveValue(expected.title)
  await expect(field(page, 'settings.description')).toHaveValue(expected.description)
  await expect(field(page, 'settings.namingRules')).toHaveValue(expected.naming_rules.join('\n'))
  await expect(field(page, 'settings.dictionary')).toHaveValue(expected.dictionary.join('\n'))
}

async function expectStyle(page: Page, label: string) {
  await expect(field(page, 'style.preferred')).toHaveValue(`bevorzugt${label}`)
  await expect(field(page, 'style.forbidden')).toHaveValue(`verboten${label}`)
  await expect(field(page, 'style.guideline')).toHaveValue(`Leitfaden ${label}`)
}

// Moving inside the app: page.goto would reload the page and hide input that is carried over.
// Scripts as strings, because the specs are type-checked without the browser's types.
const historyIndex = (page: Page) => page.evaluate<number>('window.history.state.idx')

/** Opens `tab` of project B, then the same tab of A through links; returns the way straight back to B,
 * for a page with unsaved input. */
async function openBThenA(page: Page, a: string, b: string, tab: 'settings' | 'style') {
  await page.goto(url(b, tab))
  await expect(page.locator('header.hero')).toBeVisible()
  const start = await historyIndex(page)
  await page.locator(`.side-recent a[href="/projects/${a}"]`).click()
  // The header still shows B until A is loaded.
  await expect(areas(page).locator(`a[href="${url(a, 'settings')}"]`)).toBeVisible()
  if (tab === 'settings') await areas(page).getByRole('link', { name: t('tabs.settings'), exact: true }).click()
  else {
    await openArea(page, 'plan')
    await openTab(page, tab)
  }
  await expect(page).toHaveURL(url(a, tab))
  return async () => {
    const steps = start - (await historyIndex(page))
    expect(steps).toBeLessThan(0)
    // One step, so no other page shows in between and unmounts the tab.
    await page.evaluate(`window.history.go(${steps})`)
    await page.getByRole('alertdialog').getByRole('button', { name: t('leave.discard'), exact: true }).click()
    await expect(page).toHaveURL(url(b, tab))
  }
}

/** Holds the answers to `method` calls of `path`, which the backend has already handled, until `release`. */
async function holdAnswer(page: Page, method: string, path: string) {
  let release = () => {}
  const released = new Promise<void>((resolve) => (release = resolve))
  await page.route(`**/api${path}`, async (route) => {
    if (route.request().method() !== method) return route.fallback()
    const response = await route.fetch()
    await released
    await route.fulfill({ response })
  })
  return release
}

test('the settings of one project never reach another project', async ({ page, api }) => {
  const a = await newProject(api, 'Anker')
  const b = await newProject(api, 'Boje')
  const beforeA = await loadProject(api, a)

  const backToB = await openBThenA(page, a, b, 'settings')
  await expectSettings(page, settings('Anker'))
  await field(page, 'settings.namingRules').fill('Nur für Anker')

  await backToB()
  await expect(heading(page)).toHaveText('Projekt Boje')
  await expectSettings(page, settings('Boje'))

  await field(page, 'settings.description').fill('Neue Beschreibung für Boje')
  await saveSettings(page).click()
  await expect(settingsForm(page).getByText(t('common.saved'), { exact: true })).toBeVisible()
  expect(await loadProject(api, b)).toMatchObject({ ...settings('Boje'), description: 'Neue Beschreibung für Boje' })
  expect(await loadProject(api, a)).toEqual(beforeA)
})

test('unsaved style input of one project never reaches another project', async ({ page, api }) => {
  const a = await newProject(api, 'Dorn')
  const b = await newProject(api, 'Esche')
  const beforeA = await loadStyle(api, a)

  const backToB = await openBThenA(page, a, b, 'style')
  await expectStyle(page, 'Dorn')
  await field(page, 'style.preferred').fill('nurFürDorn')

  await backToB()
  await expect(heading(page)).toHaveText('Projekt Esche')
  await expectStyle(page, 'Esche')

  await field(page, 'style.forbidden').fill('neuFürEsche')
  await saveStyle(page).click()
  await expect(page.locator('.sticky-save').getByText(t('common.saved'), { exact: true })).toBeVisible()
  expect(await loadStyle(api, b)).toMatchObject({
    preferred_words: ['bevorzugtEsche'],
    forbidden_words: ['neuFürEsche'],
    guideline: 'Leitfaden Esche',
  })
  expect(await loadStyle(api, a)).toEqual(beforeA)
})

test('a save while the next project still loads goes to the project on the screen', async ({ page, api }) => {
  const a = await newProject(api, 'Fichte')
  const b = await newProject(api, 'Ginster')
  const beforeB = await loadStyle(api, b)

  const backToB = await openBThenA(page, a, b, 'style')
  await expectStyle(page, 'Fichte')
  await field(page, 'style.preferred').fill('verworfen')

  const releaseB = await holdAnswer(page, 'GET', `/projects/${b}`)
  await backToB()
  await expect(heading(page)).toHaveText('Projekt Fichte')
  await expectStyle(page, 'Fichte')
  await field(page, 'style.preferred').fill('nurFürFichte')
  await saveStyle(page).click()
  await expect(page.locator('.sticky-save').getByText(t('common.saved'), { exact: true })).toBeVisible()
  expect(await loadStyle(api, b)).toEqual(beforeB)
  expect((await loadStyle(api, a)).preferred_words).toEqual(['nurFürFichte'])

  releaseB()
  await expect(heading(page)).toHaveText('Projekt Ginster')
  await expectStyle(page, 'Ginster')
})

for (const loaded of [true, false]) {
  const when = loaded ? 'after the next project has loaded' : 'while the next project still loads'
  test(`a save that ends ${when} does not bring the old project back`, async ({ page, api }) => {
    const a = await newProject(api, 'Hafer')
    const b = await newProject(api, 'Iris')

    const backToB = await openBThenA(page, a, b, 'settings')
    await expectSettings(page, settings('Hafer'))
    await field(page, 'settings.description').fill('Spät gespeichert')
    const releaseSave = await holdAnswer(page, 'PATCH', `/projects/${a}`)
    const releaseB = await holdAnswer(page, 'GET', `/projects/${b}`)
    const answer = page.waitForResponse((r) => r.request().method() === 'PATCH')
    await saveSettings(page).click()
    await expect.poll(async () => (await loadProject(api, a)).description).toBe('Spät gespeichert')

    await backToB()
    if (loaded) {
      releaseB()
      await expect(heading(page)).toHaveText('Projekt Iris')
    }
    releaseSave()
    await (await answer).finished()
    // The app has handled the answer once the browser has painted again.
    await page.evaluate('new Promise((done) => requestAnimationFrame(() => setTimeout(done)))')
    releaseB()

    await expect(heading(page)).toHaveText('Projekt Iris')
    await expectSettings(page, settings('Iris'))
  })
}

test('saving the settings keeps the form and its success note', async ({ page, api }) => {
  const slug = await newProject(api, 'Kiefer')
  const changed = settings('Linde')
  await page.goto(url(slug, 'settings'))
  await field(page, 'projects.title').fill(changed.title)
  await field(page, 'settings.description').fill(changed.description)
  await field(page, 'settings.namingRules').fill(changed.naming_rules[0])
  await field(page, 'settings.dictionary').fill(changed.dictionary[0])
  await saveSettings(page).click()

  // The page shows the saved project, but was not mounted anew: that would drop the note.
  await expect(heading(page)).toHaveText(changed.title)
  await expect(settingsForm(page).getByText(t('common.saved'), { exact: true })).toBeVisible()
  await expectSettings(page, changed)
  expect(await loadProject(api, slug)).toMatchObject(changed)
})
