// Claude writes a chapter in the background, the page only follows it: leaving the chapter and
// reloading the page change nothing, only "Cancel" ends it. The offline fake writes slowly or is
// silent at first (the draft here) for the marks in the text, notes or feedback (app/llm/fake.py).
import type { Page } from '@playwright/test'
import { type Api, expect, hold, pollUntil, t, test } from './fixtures.ts'

type Chapter = { content: string; status: string; running: string | null; version_count: number; issues: { id: number }[] }

const SLOW = 'Mara steht am Turm. [langsam]'
const WRITTEN = 'Der Wind trug den Geruch'

const url = (slug: string) => `/projects/${slug}/chapters/1`
const load = (api: Api, slug: string) => api.call<Chapter>('GET', url(slug))
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const editor = (page: Page) => page.getByRole('textbox', { name: t('chapter.text') })
const live = (page: Page) => page.locator('.live-text')
const cancel = (page: Page) => button(page, t('chapter.stop'))
const feedback = (page: Page) => page.getByPlaceholder(t('chapter.feedbackPlaceholder'))

/** A project whose chapter 1 may be written; with a `text` it is written already. */
async function newChapter(api: Api, title: string, text = '') {
  const slug = await api.newProject(title)
  await api.prepareScript(slug)
  const brief = text ? 'Notizen' : 'Notizen [denkt nach]'
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Kapitel 1', brief })
  await api.call('POST', `${url(slug)}/plan/approve`)
  if (text) await api.call('PUT', `${url(slug)}/content`, { content: text })
  return slug
}

/** The address changes before the chapter view is gone. */
async function leftFor(page: Page, slug: string) {
  await expect(page).toHaveURL(`/projects/${slug}/script`)
  await expect(page.locator('.chapter-steps')).toHaveCount(0)
}

async function rewrite(page: Page, slug: string, wish: string) {
  await page.goto(`${url(slug)}?panel=revise`)
  await feedback(page).fill(wish)
  await button(page, t('chapter.rewrite')).click()
}

const KINDS: Record<string, { text?: string; start: (page: Page, api: Api, slug: string) => Promise<unknown> }> = {
  draft: {
    start: async (page, _, slug) => {
      await page.goto(url(slug))
      await button(page, t('chapter.write')).click()
    },
  },
  rewrite: { text: 'Mara steht am Turm.', start: (page, _, slug) => rewrite(page, slug, 'Mehr Spannung. [langsam]') },
  fix: {
    text: SLOW,
    start: async (page, api, slug) => {
      await api.call('POST', `/projects/${slug}/book/review`, {})
      const [issue] = (await load(api, slug)).issues
      await page.goto(`${url(slug)}?fix=${issue.id}`) // Starts by itself, as from the chapter list
    },
  },
  expansion: { text: SLOW, start: (page, _, slug) => page.goto(`${url(slug)}?expand=1`) },
}

for (const [kind, { text, start }] of Object.entries(KINDS)) {
  test(`a ${kind} goes on when the chapter is left and the page is reloaded`, async ({ page, api }) => {
    const slug = await newChapter(api, `Im Hintergrund: ${kind}`, text)
    const starts: string[] = []
    page.on('request', (r) => void (/\/(draft|fix|expand)$/.test(r.url()) && starts.push(r.url())))
    await start(page, api, slug)
    if (text) await expect(live(page)).toContainText(WRITTEN)
    else await expect.poll(async () => (await load(api, slug)).running).toBe('draft')
    const { version_count: versions } = await load(api, slug)

    await page.locator(`.tabs a[href="/projects/${slug}/script"]`).click()
    await leftFor(page, slug)
    await page.goBack()
    await expect(cancel(page)).toBeVisible()
    if (text) await expect(live(page)).toContainText(WRITTEN) // From the beginning, not from here on
    await page.reload()
    await expect(cancel(page)).toBeVisible()
    if (text) await expect(live(page)).toContainText(WRITTEN)

    await expect(editor(page)).toBeEditable({ timeout: 20_000 })
    const chapter = await load(api, slug)
    expect(chapter).toMatchObject({ status: 'review_pending', running: null, version_count: versions + 1 })
    expect(chapter.content).toContain(WRITTEN)
    await expect(editor(page)).toHaveValue(chapter.content)
    expect(starts).toHaveLength(1)
  })
}

