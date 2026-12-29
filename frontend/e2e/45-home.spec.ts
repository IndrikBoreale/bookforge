// Home page (M33): the last book with its next step, the others as covers, and the "New" menu whose
// forms never lose input. Its notes about a fault: 41-app-settings.spec.ts.
import type { Page } from '@playwright/test'
import { type Api, DEMO, expect, hold, openNew, t, test, tPattern, unfold } from './fixtures.ts'

type Project = { slug: string; title: string; updated_at: string; genre: string | null }

const main = (page: Page) => page.getByRole('main')
const last = (page: Page) => main(page).getByRole('region', { name: t('ui.lastProject') })
const shelf = (page: Page) => main(page).getByRole('region', { name: t('home.others') })
const newButton = (page: Page) => main(page).getByRole('button', { name: t('home.new.button'), exact: true })
const titleField = (page: Page) => page.getByRole('textbox', { name: t('projects.title'), exact: true })
const seriesField = (page: Page) => page.getByRole('textbox', { name: t('series.title'), exact: true })
const close = (page: Page, labelKey: string) => page.getByRole('button', { name: t('home.new.close', { name: t(labelKey) }), exact: true })
const question = (page: Page) => page.getByRole('alertdialog', { name: t('leave.title') })

/** The page with these books instead of those of the worker's demo. */
async function withBooks(page: Page, books: Project[]) {
  await page.route('**/api/projects', (route) => (route.request().method() === 'GET' ? route.fulfill({ json: books }) : route.fallback()))
}
async function withHealth(page: Page, api: Api, changes: object) {
  const health = await api.call<object>('GET', '/health')
  await page.route('**/api/health', (route) => route.fulfill({ json: { ...health, ...changes } }))
}
/** The filled buttons and links that can be seen. */
const filled = async (page: Page) => {
  await page.mouse.move(0, 0)
  return page.evaluate<string[]>(`(() => {
    const main = document.querySelector('main')
    main.getAnimations({ subtree: true }).forEach((a) => a.finish())
    const probe = main.appendChild(document.createElement('button'))
    const color = getComputedStyle(probe).backgroundColor
    probe.remove()
    return [...main.querySelectorAll('button, a.button')]
      .filter((b) => b.offsetParent && getComputedStyle(b).backgroundColor === color)
      .map((b) => b.innerText.trim())
  })()`)
}

test('without a book the form for the first one is open, and its input survives everything but closing it', async ({ page }) => {
  await withBooks(page, [])
  await page.goto('/')
  await expect(titleField(page)).toBeVisible()
  await expect(last(page)).toHaveCount(0)
  expect(await filled(page)).toEqual([t('projects.create')])
  await titleField(page).fill('Mein Buch')
  await openNew(page, 'home.new.series')
  await expect(seriesField(page)).toBeFocused()
  await expect(titleField(page)).toHaveValue('Mein Buch')
  await close(page, 'home.new.series').click()
  await close(page, 'home.new.book').click()
  await expect(page.getByText(t('ui.noProjects'), { exact: true })).toBeVisible()
  expect(await filled(page)).toEqual([t('home.new.button')])
})

test('one book: it is large with its next step, and nothing pretends that there are others', async ({ page, api }) => {
  const slug = await api.newProject('Allein')
  await withBooks(page, [await api.call<Project>('GET', `/projects/${slug}`)])
  await page.goto('/')
  const { step } = await api.call<{ step: { code: string } }>('GET', `/projects/${slug}/overview`)
  await expect(last(page)).toContainText(t(`overview.step.${step.code}.title`))
  await expect(last(page)).toContainText(t('home.state.noChapters'))
  await expect(shelf(page)).toHaveCount(0)
  expect(await filled(page)).toEqual([t(`overview.step.${step.code}.action`)])
  // As before: one click to the book, one to where the author goes on
  await last(page).getByRole('heading', { name: 'Allein' }).getByRole('link').click()
  await expect(page).toHaveURL(`/projects/${slug}/overview`)
})

