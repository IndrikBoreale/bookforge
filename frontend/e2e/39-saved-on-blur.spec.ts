// Texts that are saved when their field loses the focus (appendices, content notes): leaving the
// page must save them or ask, and a save that fails keeps the text and says so (#540).
import type { Page } from '@playwright/test'
import { type Api, areas, expect, hold, openArea, openTab, t, test } from './fixtures.ts'

const TYPED = 'Ungespeichert'
const question = (page: Page) => page.getByRole('alertdialog', { name: t('leave.title') })
const answer = (page: Page, key: 'save' | 'discard' | 'stay') =>
  question(page).getByRole('button', { name: t(`leave.${key}`), exact: true })
const textbox = (page: Page, name: string) => page.getByRole('textbox', { name, exact: true })
const entryText = (page: Page, name = 'Mara') => textbox(page, t('appendix.text', { name }))
const include = (page: Page, name: string) => page.getByRole('checkbox', { name: t('appendix.include', { name }), exact: true })

/** The second volume of a series with a Bible entry in an approved chapter, every text switched on. */
async function newVolume(api: Api) {
  const first = await api.newProject('Band eins')
  const slug = `${first}-zwei`
  const series = `/series/reihe-${first}`
  await api.call('POST', '/series', { title: `Reihe ${first}`, slug: `reihe-${first}`, from_project: first })
  await api.call('POST', `${series}/volumes/next`, { title: 'Band zwei', slug })
  const base = `/projects/${slug}`
  for (const name of ['Jonas', 'Mara']) await api.call('POST', `${base}/bible`, { type: 'character', name, description: 'Alt' })
  await api.call('POST', `${base}/chapters`, { title: 'Eins', brief: '' })
  await api.call('PUT', `${base}/chapters/1/content`, { content: 'Mara wartet auf Jonas.' })
  await api.approveChapter(slug, 1)
  await api.call('PUT', `${base}/appendix`, { settings: { characters: true, places: false, glossary: false, previously: true }, previously: 'Alt' })
  await api.call('PUT', `${base}/content-notes`, { export: true, text: 'Alt' })
  return base
}

/** Opens "Book info" from another page of the app, so the browser's "back" stays inside it. */
async function openBookInfo(page: Page, base: string) {
  await page.goto(`${base}/marketing`)
  await openTab(page, 'bookInfo')
  await expect(page).toHaveURL(`${base}/book-info`)
  for (const title of ['contentNotes.title', 'appendix.title']) {
    const toggle = page.getByRole('button', { name: t(title), exact: true })
    if ((await toggle.getAttribute('aria-expanded')) !== 'true') await toggle.click()
  }
}

/** Answers every save of `path` with an error until the returned function is called. */
async function refuse(page: Page, path: string) {
  const pattern = `**/api${path}`
  await page.route(pattern, (route) =>
    route.request().method() === 'PUT'
      ? route.fulfill({ status: 502, json: { detail: { code: 'llm.empty', params: {} } } })
      : route.fallback(),
  )
  return () => page.unroute(pattern)
}

type Entries = { entries: { name: string; text: string; own_text: boolean; include: boolean }[] }
const entry = async (api: Api, base: string, name = 'Mara') =>
  (await api.call<Entries>('GET', `${base}/appendix`)).entries.find((e) => e.name === name)

const TEXTS = {
  'appendix entry': { path: '/appendix', field: (page: Page) => entryText(page) },
  previously: { path: '/appendix', field: (page: Page) => textbox(page, t('appendix.section.previously')) },
  'content notes': { path: '/content-notes', field: (page: Page) => textbox(page, t('contentNotes.pageText')) },
}
const WAYS = {
  back: { go: (page: Page) => page.goBack(), to: '/marketing' },
  'another area': { go: (page: Page) => openArea(page, 'plan'), to: '/script' },
}

