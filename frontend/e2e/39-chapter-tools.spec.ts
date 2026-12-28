// The chapter page of M33: one bar with steps, words and the step's button, the approved scene plan
// behind an entry of the tool rail, and the rarely used tools under "More tools".
import type { Page } from '@playwright/test'
import { type Api, DEMO, expect, t, test } from './fixtures.ts'

const TEXT = 'Mara steht am Turm.'
const url = (slug: string) => `/projects/${slug}/chapters/1`
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const editor = (page: Page) => page.getByRole('textbox', { name: t('chapter.text') })
const bar = (page: Page) => page.getByRole('navigation', { name: t('workspace.steps.label') })
const rail = (page: Page) => page.getByRole('complementary', { name: t('workspace.rail.label') })
const plan = (page: Page) => rail(page).getByRole('button', { name: new RegExp(`^${t('workspace.rail.plan')}`) })
const more = (page: Page) => rail(page).getByRole('button', { name: new RegExp(`^${t('workspace.rail.more')}`) })
const tool = (page: Page, key: string) => rail(page).getByRole('tab', { name: new RegExp(`^${t(key)}`) })
const notes = (page: Page) => page.getByRole('textbox', { name: t('chapters.brief'), exact: true })
const ownAnswer = (page: Page) =>
  page.locator('.clarify-question').first().getByRole('textbox', { name: t('clarify.ownAnswer'), exact: true })
const words = (page: Page, n: number) => bar(page).getByText(new RegExp(`^${n} `))

/** A project with chapter 1: planned, its plan approved, or written. */
async function newChapter(api: Api, title: string, state: 'planned' | 'approved' | 'written' = 'written', text = TEXT) {
  const slug = await api.newProject(title)
  await api.prepareScript(slug)
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Kapitel 1', brief: 'Notizen' })
  await api.call('PATCH', url(slug), { beats: '1. **Der Turm**\n   Mara sieht das Schiff.' })
  if (state !== 'planned') await api.call('POST', `${url(slug)}/plan/approve`)
  if (state === 'written') await api.call('PUT', `${url(slug)}/content`, { content: text })
  return slug
}

/** The author comes back to this tab, which then loads what changed elsewhere. */
const comeBack = (page: Page) => page.evaluate(`document.dispatchEvent(new Event('visibilitychange')); window.dispatchEvent(new Event('focus'))`)
const scrolled = (page: Page) => page.evaluate<number>('Math.round(scrollY)')
const planHeading = (page: Page) => page.getByRole('button', { name: new RegExp(`^${t('workspace.plan.title', { number: 1 })}`) })
/** The folded card says that something typed in it is not saved. */
const planMark = (page: Page) => page.locator('.chapter-plan .collapsible-head').getByText(t('workspace.rail.unsaved'))
/** The author has folded the plan card of a chapter that is still planned: remembered for all chapters. */
async function foldPlanCard(page: Page, slug: string) {
  await page.goto(url(slug))
  await planHeading(page).click()
  await expect(planHeading(page)).toHaveAttribute('aria-expanded', 'false')
}

const propose = (api: Api, slug: string, name: string) =>
  api.call('POST', `/projects/${slug}/bible`, { type: 'place', name, description: name, status: 'proposed', first_chapter: 1 })

test('the bar shows the way back, the words and the button of every step', async ({ page, api }) => {
  const slug = await newChapter(api, 'Eine Leiste', 'planned')
  await page.goto(url(slug))
  const steps = [
    { action: 'chapter.approvePlan', then: () => api.call('POST', `${url(slug)}/plan/approve`), words: 0 },
    { action: 'chapter.write', then: () => api.call('PUT', `${url(slug)}/content`, { content: TEXT }), words: 0 },
    { action: 'workspace.steps.runCheck', then: () => api.call('POST', `${url(slug)}/check`), words: 4 },
    { action: 'chapter.approve', then: () => api.call('POST', `${url(slug)}/approve`), words: 4 },
  ]
  for (const step of steps) {
    await expect(bar(page).getByRole('button')).toHaveText([t(step.action)])
    await expect(words(page, step.words)).toBeVisible()
    await step.then()
    await page.reload()
  }
  await expect(bar(page).getByText(t('workspace.steps.done'))).toBeVisible()
  await expect(bar(page).getByRole('button')).toHaveCount(0)
  await bar(page).getByRole('link', { name: t('chapter.back') }).click()
  await expect(page).toHaveURL(`/projects/${slug}/chapters`)
})

