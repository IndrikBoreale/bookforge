// Actions on the same page (#469): unsaved input of a form stays when the author opens another one or
// changes the view; before Claude replaces it, one question names the loss, and none is asked without it.
import type { Locator, Page, Route } from '@playwright/test'
import { type Api, expect, hold, openFromRail, openSections, t, test } from './fixtures.ts'

test.beforeEach(({ page }) => openSections(page))

const TYPED = 'Ungespeichert'
const button = (within: Page | Locator, key: string) => within.getByRole('button', { name: t(key), exact: true })
const field = (within: Page | Locator, key: string) => within.getByRole('textbox', { name: t(key), exact: true })
const item = (within: Page | Locator, text: string) => within.getByRole('listitem').filter({ hasText: text })
const leave = (page: Page) => page.getByRole('complementary').getByRole('link', { name: t('nav.library'), exact: true }).click()

/** Collects the confirm() questions; "no" as long as `yes` is false. */
function questions(page: Page) {
  const answers = { yes: false, asked: [] as string[] }
  page.removeAllListeners('dialog')
  page.on('dialog', (dialog) => {
    answers.asked.push(dialog.message())
    void (answers.yes ? dialog.accept() : dialog.dismiss())
  })
  return answers
}

/** Leaves the page and saves everything that is still open. */
async function saveAll(page: Page) {
  await leave(page)
  await page.getByRole('alertdialog').getByRole('button', { name: t('leave.save'), exact: true }).click()
  await expect(page).toHaveURL('/library')
}

/** Three characters; chapter 1 is written, with a proposed change for Mara and a confirmed one for Jonas. */
async function timelineProject(api: Api) {
  const slug = await api.newProject('Gleiche Seite')
  const base = `/projects/${slug}`
  const ids: number[] = []
  for (const name of ['Mara', 'Jonas', 'Runa'])
    ids.push((await api.call<{ id: number }>('POST', `${base}/bible`, { type: 'character', name, description: 'Alt' })).id)
  await api.call('POST', `${base}/chapters`, { title: 'Eins', brief: 'Notizen' })
  await api.call('PUT', `${base}/chapters/1/content`, { content: 'Mara wartet am Turm.' })
  await api.call('POST', `${base}/timeline/1/states`, { entity_id: ids[0], location: 'Turm', status: 'proposed' })
  await api.call('POST', `${base}/timeline/1/states`, { entity_id: ids[1], location: 'Hafen' })
  return slug
}

// --- Another form or another view: everything stays, nothing is asked ---

test('threads: "Edit" on another entry keeps the open one', async ({ page, api }) => {
  const slug = await api.newProject('Zwei Fäden')
  for (const title of ['Eins', 'Zwei', 'Drei']) await api.call('POST', `/projects/${slug}/threads`, { title })
  const { asked } = questions(page)
  await page.goto(`/projects/${slug}/outline`)
  const threads = page
    .locator('section')
    .filter({ has: page.getByRole('heading', { name: t('outline.threads'), exact: true }) })
    .getByRole('list')
  await button(item(threads, 'Drei'), 'common.edit').click()
  await button(item(threads, 'Eins'), 'common.edit').click()
  // The one without a change has closed
  await expect(field(threads, 'outline.description')).toHaveCount(1)
  await field(threads, 'outline.description').fill('Neu eins')
  await button(item(threads, 'Zwei'), 'common.edit').click()
  const descriptions = field(threads, 'outline.description')
  await expect(descriptions).toHaveCount(2)
  await expect(descriptions.first()).toHaveValue('Neu eins')
  await descriptions.last().fill('Neu zwei')
  await saveAll(page)
  const stored = await api.call<{ description: string }[]>('GET', `/projects/${slug}/threads`)
  expect(stored.map((th) => th.description)).toEqual(['Neu eins', 'Neu zwei', ''])
  expect(asked).toEqual([])
})

