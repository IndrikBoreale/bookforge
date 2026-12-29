// The review page of an imported book (M34): everything on one page, one click to accept it.
import type { Page } from '@playwright/test'
import { areaPages, expect, openArea, t, test, tPattern, type Api } from './fixtures.ts'

const TEXT = '# Die Nebelküste\n\nKapitel 1\n\n' + 'Die Wellen schlugen an die Klippen. '.repeat(30)

let volumes = 0

type Entry = { type: string; name: string; aliases?: string[]; description?: string }
const PROPOSALS: Entry[] = [
  { type: 'character', name: 'Ivo', aliases: ['Kapitän'], description: 'Ein alter Seemann.' },
  { type: 'character', name: 'Runa', description: 'Lotsin.' },
  { type: 'place', name: 'Möwenfels', description: 'Eine Klippe.' },
]

/** A series with an imported volume whose import is through, with what the fake of Claude proposes. */
async function imported(api: Api, page: Page) {
  const series = await api.call<{ slug: string }>('POST', '/series', { title: `Reihe ${Date.now()}`, genre: 'fantasy' })
  const response = await page.request.post(`/api/series/${series.slug}/volumes/import`, {
    multipart: { title: `Band ${++volumes}`, file: { name: 'band.md', mimeType: 'text/markdown', buffer: Buffer.from(TEXT) } },
  })
  expect(response.ok(), await response.text()).toBeTruthy()
  const { slug } = (await response.json()) as { slug: string }
  await expect.poll(async () => (await api.call<{ running: boolean }>('GET', `/projects/${slug}/import`)).running).toBe(false)
  return { series: series.slug, slug }
}

/** The same with `PROPOSALS` instead, which say something. */
async function importedVolume(api: Api, page: Page) {
  const { series, slug } = await imported(api, page)
  for (const { id } of await api.call<{ id: number }[]>('GET', `/projects/${slug}/bible`)) await api.call('DELETE', `/projects/${slug}/bible/${id}`)
  for (const entry of PROPOSALS) await api.call('POST', `/projects/${slug}/bible`, { ...entry, status: 'proposed' })
  return { series, slug }
}

const group = (page: Page, type: string) => page.locator('section.collapsible').filter({ has: page.getByRole('heading', { name: t(`importReview.group.${type}`) }) })
const row = (page: Page, name: string) => page.locator('.import-review-entry').filter({ has: page.getByRole('checkbox', { name, exact: true }) })
const accept = (page: Page) => page.getByRole('region', { name: t('importReview.finish') })

test('edit, deselect and accept: the series knows the entries', async ({ page, api }) => {
  const { series, slug } = await importedVolume(api, page)
  await page.goto(`/series/${series}`)
  await expect(page.getByText(t('importReview.waiting', { count: 3 }))).toBeVisible()
  await page.getByRole('link', { name: t('tabs.importReview'), exact: true }).click()
  await expect(page).toHaveURL(`/projects/${slug}/import-review`)

  // Everything is selected, and only the first group is open
  await expect(row(page, 'Ivo').getByRole('checkbox')).toBeChecked()
  await expect(row(page, 'Möwenfels')).toBeHidden()
  await expect(accept(page).getByRole('button')).toHaveText(t('importReview.accept', { count: 3 }))

  const ivo = page.locator('.import-review-entry').first()
  await ivo.getByRole('button', { name: t('common.edit') }).click()
  await ivo.getByRole('textbox', { name: t('bible.name') }).fill('')
  await accept(page).getByRole('button').click() // A name is missing: nothing is sent
  await expect(accept(page).getByRole('button')).toBeEnabled()
  await ivo.getByRole('textbox', { name: t('bible.name') }).fill('Ivo Brandt')
  await ivo.getByRole('textbox', { name: t('bible.description') }).fill('Hat sein Schiff verloren.')

  await row(page, 'Runa').getByRole('checkbox').uncheck()
  await expect(page.getByText(t('importReview.rejects', { count: 1 }))).toBeVisible()
  await expect(group(page, 'character').getByText(t('importReview.selected', { selected: 1, total: 2 }))).toBeVisible()
  await accept(page).getByRole('button', { name: t('importReview.accept', { count: 2 }) }).click()

  await expect(page.getByRole('status').filter({ hasText: t('importReview.done', { accepted: 2, rejected: 1 }) })).toBeVisible()
  await expect(page.getByText(t('importReview.empty'))).toBeVisible()
  await page.goto(`/series/${series}`)
  await page.getByRole('button', { name: t('series.bibleHeading') }).click() // Closed at first
  const entry = page.getByRole('listitem').filter({ hasText: 'Ivo Brandt' })
  await expect(entry).toContainText('Hat sein Schiff verloren.')
  await expect(page.getByRole('listitem').filter({ hasText: 'Möwenfels' })).toBeVisible()
  await expect(page.getByText('Runa')).toHaveCount(0)
  await expect(page.getByText(tPattern('importReview.waiting', 'other'))).toHaveCount(0)
})

