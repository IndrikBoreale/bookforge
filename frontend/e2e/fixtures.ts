// Shared helpers for the end-to-end specs.
// - `t(key, params)` looks up the German UI texts (src/i18n/de/*.json), so specs select buttons by
//   i18n key and keep working when a text changes. Placeholder answers of the fake are never
//   asserted on; only UI state is.
// - `test` accepts every confirm() dialog (BookForge asks before costly or locking steps) and
//   offers `api` for arranging data through the backend.
// - Every worker has its own servers and data folder (playwright.config.ts): `baseURL` leads there.
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { test as base, expect, type APIRequestContext, type Locator, type Page } from '@playwright/test'

type Messages = { [key: string]: string | Messages }
const I18N_DIR = join(import.meta.dirname, '..', 'src', 'i18n', 'de')

function merge(target: Messages, source: Messages): Messages {
  for (const [key, value] of Object.entries(source)) {
    // Same guard as src/i18n/index.ts: keys that could reach Object.prototype are never copied.
    if (key === '__proto__' || key === 'constructor' || key === 'prototype') continue
    const existing = target[key]
    target[key] =
      typeof existing === 'object' && typeof value === 'object' ? merge(existing, value) : value
  }
  return target
}

const messages: Messages = readdirSync(I18N_DIR)
  .filter((name) => name.endsWith('.json'))
  .reduce<Messages>(
    (acc, name) => merge(acc, JSON.parse(readFileSync(join(I18N_DIR, name), 'utf8')) as Messages),
    {},
  )

function lookup(key: string): string | undefined {
  let node: string | Messages | undefined = messages
  for (const part of key.split('.')) {
    if (typeof node !== 'object') return undefined
    node = node[part]
  }
  return typeof node === 'string' ? node : undefined
}

/** German UI text of `key`; `count` picks the `_one`/`_other` plural form like i18next. */
export function t(key: string, params: Record<string, string | number> = {}): string {
  const plural = params.count === undefined ? undefined : params.count === 1 ? 'one' : 'other'
  const text = (plural && lookup(`${key}_${plural}`)) ?? lookup(key)
  if (text === undefined) throw new Error(`Unknown i18n key: ${key}`)
  return text.replace(/\{\{(\w+)\}\}/g, (_, name: string) => String(params[name] ?? `{{${name}}}`))
}

/** The text of `key` with every {{param}} as a wildcard, for texts with numbers or dates.
 * `plural` picks the `_one`/`_other` form. */
export function tPattern(key: string, plural?: 'one' | 'other'): RegExp {
  const text = (plural && lookup(`${key}_${plural}`)) ?? lookup(key)
  if (text === undefined) throw new Error(`Unknown i18n key: ${key}`)
  const escaped = text.replace(/[.*+?^$()|[\]\\]/g, '\\$&')
  return new RegExp(escaped.replace(/\{\{\w+\}\}/g, '.*'))
}

/** Waits for a background job without sitting out the 5 s between two polls of the page: moves
 * the browser's clock one poll ahead until `done` passes (a job may need several polls).
 * Needs `page.clock.install()` before the page loads, which leaves time running as usual. */
export async function pollUntil(page: Page, done: () => Promise<void>): Promise<void> {
  await expect(async () => {
    await page.clock.fastForward(5_000)
    await done()
  }).toPass({ timeout: 30_000 })
}

/** Keeps `method` calls of `path` from the backend until one of the returned functions lets them
 * through or answers them with an error; `arrived` waits for the first call. */
export async function hold(page: Page, method: string, path: string) {
  let open = (_fail: boolean) => {}
  const opened = new Promise<boolean>((resolve) => (open = resolve))
  let arrive = () => {}
  const arrived = new Promise<void>((resolve) => (arrive = resolve))
  let answer = () => {}
  const answered = new Promise<void>((resolve) => (answer = resolve))
  const pattern = `**/api${path}`
  await page.route(pattern, async (route) => {
    if (route.request().method() !== method) return route.fallback()
    arrive()
    if (!(await opened)) return route.continue()
    await route.fulfill({ status: 502, json: { detail: { code: 'llm.empty', params: {} } } })
    answer()
  })
  return {
    arrived,
    /** Lets the calls through; resolves once the page has the backend's answer. */
    release: async () => {
      const response = page.waitForResponse((r) => r.url().endsWith(`/api${path}`) && r.request().method() === method)
      open(false)
      await response
    },
    /** Answers with an error; later calls reach the backend again. */
    fail: async () => {
      open(true)
      await answered
      await page.unroute(pattern)
    },
  }
}

/** The areas of a book in the project header (M33). */
export const areas = (page: Page) => page.getByRole('navigation', { name: t('areas.label'), exact: true })
/** The second row: the pages of the open area; not there for an area with a single page. */
export const areaPages = (page: Page) => page.getByRole('navigation', { name: t('areas.pages'), exact: true })

/** Opens an area, i.e. its first page. */
export const openArea = (page: Page, area: string) =>
  areas(page).getByRole('link', { name: t(`areas.${area}`), exact: true }).click()

/** Opens a page of the open area. */
export const openTab = (page: Page, tab: string) =>
  areaPages(page).getByRole('link', { name: t(`tabs.${tab}`), exact: true }).click()

/** Opens the approved scene plan of a chapter, or the list "More tools", from the tool rail (M33). */
export async function openFromRail(page: Page, entry: 'plan' | 'more') {
  const button = page.getByRole('complementary', { name: t('workspace.rail.label') }).getByRole('button', { name: new RegExp(`^${t(`workspace.rail.${entry}`)}`) })
  await expect(button).toHaveAttribute('aria-expanded', 'false')
  await button.click()
}