test('Story Bible: "Add", "Edit" and the type filter keep what is typed', async ({ page, api }) => {
  const slug = await timelineProject(api)
  const { asked } = questions(page)
  await page.goto(`/projects/${slug}/bible`)
  const forms = page.locator('form.entity-form')
  const entry = (name: string) => page.locator('.entity-list > li').filter({ hasText: name })
  await button(entry('Mara'), 'common.edit').click()
  await field(forms, 'bible.description').fill('Neu Mara')
  // Again on the same entry
  await button(entry('Mara'), 'common.edit').click()
  await expect(field(forms, 'bible.description')).toHaveValue('Neu Mara')
  await button(page, 'bible.add').click()
  await field(forms.first(), 'bible.name').fill('Skarvik')
  await button(entry('Jonas'), 'common.edit').click()
  await expect(forms).toHaveCount(3)
  // A second new entry waits until the first one is stored
  await button(page, 'bible.add').click()
  await expect(forms).toHaveCount(2)
  await expect(field(forms.first(), 'bible.name')).toHaveValue('Skarvik')
  await expect(field(forms.last(), 'bible.description')).toHaveValue('Neu Mara')

  await button(entry('Runa'), 'voices.add').click()
  await field(page, 'voices.style').fill('Neue Stimme')
  const filter = page.getByRole('combobox', { name: t('bible.filter'), exact: true })
  await filter.selectOption('place')
  await expect(entry('Runa')).toBeHidden()
  await expect(page.getByText(t('bible.empty'), { exact: true })).toBeVisible()
  await filter.selectOption('all')
  await expect(field(page, 'voices.style')).toHaveValue('Neue Stimme')
  await saveAll(page)
  const stored = JSON.stringify(await api.call('GET', `/projects/${slug}/bible`))
  for (const text of ['Neu Mara', 'Skarvik', 'Neue Stimme']) expect(stored).toContain(text)
  expect(asked).toEqual([])
})

test('series Bible and entries of one volume: "Edit" on another entry keeps the open one', async ({ page, api }) => {
  const slug = await api.newProject('Band')
  const series = `/series/reihe-${slug}`
  await api.call('POST', '/series', { title: `Reihe ${slug}`, from_project: slug })
  for (const name of ['Hafen', 'Turm']) await api.call('POST', `${series}/bible`, { type: 'place', name, description: 'Alt' })
  const list = page.locator('.entity-list')
  await page.goto(series)
  await button(item(list, 'Hafen'), 'common.edit').click()
  const forms = page.locator('form.entity-form')
  await field(forms, 'bible.description').fill(TYPED)
  await button(item(list, 'Turm'), 'common.edit').click()
  await expect(field(forms.last(), 'bible.description')).toHaveValue(TYPED)
  await expect(forms).toHaveCount(2)

  await page.goto(`/projects/${slug}/bible`)
  await button(item(list, 'Hafen'), 'series.overrideForVolume').click()
  await field(list, 'series.overrideForVolume').fill(TYPED)
  await button(item(list, 'Turm'), 'series.overrideForVolume').click()
  await expect(field(item(list, 'Hafen'), 'series.overrideForVolume')).toHaveValue(TYPED)
})

test('timeline: another change and the view "By entity" keep what is typed', async ({ page, api }) => {
  const slug = await timelineProject(api)
  const { asked } = questions(page)
  await page.goto(`/projects/${slug}/timeline`)
  const block = page.locator('.timeline-list')
  const change = (name: string) => block.locator('.entity-list > li').filter({ hasText: name })
  const location = (within: Locator) => field(within, 'timeline.field.location')
  await button(change('Mara'), 'common.edit').click()
  await location(change('Mara')).fill('Neu Mara')
  await button(change('Jonas'), 'common.edit').click()
  await location(change('Jonas')).fill('Neu Jonas')
  await block.getByRole('combobox', { name: t('timeline.entity'), exact: true }).selectOption({ label: 'Runa' })
  await button(block, 'timeline.addChange').click()
  await expect(location(block)).toHaveCount(3)

  const view = page.getByRole('combobox', { name: t('timeline.view'), exact: true })
  await view.selectOption('entity')
  await expect(block).toBeHidden()
  await view.selectOption('chapters')
  await expect(location(change('Mara'))).toHaveValue('Neu Mara')
  await saveAll(page)
  const stored = JSON.stringify(await api.call('GET', `/projects/${slug}/timeline`))
  for (const text of ['Neu Mara', 'Neu Jonas']) expect(stored).toContain(text)
  expect(asked).toEqual([])
})