test('the bar counts the words while the author types', async ({ page, api }) => {
  const slug = await newChapter(api, 'Wörter zählen')
  await page.goto(url(slug))
  await expect(words(page, 4)).toBeVisible()
  await editor(page).press('Control+End')
  await editor(page).pressSequentially(' Noch zwei')
  await expect(words(page, 6)).toBeVisible()
})

test('the scene plan leaves the page once it is approved and opens from the rail, beside a tool', async ({ page, api }) => {
  const slug = await newChapter(api, 'Plan in der Leiste', 'planned')
  await page.goto(url(slug))
  await expect(notes(page)).toBeVisible()
  await expect(plan(page)).toHaveCount(0)
  await button(page, t('chapter.approvePlan')).click()
  await expect(plan(page)).toHaveAttribute('aria-expanded', 'false')
  await expect(notes(page)).toBeHidden()

  await api.call('PUT', `${url(slug)}/content`, { content: TEXT })
  await page.goto(`${url(slug)}?panel=check`)
  await plan(page).click()
  await expect(plan(page)).toHaveAttribute('aria-expanded', 'true')
  await expect(notes(page)).toHaveValue('Notizen')
  // It opens in its old place above the text, and the tool stays open
  expect((await notes(page).boundingBox())!.y).toBeLessThan((await editor(page).boundingBox())!.y)
  await expect(tool(page, 'check.heading')).toHaveAttribute('aria-selected', 'true')

  // The author left it open: it is still there the next time, until it is closed
  await page.goto(url(slug))
  await expect(notes(page)).toBeVisible()
  await button(page, t('workspace.plan.title', { number: 1 })).click()
  await expect(notes(page)).toBeHidden()
  await expect(plan(page)).toBeFocused()
  await page.reload()
  await expect(editor(page)).toBeVisible()
  await expect(notes(page)).toBeHidden()
})

test('a link and the palette open the scene plan, and another tool does not close it', async ({ page, api }) => {
  const slug = await newChapter(api, 'Plan per Link')
  await page.goto(`${url(slug)}?panel=plan`)
  await expect(notes(page)).toBeVisible()
  await tool(page, 'check.heading').click()
  await expect(page).toHaveURL(/panel=check/)
  await expect(notes(page)).toBeVisible()
  await plan(page).click()
  await expect(notes(page)).toBeHidden()

  // Also from the end of a long page: the plan comes into sight
  await page.setViewportSize({ width: 1000, height: 500 })
  await button(page, t('chapter.delete')).scrollIntoViewIfNeeded()
  await page.keyboard.press('Control+k')
  const palette = page.getByRole('dialog', { name: t('palette.open') })
  const input = palette.getByRole('combobox')
  await input.fill(t('workspace.plan.action'))
  await expect(palette.getByRole('option').first()).toContainText(t('workspace.plan.action'))
  await input.press('Enter')
  await expect(page).toHaveURL(/panel=plan/)
  await expect(button(page, t('workspace.plan.title', { number: 1 }))).toBeInViewport()
  // Closed again, the address no longer asks for it
  await plan(page).click()
  await expect(page).toHaveURL(url(slug))
})

