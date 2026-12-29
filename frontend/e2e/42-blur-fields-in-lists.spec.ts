// Fields in a list that are stored when they lose the focus (English names of the glossary, weights
// of the library): leaving the page must save them or ask, and a failed save keeps them (#549).
import type { Page } from '@playwright/test'
import { type Api, expect, hold, openArea, t, test } from './fixtures.ts'

const question = (page: Page) => page.getByRole('alertdialog', { name: t('leave.title') })
const answer = (page: Page, key: 'save' | 'discard' | 'stay') =>
  question(page).getByRole('button', { name: t(`leave.${key}`), exact: true })
const sideLink = (page: Page, key: string) => page.getByRole('complementary').getByRole('link', { name: t(key), exact: true })

/** What a test needs of one of the two pages. */
type Place = {
  path: string // of the save, below /api
  typed: string
  before: string
  field: (page: Page) => ReturnType<Page['getByRole']>
  stored: () => Promise<string>
  /** Another page of the app through a link, and its address. */
  leave: (page: Page) => Promise<void>
  left: string
  back: string
}

type Glossary = { source_id: number; source_name: string; name: string }[]
const row = (page: Page, name: string) => page.getByRole('row').filter({ hasText: name })

async function glossary(page: Page, api: Api): Promise<Place> {
  const source = await api.newProject('Glossar')
  for (const name of ['Jonas', 'Mara']) await api.call('POST', `/projects/${source}/bible`, { type: 'character', name, description: 'Figur' })
  const { slug } = await api.call<{ slug: string }>('POST', `/projects/${source}/translations`)
  const base = `/projects/${slug}`
  const entries = await api.call<Glossary>('POST', `${base}/translation/glossary`)
  const mara = entries.find((e) => e.source_name === 'Mara')!
  for (const e of entries) await api.call('PATCH', `${base}/translation/glossary/${e.source_id}`, { name: `${e.source_name} old`, keep: false })
  await page.goto(`${base}/chapters`)
  await page.getByRole('link', { name: t('tabs.translation'), exact: true }).first().click()
  await expect(page).toHaveURL(`${base}/translation`)
  return {
    path: `${base}/translation/glossary/${mara.source_id}`,
    typed: 'Greycloak',
    before: 'Mara old',
    field: (p) => row(p, 'Mara').getByRole('textbox', { name: t('translation.english') }),
    stored: async () =>
      (await api.call<{ glossary: Glossary }>('GET', `${base}/translation`)).glossary.find((e) => e.source_id === mara.source_id)!.name,
    leave: (p) => openArea(p, 'publish'),
    left: base,
    back: `${base}/chapters`,
  }
}

let uploads = 0

type Item = { id: number; title: string; weight: number }

async function library(page: Page, api: Api): Promise<Place> {
  const title = `gewicht-${Date.now().toString(36)}-${++uploads}`
  await page.goto('/costs')
  await sideLink(page, 'nav.library').click()
  await expect(page).toHaveURL('/library')
  await page.locator('input[type=file]').setInputFiles({ name: `${title}.txt`, mimeType: 'text/plain', buffer: Buffer.from(`${title}. ${'Mara wartet am Leuchtturm auf Jonas. '.repeat(40)}`) })
  const item = page.getByRole('listitem').filter({ hasText: title })
  await expect(item).toBeVisible()
  const items = () => api.call<Item[]>('GET', '/library')
  const { id, weight } = (await items()).find((i) => i.title === title)!
  return {
    path: `/library/${id}`,
    typed: '2.5',
    before: String(weight),
    field: () => item.getByRole('spinbutton', { name: t('library.weight') }),
    stored: async () => String((await items()).find((i) => i.id === id)!.weight),
    leave: (p) => sideLink(p, 'nav.learning').click(),
    left: '/learning',
    back: '/costs',
  }
}

/** Answers every save of the field with an error until the returned function is called. */
async function refuse(page: Page, path: string) {
  const pattern = `**/api${path}`
  await page.route(pattern, (route) =>
    route.request().method() === 'PATCH'
      ? route.fulfill({ status: 502, json: { detail: { code: 'llm.empty', params: {} } } })
      : route.fallback(),
  )
  return () => page.unroute(pattern)
}