test('timeline from the script: several open events are all kept and all saved', async ({ page, api }) => {
  const slug = await api.newProject('Ereignisse')
  await api.call('PUT', `/projects/${slug}/script-timeline`, { events: [{ event: 'Alt eins' }, { event: 'Alt zwei' }] })
  const { asked } = questions(page)
  await page.goto(`/projects/${slug}/timeline`)
  const list = page.locator('ol.entity-list')
  const events = field(page, 'scriptTimeline.event')
  await button(item(list, 'Alt eins'), 'common.edit').click()
  await events.fill('Neu eins')
  await button(item(list, 'Alt zwei'), 'common.edit').click()
  await expect(events).toHaveCount(2)
  await events.last().fill('Neu zwei')
  await button(page, 'scriptTimeline.add').click()
  await expect(events).toHaveCount(3)
  await events.last().fill('Neu drei')
  // One after another, faster than the page shows the first one
  await saveAll(page)
  const { events: stored } = await api.call<{ events: { event: string }[] }>('GET', `/projects/${slug}/script-timeline`)
  expect(stored.map((e) => e.event)).toEqual(['Neu eins', 'Neu zwei', 'Neu drei'])
  expect(asked).toEqual([])
})

test('timeline from the script: a second event cannot be saved before the first one is', async ({ page, api }) => {
  const slug = await api.newProject('Schnell gespeichert')
  await api.call('PUT', `/projects/${slug}/script-timeline`, { events: [{ event: 'Alt eins' }, { event: 'Alt zwei' }] })
  await page.goto(`/projects/${slug}/timeline`)
  const list = page.locator('ol.entity-list')
  const events = field(list, 'scriptTimeline.event')
  for (const text of ['Alt eins', 'Alt zwei']) await button(item(list, text), 'common.edit').click()
  await events.first().fill('Neu eins')
  await events.last().fill('Neu zwei')
  const save = button(list, 'common.save')
  // Every save sends the whole list: the second one would bring the first event's old text back
  const held = await hold(page, 'PUT', `/projects/${slug}/script-timeline`)
  await save.first().click()
  await held.arrived
  await expect(save.last()).toBeDisabled()
  await held.release()
  await expect(events).toHaveCount(1)
  await save.click()
  await expect(events).toHaveCount(0)
  const { events: stored } = await api.call<{ events: { event: string }[] }>('GET', `/projects/${slug}/script-timeline`)
  expect(stored.map((e) => e.event)).toEqual(['Neu eins', 'Neu zwei'])
})

test('Story Bible: a new entry takes no input until it is stored, also if another one is stored first', async ({ page, api }) => {
  const slug = await timelineProject(api)
  await page.goto(`/projects/${slug}/bible`)
  const forms = page.locator('form.entity-form')
  await button(page.locator('.entity-list > li').filter({ hasText: 'Mara' }), 'common.edit').click()
  await field(forms, 'bible.description').fill('Neu Mara')
  await button(page, 'bible.add').click()
  await field(forms.first(), 'bible.name').fill('Skarvik')
  const created = await hold(page, 'POST', `/projects/${slug}/bible`)
  await button(forms.first(), 'common.save').click()
  await created.arrived
  await button(forms.last(), 'common.save').click()
  await expect(forms).toHaveCount(1)
  await expect(forms).toHaveAttribute('inert')
  await created.release()
  await expect(forms).toHaveCount(0)
})

test('learning rules: "Edit" on another rule keeps the open one', async ({ page, api }) => {
  const ids: number[] = []
  for (const text of ['Regel A', 'Regel B']) ids.push((await api.call<{ id: number }>('POST', '/learning/rules', { language: 'en', text })).id)
  await page.goto('/learning')
  await page.getByRole('combobox', { name: t('learning.language'), exact: true }).selectOption('en')
  const rule = (text: string) => page.locator('.rule-list > li').filter({ has: page.getByText(text, { exact: true }) })
  await button(rule('Regel A'), 'common.edit').click()
  await field(page, 'learning.ruleText').fill('Neu A')
  await button(rule('Regel B'), 'common.edit').click()
  await expect(field(page, 'learning.ruleText')).toHaveCount(2)
  const values = () => field(page, 'learning.ruleText').evaluateAll((all) => all.map((el) => (el as unknown as { value: string }).value).sort())
  expect(await values()).toEqual(['Neu A', 'Regel B'])
  await saveAll(page)
  expect(JSON.stringify(await api.call('GET', '/learning/rules?language=en'))).toContain('Neu A')
  for (const id of ids) await api.call('DELETE', `/learning/rules/${id}`)
})