test('an answer typed in the plan keeps it open on approval, survives closing it and is asked about', async ({ page, api }) => {
  const slug = await newChapter(api, 'Antwort im Plan', 'planned')
  await api.call('POST', `${url(slug)}/questions`)
  await page.goto(url(slug))
  await ownAnswer(page).fill('Meine Antwort')
  await button(page, t('chapter.approvePlan')).click()
  await expect(plan(page)).toHaveAttribute('aria-expanded', 'true')
  await expect(ownAnswer(page)).toHaveValue('Meine Antwort')

  // Closed by the author: the entry says that there is input, and nothing is lost
  await plan(page).click()
  await expect(ownAnswer(page)).toBeHidden()
  await expect(plan(page)).toHaveAccessibleName(new RegExp(t('workspace.rail.unsaved')))
  await tool(page, 'autopilot.heading').or(more(page)).first().click()
  await page.locator(`.tabs a[href="/projects/${slug}/script"]`).click()
  const question = page.getByRole('alertdialog')
  await expect(question).toBeVisible()
  await question.getByRole('button', { name: t('leave.stay') }).click()
  await plan(page).click()
  await expect(ownAnswer(page)).toHaveValue('Meine Antwort')
})

for (const { field, typed } of [
  { field: 'title', typed: (page: Page) => page.getByRole('textbox', { name: new RegExp(t('chapters.title')) }) },
  { field: 'notes', typed: notes },
]) {
  test(`${field} typed while the chapter is accepted elsewhere stays in sight, and the closed plan marks it`, async ({ page, api }) => {
    const slug = await newChapter(api, `Anderswo abgenommen ${field}`, 'planned')
    await page.goto(url(slug))
    await typed(page).fill('Nur hier getippt')
    await api.call('POST', `${url(slug)}/plan/approve`)
    await api.call('PUT', `${url(slug)}/content`, { content: TEXT })
    await api.approveChapter(slug, 1)
    await comeBack(page)
    await expect(bar(page).getByText(t('workspace.steps.done'))).toBeVisible()
    await expect(plan(page)).toHaveAttribute('aria-expanded', 'true')
    await expect(typed(page)).toBeVisible()
    await expect(typed(page)).toHaveValue('Nur hier getippt')

    // Closed by the author: the entry says so until the input is saved or discarded
    await plan(page).click()
    await expect(typed(page)).toBeHidden()
    await expect(plan(page)).toHaveAccessibleName(new RegExp(t('workspace.rail.unsaved')))
    await plan(page).click()
    await expect(typed(page)).toHaveValue('Nur hier getippt')
  })
}

test('reopening a chapter asks before it drops notes that can no longer be saved', async ({ page, api }) => {
  const slug = await newChapter(api, 'Öffnen mit Eingabe', 'planned')
  await page.goto(url(slug))
  await notes(page).fill('Nur hier getippt')
  await api.call('POST', `${url(slug)}/plan/approve`)
  await api.call('PUT', `${url(slug)}/content`, { content: TEXT })
  await api.approveChapter(slug, 1)
  await comeBack(page)
  const reopen = button(page, t('chapter.reopen'))
  await expect(reopen).toBeVisible()
  // The text written there is shown, although the notes typed here are kept
  await expect(editor(page)).toHaveValue(TEXT)

  let accept = false
  const questions: string[] = []
  page.removeAllListeners('dialog')
  page.on('dialog', (dialog) => {
    questions.push(dialog.message())
    void (accept ? dialog.accept() : dialog.dismiss())
  })
  await reopen.click()
  await expect.poll(() => questions).toEqual([t('leave.replacesPlan')])
  await expect(reopen).toBeEnabled()
  await expect(notes(page)).toHaveValue('Nur hier getippt')
  expect((await api.call<{ status: string }>('GET', url(slug))).status).toBe('approved')

  accept = true
  await reopen.click()
  await expect(reopen).toHaveCount(0)
  await expect(notes(page)).toHaveValue('Notizen')
  await expect(editor(page)).toHaveValue(TEXT)
  expect(questions).toHaveLength(2)

  // Nothing unsaved in the plan: no question
  await api.approveChapter(slug, 1)
  await page.reload()
  await reopen.click()
  await expect(reopen).toHaveCount(0)
  expect(questions).toHaveLength(2)
})

