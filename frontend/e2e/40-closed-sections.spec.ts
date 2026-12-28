// Sections that start closed (M33): the heading says what is set, a link opens them, and input in
// them is as safe as in an open one. The sections of a book's Settings, the outline and the KDP texts.
import type { Page } from '@playwright/test'
import { type Api, expect, t, test, tPattern } from './fixtures.ts'

const section = (page: Page, heading: string) =>
  page.locator('section.collapsible').filter({ has: page.getByRole('heading', { name: t(heading), exact: true }) })
/** The heading as a button; it also carries the state. */
const head = (page: Page, heading: string) => section(page, heading).getByRole('button', { name: new RegExp(`^${tPattern(heading).source}`) })
const question = (page: Page) => page.getByRole('alertdialog', { name: t('leave.title') })
const answer = (page: Page, key: 'save' | 'discard' | 'stay') => question(page).getByRole('button', { name: t(`leave.${key}`), exact: true })
const leave = (page: Page) => page.getByRole('complementary').getByRole('link', { name: t('nav.library'), exact: true }).click()

type Section = {
  tab: string
  anchor: string
  state: string
  field: (page: Page) => ReturnType<Page['getByRole']>
  /** What is typed */
  typed: string
  /** Request that saves it, relative to /api */
  save: [method: string, path: string]
}
const number = (key: string) => (page: Page) => page.getByRole('spinbutton', { name: t(key), exact: true })
const text = (heading: string, key: string) => (page: Page) => section(page, heading).getByRole('textbox', { name: t(key), exact: true }).last()

const SECTIONS: Record<string, Section> = {
  'settings.guidelines': {
    tab: 'settings',
    anchor: 'genre-guidelines',
    state: t('settings.ownRulesState', { count: 1 }),
    field: text('settings.guidelines', 'settings.custom'),
    typed: 'Neue Regel',
    save: ['PATCH', '/projects/{slug}'],
  },
  'contextBudget.heading': {
    tab: 'settings',
    anchor: 'context-budget',
    state: t('contextBudget.state', { chapters: 4, every: 10 }),
    field: number('contextBudget.recapEvery'),
    typed: '17',
    save: ['PATCH', '/projects/{slug}'],
  },
  'backup.settingsHeading': {
    tab: 'settings',
    anchor: 'auto-backup',
    state: t('backup.stateOn', { keep: 10 }),
    field: number('backup.keep'),
    typed: '173',
    save: ['PUT', '/backup/settings'],
  },
  'lengthLimits.heading': {
    tab: 'outline',
    anchor: 'length-limits',
    state: t('lengthLimits.state', { count: 1 }),
    field: (page) => page.getByRole('spinbutton', { name: `${t('lengthLimits.chapter')} (${t('lengthLimits.min')})`, exact: true }),
    typed: '1200',
    save: ['PATCH', '/projects/{slug}'],
  },
  'outline.threads': {
    tab: 'outline',
    anchor: 'outline-threads',
    state: t('outline.stateCount', { count: 1 }),
    field: text('outline.threads', 'outline.title'),
    typed: 'Neuer Faden',
    save: ['POST', '/projects/{slug}/threads'],
  },
  'outline.setups': {
    tab: 'outline',
    anchor: 'outline-setups',
    state: t('outline.stateCount', { count: 1 }),
    field: text('outline.setups', 'outline.setupDescription'),
    typed: 'Neue Andeutung',
    save: ['POST', '/projects/{slug}/setups'],
  },
  'marketing.field.cover_brief': {
    tab: 'marketing',
    anchor: 'cover-brief',
    state: t('marketing.cover.state'),
    field: text('marketing.field.cover_brief', 'marketing.cover.mood'),
    typed: 'Kalt',
    save: ['PUT', '/projects/{slug}/marketing'],
  },
  'marketing.field.aplus': {
    tab: 'marketing',
    anchor: 'aplus',
    state: t('marketing.aplus.state', { count: 1 }),
    field: text('marketing.field.aplus', 'marketing.aplus.image'),
    typed: 'Leuchtturm',
    save: ['PUT', '/projects/{slug}/marketing'],
  },
}