for (const [name, open] of Object.entries({ glossary, library })) {
  for (const way of ['back', 'another page'] as const) {
    const go = (page: Page, place: Place) => (way === 'back' ? page.goBack().then(() => {}) : place.leave(page))
    const arrived = (page: Page, place: Place) =>
      way === 'back' ? expect(page).toHaveURL(place.back) : expect(page).not.toHaveURL(/\/(translation|library)$/)

    test(`${name}, ${way}: the input is saved before the page is left`, async ({ page, api }) => {
      const place = await open(page, api)
      await place.field(page).fill(place.typed)
      const held = await hold(page, 'PATCH', place.path)
      await go(page, place)
      await held.arrived
      await expect(question(page)).toBeVisible()
      await held.release()
      await arrived(page, place)
      expect(await place.stored()).toBe(place.typed)
    })

    test(`${name}, ${way}: a failed save keeps the author and the input`, async ({ page, api }) => {
      const place = await open(page, api)
      await place.field(page).fill(place.typed)
      const allow = await refuse(page, place.path)
      await go(page, place)
      await answer(page, 'save').click()
      await expect(question(page).getByRole('alert')).toHaveText(t('errors.llm.empty'))
      await answer(page, 'stay').click()
      await expect(question(page)).toBeHidden()
      await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
      await expect(place.field(page)).toHaveValue(place.typed)
      await allow()
      await go(page, place)
      await arrived(page, place)
      expect(await place.stored()).toBe(place.typed)
    })
  }

  test(`${name}: the browser asks on reload`, async ({ page, api }) => {
    const place = await open(page, api)
    const asked: string[] = []
    page.removeAllListeners('dialog')
    page.on('dialog', (dialog) => {
      asked.push(dialog.type())
      void dialog.dismiss()
    })
    await page.route(`**/api${place.path}`, (route) => (route.request().method() === 'PATCH' ? route.abort() : route.fallback()))
    await place.field(page).fill(place.typed)
    await page.evaluate('setTimeout(() => window.location.reload())')
    await expect.poll(() => asked).toEqual(['beforeunload'])
    await expect(place.field(page)).toHaveValue(place.typed)
  })

  test(`${name}: "discard" after a failed save leaves without the input`, async ({ page, api }) => {
    const place = await open(page, api)
    await place.field(page).fill(place.typed)
    await refuse(page, place.path)
    await place.leave(page)
    await expect(answer(page, 'save')).toBeEnabled()
    await answer(page, 'discard').click()
    await arrived(page)
    expect(await place.stored()).toBe(place.before)
  })

  test(`${name}: an emptied field goes back to what is stored`, async ({ page, api }) => {
    const place = await open(page, api)
    await place.field(page).fill('')
    await place.field(page).blur()
    await expect(place.field(page)).toHaveValue(place.before)
    expect(await place.stored()).toBe(place.before)
  })
}

const arrived = (page: Page) => expect(page).not.toHaveURL(/\/(translation|library)$/)

test('confirming right after typing keeps the name', async ({ page, api }) => {
  const place = await glossary(page, api)
  await place.field(page).fill(place.typed)
  const held = await hold(page, 'PATCH', place.path)
  await row(page, 'Mara').getByRole('button', { name: t('common.confirm'), exact: true }).click()
  await held.arrived
  await held.release()
  await expect(row(page, 'Mara').getByText(t('translation.confirmed'), { exact: true })).toBeVisible()
  await expect(place.field(page)).toHaveValue(place.typed)
  expect(await place.stored()).toBe(place.typed)
})

test('keeping the original name drops a name that could not be saved', async ({ page, api }) => {
  const place = await glossary(page, api)
  await place.field(page).fill(place.typed)
  const allow = await refuse(page, place.path)
  await place.field(page).blur()
  await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
  await allow()
  await row(page, 'Mara').getByRole('checkbox').click() // ticked once it is stored
  await expect(place.field(page)).toHaveValue('Mara')
  await expect(place.field(page)).toBeDisabled()
  await place.leave(page)
  await arrived(page)
  expect(await place.stored()).toBe('Mara')
})

