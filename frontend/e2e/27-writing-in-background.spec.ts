// Claude writes a chapter in the background, the page only follows it: leaving the chapter and
// reloading the page change nothing, only "Cancel" ends it. The offline fake writes slowly or is
// silent at first (the draft here) for the marks in the text, notes or feedback (app/llm/fake.py).
import type { Page } from '@playwright/test'
import { type Api, expect, pollUntil, t, test } from './fixtures.ts'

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

    await page.locator(`.tabs a[href="/projects/${slug}/bible"]`).click()
    await expect(page).toHaveURL(`/projects/${slug}/bible`)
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

test('a page whose connection went silent finds out what became of the writing', async ({ page, api }) => {
  const slug = await newChapter(api, 'Verbindung weg', 'Mara steht am Turm.')
  // As behind the dev server's proxy, which keeps the page's connection open when the backend is gone
  await page.addInitScript(`{
    const real = window.fetch
    window.fetch = (url, init) => String(url).endsWith('/draft')
      ? Promise.resolve(new Response(new ReadableStream({
          start: (c) => c.enqueue(new TextEncoder().encode('data: {"type":"phase","phase":"writing"}\\n\\n')),
        })))
      : real(url, init)
  }`)
  await page.clock.install()
  await rewrite(page, slug, 'Mehr Spannung.')
  await expect(live(page)).toBeVisible()
  await pollUntil(page, () => expect(editor(page)).toBeEditable({ timeout: 500 }))
  await expect(page.getByText(t('chapter.notCompleted.draft'))).toBeVisible()
  await expect(editor(page)).toHaveValue('Mara steht am Turm.')
})