/** A book in which every section is filled in, so each of them starts closed. */
async function filledBook(api: Api) {
  const slug = await api.newProject('Ruhige Seiten')
  const base = `/projects/${slug}`
  const { genre_settings } = await api.call<{ genre_settings: object }>('GET', base)
  await api.call('PATCH', base, {
    length: { chapter_words_min: 1000 },
    context: { recent_chapters: 4, recap_every: 10 },
    genre_settings: { ...genre_settings, custom: ['Alt'] },
  })
  await api.call('PUT', '/backup/settings', { enabled: true, folder: '', keep: 10 })
  await api.call('POST', `${base}/threads`, { title: 'Alt' })
  await api.call('POST', `${base}/setups`, { description: 'Alt' })
  await api.call('PUT', `${base}/marketing`, {
    cover_brief: { mood: 'Alt' },
    aplus: [{ headline: 'Alt', text: 'Alt', image_idea: 'Alt' }],
  })
  return slug
}

for (const [heading, { tab, anchor, state, field, typed, save: [method, path] }] of Object.entries(SECTIONS)) {
  test(`${heading}: closed with its state, opened by keyboard and link`, async ({ page, api }) => {
    const slug = await filledBook(api)
    await page.goto(`/projects/${slug}/${tab}`)
    const toggle = head(page, heading)
    await expect(toggle).toHaveAttribute('aria-expanded', 'false')
    await expect(toggle).toContainText(state)
    await expect(field(page)).toBeHidden()

    await toggle.focus()
    await page.keyboard.press('Enter')
    await expect(field(page)).toBeVisible()
    await page.keyboard.press('Space')
    await expect(field(page)).toBeHidden()
    // Closed by the author, and a link opens it all the same
    await page.goto(`/library`)
    await page.goto(`/projects/${slug}/${tab}#${anchor}`)
    await expect(field(page)).toBeVisible()
    await expect(toggle).toBeInViewport()
  })

  test(`${heading}: input in the closed section is kept, asked about and saved`, async ({ page, api }) => {
    const slug = await filledBook(api)
    await page.goto(`/projects/${slug}/${tab}`)
    const toggle = head(page, heading)
    await toggle.click()
    await field(page).fill(typed)
    await toggle.click()
    await expect(field(page)).toBeHidden()
    await expect(toggle).toContainText(t('workspace.rail.unsaved'))
    await toggle.click()
    await expect(field(page)).toHaveValue(typed)
    await toggle.click()

    // A failed save opens the section and shows the error; the author stays, the input too
    const url = `**/api${path.replace('{slug}', slug)}`
    await page.route(url, (route) =>
      route.request().method() === method ? route.fulfill({ status: 500, json: { detail: { code: 'network', params: {} } } }) : route.fallback(),
    )
    await leave(page)
    await answer(page, 'save').click()
    await expect(question(page).getByRole('alert')).toBeVisible()
    await answer(page, 'stay').click()
    await expect(toggle).toHaveAttribute('aria-expanded', 'true')
    await expect(field(page)).toHaveValue(typed)
    await expect(page.getByRole('main').getByRole('alert')).toBeVisible()
    await page.unroute(url)

    await toggle.click()
    await leave(page)
    await answer(page, 'save').click()
    await expect(page).toHaveURL('/library')
    const stored = await api.call('GET', path.replace('{slug}', slug))
    expect(JSON.stringify(stored)).toContain(typed)
    await api.call('PUT', '/backup/settings', { enabled: true, folder: '', keep: 10 })
  })
}

test('input the browser cannot accept opens its closed section', async ({ page, api }) => {
  const slug = await filledBook(api)
  await page.goto(`/projects/${slug}/outline#outline-threads`)
  // A new thread needs a title
  const description = text('outline.threads', 'outline.description')(page)
  await description.fill('Ohne Titel')
  await head(page, 'outline.threads').click()
  await expect(description).toBeHidden()
  await leave(page)
  await answer(page, 'save').click()
  await expect(question(page).getByRole('alert')).toHaveText(t('errors.leave.invalid', { field: t('outline.title') }))
  await answer(page, 'stay').click()
  await expect(description).toHaveValue('Ohne Titel')
  await expect(description).toBeVisible()
})