test('notes saved with the approval of the plan do not keep it open', async ({ page, api }) => {
  const slug = await newChapter(api, 'Mit Freigabe gespeichert', 'planned')
  await page.goto(url(slug))
  await notes(page).fill('Neue Notizen')
  await button(page, t('chapter.approvePlan')).click()
  await expect(plan(page)).toHaveAttribute('aria-expanded', 'false')
  await expect(plan(page)).toHaveAccessibleName(t('workspace.rail.plan'))
  await expect(notes(page)).toBeHidden()
  await plan(page).click()
  await expect(notes(page)).toHaveValue('Neue Notizen')
})

for (const { how, id, open } of [
  { how: 'opening Check', id: 'check.heading', open: (page: Page) => tool(page, 'check.heading').click() },
  { how: 'opening Revise', id: 'chapter.revise', open: (page: Page) => tool(page, 'chapter.revise').click() },
  // Not with the mouse, for which Playwright would scroll up to the bar
  { how: 'the check started in the bar', id: 'check.heading', open: (page: Page) => bar(page).getByRole('button').dispatchEvent('click') },
]) {
  test(`after a link to the plan, ${how} leaves the page where it is`, async ({ page, api }) => {
    const slug = await newChapter(api, `Kein Sprung: ${how}`, 'written', `${TEXT}\n\n`.repeat(80))
    await page.goto(`${url(slug)}?panel=plan`)
    await expect(notes(page)).toBeVisible()
    await button(page, t('chapter.delete')).scrollIntoViewIfNeeded()
    const before = await scrolled(page)
    expect(before).toBeGreaterThan(500)
    await open(page)
    await expect(rail(page).getByRole('tabpanel', { name: t(id) })).toBeVisible()
    await expect(page).toHaveURL(/panel=(check|revise)/)
    expect(await scrolled(page)).toBeGreaterThan(before - 100)
  })
}

test('"Edit plan again" shows the fields and the typed answer, also if the card was folded once', async ({ page, api }) => {
  const slug = await newChapter(api, 'Zugeklappt gemerkt', 'planned')
  await foldPlanCard(page, slug)
  await api.call('POST', `${url(slug)}/questions`)
  await api.call('POST', `${url(slug)}/plan/approve`)
  await page.reload()
  await plan(page).click()
  await ownAnswer(page).fill('Meine Antwort')
  await button(page, t('chapter.reopenPlan')).click()
  await expect(bar(page).getByRole('button')).toHaveText([t('chapter.approvePlan')])
  await expect(notes(page)).toBeEditable()
  await expect(notes(page)).toBeVisible()
  await expect(ownAnswer(page)).toHaveValue('Meine Antwort')

  // Its heading folds and unfolds it as always
  await planHeading(page).click()
  await expect(planHeading(page)).toHaveAttribute('aria-expanded', 'false')
  await expect(notes(page)).toBeHidden()
  await planHeading(page).click()
  await expect(notes(page)).toBeVisible()
  await expect(ownAnswer(page)).toHaveValue('Meine Antwort')
})

test('the folded card of a planned chapter says that input in it is not saved', async ({ page, api }) => {
  const slug = await newChapter(api, 'Zugeklappt mit Eingabe', 'planned')
  await api.call('POST', `${url(slug)}/questions`)
  await page.goto(url(slug))
  await planHeading(page).click()
  await expect(planMark(page)).toBeHidden()
  await planHeading(page).click()
  for (const field of [notes(page), ownAnswer(page)]) {
    const saved = await field.inputValue()
    await field.fill('Nur hier getippt')
    await expect(planMark(page)).toBeHidden()
    await planHeading(page).click()
    await expect(field).toBeHidden()
    await expect(planMark(page)).toBeVisible()
    await planHeading(page).click()
    await expect(field).toHaveValue('Nur hier getippt')
    await field.fill(saved)
  }
  await planHeading(page).click()
  await expect(planMark(page)).toBeHidden()
})

test('a plan card that was never folded folds with one click after "Edit plan again"', async ({ page, api }) => {
  const slug = await newChapter(api, 'Nie zugeklappt', 'approved')
  await page.goto(`${url(slug)}?panel=plan`)
  await button(page, t('chapter.reopenPlan')).click()
  await expect(notes(page)).toBeEditable()
  await planHeading(page).click()
  await expect(notes(page)).toBeHidden()
})