test('a second tab follows the rewrite, and its cancel stores nothing', async ({ page, api, context }) => {
  const slug = await newChapter(api, 'Abbrechen', 'Mara steht am Turm.')
  const before = await load(api, slug)
  await rewrite(page, slug, 'Mehr Spannung. [langsam]')
  await expect(live(page)).toContainText(WRITTEN)
  const tab = await context.newPage()
  await tab.goto(url(slug))
  await expect(live(tab)).toContainText(WRITTEN)
  await cancel(tab).click()
  for (const view of [page, tab]) {
    await expect(view.getByText(t('chapter.notCompleted.draft'))).toBeVisible()
    await expect(editor(view)).toBeEditable()
    await expect(editor(view)).toHaveValue(before.content)
  }
  expect(await load(api, slug)).toEqual(before)
  await expect(feedback(page)).toHaveValue('Mehr Spannung. [langsam]')
})

test('the author is told of a text that a restart interrupted, until it is confirmed', async ({ page, api }) => {
  const slug = await newChapter(api, 'Neustart', 'Mara steht am Turm.')
  let unfinished: unknown = { status: 'interrupted', stored: false, error: null }
  await page.route(`**/api${url(slug)}`, async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), unfinished } })
  })
  page.on('request', (r) => {
    if (r.method() === 'DELETE' && r.url().endsWith(`${url(slug)}/writing`)) unfinished = null
  })
  await page.goto(url(slug))
  const told = page.getByText(t('chapter.unfinished.interrupted'))
  await expect(told).toBeVisible()
  await expect(editor(page)).toBeEditable()
  await button(page, t('chapter.unfinished.seen')).click()
  await expect(told).toBeHidden()
})

/** The dev server's proxy keeps the page's connection open when the backend is gone: the page gets the
 * first event and nothing more. `reachesBackend`: the job was started before that. */
const goSilent = (page: Page, reachesBackend: boolean) =>
  page.addInitScript(`{
    const real = window.fetch
    window.fetch = (url, init) => {
      if (!String(url).endsWith('/draft')) return real(url, init)
      if (${reachesBackend}) void real(url, { ...init, signal: undefined })
      return Promise.resolve(new Response(new ReadableStream({
        start: (c) => c.enqueue(new TextEncoder().encode('data: {"type":"started","at":"2026-01-01T00:00:00Z"}\\n\\n')),
      })))
    }
  }`)

test('a page whose connection went silent finds out that nothing was written', async ({ page, api }) => {
  const slug = await newChapter(api, 'Verbindung weg', 'Mara steht am Turm.')
  await goSilent(page, false)
  await page.clock.install()
  await rewrite(page, slug, 'Mehr Spannung.')
  await expect(live(page)).toBeVisible()
  await pollUntil(page, () => expect(editor(page)).toBeEditable({ timeout: 500 }))
  await expect(page.getByText(t('chapter.notCompleted.draft'))).toBeVisible()
  await expect(editor(page)).toHaveValue('Mara steht am Turm.')
})

test('a page whose connection went silent joins the job that still runs', async ({ page, api }) => {
  const slug = await newChapter(api, 'Verbindung wieder da', 'Mara steht am Turm.')
  await goSilent(page, true)
  await page.clock.install()
  await rewrite(page, slug, 'Mehr Spannung. [langsam]')
  await expect(live(page)).toBeVisible()
  await page.clock.fastForward(10_000)
  await expect(live(page)).toContainText(WRITTEN)
  await expect(editor(page)).toBeEditable()
  const { content, version_count: versions } = await load(api, slug)
  expect(versions).toBe(2)
  await expect(editor(page)).toHaveValue(content)
  await expect(feedback(page)).toHaveValue('')
})