test('retraining settings: another language and genre and a run that ends keep them', async ({ page }) => {
  // No training here: the answers of the backend are played
  const run = { id: 1, language: 'de', genre: 'fantasy', mode: 'manual', status: 'running', phase: null, progress: 5, train_examples: 9, started_at: '2026-12-01T10:00:00Z', finished_at: null, result: null, error: null, log_excerpt: '' }
  let running = true
  await page.route('**/api/style-model/retrain', (route) => route.fulfill({ json: { run: running ? run : null, unavailable: null } }))
  await page.route('**/retrain/history', (route) =>
    route.fulfill({ json: running ? [] : [{ ...run, status: 'cancelled', finished_at: '2026-12-01T11:00:00Z' }] }),
  )
  await page.clock.install()
  await page.goto('/style-model')
  await page.getByText(t('retrain.settings.heading'), { exact: true }).click()
  const cap = page.getByRole('spinbutton', { name: t('retrain.settings.cost_cap_usd'), exact: true })
  await cap.fill('7.5')
  await page.getByRole('combobox', { name: t('learning.language'), exact: true }).selectOption('en')
  await page.getByRole('combobox', { name: t('styleModel.genre'), exact: true }).selectOption('romance')
  await expect(cap).toHaveValue('7.5')

  running = false
  await expect(async () => {
    await page.clock.fastForward(10_000)
    await expect(page.getByRole('cell', { name: t('retrain.run.status.cancelled') })).toBeVisible({ timeout: 1_000 })
  }).toPass()
  await expect(cap).toHaveValue('7.5')
})

// --- Claude replaces it: one question that names the loss ---

test('timeline: new proposals ask before the text of an edited one is lost', async ({ page, api }) => {
  const slug = await timelineProject(api)
  const answers = questions(page)
  await page.goto(`/projects/${slug}/timeline`)
  const change = (name: string) => page.locator('.timeline-list .entity-list > li').filter({ hasText: name })
  const propose = button(page, 'timeline.propose')
  // A confirmed one stays: nothing to ask
  await button(change('Jonas'), 'common.edit').click()
  await field(change('Jonas'), 'timeline.field.location').fill('Bleibt')
  await button(change('Mara'), 'common.edit').click()
  const location = field(change('Mara'), 'timeline.field.location')
  const held = await hold(page, 'POST', `/projects/${slug}/timeline/1/propose`)
  await propose.click()
  await held.arrived
  await expect(page.locator('.timeline-list .entity-list')).toHaveAttribute('inert')
  await held.fail()
  await expect(propose).toBeEnabled()
  expect(answers.asked).toEqual([])

  await location.fill(TYPED)
  await propose.click()
  expect(answers.asked).toEqual([t('leave.replacesProposal')])
  await expect(location).toHaveValue(TYPED)
  answers.yes = true
  await propose.click()
  await expect(location).toBeHidden()
  await expect(field(change('Jonas'), 'timeline.field.location')).toHaveValue('Bleibt')
  expect(answers.asked).toHaveLength(2)
})

test('timeline from the script: generating it again asks only about a proposed event', async ({ page, api }) => {
  const slug = await api.newProject('Neu erstellen')
  await api.call('PUT', `/projects/${slug}/script-timeline`, {
    events: [{ event: 'Bestätigt', status: 'confirmed' }, { event: 'Vorgeschlagen', status: 'proposed' }],
  })
  const answers = questions(page)
  await page.goto(`/projects/${slug}/timeline`)
  const list = page.locator('ol.entity-list')
  const events = field(list, 'scriptTimeline.event')
  const generate = page.getByRole('button', { name: new RegExp(`^(${t('scriptTimeline.generate')}|${t('scriptTimeline.regenerate')})$`) })
  await button(item(list, 'Vorgeschlagen'), 'common.edit').click()
  await events.fill(TYPED)
  await generate.click()
  expect(answers.asked).toEqual([t('leave.replacesProposal')])
  await expect(events).toHaveValue(TYPED)
  answers.yes = true
  const held = await hold(page, 'POST', `/projects/${slug}/script-timeline/generate`)
  await generate.click()
  await held.arrived
  await expect(list).toHaveAttribute('inert')
  await held.release()
  await expect(events).toBeHidden()

  await button(item(list, 'Bestätigt'), 'common.edit').click()
  await events.fill('Bleibt')
  await generate.click()
  await expect(generate).toBeEnabled()
  await expect(events).toHaveValue('Bleibt')
  expect(answers.asked).toHaveLength(2)
})