test('questions of Claude still without an answer are counted at the closed plan', async ({ page, api }) => {
  const slug = await newChapter(api, 'Offene Fragen', 'approved')
  const { length } = await api.call<unknown[]>('POST', `${url(slug)}/questions`)
  await page.goto(url(slug))
  await expect(plan(page)).toHaveAccessibleName(`${t('workspace.rail.plan')} (${t('workspace.rail.badge', { count: length })})`)
})

test('a question that fails while the plan is closed opens it again', async ({ page, api }) => {
  const slug = await newChapter(api, 'Fehler im Plan', 'approved')
  await page.goto(`${url(slug)}?panel=plan`)
  await page.route(`**/api${url(slug)}/questions`, async (route) => {
    if (route.request().method() !== 'POST') return route.fallback()
    await expect(notes(page)).toBeHidden()
    await route.fulfill({ status: 502, json: { detail: { code: 'llm.empty', params: {} } } })
  })
  await button(page, t('clarify.ask')).click()
  await plan(page).click()
  await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
})

test('the rail shows five entries, and "More tools" remembers whether the author left it open', async ({ page, api }) => {
  const slug = await newChapter(api, 'Weitere Werkzeuge')
  await page.goto(url(slug))
  await expect(rail(page).getByRole('tab')).toHaveText(['check.heading', 'chapter.revise', 'craft.heading', 'chapter.versions'].map((key) => t(key)))
  await expect(more(page)).toHaveAttribute('aria-expanded', 'false')
  await more(page).click()
  const hidden = ['autopilot.heading', 'betaReaders.chapter.heading', 'styleModel.panel', 'chapter.proposals']
  for (const key of hidden) await expect(tool(page, key)).toBeVisible()
  await page.reload()
  await expect(tool(page, 'autopilot.heading')).toBeVisible()
  await more(page).click()
  await page.reload()
  await expect(editor(page)).toBeVisible()
  await expect(more(page)).toHaveAttribute('aria-expanded', 'false')
})

for (const [id, key] of Object.entries({
  autopilot: 'autopilot.heading',
  beta: 'betaReaders.chapter.heading',
  style: 'styleModel.panel',
  proposals: 'chapter.proposals',
})) {
  test(`a link to the tool "${id}" opens it and the list it is in, only for this visit`, async ({ page, api }) => {
    const slug = await newChapter(api, `Link ${id}`)
    await page.goto(`${url(slug)}?panel=${id}`)
    await expect(tool(page, key)).toHaveAttribute('aria-selected', 'true')
    await expect(rail(page).getByRole('tabpanel', { name: t(key) })).toBeVisible()
    await page.goto(url(slug))
    await expect(editor(page)).toBeVisible()
    await expect(tool(page, key)).toBeHidden()
  })
}

test('the list opens by itself for proposals, and once closed only for further ones', async ({ page, api }) => {
  const slug = await newChapter(api, 'Neue Namen')
  await propose(api, slug, 'Skarvik')
  await propose(api, slug, 'Nordkap')
  await page.goto(url(slug))
  await expect(tool(page, 'chapter.proposals')).toBeVisible()
  await tool(page, 'chapter.proposals').click()
  await more(page).click()
  await expect(tool(page, 'chapter.proposals')).toBeHidden()
  await expect(more(page)).toHaveAccessibleName(new RegExp(t('workspace.rail.badge', { count: 2 }).replace(/[()]/g, '')))
  // The tool in use stays; one proposal less is nothing new
  await button(page, t('chapter.reject')).first().click()
  await expect(button(page, t('chapter.reject'))).toHaveCount(1)
  await expect(more(page)).toHaveAttribute('aria-expanded', 'false')
  // Closing the tool returns the focus to what is still visible
  await button(page, t('workspace.rail.close')).click()
  await expect(more(page)).toBeFocused()
})