for (const [name, { path, field }] of Object.entries(TEXTS)) {
  for (const [way, { go, to }] of Object.entries(WAYS)) {
    test(`${name}, ${way}: the text is saved before the page is left`, async ({ page, api }) => {
      const base = await newVolume(api)
      await openBookInfo(page, base)
      await field(page).fill(TYPED)
      const held = await hold(page, 'PUT', base + path)
      await go(page)
      await held.arrived
      await expect(question(page)).toBeVisible()
      await held.release()
      await expect(page).toHaveURL(base + to)
      expect(JSON.stringify(await api.call('GET', base + path))).toContain(TYPED)
    })

    test(`${name}, ${way}: a failed save keeps the author and the text`, async ({ page, api }) => {
      const base = await newVolume(api)
      await openBookInfo(page, base)
      await field(page).fill(TYPED)
      const allow = await refuse(page, base + path)
      await go(page)
      await answer(page, 'save').click()
      await expect(question(page).getByRole('alert')).toHaveText(t('errors.llm.empty'))
      await answer(page, 'stay').click()
      await expect(question(page)).toBeHidden()
      await expect(page).toHaveURL(`${base}/book-info`)
      await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
      await expect(field(page)).toHaveValue(TYPED)
      await allow()
      await go(page)
      await expect(page).toHaveURL(base + to)
      expect(JSON.stringify(await api.call('GET', base + path))).toContain(TYPED)
    })
  }

  test(`${name}: the browser asks on reload`, async ({ page, api }) => {
    const base = await newVolume(api)
    await openBookInfo(page, base)
    const asked: string[] = []
    page.removeAllListeners('dialog')
    page.on('dialog', (dialog) => {
      asked.push(dialog.type())
      void dialog.dismiss()
    })
    // A save that starts because of the reload does not get through
    await page.route(`**/api${base}${path}`, (route) => (route.request().method() === 'PUT' ? route.abort() : route.fallback()))
    await field(page).fill(TYPED)
    await page.evaluate('setTimeout(() => window.location.reload())')
    await expect.poll(() => asked).toEqual(['beforeunload'])
    await expect(field(page)).toHaveValue(TYPED)
  })

  test(`${name}: "discard" after a failed save leaves without the text`, async ({ page, api }) => {
    const base = await newVolume(api)
    await openBookInfo(page, base)
    await field(page).fill(TYPED)
    await refuse(page, base + path)
    await openArea(page, 'plan')
    await expect(answer(page, 'save')).toBeEnabled()
    await answer(page, 'discard').click()
    await expect(page).toHaveURL(`${base}/script`)
    expect(JSON.stringify(await api.call('GET', base + path))).not.toContain(TYPED)
  })
}

test('a text whose save failed is stored by the next change on the card', async ({ page, api }) => {
  const base = await newVolume(api)
  await openBookInfo(page, base)
  await entryText(page).fill(TYPED)
  const held = await hold(page, 'PUT', `${base}/appendix`)
  await entryText(page).blur()
  await held.arrived
  await held.fail()
  await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
  await expect(entryText(page)).toHaveValue(TYPED)

  await include(page, 'Jonas').click()
  await expect(include(page, 'Jonas')).not.toBeChecked()
  await expect(page.getByText(t('errors.llm.empty'))).toBeHidden()
  expect(await entry(api, base)).toMatchObject({ text: TYPED, include: true })
  expect(await entry(api, base, 'Jonas')).toMatchObject({ own_text: false, include: false })
})

test('leaving out an entry right after typing keeps its text', async ({ page, api }) => {
  const base = await newVolume(api)
  await openBookInfo(page, base)
  await entryText(page).fill(TYPED)
  const held = await hold(page, 'PUT', `${base}/appendix`)
  await include(page, 'Mara').click() // the field loses the focus first: two saves
  await held.arrived
  await held.release()
  await expect(include(page, 'Mara')).not.toBeChecked()
  await expect(entryText(page)).toHaveValue(TYPED)
  expect(await entry(api, base)).toMatchObject({ text: TYPED, include: false })
})

test('a text typed while another one is being saved stays', async ({ page, api }) => {
  const base = await newVolume(api)
  await openBookInfo(page, base)
  await entryText(page).fill('Eins')
  const held = await hold(page, 'PUT', `${base}/appendix`)
  await entryText(page, 'Jonas').fill('Zwei')
  await held.arrived
  await held.release()
  await expect.poll(async () => (await entry(api, base))?.text).toBe('Eins')
  await expect(entryText(page, 'Jonas')).toHaveValue('Zwei')
  await openArea(page, 'plan')
  await expect(page).toHaveURL(`${base}/script`)
  expect(await entry(api, base, 'Jonas')).toMatchObject({ text: 'Zwei' })
})

