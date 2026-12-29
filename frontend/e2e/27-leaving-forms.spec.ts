// Leaving a page with unsaved input in one of its forms: all forms of a page share one question
// (`useUnsavedInput`). The question itself is tested with the chapter view (24-…).
import type { Locator, Page } from '@playwright/test'
import { type Api, expect, hold, openArea, openSections, openTab, t, test, tPattern, volumeAction } from './fixtures.ts'

test.beforeEach(({ page }) => openSections(page))

const field = (page: Page, key: string) => page.getByRole('textbox', { name: t(key), exact: true })
const number = (page: Page, name: string) => page.getByRole('spinbutton', { name, exact: true })
const card = (page: Page, heading: string) =>
  page.locator('section').filter({ has: page.getByRole('heading', { name: t(heading), exact: true }) })

const question = (page: Page) => page.getByRole('alertdialog', { name: t('leave.title') })
const answer = (page: Page, key: 'save' | 'discard' | 'stay') =>
  question(page).getByRole('button', { name: t(`leave.${key}`), exact: true })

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
    book: { author: 'Alt', subtitle: 'Alt' },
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
  await api.call('PUT', `${base}/audiobook`, { lexicon: [{ term: 'Skarvik', spoken: 'SKAR-wik' }], narrator: 'Alt' })
  return slug
}

type Form = {
  /** The project's tab, or the address of a page outside of a project. */
  tab: string
  /** Where the backend shows what is stored: below the project, or outside of it with `{slug}` or `tab`. */
  path?: string
  /** `path` is outside of the project, although neither says so. */
  global?: boolean
  /** Stores a value for the form beyond `newProject`; what is global is removed by `cleanUp`. */
  arrange?: (api: Api, slug: string) => Promise<unknown>
  cleanUp?: (api: Api) => Promise<unknown>
  type: (page: Page, value: string) => Promise<unknown>
  old?: string
  typed?: string
}
const editItem = async (page: Page, heading: string, label: string, value: string) => {
  const list = card(page, heading).getByRole('list')
  const edit = list.getByRole('button', { name: t('common.edit'), exact: true })
  const input = list.getByRole('textbox', { name: t(label), exact: true })
  await expect(edit.or(input)).toBeVisible()
  if (await edit.isVisible()) await edit.click()
  await input.fill(value)
}
/** Opens the form with `button` unless it is open, then types into its field. */
const openAndType = async (button: Locator, input: Locator, value: string) => {
  await expect(button.or(input).first()).toBeVisible()
  if (!(await input.isVisible())) await button.click()
  await input.fill(value)
}
const item = (page: Page, list: string, text: string) => page.locator(list).getByRole('listitem').filter({ hasText: text })
const button = (within: Page | Locator, key: string) => within.getByRole('button', { name: t(key), exact: true })