test('script review: a new analysis, an upload and a deleted file ask before an own answer is lost', async ({ page, api }) => {
  const slug = await api.newProject('Eigene Antwort')
  await api.call('POST', `/projects/${slug}/script-review/analyze`)
  const answers = questions(page)
  await page.goto(`/projects/${slug}/script`)
  const open = page.locator('.contradiction.open').first()
  await open.getByRole('radio', { name: t('scriptReview.ownResolution'), exact: true }).check()
  const own = field(open, 'scriptReview.ownResolution')
  await own.fill(TYPED)
  const upload = (name: string) =>
    page.getByLabel(t('script.upload')).setInputFiles({ name, mimeType: 'text/markdown', buffer: Buffer.from('Mehr Plot.') })
  const analyze = button(page, 'scriptReview.reanalyze')

  await analyze.click()
  await upload('mehr.md')
  await button(page, 'common.delete').click()
  const loss = t('leave.replacesAnswer')
  expect(answers.asked).toEqual([loss, loss, `${t('script.confirmDelete', { name: 'plot.md' })}\n\n${loss}`])
  await expect(own).toHaveValue(TYPED)
  expect(await api.call('GET', `/projects/${slug}/script`)).toHaveLength(1)

  // A failed analysis replaces nothing, and until its answer is there nothing can be typed
  answers.yes = true
  const held = await hold(page, 'POST', `/projects/${slug}/script-review/analyze`)
  await analyze.click()
  await held.arrived
  await expect(open.getByRole('group')).toHaveAttribute('inert')
  await held.fail()
  await expect(own).toHaveValue(TYPED)
  // The same during an upload, whatever else is clicked
  const uploading = await hold(page, 'POST', `/projects/${slug}/script`)
  await upload('mehr.md')
  await uploading.arrived
  await page.getByRole('button', { name: 'plot.md', exact: true }).click()
  await expect(page.locator('pre.preview')).toBeVisible()
  await expect(open.getByRole('group')).toHaveAttribute('inert')
  await uploading.fail()
  await expect(own).toHaveValue(TYPED)
  // An upload analyses the script right away: still one question
  await upload('mehr.md')
  await expect(page.locator('.file-list')).toContainText('mehr.md')
  await expect(analyze).toBeEnabled()
  await expect(own).toBeHidden()
  expect(answers.asked).toHaveLength(6)
  // Nothing typed: nothing asked
  await analyze.click()
  await expect(analyze).toBeEnabled()
  expect(answers.asked).toHaveLength(6)
})

test('beta readers: the question before new personas names the one that is being edited', async ({ page, api }) => {
  const slug = await api.newProject('Personas')
  await api.call('POST', `/projects/${slug}/beta-readers/personas`, { name: 'Lea', portrait: 'Alt' })
  const answers = questions(page)
  await page.goto(`/projects/${slug}/beta-readers`)
  const suggest = button(page, 'betaReaders.suggestNew')
  await suggest.click()
  await button(page, 'betaReaders.edit').click()
  const portrait = field(page, 'betaReaders.field.portrait')
  await portrait.fill(TYPED)
  await suggest.click()
  const question = t('betaReaders.confirmReplace')
  expect(answers.asked).toEqual([question, `${question}\n\n${t('leave.replacesPersona')}`])
  await expect(portrait).toHaveValue(TYPED)
  answers.yes = true
  const held = await hold(page, 'POST', `/projects/${slug}/beta-readers/personas/suggest`)
  await suggest.click()
  await held.arrived
  await expect(page.locator('.beta-personas')).toHaveAttribute('inert')
  await held.release()
  await expect(portrait).toBeHidden()
  expect(answers.asked).toHaveLength(3)
})

// --- The chapter view ---

const QUOTE = 'Der Wind trug den Geruch von Salz und Tang über die Klippen.' // the fake finds its own sentences