test('"use Bible text" drops the own text, also one typed just before', async ({ page, api }) => {
  const base = await newVolume(api)
  await openBookInfo(page, base)
  await entryText(page).fill('Eigener Text')
  await entryText(page).blur()
  await expect(reset(page)).toBeVisible()
  await entryText(page).fill(TYPED)
  await reset(page).click()
  await expect(reset(page)).toBeHidden()
  await expect(entryText(page)).toHaveValue('Alt')
  expect(await entry(api, base)).toMatchObject({ text: 'Alt', own_text: false })
})

test('Claude replaces no text that is not saved, and takes no input while writing', async ({ page, api }) => {
  const base = await newVolume(api)
  await openBookInfo(page, base)
  const generate = page.getByRole('button', { name: t('appendix.generate'), exact: true })
  await entryText(page).fill(TYPED)
  const failing = await hold(page, 'PUT', `${base}/appendix`)
  await entryText(page).blur()
  await failing.arrived
  await failing.fail()

  // The text cannot be saved: Claude is not asked
  let asked = 0
  page.on('request', (r) => void (r.url().endsWith('/appendix/generate') && asked++))
  const again = await hold(page, 'PUT', `${base}/appendix`)
  await generate.click()
  await again.arrived
  await again.fail()
  await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
  await expect(entryText(page)).toHaveValue(TYPED)
  expect(asked).toBe(0)

  const writing = await hold(page, 'POST', `${base}/appendix/generate`)
  await generate.click()
  await writing.arrived
  expect(await entry(api, base)).toMatchObject({ text: TYPED })
  await expect(page.locator('.appendix-texts')).toHaveAttribute('inert')
  await writing.release()
  await expect(page.locator('.appendix-texts')).not.toHaveAttribute('inert')
})

/** Makes every save of `path` take a while, so that several wait for each other; collects them. */
async function slow(page: Page, path: string) {
  const sent: string[] = []
  await page.route(`**/api${path}`, async (route) => {
    if (route.request().method() !== 'PUT') return route.fallback()
    sent.push(route.request().postData() ?? '')
    await new Promise((resolve) => setTimeout(resolve, 500))
    await route.continue()
  })
  return sent
}
const reset = (page: Page) => page.getByRole('button', { name: t('appendix.reset'), exact: true })
/** Nothing is on its way any more: the tick boxes are locked while a save runs. */
const settled = (page: Page) =>
  expect(async () => {
    const places = page.getByRole('checkbox', { name: t('appendix.section.places'), exact: true })
    for (let i = 0; i < 5; i++) {
      await expect(places).toBeEnabled({ timeout: 100 })
      await page.waitForTimeout(50)
    }
  }).toPass()

test('several quick changes: an entry that was left out stays out', async ({ page, api }) => {
  const base = await newVolume(api)
  await openBookInfo(page, base)
  const sent = await slow(page, `${base}/appendix`)
  await entryText(page).fill(TYPED)
  await include(page, 'Mara').click()
  await include(page, 'Jonas').click()
  await expect.poll(() => sent.length).toBe(3)
  await settled(page)
  expect(await entry(api, base)).toMatchObject({ text: TYPED, include: false })
  expect(await entry(api, base, 'Jonas')).toMatchObject({ own_text: false, include: false })
})

test('a text typed right after leaving out its entry does not include it again', async ({ page, api }) => {
  const base = await newVolume(api)
  await openBookInfo(page, base)
  const sent = await slow(page, `${base}/appendix`)
  await include(page, 'Mara').click()
  await entryText(page).fill(TYPED)
  await entryText(page).blur()
  await expect.poll(() => sent.length).toBe(2)
  await settled(page)
  expect(await entry(api, base)).toMatchObject({ text: TYPED, include: false })
})

test('"use Bible text" is not undone by the next save', async ({ page, api }) => {
  const base = await newVolume(api)
  await openBookInfo(page, base)
  await entryText(page).fill('Eigener Text')
  await entryText(page).blur()
  await expect(reset(page)).toBeVisible()
  await settled(page)
  const sent = await slow(page, `${base}/appendix`)
  await entryText(page).fill(TYPED)
  await reset(page).click()
  await entryText(page, 'Jonas').fill('Zwei')
  await entryText(page, 'Jonas').blur()
  await expect.poll(() => sent.length).toBe(3)
  await settled(page)
  expect(await entry(api, base)).toMatchObject({ text: 'Alt', own_text: false })
  expect(await entry(api, base, 'Jonas')).toMatchObject({ text: 'Zwei' })
})