test('empty lists and limits are open, and stay open while they are filled in', async ({ page, api }) => {
  const slug = await api.newProject('Leer')
  await page.goto(`/projects/${slug}/outline`)
  for (const heading of ['lengthLimits.heading', 'outline.threads', 'outline.setups']) {
    await expect(head(page, heading)).toHaveAttribute('aria-expanded', 'true')
  }
  await expect(head(page, 'lengthLimits.heading')).toContainText(t('lengthLimits.stateNone'))
  await text('outline.threads', 'outline.title')(page).fill('Erster Faden')
  await section(page, 'outline.threads').getByRole('button', { name: t('outline.addThread'), exact: true }).click()
  await expect(head(page, 'outline.threads')).toContainText(t('outline.stateCount', { count: 1 }))
  await expect(head(page, 'outline.threads')).toHaveAttribute('aria-expanded', 'true')

  // Next time it is closed, unless a proposal waits for the author
  await page.reload()
  await expect(head(page, 'outline.setups')).toHaveAttribute('aria-expanded', 'true')
  await expect(head(page, 'outline.threads')).toHaveAttribute('aria-expanded', 'false')
  await api.call('POST', `/projects/${slug}/threads`, { title: 'Vorschlag', proposed: true })
  await page.reload()
  await expect(head(page, 'outline.threads')).toContainText(t('outline.stateProposed', { count: 1 }))
  await expect(head(page, 'outline.threads')).toHaveAttribute('aria-expanded', 'true')
})

test('a link on the open page opens a section, which is not remembered', async ({ page, api }) => {
  const slug = await filledBook(api)
  await page.goto(`/projects/${slug}/outline`)
  const threads = head(page, 'outline.threads')
  await expect(threads).toHaveAttribute('aria-expanded', 'false')
  await page.goto(`/projects/${slug}/outline#outline-threads`) // Only the anchor changes: the page stays
  await expect(threads).toHaveAttribute('aria-expanded', 'true')
  // Gone from the address: it stays open and in place
  await page.goBack()
  await expect(page).toHaveURL(`/projects/${slug}/outline`)
  await expect(threads).toHaveAttribute('aria-expanded', 'true')

  await page.goto('/library')
  await page.goto(`/projects/${slug}/outline`)
  await expect(head(page, 'outline.setups')).toHaveAttribute('aria-expanded', 'false')
  await expect(threads).toHaveAttribute('aria-expanded', 'false')
})

test('an empty section the author closed stays closed', async ({ page, api }) => {
  const slug = await api.newProject('Leer und zu')
  const headings = ['lengthLimits.heading', 'outline.threads', 'outline.setups']
  await page.goto(`/projects/${slug}/outline`)
  for (const heading of headings) {
    await expect(head(page, heading)).toHaveAttribute('aria-expanded', 'true')
    await head(page, heading).click()
  }
  await page.reload()
  for (const [i, heading] of headings.entries()) {
    await expect(head(page, heading)).toContainText(t(i ? 'outline.stateNone' : 'lengthLimits.stateNone'))
    await expect(head(page, heading)).toHaveAttribute('aria-expanded', 'false')
  }
})

test('a cover briefing whose fields were all cleared counts as empty', async ({ page, api }) => {
  const slug = await filledBook(api)
  await page.goto(`/projects/${slug}/marketing#cover-brief`)
  await expect(head(page, 'marketing.field.cover_brief')).toContainText(t('marketing.cover.state'))
  await text('marketing.field.cover_brief', 'marketing.cover.mood')(page).fill('')
  await section(page, 'marketing.field.cover_brief').getByRole('button', { name: t('common.save'), exact: true }).click()
  await expect(head(page, 'marketing.field.cover_brief')).toContainText(t('marketing.stateEmpty'))
})

test('a section the author opened is open the next time', async ({ page, api }) => {
  const slug = await filledBook(api)
  await page.goto(`/projects/${slug}/outline`)
  await head(page, 'outline.threads').click()
  await page.reload()
  await expect(head(page, 'outline.threads')).toHaveAttribute('aria-expanded', 'true')
  await expect(head(page, 'outline.setups')).toHaveAttribute('aria-expanded', 'false')
})