test('the list opens by itself for an autopilot that is running', async ({ page, api }) => {
  const slug = await newChapter(api, 'Autopilot läuft', 'written', `${TEXT} [denkt nach]`)
  await api.call('POST', `${url(slug)}/autopilot`)
  await page.goto(url(slug))
  await expect(tool(page, 'autopilot.heading')).toBeVisible()
  await expect(editor(page)).not.toBeEditable()
  // It is over: the list does not close by itself
  await expect(editor(page)).toBeEditable({ timeout: 45_000 })
  await expect(tool(page, 'autopilot.heading')).toBeVisible()
})

test('input in a closed tool and in the closed list is shown there and stays', async ({ page, api }) => {
  const slug = await newChapter(api, 'Getippt und zugeklappt')
  await page.goto(`${url(slug)}?panel=revise`)
  await page.getByPlaceholder(t('chapter.feedbackPlaceholder')).fill('Kürzer.')
  await more(page).click()
  await tool(page, 'autopilot.heading').click()
  await expect(tool(page, 'chapter.revise')).toHaveAccessibleName(new RegExp(t('workspace.rail.unsaved')))
  await button(page, t('autopilot.settings.heading')).click()
  const rounds = page.getByRole('spinbutton', { name: t('autopilot.settings.max_iterations'), exact: true })
  await rounds.fill('7')
  await tool(page, 'chapter.revise').click()
  await more(page).click()
  await expect(more(page)).toHaveAccessibleName(new RegExp(t('workspace.rail.unsaved')))
  await expect(page.getByPlaceholder(t('chapter.feedbackPlaceholder'))).toHaveValue('Kürzer.')
  await more(page).click()
  await tool(page, 'autopilot.heading').click()
  await button(page, t('autopilot.settings.heading')).click()
  await expect(rounds).toHaveValue('7')
})

test('while Claude writes, the tools are locked but the plan and the list still open', async ({ page, api }) => {
  const slug = await newChapter(api, 'Claude schreibt')
  await page.goto(`${url(slug)}?panel=revise`)
  await page.getByPlaceholder(t('chapter.feedbackPlaceholder')).fill('Kürzer. [langsam]')
  await button(page, t('chapter.rewrite')).click()
  await expect(page.locator('.live-text')).toBeVisible()
  await expect(tool(page, 'check.heading')).toBeDisabled()
  await more(page).click()
  await expect(tool(page, 'autopilot.heading')).toBeDisabled()
  await plan(page).click()
  await expect(notes(page)).toBeVisible()
  await expect(notes(page)).toBeDisabled()
  await button(page, t('chapter.stop')).click()
  await expect(editor(page)).toBeEditable()
  await expect(notes(page)).toBeVisible()
})

test('while the approval runs, the plan opens and the text stays locked', async ({ page, api }) => {
  const slug = await newChapter(api, 'Abnahme läuft', 'written', `${TEXT} [denkt nach]`)
  await api.call('POST', `${url(slug)}/check`)
  await page.goto(url(slug))
  await button(page, t('chapter.approve')).click()
  await expect(page.getByText(t('chapter.approving'))).toBeVisible()
  await plan(page).click()
  await expect(notes(page)).toBeDisabled()
  await expect(editor(page)).not.toBeEditable()
  await expect(button(page, t('chapter.reopen'))).toBeEnabled()
  await expect(notes(page)).toBeVisible()
})

test('a translation keeps its title above the text and has no scene plan', async ({ page, api }) => {
  const source = await newChapter(api, 'Original')
  await api.approveChapter(source, 1)
  const { slug } = await api.call<{ slug: string }>('POST', `/projects/${source}/translations`)
  await api.call('POST', `/projects/${slug}/translation/start`)
  await api.call('GET', `/projects/${slug}/translation/job`)
  await page.goto(url(slug))
  await expect(bar(page).getByRole('button')).toHaveText([t('chapter.approve')])
  await expect(page.getByRole('textbox', { name: new RegExp(t('chapters.title')) })).toBeEditable()
  await expect(plan(page)).toHaveCount(0)
  await expect(rail(page).getByRole('tab')).toHaveText(['check.heading', 'translation.retranslate', 'chapter.versions'].map((key) => t(key)))
  await more(page).click()
  await expect(tool(page, 'styleModel.panel')).toBeVisible()
  await expect(tool(page, 'autopilot.heading')).toHaveCount(0)
})