test('"discard" keeps a waiting save from being sent', async ({ page, api }) => {
  const base = await newVolume(api)
  await openBookInfo(page, base)
  await entryText(page).fill('Eins')
  const held = await hold(page, 'PUT', `${base}/appendix`)
  await entryText(page, 'Jonas').fill(TYPED)
  await held.arrived
  await openArea(page, 'plan')
  await answer(page, 'discard').click()
  await expect(page).toHaveURL(`${base}/script`)
  let more = 0
  page.on('request', (r) => void (r.method() === 'PUT' && more++))
  await held.release()
  await page.waitForTimeout(500)
  expect(more).toBe(0)
  expect(await entry(api, base, 'Jonas')).toMatchObject({ own_text: false })
})

test('a space at the end makes no own text, whatever is saved next', async ({ page, api }) => {
  const base = await newVolume(api)
  await openBookInfo(page, base)
  await entryText(page, 'Jonas').fill('Alt ')
  await entryText(page).fill(TYPED)
  await entryText(page).blur()
  await expect.poll(async () => (await entry(api, base))?.text).toBe(TYPED)
  await include(page, 'Jonas').click()
  await expect(include(page, 'Jonas')).not.toBeChecked()
  await settled(page)
  expect(await entry(api, base, 'Jonas')).toMatchObject({ own_text: false, include: false })
})

test('a text the backend refuses holds back no other change', async ({ page, api }) => {
  const base = await newVolume(api)
  await openBookInfo(page, base)
  const previously = TEXTS.previously.field(page)
  await previously.fill('x'.repeat(20_001))
  await previously.blur()
  const refused = page.getByText(t('errors.validation'))
  await expect(refused).toBeVisible()
  await entryText(page).fill(TYPED)
  await entryText(page).blur()
  await settled(page)
  await include(page, 'Jonas').click()
  await expect(include(page, 'Jonas')).not.toBeChecked()
  await settled(page)
  await expect(refused).toBeVisible()
  await expect(previously).toHaveValue('x'.repeat(20_001))
  expect(await entry(api, base)).toMatchObject({ text: TYPED })
})

test('the fields are locked from the click on "write with Claude"', async ({ page, api }) => {
  const base = await newVolume(api)
  await openBookInfo(page, base)
  const allow = await refuse(page, `${base}/appendix`)
  await entryText(page).fill(TYPED)
  await entryText(page).blur()
  await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
  await settled(page)
  await allow()
  const held = await hold(page, 'PUT', `${base}/appendix`)
  await page.getByRole('button', { name: t('appendix.generate'), exact: true }).click()
  await held.arrived
  await expect(page.locator('.appendix-texts')).toHaveAttribute('inert')
  await held.release()
  await expect(page.locator('.appendix-texts')).not.toHaveAttribute('inert')
})

test('the old text, put back while the new one is being saved, is stored', async ({ page, api }) => {
  const base = await newVolume(api)
  await openBookInfo(page, base)
  await entryText(page).fill(TYPED)
  const held = await hold(page, 'PUT', `${base}/appendix`)
  await entryText(page).blur()
  await held.arrived
  await entryText(page).fill('Alt')
  await openArea(page, 'plan')
  await expect(question(page)).toBeVisible()
  await held.release()
  await expect(page).toHaveURL(`${base}/script`)
  expect(await entry(api, base)).toMatchObject({ text: 'Alt' })
})

for (const order of ['leave out, then reset', 'reset, then leave out']) {
  test(`two changes of an entry both hold when the page is left at once: ${order}`, async ({ page, api }) => {
    const base = await newVolume(api)
    await openBookInfo(page, base)
    await entryText(page).fill('Eigener Text')
    await entryText(page).blur()
    await expect(reset(page)).toBeVisible()
    await settled(page)
    const sent = await slow(page, `${base}/appendix`)
    const steps = [() => include(page, 'Mara').click(), () => reset(page).click()]
    for (const step of order.startsWith('reset') ? steps.reverse() : steps) await step()
    await openArea(page, 'plan')
    await expect(page).toHaveURL(`${base}/script`)
    await expect.poll(() => sent.length).toBe(2)
    await expect.poll(() => entry(api, base)).toMatchObject({ own_text: false, include: false })
  })
}