/** A written chapter 2 with a finding that offers options, opened with its checks. */
async function openTools(page: Page, api: Api) {
  const slug = await timelineProject(api)
  await api.prepareScript(slug)
  const chapter = `/projects/${slug}/chapters/2`
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Zwei', brief: 'Notizen' })
  await api.call('PUT', `${chapter}/content`, { content: `Mara wartet.\n\n${QUOTE}` })
  await api.approveChapter(slug, 1)
  await api.call('POST', `/projects/${slug}/book/review`, {})
  await page.goto(`${chapter}?panel=check`)
  const decision = field(page, 'clarify.ownDecision').first()
  await expect(decision).toBeVisible()
  return { slug, chapter, decision, answers: questions(page) }
}
const versions = async (api: Api, chapter: string) => (await api.call<{ version_count: number }>('GET', chapter)).version_count
const tool = (page: Page, key: string) => page.getByRole('tab', { name: new RegExp(`^${t(key)}`) }).click()

test('a rewrite asks before input in a tool is lost, and keeps the settings of the autopilot', async ({ page, api }) => {
  const { chapter, decision, answers } = await openTools(page, api)
  await openFromRail(page, 'more')
  await tool(page, 'autopilot.heading')
  await button(page, 'autopilot.settings.heading').click()
  const cap = page.getByRole('spinbutton', { name: t('autopilot.settings.max_cost_usd'), exact: true })
  await cap.fill('7.5')
  await tool(page, 'check.heading')
  await decision.fill(TYPED)
  await tool(page, 'chapter.revise')
  const rewrite = button(page, 'chapter.rewriteFresh')
  await rewrite.click()
  expect(answers.asked).toEqual([t('leave.replacesTool')])
  await tool(page, 'check.heading')
  await expect(decision).toHaveValue(TYPED)
  expect(await versions(api, chapter)).toBe(1)

  // Without that input there is nothing to ask: the settings stay
  await decision.fill('')
  await tool(page, 'chapter.revise')
  await rewrite.click()
  await expect.poll(() => versions(api, chapter)).toBe(2)
  await tool(page, 'autopilot.heading')
  await button(page, 'autopilot.settings.heading').click()
  await expect(cap).toHaveValue('7.5')
  expect(answers.asked).toHaveLength(1)

  // They go only with the approval, which says so
  await page.locator('.chapter-steps').getByRole('button', { name: t('workspace.steps.runCheck'), exact: true }).click()
  const approve = button(page, 'chapter.approve')
  await approve.click()
  expect(answers.asked.at(-1)).toContain(t('leave.replacesSettings'))
  expect(answers.asked).toHaveLength(2)
})

test('a fix never asks about the decision that starts it, and gives it back if it fails', async ({ page, api }) => {
  const { chapter, decision, answers } = await openTools(page, api)
  const question = t('chapter.confirmFix', { number: 2 })
  await decision.fill(TYPED)
  // Another way to fix the finding does not use the decision
  await button(page, 'clarify.fixWithSuggestion').first().click()
  expect(answers.asked).toEqual([`${question}\n\n${t('leave.replacesTool')}`])

  answers.yes = true
  await page.route('**/issues/*/fix', (route) => route.fulfill({ status: 502, json: { detail: { code: 'llm.empty', params: {} } } }))
  await button(page, 'clarify.fixWithDecision').first().click()
  await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
  expect(answers.asked.slice(1)).toEqual([question])
  await expect(decision).toHaveValue(TYPED)

  await page.unrouteAll()
  await button(page, 'clarify.fixWithDecision').first().click()
  await expect.poll(() => versions(api, chapter)).toBe(2)
  expect(answers.asked.slice(2)).toEqual([question])
})

test('writing that cannot start costs no input of the tools, and an old decision never comes back', async ({ page, api }) => {
  const { chapter, decision, answers } = await openTools(page, api)
  answers.yes = true
  const refuse = (route: Route) => route.fulfill({ status: 502, json: { detail: { code: 'llm.empty', params: {} } } })
  await page.route('**/issues/*/fix', refuse)
  await decision.fill('Alte Entscheidung')
  await button(page, 'clarify.fixWithDecision').first().click()
  await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
  await decision.fill(TYPED)
  await tool(page, 'chapter.revise')
  await page.route('**/draft', refuse)
  const rewrite = button(page, 'chapter.rewriteFresh')
  await rewrite.click()
  await expect(page.getByText(t('errors.llm.empty'))).toBeVisible()
  await expect(rewrite).toBeEnabled()
  await tool(page, 'check.heading')
  await expect(decision).toHaveValue(TYPED)

  await page.unrouteAll()
  await tool(page, 'chapter.revise')
  await rewrite.click()
  await expect.poll(() => versions(api, chapter)).toBe(2)
  await tool(page, 'check.heading')
  await expect(decision).toHaveValue('')
})