test('many books: only the last one asks for its step, a translation says its language', async ({ page, api }) => {
  await api.newProject('Zuletzt')
  const asked = new Set<string>()
  page.on('request', (r) => void (r.url().endsWith('/overview') && asked.add(new URL(r.url()).pathname)))
  await page.goto('/')
  await expect(last(page)).toContainText('Zuletzt')
  const english = await api.call<Project>('GET', `/projects/${DEMO.translation}`)
  await expect(shelf(page).getByRole('link', { name: `${english.title} (EN)` })).toBeVisible()
  const demo = shelf(page).locator(`a[href="/projects/${DEMO.project}"]`)
  await expect(demo).toContainText(tPattern('ui.chaptersApproved'))
  await expect(last(page).locator('.overview-step')).toBeVisible()
  expect(asked.size).toBe(1)
  expect((await demo.locator('.book-cover').boundingBox())!.width).toBeCloseTo(132, 0)
  // The series are reached from here, too
  await main(page).locator(`a[href="/series/${DEMO.series}"]`).click()
  await expect(page).toHaveURL(`/series/${DEMO.series}`)
})

test('the step of a last book that cannot be determined leaves the rest of the page', async ({ page, api }) => {
  const slug = await api.newProject('Ohne Schritt')
  await page.route(`**/api/projects/${slug}/overview`, (route) => route.fulfill({ status: 500, body: 'x' }))
  await page.goto('/')
  await expect(last(page).getByRole('alert')).toHaveText(t('errors.unknown'))
  await expect(last(page).getByRole('link', { name: 'Ohne Schritt' })).toBeVisible()
  await expect(shelf(page).getByRole('link').first()).toBeVisible()
  // As for a book in use by something else: trying again is enough
  await page.unroute(`**/api/projects/${slug}/overview`)
  await last(page).getByRole('button', { name: t('ui.statsRetry') }).click()
  await expect(last(page).locator('.overview-step')).toBeVisible()
  await expect(last(page).getByRole('alert')).toHaveCount(0)
})

test('the "New" menu by keyboard, and leaving with typed input asks', async ({ page, api }) => {
  await page.goto('/')
  await expect(last(page).locator('.overview-step')).toBeVisible()
  await newButton(page).focus()
  await page.keyboard.press('ArrowDown')
  const entry = (key: string) => page.getByRole('menuitem', { name: t(key), exact: true })
  await expect(entry('home.new.book')).toBeFocused()
  await page.keyboard.press('ArrowUp')
  await expect(entry('backup.importHeading')).toBeFocused()
  await page.keyboard.press('Home')
  await page.keyboard.press('Escape')
  await expect(page.getByRole('menu')).toHaveCount(0)
  await expect(newButton(page)).toBeFocused()
  await page.keyboard.press('Enter')
  await page.keyboard.press('ArrowDown')
  await page.keyboard.press('Enter')
  await expect(seriesField(page)).toBeFocused()
  // The form has the one filled button now
  expect(await filled(page)).toEqual([t('series.create')])

  const title = `Reihe ${Date.now().toString(36)}`
  await seriesField(page).fill(title)
  await page.getByRole('link', { name: t('nav.library'), exact: true }).click()
  // Without a genre it cannot be saved, and the question says so
  await question(page).getByRole('button', { name: t('leave.save'), exact: true }).click()
  await expect(question(page).getByRole('alert')).toContainText(t('projects.genre'))
  await question(page).getByRole('button', { name: t('leave.stay'), exact: true }).click()
  await page.getByRole('combobox', { name: t('projects.genre'), exact: true }).selectOption('crime')
  await page.getByRole('link', { name: t('nav.library'), exact: true }).click()
  await question(page).getByRole('button', { name: t('leave.save'), exact: true }).click()
  await expect(page).toHaveURL('/library')
  expect((await api.call<{ title: string }[]>('GET', '/series')).map((s) => s.title)).toContain(title)
})