test('a change that failed is still reported after a waiting save went well', async ({ page, api }) => {
  const base = await newVolume(api)
  await openBookInfo(page, base)
  const held = await hold(page, 'PUT', `${base}/appendix`)
  await include(page, 'Mara').click()
  await held.arrived
  await entryText(page, 'Jonas').fill('Zwei')
  await entryText(page, 'Jonas').blur()
  await held.fail()
  await expect.poll(async () => (await entry(api, base, 'Jonas'))?.text).toBe('Zwei')
  await settled(page)
  await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
  await expect(include(page, 'Mara')).toBeChecked()
})

test('a text put back while its save fails does not hide what Claude writes', async ({ page, api }) => {
  const base = await newVolume(api)
  await openBookInfo(page, base)
  await entryText(page).fill(TYPED)
  const held = await hold(page, 'PUT', `${base}/appendix`)
  await entryText(page).blur()
  await held.arrived
  await entryText(page).fill('Alt')
  await entryText(page).blur()
  await held.fail()
  await settled(page)
  await page.route(`**/api${base}/appendix/generate`, async (route) => {
    const appendix = await api.call<Entries>('GET', `${base}/appendix`)
    const entries = appendix.entries.map((e) => ({ ...e, text: 'Von Claude', own_text: true }))
    await route.fulfill({ json: { ...appendix, entries } })
  })
  await page.getByRole('button', { name: t('appendix.generate'), exact: true }).click()
  await expect(entryText(page, 'Jonas')).toHaveValue('Von Claude')
  await expect(entryText(page)).toHaveValue('Von Claude')
})

test('a tick that waits while the page is left does not bring back a dropped text', async ({ page, api }) => {
  const base = await newVolume(api)
  await openBookInfo(page, base)
  await entryText(page).fill('Eigener Text')
  await entryText(page).blur()
  await expect(reset(page)).toBeVisible()
  await settled(page)
  const sent = await slow(page, `${base}/appendix`)
  await entryText(page).fill(TYPED)
  await reset(page).click()
  await include(page, 'Jonas').click()
  await openArea(page, 'plan')
  await expect(page).toHaveURL(`${base}/script`)
  await expect.poll(async () => (await entry(api, base, 'Jonas'))?.include).toBe(false)
  await page.waitForTimeout(1000) // a fourth request would follow at once
  expect(sent).toHaveLength(3)
  expect(await entry(api, base)).toMatchObject({ text: 'Alt', own_text: false })
})

test('a text typed while the next book loads is still saved to its own book', async ({ page, api }) => {
  const other = `/projects/${await api.newProject('Anderes Buch')}`
  const base = await newVolume(api)
  const historyIndex = () => page.evaluate<number>('window.history.state.idx')
  await page.goto(`${other}/book-info`)
  await expect(page.locator('header.hero')).toBeVisible()
  const start = await historyIndex()
  await page.locator(`.side-recent a[href="${base}"]`).click()
  // The header still shows the other book until this one is loaded
  await expect(areas(page).locator(`a[href="${base}/settings"]`)).toBeVisible()
  await openArea(page, 'publish')
  await openTab(page, 'bookInfo')
  await page.getByRole('button', { name: t('appendix.title'), exact: true }).click()

  const saves = await hold(page, 'PUT', `${base}/appendix`)
  await include(page, 'Jonas').click()
  await saves.arrived
  // Straight back to the other book: until it is loaded, the page still shows this one
  const load = await hold(page, 'GET', other)
  await page.evaluate(`window.history.go(${start - (await historyIndex())})`)
  await load.arrived
  await entryText(page).fill(TYPED)
  await entryText(page).blur()
  await load.release()
  await expect(entryText(page)).toHaveCount(0)
  await saves.release()
  await expect.poll(() => entry(api, base)).toMatchObject({ text: TYPED })
  expect(await entry(api, base, 'Jonas')).toMatchObject({ include: false })
})