test('all and none of a group, and the question before a selection is lost', async ({ page, api }) => {
  const { slug } = await importedVolume(api, page)
  await page.goto(`/projects/${slug}/overview`)
  await page.getByRole('link', { name: t('overview.waiting.import_review', { count: 3 }) }).click()
  const characters = t('importReview.group.character')
  await page.getByRole('button', { name: t('importReview.noneOf', { group: characters }) }).click()
  await expect(accept(page).getByRole('button')).toHaveText(t('importReview.accept', { count: 1 }))
  await openArea(page, 'write')
  const question = page.getByRole('alertdialog')
  await question.getByRole('button', { name: t('leave.stay') }).click()
  await page.getByRole('button', { name: t('importReview.allOf', { group: characters }) }).click()
  await expect(accept(page).getByRole('button')).toHaveText(t('importReview.accept', { count: 3 }))
  await openArea(page, 'write') // Nothing to lose any more
  await expect(page).toHaveURL(new RegExp(`/projects/${slug}/chapters`))
})

test('an entry that clashes is named, and nothing can be accepted while the import runs', async ({ page, api }) => {
  const { series, slug } = await importedVolume(api, page)
  // Without a description: one the author wrote for this volume would stay
  await api.call('POST', `/series/${series}/bible`, { type: 'character', name: 'Ivo' })
  await api.call('POST', `/series/${series}/bible`, { type: 'place', name: 'Klippe', aliases: ['Möwenfels'] })
  let running = true
  await page.route(`**/api/projects/${slug}/import/review`, async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), running } })
  })
  await page.goto(`/projects/${slug}/import-review`)
  await expect(page.getByText(t('importReview.running'))).toBeVisible()
  await expect(accept(page).getByRole('button')).toBeDisabled()
  running = false // The page notices it on its own
  await accept(page).getByRole('button', { name: t('importReview.accept', { count: 3 }) }).click()
  await expect(page.getByText(t('importReview.described', { names: 'Ivo' }))).toBeVisible()
  await expect(page.getByText(t('importReview.kept', { names: 'Möwenfels' }))).toBeVisible()
  await expect(page.getByText(t('importReview.empty'))).toBeVisible()
})

test('a book that was not imported has no such page in its plan', async ({ page, api }) => {
  const slug = await api.newProject('Eigenes Buch')
  await page.goto(`/projects/${slug}/bible`)
  await expect(areaPages(page).getByRole('link', { name: t('tabs.bible'), exact: true })).toBeVisible()
  await expect(areaPages(page).getByRole('link', { name: t('tabs.importReview') })).toHaveCount(0)
})

test('merged entries can be taken apart, merged again and accepted as one', async ({ page, api }) => {
  const { series, slug } = await imported(api, page)
  // The import proposes Mara Lindqvist; the fake of Claude merges the first two entries of a book
  await api.call('POST', `/projects/${slug}/bible`, { type: 'character', name: 'Ivo', status: 'proposed' })
  await api.call('POST', `/projects/${slug}/bible`, { type: 'place', name: 'Möwenfels', status: 'proposed' })
  await api.call('POST', `/projects/${slug}/import/analyse`)
  await page.goto(`/projects/${slug}/import-review`)
  const merged = page.getByText(t('importReview.mergedFrom', { names: 'Mara Lindqvist, Ivo' }))
  await expect(merged).toBeVisible()
  await expect(accept(page).getByRole('button')).toHaveText(t('importReview.accept', { count: 2 }))
  await row(page, 'Mara Lindqvist').getByRole('button', { name: t('importReview.separate') }).click()
  await expect(merged).toHaveCount(0)
  await expect(accept(page).getByRole('button')).toHaveText(t('importReview.accept', { count: 3 }))
  await row(page, 'Ivo').getByRole('button', { name: t('importReview.join') }).click()
  await expect(merged).toBeVisible()
  await accept(page).getByRole('button', { name: t('importReview.accept', { count: 2 }) }).click()
  await expect(page.getByText(t('importReview.empty'))).toBeVisible()
  await expect(page.getByRole('region', { name: t('importReview.analyse') })).toHaveCount(0) // Nothing is left
  const entries = await api.call<{ name: string; aliases: string[] }[]>('GET', `/series/${series}/bible`)
  expect(entries.map(({ name }) => name).sort()).toEqual(['Mara Lindqvist', 'Möwenfels'])
  expect(entries.find(({ name }) => name === 'Mara Lindqvist')?.aliases).toContain('Ivo')
})

test('after a failed analysis the author can try again', async ({ page, api }) => {
  const { slug } = await importedVolume(api, page)
  let failed = true
  await page.route(`**/api/projects/${slug}/import/review`, async (route) => {
    const response = await route.fetch()
    const json = await response.json()
    await route.fulfill({ response, json: failed ? { ...json, analysed_at: null, analysis_error: 'llm.overloaded' } : json })
  })
  await page.route(`**/api/projects/${slug}/import/analyse`, (route) => ((failed = false), route.continue()))
  await page.goto(`/projects/${slug}/import-review`)
  const card = page.getByRole('region', { name: t('importReview.analyse') })
  await expect(card.getByText(t('errors.llm.overloaded'))).toBeVisible()
  await expect(row(page, 'Ivo')).toBeVisible() // The entries are there as they were found
  await card.getByRole('button', { name: t('importReview.tryAgain') }).click()
  await expect(card).toHaveCount(0)
  await accept(page).getByRole('button', { name: t('importReview.accept', { count: 3 }) }).click()
  await expect(page.getByText(t('importReview.empty'))).toBeVisible()
})