test('editing the plan again asks before the settings of the autopilot are lost', async ({ page, api }) => {
  const slug = await api.newProject('Plan wieder öffnen')
  const chapter = `/projects/${slug}/chapters/1`
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Eins', brief: 'Notizen' })
  await api.call('POST', `${chapter}/plan/approve`)
  const answers = questions(page)
  await page.goto(`${chapter}?panel=autopilot`)
  await button(page, 'autopilot.settings.heading').click()
  const cap = page.getByRole('spinbutton', { name: t('autopilot.settings.max_cost_usd'), exact: true })
  await cap.fill('7.5')
  await openFromRail(page, 'plan')
  const reopen = button(page, 'chapter.reopenPlan')
  await reopen.click()
  expect(answers.asked).toEqual([t('leave.replacesSettings')])
  await button(page, 'autopilot.settings.heading').click()
  await expect(cap).toHaveValue('7.5')
  answers.yes = true
  await reopen.click()
  await expect(reopen).toBeHidden()
  expect(answers.asked).toHaveLength(2)
})

test('an expansion names the input that is lost in its own question', async ({ page, api }) => {
  const { decision, answers } = await openTools(page, api)
  await decision.fill(TYPED)
  await button(page, 'lengthLimits.expand').click()
  expect(answers.asked).toEqual([`${t('lengthLimits.confirmExpand', { number: 2 })}\n\n${t('leave.replacesTool')}`])
  await expect(decision).toHaveValue(TYPED)
})

test('a new state check asks before the input for a fix of the old one is lost', async ({ page, api }) => {
  const { answers } = await openTools(page, api)
  const check = button(page, 'timeline.check')
  await check.click()
  const panel = page.locator('.stack').filter({ has: page.getByText(t('timeline.checkIntro'), { exact: true }) }).last()
  await button(panel, 'autofix.proposeConflict').first().click()
  const instruction = panel.locator('.fix-instruction').first()
  await instruction.fill(TYPED)
  await check.click()
  expect(answers.asked).toEqual([t('leave.replacesTool')])
  await expect(instruction).toHaveValue(TYPED)
  answers.yes = true
  await check.click()
  await expect(instruction).toBeHidden()
  await expect(check).toBeEnabled()
  await check.click()
  expect(answers.asked).toHaveLength(2)
})

test('the first draft and new questions ask before an own answer is lost', async ({ page, api }) => {
  const slug = await api.newProject('Eigene Antworten')
  await api.prepareScript(slug)
  const chapter = `/projects/${slug}/chapters/1`
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Eins', brief: 'Notizen' })
  await api.call('PATCH', chapter, { beats: '1. **Der Turm**\n   Mara sieht das Schiff.' })
  await api.call('POST', `${chapter}/questions`)
  await api.call('POST', `${chapter}/plan/approve`)
  const answers = questions(page)
  await page.goto(chapter)
  await openFromRail(page, 'plan')
  const own = field(page.locator('.clarify-question').first(), 'clarify.ownAnswer')
  await own.fill(TYPED)
  const again = button(page, 'clarify.askAgain')
  const loss = t('leave.replacesAnswer')
  await again.click()
  await button(page, 'chapter.write').click()
  await openFromRail(page, 'more')
  await tool(page, 'autopilot.heading')
  await button(page, 'autopilot.startDraft').click()
  // The autopilot also asks about the costs, once their estimate is there
  expect(answers.asked).toEqual([loss, loss, expect.stringContaining(loss)])
  await expect(own).toHaveValue(TYPED)

  // A request that fails replaces nothing
  answers.yes = true
  const held = await hold(page, 'POST', `${chapter}/questions`)
  await again.click()
  await held.arrived
  await expect(own).toBeHidden()
  await held.fail()
  await expect(own).toHaveValue(TYPED)

  const draft = await hold(page, 'POST', `${chapter}/draft`)
  await button(page, 'chapter.write').click()
  await draft.arrived
  await expect(page.locator('.clarify-list')).toHaveAttribute('inert')
  await draft.release()
  await expect(own).toBeHidden()
  expect(answers.asked).toHaveLength(5)
})