async function addCharacters(api: Api, slug: string) {
  const add = (name: string) => api.call<{ id: number }>('POST', `/projects/${slug}/bible`, { type: 'character', name, description: 'Alt' })
  const [mara, jonas] = [await add('Mara'), await add('Jonas')]
  await api.call('PATCH', `/projects/${slug}/bible/${mara.id}`, { voice: { style: 'Alt' } })
  await api.call('POST', `/projects/${slug}/relations`, { a_id: mara.id, b_id: jonas.id, kind: 'friendship', label: 'Alt', chapter: 1 })
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Eins', brief: '' })
  await api.call('PUT', `/projects/${slug}/timeline/1`, { time_anchor: 'Tag 1', duration: 'Alt', events: ['Ankunft'] })
  await api.call('POST', `/projects/${slug}/timeline/1/states`, { entity_id: mara.id, location: 'Alt' })
  await api.call('PUT', `/projects/${slug}/script-timeline`, { events: [{ event: 'Alt' }] })
}
/** The project as the first volume of a series with an entry that the volume describes in its own words. */
async function addSeries(api: Api, slug: string) {
  const base = `/series/reihe-${slug}`
  await api.call('POST', '/series', { title: `Reihe ${slug}`, from_project: slug })
  await api.call('PATCH', base, { description: 'Alt' })
  await api.call('PUT', `${base}/volumes/${slug}/summary`, { summary: 'Alt' })
  const { id } = await api.call<{ id: number }>('POST', `${base}/bible`, { type: 'place', name: 'Hafen', description: 'Alt' })
  await api.call('PUT', `${base}/bible/${id}/overrides/${slug}`, { description: 'Alt' })
}
const removeRules = async (api: Api) => {
  for (const { id } of await api.call<{ id: number }[]>('GET', '/learning/rules?language=en')) await api.call('DELETE', `/learning/rules/${id}`)
}
const resetCostCap = async (api: Api) => {
  const settings = await api.call<object>('GET', '/style-model/retrain-settings')
  await api.call('PUT', '/style-model/retrain-settings', { ...settings, cost_cap_usd: 2 })
}
const addRule = async (api: Api) => {
  await removeRules(api) // also what a failed run left behind
  await api.call('POST', '/learning/rules', { language: 'en', text: 'Alt' })
}
const resetBackups = (api: Api) => api.call('PUT', '/backup/settings', { enabled: true, folder: '', keep: 10 })
const chooseEnglish = (page: Page) => page.getByRole('combobox', { name: t('learning.language'), exact: true }).selectOption('en')
const openAudiobook = async (page: Page) => {
  const toggle = button(page, 'audiobook.title')
  if ((await toggle.getAttribute('aria-expanded')) !== 'true') await toggle.click()
}
const addChapter = (api: Api, slug: string) => api.call('POST', `/projects/${slug}/chapters`, { title: 'Eins', brief: 'Notizen' })
const ownAnswer = (page: Page) => page.locator('.contradiction.open').first()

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
  'book info': { tab: 'book-info', path: '', type: (page, v) => field(page, 'book.subtitle').fill(v) },
  audiobook: { tab: 'export', path: '/audiobook', type: async (page, v) => (await openAudiobook(page), field(page, 'audiobook.narrator').fill(v)) },
  'Story Bible entry': {
    tab: 'bible',
    arrange: addCharacters,
    type: (page, v) => openAndType(button(item(page, '.entity-list', 'Jonas'), 'common.edit'), field(page, 'bible.description'), v),
  },
  'voice profile': {
    tab: 'bible',
    arrange: addCharacters,
    type: (page, v) => openAndType(button(page, 'voices.edit'), field(page, 'voices.style'), v),
  },
  relationships: {
    tab: 'timeline',
    path: '/relations',
    arrange: addCharacters,
    type: (page, v) => openAndType(button(page.locator('.relation-list'), 'common.edit'), page.locator('.relation-list li').getByRole('textbox', { name: t('relations.label'), exact: true }), v),
  },
  'entry for one volume': {
    tab: 'bible',
    path: '/series/reihe-{slug}/bible',
    arrange: addSeries,
    type: (page, v) => openAndType(button(page, 'series.overrideForVolume'), field(page, 'series.overrideForVolume'), v),
  },
  'series Bible entry': {
    tab: '/series/reihe-{slug}',
    path: '/series/reihe-{slug}/bible',
    arrange: addSeries,
    type: (page, v) =>
      openAndType(
        button(item(page, '.entity-list', 'Hafen'), 'common.edit'),
        page.locator('form').getByRole('textbox', { name: t('bible.description'), exact: true }),
        v,
      ),
  },
  'series description': {
    tab: '/series/reihe-{slug}',
    arrange: addSeries,
    type: (page, v) => field(page, 'series.description').fill(v),
  },
  'volume summary': {
    tab: '/series/reihe-{slug}',
    arrange: addSeries,
    type: async (page, v) => {
      const edit = button(page, 'series.editSummary')
      const input = field(page, 'series.editSummary')
      const menu = page.getByRole('button', { name: tPattern('series.volumeMenu') })
      await expect(menu).toBeVisible()
      if (!(await edit.or(input).first().isVisible())) await volumeAction(page.getByRole('listitem').filter({ has: menu }), 'series.recap')
      await openAndType(edit, input, v)
    },
  },
  'reader persona': {
    tab: 'beta-readers',
    path: '/beta-readers/personas',
    arrange: (api, slug) => api.call('POST', `/projects/${slug}/beta-readers/personas`, { name: 'Lea', portrait: 'Alt' }),
    type: (page, v) => openAndType(button(page, 'betaReaders.edit'), field(page, 'betaReaders.field.portrait'), v),
  },
  'time of a chapter': {
    tab: 'timeline',
    arrange: addCharacters,
    type: (page, v) => openAndType(button(page.locator('p').filter({ hasText: 'Tag 1' }), 'common.edit'), field(page, 'timeline.duration'), v),
  },
  'change in a chapter': {
    tab: 'timeline',
    arrange: addCharacters,
    type: (page, v) => openAndType(button(page.locator('.entity-list .confirmed').filter({ hasText: 'Mara' }), 'common.edit'), field(page, 'timeline.field.location'), v),
  },
  'timeline from the script': {
    tab: 'timeline',
    path: '/script-timeline',
    arrange: addCharacters,
    type: (page, v) => openAndType(button(page.locator('ol.entity-list'), 'common.edit'), field(page, 'scriptTimeline.event'), v),
  },
  'own answer to a contradiction': {
    tab: 'script',
    path: '/script-review',
    arrange: (api, slug) => api.call('POST', `/projects/${slug}/script-review/analyze`),
    type: async (page, v) => {
      await ownAnswer(page).getByRole('radio', { name: t('scriptReview.ownResolution'), exact: true }).check()
      await ownAnswer(page).getByRole('textbox', { name: t('scriptReview.ownResolution'), exact: true }).fill(v)
    },
    old: '',
  },
  'chapter planned by hand': { tab: 'chapters', type: (page, v) => field(page, 'chapters.title').fill(v), old: '' },
  'project budget': {
    tab: 'costs',
    arrange: (api, slug) => api.call('PUT', `/projects/${slug}/costs/budget`, { limit_usd: 10 }),
    type: (page, v) => number(page, t('costs.budgetLimit')).fill(v),
    old: '10',
    typed: '17.5',
  },
  'price table': {
    tab: '/costs',
    path: '/costs/pricing',
    arrange: (api) => api.call('DELETE', '/costs/pricing'),
    cleanUp: (api) => api.call('DELETE', '/costs/pricing'),
    type: (page, v) => number(page, t('costs.batchDiscount')).fill(v),
    old: '0.5',
    typed: '0.45',
  },
  'retraining settings': {
    tab: '/style-model',
    path: '/style-model/retrain-settings',
    arrange: resetCostCap,
    cleanUp: resetCostCap,
    type: async (page, v) => {
      const input = number(page, t('retrain.settings.cost_cap_usd'))
      await openAndType(page.getByText(t('retrain.settings.heading'), { exact: true }), input, v)
    },
    old: '2',
    typed: '7.5',
  },
  'new learning rule': {
    tab: '/learning',
    path: '/learning/rules?language=en',
    cleanUp: removeRules,
    type: async (page, v) => {
      await chooseEnglish(page)
      await field(page, 'learning.newRule').fill(v)
    },
    old: '',
  },
  'learning rule': {
    tab: '/learning',
    path: '/learning/rules?language=en',
    arrange: addRule,
    cleanUp: removeRules,
    type: async (page, v) => {
      await chooseEnglish(page)
      // By its text: the rules of the other language stay on the screen until the new ones are loaded
      const rule = page.locator('.rule-list > li').filter({ has: page.getByText('Alt', { exact: true }) })
      await openAndType(button(rule, 'common.edit'), field(page, 'learning.ruleText'), v)
    },
  },
  'backup settings': {
    tab: 'settings',
    path: '/backup/settings',
    global: true,
    arrange: resetBackups,
    cleanUp: resetBackups,
    type: (page, v) => number(page, t('backup.keep')).fill(v),
    old: '10',
    typed: '173',
  },
  'autopilot settings': {
    tab: 'chapters/1?panel=autopilot',
    path: '/autopilot/settings',
    arrange: async (api, slug) => {
      await addChapter(api, slug)
      await api.call('POST', `/projects/${slug}/chapters/1/plan/approve`)
    },
    type: (page, v) => openAndType(button(page, 'autopilot.settings.heading'), number(page, t('autopilot.settings.max_cost_usd')), v),
    old: '2',
    typed: '7.5',
  },
  'own answer to a question of Claude': {
    tab: 'chapters/1',
    path: '/chapters/1/questions',
    arrange: async (api, slug) => {
      await addChapter(api, slug)
      await api.call('POST', `/projects/${slug}/chapters/1/questions`)
    },
    type: (page, v) => page.locator('.clarify-question').first().getByRole('textbox', { name: t('clarify.ownAnswer'), exact: true }).fill(v),
    old: '',
  },
  'context budget': { tab: 'settings', path: '', type: (page, v) => number(page, t('contextBudget.recapEvery')).fill(v), old: '10', typed: '17' },
}