/** The sections that start closed (M33), as an author has them who opened them once. For specs about
 * what is inside; 40-closed-sections.spec.ts covers the closed ones. Call it before the page loads. */
export const openSections = (page: Page) =>
  page.addInitScript(() => {
    const ids = ['genre-guidelines', 'context-budget', 'auto-backup', 'length-limits', 'outline-threads', 'outline-setups', 'cover-brief', 'aplus', 'series-bible', 'series-settings']
    for (const id of ids) localStorage.setItem(`bookforge.panel.${id}`, '1')
  })

/** Chooses an entry of the "New" menu on the home page (M33). */
export async function openNew(page: Page, labelKey: 'home.new.book' | 'home.new.series' | 'backup.importHeading') {
  await page.getByRole('main').getByRole('button', { name: t('home.new.button'), exact: true }).click()
  await page.getByRole('menuitem', { name: t(labelKey), exact: true }).click()
}

/** Unfolds a closed section, unless it is open. */
export async function unfold(page: Page, headingKey: string) {
  const toggle = page.getByRole('button', { name: new RegExp(`^${t(headingKey)}`) }).and(page.locator('.collapsible-toggle'))
  if ((await toggle.getAttribute('aria-expanded')) !== 'true') await toggle.click()
}

/** Chooses an action in the menu of a volume on the series page. */
export async function volumeAction(row: Locator, labelKey: 'series.recap' | 'series.moveUp' | 'series.moveDown' | 'series.removeVolume') {
  await row.getByRole('button', { name: tPattern('series.volumeMenu') }).click()
  await row.getByRole('menuitem', { name: t(labelKey), exact: true }).click()
}

let counter = 0

/** Calls of the backend used to arrange data, so each spec starts from a known state. */
export class Api {
  private readonly request: APIRequestContext

  constructor(request: APIRequestContext) {
    this.request = request
  }

  async call<T = unknown>(method: string, path: string, data?: unknown): Promise<T> {
    const response = await this.request.fetch(`/api${path}`, { method, data })
    expect(response.ok(), `${method} ${path}: ${await response.text()}`).toBeTruthy()
    return (response.status() === 204 ? undefined : await response.json()) as T
  }

  /** A new German fantasy project with an uploaded script; returns its slug. */
  async newProject(title: string, script = SCRIPT): Promise<string> {
    const slug = `e2e-${Date.now().toString(36)}-${++counter}`
    await this.call('POST', '/projects', { title, genre: 'fantasy', slug })
    const response = await this.request.post(`/api/projects/${slug}/script`, {
      multipart: {
        files: { name: 'plot.md', mimeType: 'text/markdown', buffer: Buffer.from(script) },
      },
    })
    expect(response.ok(), await response.text()).toBeTruthy()
    return slug
  }

  /** Checks and accepts a drafted chapter, unless it is accepted already. */
  async approveChapter(slug: string, number: number): Promise<void> {
    const path = `/projects/${slug}/chapters/${number}`
    const chapter = await this.call<{ status: string }>('GET', path)
    if (chapter.status === 'approved') return
    await this.call('POST', `${path}/check`)
    await this.call('POST', `${path}/approve`)
  }

  /** Adds a Claude task to the queue and waits until it is done. */
  async run(path: string): Promise<void> {
    const task = await this.call<{ id: number }>('POST', path)
    await expect
      .poll(async () => {
        const { jobs } = await this.call<{ jobs: { queue_id: number | null; status: string }[] }>('GET', '/jobs')
        return jobs.find((j) => j.queue_id === task.id)?.status
      }, { timeout: 20_000 })
      .toBe('done')
  }

  /** Analyses the script of `slug`, resolves its contradictions and adds two Bible entries,
   * like the demo seed does: the project is then ready for an outline. */
  async prepareScript(slug: string): Promise<void> {
    const base = `/projects/${slug}`
    for (const name of ['Mara Lindqvist', 'Jonas Brekke']) {
      await this.call('POST', `${base}/bible`, { type: 'character', name, description: name })
    }
    await this.run(`${base}/script-review/analyze`)
    const review = await this.call<{ analysis: { contradictions: { id: string }[] } }>('GET', `${base}/script-review`)
    for (const item of review.analysis.contradictions) {
      await this.call('POST', `${base}/script-review/contradictions/${item.id}/resolve`, {
        resolution: 'Es gilt die Fassung des Exposés.',
      })
    }
  }
}

export const SCRIPT = `# Die Nebelküste

Mara Lindqvist hütet den Leuchtturm von Skarvik. Jonas Brekke warnt sie vor dem Orden.
`

/** The seeded demo (backend/scripts/seed_demo.py). */
export const DEMO = {
  project: 'nebelkueste',
  series: 'nebelkueste-saga',
  volume: 'das-leuchtfeuer',
  translation: 'nebelkueste-en',
}

export const test = base.extend<{ api: Api }>({
  baseURL: async ({ baseURL }, provide, { config, parallelIndex }) => {
    const { workers } = config.metadata as { workers: number }
    if (parallelIndex >= workers) throw new Error(`Only ${workers} workers have servers: change WORKERS in playwright.config.ts`)
    const url = new URL(baseURL!)
    url.port = String(Number(url.port) + parallelIndex)
    await provide(url.origin)
  },
  // `provide` is Playwright's `use`, renamed so the React hooks lint rule does not apply.
  page: async ({ page }, provide) => {
    page.on('dialog', (dialog) => void dialog.accept())
    await provide(page)
  },
  api: async ({ request }, provide) => {
    await provide(new Api(request))
  },
})

export { expect }