test('another change of a text keeps a weight that could not be saved', async ({ page, api }) => {
  const place = await library(page, api)
  await place.field(page).fill(place.typed)
  const held = await hold(page, 'PATCH', place.path)
  await place.field(page).blur()
  await held.arrived
  await held.fail()
  await expect(place.field(page)).toHaveValue(place.typed)
  const item = place.field(page).locator('xpath=ancestor::li')
  await item.getByRole('combobox', { name: t('library.language') }).selectOption('en')
  await expect(place.field(page)).toHaveValue(place.typed)
  await place.leave(page)
  await arrived(page)
  expect(await place.stored()).toBe(place.typed)
})

test('confirming a name that could not be saved confirms the typed one', async ({ page, api }) => {
  const place = await glossary(page, api)
  await place.field(page).fill(place.typed)
  const allow = await refuse(page, place.path)
  await place.field(page).blur()
  await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
  await allow()
  const sent: unknown[] = []
  page.on('request', (r) => r.method() === 'PATCH' && sent.push(r.postDataJSON()))
  await row(page, 'Mara').getByRole('button', { name: t('common.confirm'), exact: true }).click()
  await expect(row(page, 'Mara').getByText(t('translation.confirmed'), { exact: true })).toBeVisible()
  await expect(page.getByText(t('errors.llm.empty'))).toBeHidden()
  expect(sent.at(-1)).toEqual({ name: place.typed, status: 'confirmed' })
  expect(await place.stored()).toBe(place.typed)
})

test('a kept entry confirmed at once keeps the original name', async ({ page, api }) => {
  const place = await glossary(page, api)
  await place.field(page).fill(place.typed)
  const allow = await refuse(page, place.path)
  await place.field(page).blur()
  await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
  await allow()
  const held = await hold(page, 'PATCH', place.path)
  await row(page, 'Mara').getByRole('checkbox').click()
  await held.arrived
  await row(page, 'Mara').getByRole('button', { name: t('common.confirm'), exact: true }).click()
  await held.release()
  await expect(row(page, 'Mara').getByText(t('translation.confirmed'), { exact: true })).toBeVisible()
  await expect(place.field(page)).toHaveValue('Mara')
  expect(await place.stored()).toBe('Mara')
})

test('nothing starts with a name that could not be saved, and its error goes with the save', async ({ page, api }) => {
  const place = await glossary(page, api)
  await place.field(page).fill(place.typed)
  const allow = await refuse(page, place.path)
  const generated: string[] = []
  page.on('request', (r) => r.method() === 'POST' && r.url().endsWith('/translation/glossary') && generated.push(r.url()))
  await page.getByRole('button', { name: t('translation.regenerateGlossary') }).click()
  await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
  await allow()
  await place.field(page).fill('Greymantle')
  await place.field(page).blur()
  await expect(page.getByText(t('errors.llm.empty'))).toBeHidden()
  expect(generated).toEqual([])
  expect(await place.stored()).toBe('Greymantle')
})

test('a weight that is saved late brings back nothing older', async ({ page, api }) => {
  const place = await library(page, api)
  const item = place.field(page).locator('xpath=ancestor::li')
  await place.field(page).fill(place.typed)
  const held = await hold(page, 'PATCH', place.path)
  await place.field(page).blur()
  await held.arrived
  await api.call('PATCH', place.path, { language: 'en' }) // stored by something else meanwhile
  await held.release()
  await expect(item.getByRole('combobox', { name: t('library.language') })).toHaveValue('en')
  await expect(place.field(page)).toHaveValue(place.typed)
})

test('a deleted text leaves no question about its weight', async ({ page, api }) => {
  const place = await library(page, api)
  const item = place.field(page).locator('xpath=ancestor::li')
  await place.field(page).fill(place.typed)
  await refuse(page, place.path)
  await place.field(page).blur()
  await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
  page.removeAllListeners('dialog')
  page.on('dialog', (dialog) => void dialog.accept())
  await item.getByRole('button', { name: t('common.delete'), exact: true }).click()
  await expect(place.field(page)).toBeHidden()
  await expect(page.getByText(t('errors.llm.empty'))).toBeHidden()
  await place.leave(page)
  await arrived(page)
})