/** Leaves by the sidebar, which every page has. */
const leave = (page: Page) => page.getByRole('complementary').getByRole('link', { name: t('nav.library'), exact: true }).click()

for (const [name, { tab, path = tab.startsWith('/') ? tab : `/${tab}`, global, arrange, cleanUp, type, old = 'Alt', typed = 'Ungespeichert' }] of Object.entries(FORMS)) {
  test(`unsaved input: ${name}`, async ({ page, api }) => {
    const slug = await newProject(api)
    await arrange?.(api, slug)
    const base = `/projects/${slug}`
    const url = tab.startsWith('/') ? tab.replace('{slug}', slug) : `${base}/${tab}`
    const outside = global || tab.startsWith('/') || path.includes('{slug}')
    const stored = async () => JSON.stringify(await api.call('GET', outside ? path.replace('{slug}', slug) : base + path))
    await page.goto(url)

    // Changed back to what was saved: nothing to ask
    await type(page, typed)
    await type(page, old)
    await leave(page)
    await expect(page).toHaveURL('/library')
    await expect(question(page)).toBeHidden()
    await expect(page.locator('.chapter-steps')).toHaveCount(0) // The address changes before the chapter view is gone
    await page.goBack()
    await expect(page).toHaveURL(url)

    await type(page, typed)
    await leave(page)
    await answer(page, 'save').click()
    await expect(page).toHaveURL('/library')
    await expect(question(page)).toBeHidden()
    expect(await stored()).toContain(typed)
    await cleanUp?.(api)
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

test('"stay" while the first form is being saved leaves the others unsaved', async ({ page, api }) => {
  const slug = await newProject(api)
  await page.goto(`/projects/${slug}/outline`)
  await number(page, chapterMin).fill('1200')
  const title = card(page, 'outline.threads').locator('form').last().getByRole('textbox', { name: t('outline.title'), exact: true })
  await title.fill('Neuer Faden')
  const held = await hold(page, 'PATCH', `/projects/${slug}`)
  await openTab(page, 'timeline')
  await answer(page, 'save').click()
  await held.arrived
  await answer(page, 'stay').click()
  await expect(question(page)).toBeHidden()
  await title.fill('Neuer Faden, halb')
  await held.release()
  await expect(card(page, 'lengthLimits.heading').getByText(t('common.saved'), { exact: true })).toBeVisible()
  await expect(title).toHaveValue('Neuer Faden, halb')
  expect(await api.call('GET', `/projects/${slug}/threads`)).toHaveLength(1)
})

test('a moved chapter takes its thread along, although the thread is saved after it', async ({ page, api }) => {
  const slug = await newProject(api)
  await api.call('PUT', `/projects/${slug}/outline`, { entries: [{ title: 'A' }, { title: 'B' }] })
  await api.call('POST', `/projects/${slug}/threads`, { title: 'Faden', planned_open_chapter: 2 })
  await page.goto(`/projects/${slug}/outline`)
  await card(page, 'outline.heading').getByRole('button', { name: t('outline.up') }).last().click()
  const thread = card(page, 'outline.threads').getByRole('listitem').filter({ hasText: 'Faden' })
  await thread.getByRole('button', { name: t('common.edit'), exact: true }).click()
  const description = card(page, 'outline.threads').getByRole('list').getByRole('textbox', { name: t('outline.description'), exact: true })
  await description.fill('Neu')
  await openTab(page, 'timeline')
  await answer(page, 'save').click()
  await expect(page).toHaveURL(`/projects/${slug}/timeline`)
  const threads = await api.call<{ title: string }[]>('GET', `/projects/${slug}/threads`)
  expect(threads.find((th) => th.title === 'Faden')).toMatchObject({ description: 'Neu', planned_open_chapter: 1 })
})

test('an open form whose entry was replaced asks nothing', async ({ page, api }) => {
  const slug = await newProject(api)
  await api.call('POST', `/projects/${slug}/threads`, { title: 'Vorschlag', proposed: true })
  await page.goto(`/projects/${slug}/outline`)
  const threads = card(page, 'outline.threads').getByRole('list')
  await threads.getByRole('listitem').filter({ hasText: 'Vorschlag' }).getByRole('button', { name: t('common.edit'), exact: true }).click()
  await threads.getByRole('textbox', { name: t('outline.description'), exact: true }).fill('Neu')
  // Like a new derivation, which replaces the proposals; the other status loads the list anew
  const all = await api.call<{ id: number; title: string }[]>('GET', `/projects/${slug}/threads`)
  await api.call('DELETE', `/projects/${slug}/threads/${all.find((th) => th.title === 'Vorschlag')!.id}`)
  await threads.getByRole('combobox', { name: t('outline.status'), exact: true }).selectOption('developed')
  await expect(threads.getByRole('listitem')).toHaveCount(1)
  await openTab(page, 'timeline')
  await expect(page).toHaveURL(`/projects/${slug}/timeline`)
})

for (const next of ['Alt', 'Zwei']) {
  test(`the form of "${next}", opened while "Alt" is still being saved, is left alone`, async ({ page, api }) => {
    const slug = await newProject(api)
    await api.call('POST', `/projects/${slug}/threads`, { title: 'Zwei' })
    const [{ id }] = await api.call<{ id: number }[]>('GET', `/projects/${slug}/threads`)
    await page.goto(`/projects/${slug}/outline`)
    const threads = card(page, 'outline.threads').getByRole('list')
    const description = threads.getByRole('textbox', { name: t('outline.description'), exact: true })
    const edit = (title: string) =>
      threads.getByRole('listitem').filter({ hasText: title }).getByRole('button', { name: t('common.edit'), exact: true }).click()
    await edit('Alt')
    await description.fill('Gespeichert')
    const held = await hold(page, 'PATCH', `/projects/${slug}/threads/${id}`)
    await threads.getByRole('button', { name: t('common.save'), exact: true }).click()
    await held.arrived
    await threads.getByRole('button', { name: t('common.cancel'), exact: true }).click()
    await edit(next)
    if (next !== 'Alt') await description.fill('Getippt')
    const reloaded = page.waitForResponse((r) => r.url().endsWith('/threads') && r.request().method() === 'GET')
    await held.release()
    await reloaded

    await openTab(page, 'timeline')
    if (next !== 'Alt') await answer(page, 'save').click()
    await expect(page).toHaveURL(`/projects/${slug}/timeline`)
    const stored = await api.call<{ description: string }[]>('GET', `/projects/${slug}/threads`)
    expect(stored.map((th) => th.description)).toEqual(['Gespeichert', next === 'Alt' ? '' : 'Getippt'])
  })
}

test('nothing can be typed into the outline while it is being saved', async ({ page, api }) => {
  const slug = await newProject(api)
  await page.goto(`/projects/${slug}/outline`)
  await FORMS.outline.type(page, 'Neu')
  const held = await hold(page, 'PUT', `/projects/${slug}/outline`)
  await card(page, 'outline.heading').getByRole('button', { name: t('common.save'), exact: true }).click()
  await held.arrived
  await expect(page.locator('.outline-list')).toHaveAttribute('inert')
  await held.release()
  await expect(page.locator('.outline-list')).not.toHaveAttribute('inert')
})

test('a form the backend refuses keeps the author on the page', async ({ page, api }) => {
  const slug = await newProject(api)
  await page.goto(`/projects/${slug}/marketing`)
  await FORMS['KDP texts'].type(page, 'Ungespeichert')
  const held = await hold(page, 'PUT', `/projects/${slug}/marketing`)
  await openArea(page, 'plan')
  await answer(page, 'save').click()
  await expect(answer(page, 'save')).toBeDisabled()
  await held.fail()
  await expect(question(page).getByRole('alert')).toHaveText(t('errors.llm.empty'))
  await expect(page).toHaveURL(`/projects/${slug}/marketing`)
  await answer(page, 'save').click()
  await expect(page).toHaveURL(`/projects/${slug}/script`)
  const { texts } = await api.call<{ texts: { keywords: string[] } }>('GET', `/projects/${slug}/marketing`)
  expect(texts.keywords[0]).toBe('Ungespeichert')
})

test('a form that closes once it is saved stays open with its input when the backend refuses it', async ({ page, api }) => {
  const slug = await newProject(api)
  await addCharacters(api, slug)
  await page.goto(`/projects/${slug}/timeline`)
  await FORMS['time of a chapter'].type(page, 'Ungespeichert')
  const duration = field(page, 'timeline.duration')
  const held = await hold(page, 'PUT', `/projects/${slug}/timeline/1`)
  await button(page.locator('form').filter({ has: duration }), 'common.save').click()
  await held.arrived
  await held.fail()
  await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
  await expect(duration).toHaveValue('Ungespeichert')
  await leave(page)
  await answer(page, 'save').click()
  await expect(page).toHaveURL('/library')
  expect(JSON.stringify(await api.call('GET', `/projects/${slug}/timeline`))).toContain('Ungespeichert')
})

test('a pronunciation without its word is not dropped silently', async ({ page, api }) => {
  const slug = await newProject(api)
  await page.goto(`/projects/${slug}/export`)
  await openAudiobook(page)
  await button(page, 'audiobook.add').click()
  // An empty row is nothing to save
  await leave(page)
  await expect(page).toHaveURL('/library')
  await page.goBack()
  await openAudiobook(page)
  await button(page, 'audiobook.add').click()
  const cell = (key: string) => page.getByRole('textbox', { name: t('audiobook.fieldOf', { field: t(`audiobook.${key}`), term: 2 }), exact: true })
  await cell('spoken').fill('BREK-ke')
  await leave(page)
  await answer(page, 'save').click()
  const name = t('audiobook.fieldOf', { field: t('audiobook.term'), term: 2 })
  await expect(question(page).getByRole('alert')).toHaveText(t('errors.leave.invalid', { field: name }))
  await answer(page, 'stay').click()
  await expect(question(page)).toBeHidden()
  await cell('term').fill('Brekke')
  await leave(page)
  await answer(page, 'save').click()
  await expect(page).toHaveURL('/library')
  expect(JSON.stringify(await api.call('GET', `/projects/${slug}/audiobook`))).toContain('BREK-ke')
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
  await openArea(page, 'plan')
  await expect(question(page)).toBeVisible()
})

test('genre settings changed and changed back ask nothing', async ({ page, api }) => {
  const slug = await newProject(api)
  await page.goto(`/projects/${slug}/settings`)
  const rules = settingsForm(page).locator('.genre-settings .tip-row input[type=checkbox]')
  // Order must not matter: both off, then on again the other way round
  for (const i of [0, 1]) await rules.nth(i).uncheck()
  await openArea(page, 'plan')
  await answer(page, 'stay').click()
  for (const i of [0, 1]) await rules.nth(i).check()
  await openArea(page, 'plan')
  await expect(page).toHaveURL(`/projects/${slug}/script`)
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

/** Answers the page's confirm() dialogs: "no" to the warning about an edited proposal while
 * `refuse` is set. Collects what was asked. */
function answerWarning(page: Page) {
  const answers = { refuse: true, asked: [] as string[] }
  page.removeAllListeners('dialog')
  page.on('dialog', (dialog) => {
    answers.asked.push(dialog.message())
    const warned = dialog.message().includes(t('leave.replacesProposal'))
    void (warned && answers.refuse ? dialog.dismiss() : dialog.accept())
  })
  return answers
}

for (const action of ['derive', 'generate'] as const) {
  test(`replacing the proposals asks before the text of an edited one is lost: ${action}`, async ({ page, api }) => {
    const slug = await newProject(api)
    await api.prepareScript(slug)
    await api.call('POST', `/projects/${slug}/threads`, { title: 'Alte Idee', proposed: true })
    const events = [{ chapter: 1, kind: 'opened' }]
    await api.call('POST', `/projects/${slug}/threads`, { title: 'Aus dem Text', proposed: true, events })
    await page.goto(`/projects/${slug}/outline`)
    const answers = answerWarning(page)
    const threads = card(page, 'outline.threads').getByRole('list')
    const thread = (title: string) => threads.getByRole('listitem').filter({ has: page.getByText(title, { exact: true }) })
    const edit = (title: string) => thread(title).getByRole('button', { name: t('common.edit'), exact: true }).click()
    const description = threads.getByRole('textbox', { name: t('outline.description'), exact: true })
    const replace = page.getByRole('button', { name: t(`outline.${action}`), exact: true })

    await edit('Alte Idee')
    await description.fill('Getippt')
    await replace.click()
    await expect(replace).toBeEnabled()
    await expect(description).toHaveValue('Getippt')
    expect(answers.asked).toHaveLength(1)

    // Asked and accepted: replaced. What is confirmed or found in a chapter's text stays: no question.
    answers.refuse = false
    await replace.click()
    await expect(thread('Alte Idee')).toHaveCount(0)
    await expect(description).toBeHidden()
    await edit(action === 'derive' ? 'Aus dem Text' : 'Alt')
    await description.fill('Bleibt')
    await replace.click()
    await expect(replace).toBeEnabled()
    await expect(description).toHaveValue('Bleibt')
    expect(answers.asked).toHaveLength(3)
    expect(answers.asked[2]).not.toContain(t('leave.replacesProposal'))
  })
}

test('nothing can be saved into a proposal while it is being replaced', async ({ page, api }) => {
  const slug = await newProject(api)
  await api.prepareScript(slug)
  await api.call('POST', `/projects/${slug}/threads`, { title: 'Vorschlag', proposed: true })
  await page.goto(`/projects/${slug}/outline`)
  const thread = card(page, 'outline.threads').getByRole('list').getByRole('listitem').filter({ hasText: 'Vorschlag' })
  await button(thread, 'common.edit').click()
  await card(page, 'outline.threads').getByRole('list').getByRole('textbox', { name: t('outline.description'), exact: true }).fill('Getippt')
  const held = await hold(page, 'POST', `/projects/${slug}/outline/derive`)
  await button(page, 'outline.derive').click()
  await held.arrived
  await leave(page)
  await expect(answer(page, 'save')).toBeDisabled()
  // The proposal is gone and its text with it, as the author agreed: nothing is left to ask about
  await held.release()
  await expect(page).toHaveURL('/library')
})

test('two personas saved one after another both show their new text', async ({ page, api }) => {
  const slug = await newProject(api)
  const personas = `/projects/${slug}/beta-readers/personas`
  for (const name of ['Lea', 'Tom']) await api.call('POST', personas, { name, portrait: `Alt ${name}` })
  await page.goto(`/projects/${slug}/beta-readers`)
  for (const name of ['Lea', 'Tom']) {
    await button(page.locator('.beta-persona').filter({ hasText: `Alt ${name}` }), 'betaReaders.edit').click()
    const form = page.locator('.beta-persona form').last()
    await expect(form.getByRole('textbox', { name: t('betaReaders.field.name'), exact: true })).toHaveValue(name)
    await form.getByRole('textbox', { name: t('betaReaders.field.portrait'), exact: true }).fill(`Neu ${name}`)
  }
  // A new one without a name cannot be saved: the author stays and sees the list
  await button(page, 'betaReaders.add').click()
  await page.locator('section > form').getByRole('textbox', { name: t('betaReaders.field.portrait'), exact: true }).fill('Ohne Namen')
  await leave(page)
  await answer(page, 'save').click()
  await expect(question(page).getByRole('alert')).toBeVisible()
  await answer(page, 'stay').click()
  for (const name of ['Lea', 'Tom']) await expect(page.locator('.beta-persona').filter({ hasText: `Neu ${name}` })).toBeVisible()
})

test('a volume summary cannot be saved while Claude writes one', async ({ page, api }) => {
  const slug = await newProject(api)
  await addSeries(api, slug)
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Eins', brief: '' })
  await api.call('PUT', `/projects/${slug}/chapters/1/content`, { content: 'Mara wartet.' })
  await api.approveChapter(slug, 1)
  await page.goto(`/series/reihe-${slug}`)
  await FORMS['volume summary'].type(page, 'Getippt')
  const held = await hold(page, 'POST', `/series/reihe-${slug}/volumes/${slug}/summary`)
  await button(page, 'series.generateSummary').click()
  await held.arrived
  await leave(page)
  await expect(answer(page, 'save')).toBeDisabled()
  await held.release()
  await answer(page, 'save').click()
  await expect(page).toHaveURL('/library')
  expect(await api.call('GET', `/series/reihe-${slug}`)).toMatchObject({ volume_info: [{ summary: 'Getippt' }] })
})

test('deleting a series asks nothing about its unsaved input', async ({ page, api }) => {
  const slug = await newProject(api)
  await addSeries(api, slug)
  await page.goto(`/series/reihe-${slug}`)
  await field(page, 'series.description').fill('Ungespeichert')
  await button(page, 'series.delete').click()
  await expect(page).toHaveURL('/')
  await expect(question(page)).toBeHidden()
})

test('forms that close or lead away once saved take no input meanwhile', async ({ page, api }) => {
  const slug = await newProject(api)
  await page.goto(`/projects/${slug}/bible`)
  await button(page, 'bible.add').click()
  const entry = page.locator('form.entity-form')
  await entry.getByRole('textbox', { name: t('bible.name'), exact: true }).fill('Hafen')
  const bible = await hold(page, 'POST', `/projects/${slug}/bible`)
  await button(entry, 'common.save').click()
  await bible.arrived
  await expect(entry).toHaveAttribute('inert')
  await bible.release()
  await expect(entry).toBeHidden()

  await page.goto(`/projects/${slug}/chapters`)
  await field(page, 'chapters.title').fill('Ankunft')
  const chapters = await hold(page, 'POST', `/projects/${slug}/chapters`)
  await button(page, 'chapters.create').click()
  await chapters.arrived
  await expect(page.locator('form.new-chapter')).toHaveAttribute('inert')
  await chapters.release()
  await expect(page).toHaveURL(`/projects/${slug}/chapters/1`)
})

test('fetching current prices keeps the typed price and shows the new ones beside it', async ({ page, api }) => {
  type Prices = { models: Record<string, Record<string, number>> }
  const pricing = await api.call<Prices>('GET', '/costs/pricing')
  const [model, price] = Object.entries(pricing.models)[0]
  pricing.models[model] = { ...price, output: 99 }
  await page.route('**/api/costs/pricing/refresh', (route) => route.fulfill({ json: { pricing, changed: [model] } }))
  await page.goto('/costs')
  const cell = (key: string) => number(page, `${model} ${t(`costs.${key}`)}`)
  await cell('input').fill('77')
  await button(page, 'costs.refreshPricing').click()
  await expect(cell('output')).toHaveValue('99')
  await expect(cell('input')).toHaveValue('77')
})

test('an edited learning rule is still asked about after a look at the other language', async ({ page, api }) => {
  await addRule(api)
  await page.goto('/learning')
  await FORMS['learning rule'].type(page, 'Ungespeichert')
  await page.getByRole('combobox', { name: t('learning.language'), exact: true }).selectOption('de')
  await expect(field(page, 'learning.ruleText')).toBeHidden()
  await leave(page)
  await answer(page, 'save').click()
  await expect(page).toHaveURL('/library')
  expect(JSON.stringify(await api.call('GET', '/learning/rules?language=en'))).toContain('Ungespeichert')
  await removeRules(api)
})

const QUOTE = 'Der Wind trug den Geruch von Salz und Tang über die Klippen.' // the fake finds its own sentences

/** A written chapter 1 with a finding that offers options and one with a proposed fix; opens its tools. */
async function openTools(page: Page, api: Api) {
  const slug = await newProject(api)
  const chapter = `/projects/${slug}/chapters/1`
  await addChapter(api, slug)
  await api.call('PUT', `${chapter}/content`, { content: `Mara wartet.\n\n${QUOTE}` })
  await api.call('POST', `/projects/${slug}/book/review`, {})
  const conflict = { category: 'other', severity: 'medium', entity: 'Mara', quote: QUOTE, explanation: 'Widerspruch.', suggestion: '' }
  const { id } = await api.call<{ id: number }>('POST', `/projects/${slug}/autofix/state-conflicts/1`, conflict)
  await api.call('POST', `/projects/${slug}/autofix/issues/${id}/propose`, { instruction: '' })
  await page.goto(`${chapter}?panel=check`)
  return { slug, chapter, issue: page.locator(`#issue-${id}`) }
}

test('input for Claude that nothing stores: only "stay" or "leave anyway"', async ({ page, api }) => {
  const { chapter, issue } = await openTools(page, api)
  const instruction = issue.getByPlaceholder(t('autofix.instructionAgain'))
  const fixText = issue.locator('.fix-edit').getByRole('textbox')
  const decision = page.getByRole('textbox', { name: t('clarify.ownDecision'), exact: true }).first()
  const feedback = page.getByPlaceholder(t('chapter.feedbackPlaceholder'))
  const openRevise = () => page.getByRole('tab', { name: t('chapter.revise') }).click()

  const asksOnce = async (input: Locator, reset: string) => {
    await input.fill('Getippt')
    await leave(page)
    await expect(question(page).getByText(t('leave.notStored'))).toBeVisible()
    await expect(answer(page, 'save')).toHaveCount(0)
    await answer(page, 'stay').click()
    await expect(question(page)).toBeHidden()
    await expect(input).toHaveValue('Getippt')
    await input.fill(reset)
  }
  await asksOnce(instruction, '')
  await asksOnce(decision, '')
  await button(issue, 'autofix.editReplacement').click()
  await asksOnce(fixText, await fixText.inputValue())
  await openRevise()
  await asksOnce(feedback, '')

  // Everything is back to what it was: nothing to ask
  await leave(page)
  await expect(page).toHaveURL('/library')
  await expect(page.locator('.chapter-steps')).toHaveCount(0)
  await page.goBack() // the tool is part of the address
  await feedback.fill('Mehr Spannung.')
  await leave(page)
  await question(page).getByRole('button', { name: t('leave.anyway'), exact: true }).click()
  await expect(page).toHaveURL('/library')
  expect(await api.call('GET', chapter)).toMatchObject({ version_count: 1 })
})

test('"save and leave" says what it cannot store, and keeps it if saving fails', async ({ page, api }) => {
  const { chapter } = await openTools(page, api)
  const text = page.getByRole('textbox', { name: t('chapter.text') })
  await text.press('Control+End')
  await text.pressSequentially(' Neu.')
  await page.getByRole('tab', { name: t('chapter.revise') }).click()
  const feedback = page.getByPlaceholder(t('chapter.feedbackPlaceholder'))
  await feedback.fill('Mehr Spannung.')
  const held = await hold(page, 'PUT', `${chapter}/content`)
  await leave(page)
  await expect(question(page).getByText(t('leave.notStored'))).toBeVisible()
  await answer(page, 'save').click()
  await held.arrived
  await held.fail()
  await expect(question(page).getByRole('alert')).toHaveText(t('errors.llm.empty'))
  await answer(page, 'stay').click()
  await expect(feedback).toHaveValue('Mehr Spannung.')
  await leave(page)
  await answer(page, 'save').click()
  await expect(page).toHaveURL('/library')
  expect(await api.call('GET', chapter)).toMatchObject({ content: `Mara wartet.\n\n${QUOTE} Neu.` })
})

test('answers to several questions are stored one after another, and one without its entry stays', async ({ page, api }) => {
  const slug = await newProject(api)
  await FORMS['own answer to a question of Claude'].arrange!(api, slug)
  await page.goto(`/projects/${slug}/chapters/1`)
  const questions = page.locator('.clarify-question')
  const count = await questions.count().then(async () => (await expect(questions.first()).toBeVisible(), questions.count()))
  expect(count).toBeGreaterThan(1)
  const own = (n: number) => questions.nth(n).getByRole('textbox', { name: t('clarify.ownAnswer'), exact: true })
  for (let n = 0; n < count; n++) await own(n).fill(`Antwort ${n + 1}`)
  const last = questions.nth(count - 1)
  await last.getByRole('radio', { name: t('clarify.targets.bible'), exact: true }).click()
  await last.getByRole('textbox', { name: t('clarify.entity'), exact: true }).fill('')
  await leave(page)
  await answer(page, 'save').click()
  await expect(question(page).getByRole('alert')).toHaveText(t('errors.leave.invalid', { field: t('clarify.entity') }))
  await answer(page, 'stay').click()
  await expect(questions).toHaveCount(1)
  await expect(own(0)).toHaveValue(`Antwort ${count}`)
  const stored = await api.call<{ answer: string | null }[]>('GET', `/projects/${slug}/chapters/1/questions`)
  expect(stored.map((q) => q.answer).filter(Boolean)).toHaveLength(count - 1)
})