test('changes to series entries are selected, minor entries are not', async ({ page, api }) => {
  const { slug } = await importedVolume(api, page)
  const change = { id: -99, type: 'character', name: 'Tjark', before: 'Koch.', description: 'Kapitän.' }
  await page.route(`**/api/projects/${slug}/import/review`, async (route) => {
    const response = await route.fetch()
    const json = await response.json()
    const entries = json.entries.map((entry: Entry) => ({ ...entry, minor: entry.name === 'Runa' }))
    await route.fulfill({ response, json: { ...json, entries, series_changes: [change] } })
  })
  await page.goto(`/projects/${slug}/import-review`)
  await expect(accept(page).getByRole('button')).toHaveText(t('importReview.accept', { count: 3 }))
  await page.getByRole('button', { name: t('importReview.group.series') }).first().click()
  await expect(row(page, 'Tjark')).toContainText(t('importReview.before', { text: 'Koch.' }))
  await expect(row(page, 'Tjark')).toContainText(t('importReview.after', { text: 'Kapitän.' }))
  await page.getByRole('button', { name: t('importReview.group.minor') }).first().click()
  await expect(row(page, 'Runa').getByRole('checkbox')).not.toBeChecked()
  const sent = page.waitForRequest(`**/api/projects/${slug}/import/review/apply`)
  await accept(page).getByRole('button').click()
  const decision = (await sent).postDataJSON() as { accept: unknown[]; reject: number[]; accept_series: unknown[] }
  expect([decision.accept.length, decision.reject.length]).toEqual([2, 1])
  expect(decision.accept_series).toEqual([{ id: -99 }])
  await expect(page.getByRole('status')).toContainText(t('importReview.done', { accepted: 2, rejected: 1 }))
  await expect(page.getByText(t('importReview.skipped', { names: 'Tjark' }))).toBeVisible() // The series has no such entry
})

test('what the author decided about an entry before it was merged stays with it', async ({ page, api }) => {
  const { slug } = await importedVolume(api, page)
  let merged = false
  await page.route(`**/api/projects/${slug}/import/review`, async (route) => {
    const response = await route.fetch()
    const json = await response.json()
    const [ivo, runa, ...rest] = json.entries
    const one = { ...ivo, analysed: true, merged_from: [ivo, runa] }
    // Until then the import runs, so the page asks again by itself
    await route.fulfill({ response, json: merged ? { ...json, entries: [one, ...rest] } : { ...json, running: true } })
  })
  await page.goto(`/projects/${slug}/import-review`)
  await row(page, 'Ivo').getByRole('checkbox').uncheck()
  await row(page, 'Runa').getByRole('checkbox').uncheck()
  merged = true
  await expect(accept(page).getByRole('button')).toBeEnabled()
  await expect(row(page, 'Ivo').getByRole('button', { name: t('importReview.join') })).toBeVisible()
  await row(page, 'Runa').getByRole('checkbox').check()
  // Still two entries, and only the one the author deselected is
  await expect(row(page, 'Runa').getByRole('checkbox')).toBeChecked()
  await expect(row(page, 'Ivo').getByRole('checkbox')).not.toBeChecked()
  await row(page, 'Ivo').getByRole('button', { name: t('importReview.join') }).click()
  await expect(page.getByText(t('importReview.mergedFrom', { names: 'Ivo, Runa' }))).toBeVisible()
  await expect(row(page, 'Ivo').getByRole('checkbox')).toBeChecked()
})

test('an entry the author edited stays selected if Claude then calls it minor', async ({ page, api }) => {
  const { slug } = await importedVolume(api, page)
  let minor = false
  await page.route(`**/api/projects/${slug}/import/review`, async (route) => {
    const response = await route.fetch()
    const json = await response.json()
    // Until then the import runs, so the page asks again by itself
    await route.fulfill({ response, json: { ...json, running: !minor, entries: json.entries.map((entry: Entry) => ({ ...entry, minor })) } })
  })
  await page.goto(`/projects/${slug}/import-review`)
  await row(page, 'Ivo').getByRole('button', { name: t('common.edit') }).click()
  await row(page, 'Ivo').getByRole('textbox', { name: t('bible.description') }).fill('Vom Autor.')
  minor = true
  await expect(accept(page).getByRole('button')).toHaveText(t('importReview.accept', { count: 1 }))
  await expect(row(page, 'Ivo').getByRole('checkbox')).toBeChecked()
  await row(page, 'Ivo').getByRole('checkbox').uncheck() // The author still can deselect it
  await expect(row(page, 'Ivo').getByRole('checkbox')).not.toBeChecked()
})