test('a failure after the text was stored shows the stored text', async ({ page, api }) => {
  const slug = await newChapter(api, 'Fehler nach dem Speichern', 'Mara steht am Turm.')
  await page.route(`**/api${url(slug)}/draft`, async (route) => {
    await api.call('PUT', `${url(slug)}/content`, { content: 'Der neue Text.' })
    const events = [{ type: 'started', at: '2026-01-01T00:00:00Z' }, { type: 'error', code: 'unknown', params: {} }]
    await route.fulfill({ contentType: 'text/event-stream', body: events.map((e) => `data: ${JSON.stringify(e)}\n\n`).join('') })
  })
  await rewrite(page, slug, 'Mehr Spannung.')
  await expect(editor(page)).toHaveValue('Der neue Text.')
  await expect(page.getByText(t('errors.unknown'))).toBeVisible()
})

/** Opens the chapter in a second tab, then has it rewritten in the first one. */
async function rewriteElsewhere(page: Page, slug: string, prepare: (tab: Page) => Promise<unknown>) {
  const tab = await page.context().newPage()
  await tab.goto(`${url(slug)}?panel=revise`)
  await prepare(tab)
  await rewrite(page, slug, 'Mehr Spannung. [langsam]')
  await expect(live(page)).toContainText(WRITTEN)
  return tab
}

test('cancelling a start that is refused does not end the rewrite of another tab', async ({ page, api }) => {
  const slug = await newChapter(api, 'Zwei Starts', 'Mara steht am Turm.')
  const tab = await rewriteElsewhere(page, slug, (other) => feedback(other).fill('Kürzer.'))
  const start = await hold(tab, 'POST', `${url(slug)}/draft`)
  await button(tab, t('chapter.rewrite')).click()
  await cancel(tab).click()
  await start.arrived
  await start.release()
  await expect(live(tab)).toContainText(WRITTEN)
  for (const view of [page, tab]) await expect(editor(view)).toBeEditable()
  const { content, version_count: versions } = await load(api, slug)
  expect(versions).toBe(2)
  await expect(editor(tab)).toHaveValue(content)
  await expect(feedback(tab)).toHaveValue('Kürzer.')
})

test('text typed in another tab before it knew of the rewrite can still be saved', async ({ page, api }) => {
  const slug = await newChapter(api, 'Getippt nebenan', 'Mara steht am Turm.')
  const entry = { type: 'place', name: 'Skarvik', description: 'Ein Hafen.', status: 'proposed', first_chapter: 1 }
  await api.call('POST', `/projects/${slug}/bible`, entry)
  const typed = 'Mara steht am Turm. Und dann?'
  const tab = await rewriteElsewhere(page, slug, (other) => editor(other).fill(typed))
  // The tab learns of the rewrite when it loads the chapter the next time
  await tab.getByRole('tab', { name: t('chapter.proposals') }).click()
  await button(tab, t('chapter.reject')).click()
  await expect(live(tab)).toContainText(WRITTEN)
  await expect(editor(tab)).toBeEditable()
  await expect(editor(tab)).toHaveValue(typed)
  await button(tab, t('chapter.saveText')).click()
  await expect.poll(() => load(api, slug)).toMatchObject({ content: typed, version_count: 3 })
})

test('a chapter opened again before its rewrite has started offers no cancel yet, then joins', async ({ page, api }) => {
  const slug = await newChapter(api, 'Start unterwegs', 'Mara steht am Turm.')
  await page.goto(`${url(slug)}?panel=revise`)
  await feedback(page).fill('Mehr Spannung. [langsam]')
  await editor(page).fill('Mara steht am Hafen.')
  const save = await hold(page, 'PUT', `${url(slug)}/content`)
  await button(page, t('chapter.rewrite')).click()
  await save.arrived
  await page.locator(`.tabs a[href="/projects/${slug}/script"]`).click()
  await page.getByRole('alertdialog').getByRole('button', { name: t('leave.discard') }).click()
  await leftFor(page, slug)
  await page.goBack()
  await expect(editor(page)).toBeVisible()
  await expect(editor(page)).not.toBeEditable()
  await expect(cancel(page)).toBeHidden()
  await save.release()
  await expect(live(page)).toContainText(WRITTEN)
  await cancel(page).click()
  await expect(editor(page)).toBeEditable()
  await expect(editor(page)).toHaveValue('Mara steht am Hafen.')
  expect((await load(api, slug)).version_count).toBe(2)
})