test('closing a form with input asks, and refusing keeps it', async ({ page }) => {
  page.removeAllListeners('dialog')
  let accept = false
  const asked: string[] = []
  page.on('dialog', (dialog) => {
    asked.push(dialog.message())
    void (accept ? dialog.accept() : dialog.dismiss())
  })
  await page.goto('/')
  await openNew(page, 'home.new.book')
  await close(page, 'home.new.book').click()
  expect(asked).toEqual([])
  await openNew(page, 'home.new.book')
  await titleField(page).fill('Getippt')
  await close(page, 'home.new.book').click()
  await expect(titleField(page)).toHaveValue('Getippt')
  accept = true
  await close(page, 'home.new.book').click()
  await expect(titleField(page)).toHaveCount(0)
  expect(asked).toEqual([t('home.new.confirmClose'), t('home.new.confirmClose')])
})

test('a new series starts with an existing book and opens without a question', async ({ page, api }) => {
  const slug = await api.newProject(`Erster Band ${Date.now().toString(36)}`)
  await page.goto('/')
  await openNew(page, 'home.new.series')
  await seriesField(page).fill(`Saga ${slug}`)
  await page.getByRole('combobox', { name: t('series.fromProject') }).selectOption(slug)
  await page.getByRole('button', { name: t('series.create') }).click()
  await expect(page).toHaveURL(/\/series\/saga-/)
  await expect(page.getByRole('listitem').filter({ hasText: 'Erster Band' })).toBeVisible()
})

test('an imported book appears at once, and the result stays on the page', async ({ page, api, request }) => {
  const slug = await api.newProject('Zum Einspielen')
  const buffer = await (await request.post(`/api/projects/${slug}/backup/export`)).body()
  await page.goto('/')
  await openNew(page, 'backup.importHeading')
  await page.getByLabel(t('backup.chooseFile')).setInputFiles({ name: 'buch.bookforge.zip', mimeType: 'application/zip', buffer })
  await page.getByRole('button', { name: tPattern('backup.importCopy') }).click()
  await expect(page.getByText(t('backup.imported'))).toBeVisible()
  await expect(main(page).locator(`a[href="/projects/${slug}-2"]`)).not.toHaveCount(0)
})

test('the page follows a book that changes elsewhere', async ({ page, api }) => {
  const slug = await api.newProject('Wird fertig')
  await page.goto('/')
  await expect(last(page)).toContainText(t('overview.step.analyze_script.title'))
  await api.call('PATCH', `/projects/${slug}`, { finished: true })
  // Any request that changes something announces it, as the end of a job does
  await openNew(page, 'home.new.series')
  const other = await hold(page, 'POST', '/series')
  await seriesField(page).fill('Anstoß')
  await page.getByRole('combobox', { name: t('projects.genre'), exact: true }).selectOption('crime')
  await page.getByRole('button', { name: t('series.create') }).click()
  await other.arrived
  await other.fail()
  await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
  await expect(last(page)).toContainText(t('overview.step.finished.title'))
  await expect(seriesField(page)).toHaveValue('Anstoß')
})

test('totals and activity start closed at the end and stay as the author left them', async ({ page }) => {
  await page.goto('/')
  await expect(last(page)).toBeVisible()
  const totals = page.locator('.kpi-row')
  await expect(totals).toBeHidden()
  await unfold(page, 'home.totals')
  await expect(totals).toContainText(tPattern('ui.share'))
  await expect(main(page).getByRole('heading', { name: t('activity.heading'), exact: true })).toBeVisible()
  await page.reload()
  await expect(totals).toBeVisible()
})

test('the home page fits into a narrow window, also with a long title', async ({ page, api }) => {
  await api.newProject('Die unwahrscheinlich lange Reise der Leuchtturmwärterin')
  await page.setViewportSize({ width: 400, height: 900 })
  await page.goto('/')
  await expect(last(page).locator('.overview-step')).toBeVisible()
  for (const kind of ['home.new.book', 'home.new.series', 'backup.importHeading'] as const) await openNew(page, kind)
  await unfold(page, 'home.totals')
  await expect(page.locator('.kpi-row')).toContainText(tPattern('ui.share'))
  expect(await page.evaluate('document.documentElement.scrollWidth')).toBeLessThanOrEqual(400)
})