test('the rail works with the keyboard', async ({ page, api }) => {
  const slug = await newChapter(api, 'Tastatur')
  await page.goto(url(slug))
  await plan(page).focus()
  await page.keyboard.press('Enter')
  await expect(notes(page)).toBeVisible()
  await expect(plan(page)).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(tool(page, 'check.heading')).toBeFocused()
  await page.keyboard.press('End')
  await expect(tool(page, 'chapter.versions')).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(more(page)).toBeFocused()
  await page.keyboard.press('Enter')
  await page.keyboard.press('Tab')
  await expect(tool(page, 'autopilot.heading')).toBeFocused()
  await page.keyboard.press('ArrowDown')
  await page.keyboard.press('Enter')
  await expect(rail(page).getByRole('tabpanel', { name: t('betaReaders.chapter.heading') })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(tool(page, 'betaReaders.chapter.heading')).toBeFocused()
  await expect(rail(page).getByRole('tabpanel')).toHaveCount(0)
})

test('the text is at most about 640 px wide, and every entry fits into narrow windows', async ({ page, api }) => {
  const slug = await newChapter(api, 'Breiten')
  await page.goto(url(slug))
  await more(page).click()
  for (const width of [1440, 1280, 1200, 900, 600, 400]) {
    await page.setViewportSize({ width, height: 900 })
    const text = (await editor(page).boundingBox())!
    expect(text.width).toBeLessThanOrEqual(650)
    expect(text.width).toBeGreaterThan(width > 900 ? 600 : width > 400 ? 400 : 250)
    for (const entry of await rail(page).locator('.chapter-rail-tab').all()) {
      const { x, width: size } = (await entry.boundingBox())!
      expect(x).toBeGreaterThanOrEqual(0)
      expect(x + size).toBeLessThanOrEqual(width)
    }
    expect(await page.evaluate('document.documentElement.scrollWidth <= innerWidth')).toBe(true)
  }
  // Narrower still, the bar at the bottom scrolls
  await page.setViewportSize({ width: 320, height: 900 })
  await tool(page, 'chapter.proposals').scrollIntoViewIfNeeded()
  await expect(tool(page, 'chapter.proposals')).toBeInViewport({ ratio: 1 })
})

for (const [lang, label] of Object.entries({ de: t('workspace.steps.label'), en: 'Chapter progress' })) {
  test(`the bar keeps the words, and one line in common window widths (${lang})`, async ({ page, api }) => {
    const slug = await newChapter(api, `Eine Zeile ${lang}`, 'planned')
    await page.addInitScript(`localStorage.setItem('bookforge.uiLanguage', '${lang}')`)
    const nav = page.getByRole('navigation', { name: label })
    const next = [
      () => api.call('POST', `${url(slug)}/plan/approve`),
      () => api.call('PUT', `${url(slug)}/content`, { content: 'Wort '.repeat(12_345) }),
      () => api.call('POST', `${url(slug)}/check`),
      () => Promise.resolve(),
    ]
    for (const step of next) {
      await page.goto(url(slug))
      await expect(nav.getByRole('button')).toBeVisible()
      for (const width of [1440, 1280, 1201, 1200, 1100, 900]) {
        await page.setViewportSize({ width, height: 900 })
        const action = (await nav.getByRole('button').textContent())!
        expect((await nav.boundingBox())!.height, `${action}, ${width} px`).toBeLessThan(55)
        const words = nav.locator('.chapter-steps-words')
        expect((await words.boundingBox())!.width).toBeGreaterThan(30)
        await expect(words).toHaveText(/^\d+ .* 3000 /)
      }
      await step()
    }
  })
}

test('the text begins at most 320 px from the top, also in a volume of a series', async ({ page }) => {
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.goto(url(DEMO.project))
  await expect(editor(page)).not.toBeEmpty()
  const { y } = (await editor(page).boundingBox())!
  expect(y).toBeLessThanOrEqual(320)
})

// --- The folding cards above the text (`ui/Collapsible`) ---

const card = (page: Page, title: string) => page.getByRole('button', { name: new RegExp(`^${title}`) })
const briefing = (page: Page) => card(page, t('storyOverview.briefing.title'))
const planCard = (page: Page) => card(page, t('workspace.plan.title', { number: 1 }))

test('a link opens the folded plan card; typing in it moves neither page nor focus', async ({ page, api }) => {
  await page.setViewportSize({ width: 1000, height: 500 })
  const slug = await newChapter(api, 'Plan per Anker', 'planned')
  await page.goto(url(slug))
  await planCard(page).click()
  await expect(notes(page)).toBeHidden()
  await page.goto('/library')
  await page.goto(`${url(slug)}#chapter-plan-open`)
  await expect(notes(page)).toBeVisible()
  await expect(planCard(page)).toBeFocused()

  await button(page, t('chapter.generateBeats')).or(button(page, t('chapter.regenerateBeats'))).scrollIntoViewIfNeeded()
  await notes(page).press('Control+End')
  await notes(page).pressSequentially(' und mehr')
  await expect(notes(page)).toBeFocused()
  await expect(notes(page)).toHaveValue('Notizen und mehr')
  await expect(notes(page)).toBeInViewport()
})

test('a link opens the folded briefing; a tool opened afterwards does not lead back to it', async ({ page, api }) => {
  await page.setViewportSize({ width: 1000, height: 500 })
  const slug = await newChapter(api, 'Briefing per Anker')
  await page.goto(url(slug))
  await plan(page).click() // The briefing is in the plan, which stays open from now on
  await expect(briefing(page)).toHaveAttribute('aria-expanded', 'false')
  await page.goto('/library')
  await page.goto(`${url(slug)}#chapter-briefing-written`)
  await expect(briefing(page)).toHaveAttribute('aria-expanded', 'true')
  await expect(briefing(page)).toBeFocused()

  const entry = tool(page, 'check.heading')
  await entry.click()
  await expect(page).toHaveURL(/panel=check/)
  await expect(entry).toBeFocused()
  // At the end of the page: closing the tool changes the address again
  await button(page, t('chapter.delete')).scrollIntoViewIfNeeded()
  await expect(briefing(page)).not.toBeInViewport()
  await entry.evaluate((el) => (el as unknown as { click(): void }).click()) // without scrolling to it
  await expect(page).not.toHaveURL(/panel=/)
  await expect(briefing(page)).not.toBeInViewport()

  // Opened by the link only: folded again on the next visit
  await page.goto('/library')
  await page.goto(url(slug))
  await expect(briefing(page)).toHaveAttribute('aria-expanded', 'false')
})

test('the folded plan card says that an answer in it is not saved, and typing keeps the focus', async ({ page, api }) => {
  const slug = await newChapter(api, 'Eingabe in der Karte', 'planned')
  await api.call('POST', `${url(slug)}/questions`)
  await page.goto(url(slug))
  await ownAnswer(page).pressSequentially('Meine Antwort')
  await expect(ownAnswer(page)).toBeFocused()
  await planCard(page).click()
  await expect(ownAnswer(page)).toBeHidden()
  await expect(planCard(page)).toContainText(t('workspace.rail.unsaved'))
  await planCard(page).click()
  await expect(ownAnswer(page)).toHaveValue('Meine Antwort')
})

test('"Edit plan again" shows the fields, also if the card was folded before the approval', async ({ page, api }) => {
  const slug = await newChapter(api, 'Plan wieder öffnen', 'planned')
  await page.goto(url(slug))
  await planCard(page).click()
  await expect(notes(page)).toBeHidden()
  await button(page, t('chapter.approvePlan')).click()
  await plan(page).click()
  await expect(notes(page)).toBeVisible()
  await button(page, t('chapter.reopenPlan')).click()
  await expect(notes(page)).toBeEnabled()
  await expect(notes(page)).toBeVisible()
})