test('only books that cannot be read: nothing claims that there is none', async ({ page, api }) => {
  await withBooks(page, [])
  await withHealth(page, api, { unreadable_projects: ['kaputt'] })
  await page.goto('/')
  await expect(page.getByText(t('home.unreadable', { count: 1, folders: 'kaputt' }))).toBeVisible()
  await expect(titleField(page)).toHaveCount(0)
  await expect(page.getByText(t('ui.noProjects'), { exact: true })).toHaveCount(0)
})

test('two forms with input are both saved on leaving; what was created shows if the author stays', async ({ page, api }) => {
  const id = Date.now().toString(36)
  await page.goto('/')
  await openNew(page, 'home.new.series')
  await seriesField(page).fill(`Halbe Reihe ${id}`)
  await openNew(page, 'home.new.book')
  await titleField(page).fill(`Ganzes Buch ${id}`)
  const genre = (submitKey: string) =>
    page.locator('form').filter({ has: page.getByRole('button', { name: t(submitKey), exact: true }) }).getByRole('combobox', { name: t('projects.genre'), exact: true })
  await genre('projects.create').selectOption('crime')
  await page.getByRole('link', { name: t('nav.library'), exact: true }).click()
  await question(page).getByRole('button', { name: t('leave.save'), exact: true }).click()
  // The series has no genre yet: the author stays, and the book is there
  await expect(question(page).getByRole('alert')).toContainText(t('projects.genre'))
  await question(page).getByRole('button', { name: t('leave.stay'), exact: true }).click()
  await expect(last(page)).toContainText(`Ganzes Buch ${id}`)
  await expect(titleField(page)).toHaveValue('')
  await expect(seriesField(page)).toHaveValue(`Halbe Reihe ${id}`)
  await genre('series.create').selectOption('crime')
  await page.getByRole('link', { name: t('nav.library'), exact: true }).click()
  await question(page).getByRole('button', { name: t('leave.save'), exact: true }).click()
  await expect(page).toHaveURL('/library')
  expect((await api.call<{ title: string }[]>('GET', '/series')).map((x) => x.title)).toContain(`Halbe Reihe ${id}`)
  expect((await api.call<Project[]>('GET', '/projects')).filter((x) => x.title === `Ganzes Buch ${id}`)).toHaveLength(1)
})

test('the last book is the one with the newest change, of a chapter or of its settings', async ({ page, api }) => {
  const written = await api.newProject('Geschrieben')
  const other = await api.newProject('Nur eingestellt')
  await api.call('POST', `/projects/${written}/chapters`, { title: 'Eins' })
  await page.goto('/')
  await expect(last(page)).toContainText('Geschrieben')
  await api.call('PATCH', `/projects/${other}`, { description: 'Neu' })
  await page.reload()
  await expect(last(page)).toContainText('Nur eingestellt')
})

test('a form cannot be closed while its request runs, and closing it leads back to "New"', async ({ page }) => {
  await page.goto('/')
  await openNew(page, 'home.new.series')
  await seriesField(page).fill('Läuft noch')
  await page.getByRole('combobox', { name: t('projects.genre'), exact: true }).selectOption('crime')
  const request = await hold(page, 'POST', '/series')
  await page.getByRole('button', { name: t('series.create') }).click()
  await request.arrived
  await expect(close(page, 'home.new.series')).toBeDisabled()
  await request.fail()
  await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
  await close(page, 'home.new.series').click()
  await expect(seriesField(page)).toHaveCount(0)
  await expect(newButton(page)).toBeFocused()
})

test('books without a genre are named', async ({ page, api }) => {
  const project = await api.call<Project>('GET', `/projects/${DEMO.project}`)
  await withBooks(page, [project, { ...project, slug: DEMO.volume, title: 'Altes Buch', genre: null }])
  await page.goto('/')
  await expect(page.getByText(t('projects.legacyHint', { titles: 'Altes Buch' }))).toBeVisible()
})
