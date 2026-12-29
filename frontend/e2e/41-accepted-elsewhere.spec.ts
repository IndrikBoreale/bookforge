// A chapter is accepted in another tab while this one holds unsaved input: the input stays, although
// it cannot be saved now, and what would drop it asks first (the plan and reopening: 39-chapter-tools).
import type { Page } from '@playwright/test'
import { type Api, expect, t, test } from './fixtures.ts'

const QUOTE = 'Der Wind trug den Geruch von Salz und Tang über die Klippen.' // the fake finds its own sentences
const HERE = 'Nur hier getippt.'
const THERE = `Im anderen Tab geschrieben.\n\n${QUOTE}`

const url = (slug: string) => `/projects/${slug}/chapters/1`
const button = (page: Page, name: string) => page.getByRole('button', { name, exact: true })
const field = (page: Page, name: string) => page.getByRole('textbox', { name, exact: true })
const editor = (page: Page) => field(page, t('chapter.text'))
const notes = (page: Page) => field(page, t('chapters.brief'))
const status = async (api: Api, slug: string) => (await api.call<{ status: string }>('GET', url(slug))).status

/** Types into the text of a written chapter or the notes of a planned one; then the chapter is accepted
 * elsewhere with another text and an open logic issue, and the author comes back. */
async function typedAndAccepted(page: Page, api: Api, what: 'text' | 'notes', stored = THERE) {
  const slug = await api.newProject(`Anderswo akzeptiert: ${what}`)
  await api.prepareScript(slug)
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Kapitel 1', brief: 'Notizen' })
  await api.call('PATCH', url(slug), { beats: '1. **Der Turm**\n   Mara sieht das Schiff.' })
  if (what === 'text') await api.call('PUT', `${url(slug)}/content`, { content: 'Erster Text.' })
  await page.goto(url(slug))
  const input = what === 'text' ? editor(page) : notes(page)
  await input.fill(HERE)

  if (what === 'notes') await api.call('POST', `${url(slug)}/plan/approve`)
  await api.call('PUT', `${url(slug)}/content`, { content: stored })
  await api.approveChapter(slug, 1)
  const conflict = { category: 'other', severity: 'medium', entity: 'Mara', quote: QUOTE, explanation: 'Widerspruch.', suggestion: '' }
  const issue = await api.call<{ id: number }>('POST', `/projects/${slug}/autofix/state-conflicts/1`, conflict)
  await api.call('POST', `/projects/${slug}/autofix/issues/${issue.id}/propose`, { instruction: '' })
  await page.evaluate(`window.dispatchEvent(new Event('focus'))`)
  await expect(button(page, t('chapter.reopen'))).toBeVisible()
  await expect(input).toHaveValue(HERE)
  await page.getByRole('tab', { name: new RegExp(`^${t('check.heading')}`) }).click()
  return { slug, input, issueId: issue.id, issue: page.locator(`#issue-${issue.id}`) }
}

/** Collects the questions of confirm(); answers with "no" until `accept` is set. */
function questions(page: Page) {
  const asked = { texts: [] as string[], accept: false }
  page.removeAllListeners('dialog')
  page.on('dialog', (dialog) => {
    asked.texts.push(dialog.message())
    void (asked.accept ? dialog.accept() : dialog.dismiss())
  })
  return asked
}

for (const what of ['text', 'notes'] as const) {
  test(`dismissing a logic issue of the accepted chapter keeps unsaved ${what}`, async ({ page, api }) => {
    const { input, issue } = await typedAndAccepted(page, api, what)
    const asked = questions(page)
    await issue.getByRole('button', { name: t('chapter.dismissIssue'), exact: true }).click()
    await expect(issue).toHaveCount(0)
    await expect(input).toHaveValue(HERE)
    expect(asked.texts).toEqual([])
  })

  test(`a fix by Claude asks before it drops unsaved ${what} of the accepted chapter`, async ({ page, api }) => {
    const { slug, input, issue } = await typedAndAccepted(page, api, what)
    const asked = questions(page)
    const fix = issue.getByRole('button', { name: t('chapter.fixIssue'), exact: true })
    await fix.click()
    expect(asked.texts).toEqual([`${t('chapter.confirmFix', { number: 1 })}\n\n${t('leave.replacesAccepted')}`])
    await expect(input).toHaveValue(HERE)
    expect(await status(api, slug)).toBe('approved')

    asked.accept = true
    await fix.click()
    await expect(editor(page)).toBeEditable()
    await expect(input).not.toHaveValue(HERE)
    expect(asked.texts).toHaveLength(2)
  })

  test(`an expansion by Claude asks before it drops unsaved ${what} of the accepted chapter`, async ({ page, api }) => {
    const { slug, input } = await typedAndAccepted(page, api, what)
    const asked = questions(page)
    const expand = button(page, t('lengthLimits.expand'))
    await expand.click()
    expect(asked.texts).toEqual([`${t('lengthLimits.confirmExpand', { number: 1 })}\n\n${t('leave.replacesAccepted')}`])
    await expect(input).toHaveValue(HERE)
    expect(await status(api, slug)).toBe('approved')

    asked.accept = true
    await expand.click()
    await expect(editor(page)).toBeEditable()
    await expect(input).not.toHaveValue(HERE)
    expect(asked.texts).toHaveLength(2)
  })
}

test('an accepted correction asks before it drops unsaved notes of the accepted chapter', async ({ page, api }) => {
  const { slug, issue } = await typedAndAccepted(page, api, 'notes')
  const asked = questions(page)
  const accept = issue.getByRole('button', { name: t('autofix.accept'), exact: true })
  await accept.click()
  await expect.poll(() => asked.texts).toEqual([t('leave.replacesPlan')])
  await expect(notes(page)).toHaveValue(HERE)
  expect(await status(api, slug)).toBe('approved')

  asked.accept = true
  await accept.click()
  await expect(editor(page)).toBeEditable()
  await expect(notes(page)).toHaveValue('Notizen')
  await expect(page.getByText(t('chapter.outdated'))).toHaveCount(0)
})

test('without unsaved input a fix asks only what it always asks, and a correction nothing', async ({ page, api }) => {
  const { slug, issue } = await typedAndAccepted(page, api, 'notes')
  await page.reload()
  const asked = questions(page)
  await issue.getByRole('button', { name: t('chapter.fixIssue'), exact: true }).click()
  expect(asked.texts).toEqual([t('chapter.confirmFix', { number: 1 })])
  await issue.getByRole('button', { name: t('autofix.accept'), exact: true }).click()
  await expect(editor(page)).toBeEditable()
  expect(asked.texts).toHaveLength(1)
  expect(await status(api, slug)).not.toBe('approved')
})

test('a chapter reopened elsewhere meanwhile is shown as it is', async ({ page, api }) => {
  const { slug } = await typedAndAccepted(page, api, 'text')
  await page.reload()
  await expect(button(page, t('chapter.reopen'))).toBeEnabled()
  await api.call('POST', `${url(slug)}/reopen`)
  await button(page, t('chapter.reopen')).click()
  await expect(editor(page)).toBeEditable()
  await expect(button(page, t('chapter.reopen'))).toHaveCount(0)
})

const outdated = (page: Page) => page.getByText(t('chapter.outdated'))

test('a fix started in a second tab keeps unsaved notes here', async ({ page, api, context }) => {
  const { slug, input, issueId } = await typedAndAccepted(page, api, 'notes', `${THERE} [langsam]`)
  const tab = await context.newPage()
  tab.on('dialog', (dialog) => void dialog.accept())
  await tab.goto(`${url(slug)}?fix=${issueId}`)
  await expect(tab.locator('.live-text')).toBeVisible()
  // The author comes back while Claude writes: this tab follows (it loads at most once in two seconds)
  await expect(async () => {
    await page.evaluate(`window.dispatchEvent(new Event('focus'))`)
    await expect(page.locator('.live-text')).toBeVisible({ timeout: 500 })
  }).toPass()
  await expect(editor(tab)).toBeEditable({ timeout: 20_000 })
  await expect(outdated(page)).toBeVisible()
  await expect(input).toHaveValue(HERE)
  expect(await status(api, slug)).not.toBe('approved')

  await page.reload()
  await expect(editor(page)).toBeEditable()
  await expect(outdated(page)).toHaveCount(0)
})

test('dismissing a logic issue after the chapter was reopened elsewhere keeps unsaved notes', async ({ page, api }) => {
  const { slug, input, issue } = await typedAndAccepted(page, api, 'notes')
  await api.call('POST', `${url(slug)}/reopen`)
  await issue.getByRole('button', { name: t('chapter.dismissIssue'), exact: true }).click()
  await expect(issue).toHaveCount(0)
  await expect(outdated(page)).toBeVisible()
  await expect(input).toHaveValue(HERE)
})

test('dismissing a logic issue after the chapter was accepted elsewhere keeps unsaved text', async ({ page, api }) => {
  const { slug, input, issue } = await typedAndAccepted(page, api, 'text')
  await button(page, t('chapter.reopen')).click()
  await expect(input).toBeEditable()
  await api.approveChapter(slug, 1)
  await issue.getByRole('button', { name: t('chapter.dismissIssue'), exact: true }).click()
  await expect(issue).toHaveCount(0)
  await expect(button(page, t('chapter.reopen'))).toBeVisible()
  await expect(input).toHaveValue(HERE)
})

test('a fix that fails after it started shows the error of Claude', async ({ page, api }) => {
  const { slug, input, issue, issueId } = await typedAndAccepted(page, api, 'notes')
  await page.route(`**/api${url(slug)}/issues/${issueId}/fix`, async (route) => {
    const events = [{ type: 'started', at: '2026-01-01T00:00:00Z' }, { type: 'error', code: 'llm.refused', params: {} }]
    await route.fulfill({ contentType: 'text/event-stream', body: events.map((e) => `data: ${JSON.stringify(e)}\n\n`).join('') })
  })
  // As the backend reports it once the job has failed: seen only when the chapter was loaded again
  const unfinished = { status: 'failed', stored: false, error: { code: 'llm.refused', params: {} } }
  await page.route(`**/api${url(slug)}`, async (route) => {
    const response = await route.fetch()
    await route.fulfill({ response, json: { ...(await response.json()), unfinished } })
  })
  questions(page).accept = true
  await issue.getByRole('button', { name: t('chapter.fixIssue'), exact: true }).click()
  await expect(page.getByText(t('chapter.unfinished.failed', { error: t('errors.llm.refused') }))).toBeVisible()
  await expect(page.getByText(t('errors.chapter.locked', { number: 1 }))).toBeHidden()
  await expect(input).toHaveValue(HERE)
})

test('a correction that changes only another chapter asks nothing', async ({ page, api }) => {
  type Fix = { status: string; previews: { chapter: number }[] }
  const elsewhere = (fix: Fix, state = fix.status) => ({ ...fix, status: state, previews: fix.previews.map((p) => ({ ...p, chapter: 2 })) })
  let fix: Fix | undefined
  await page.route('**/api/projects/*/autofix/issues/*', async (route) => {
    const response = await route.fetch()
    fix = (await response.json()) as Fix
    await route.fulfill({ response, json: elsewhere(fix) })
  })
  await page.route('**/api/projects/*/autofix/fixes/*/accept', (route) => route.fulfill({ json: elsewhere(fix!, 'accepted') }))
  const { input, issue } = await typedAndAccepted(page, api, 'notes')
  await expect(issue.getByText(t('autofix.inChapter', { number: 2 }))).toBeVisible()
  const asked = questions(page)
  await issue.getByRole('button', { name: t('autofix.accept'), exact: true }).click()
  await expect(issue.getByText(t('autofix.status.accepted'), { exact: true })).toBeVisible()
  await expect(input).toHaveValue(HERE)
  expect(asked.texts).toEqual([])
})

test('the hint above the corrections says how to save text kept in an accepted chapter', async ({ page, api }) => {
  await typedAndAccepted(page, api, 'text')
  await expect(page.getByText(t('autofix.unsavedAccepted'))).toBeVisible()
  await button(page, t('chapter.reopen')).click()
  await expect(page.getByText(t('autofix.unsaved'))).toBeVisible()
  await expect(page.getByText(t('autofix.unsavedAccepted'))).toBeHidden()
})

test('a fix the author agreed to shows its text although the connection broke', async ({ page, api }) => {
  const { slug, issue, issueId } = await typedAndAccepted(page, api, 'notes', `${THERE} [langsam]`)
  await page.route(`**/api${url(slug)}/issues/${issueId}/fix`, async (route) => {
    void route.fetch().catch(() => undefined) // The job goes on in the backend
    await expect.poll(async () => (await api.call<{ running: string | null }>('GET', url(slug))).running).toBe('draft')
    await route.fulfill({ contentType: 'text/event-stream', body: 'data: {"type":"started","at":"2026-01-01T00:00:00Z"}\n\n' })
  })
  questions(page).accept = true
  await issue.getByRole('button', { name: t('chapter.fixIssue'), exact: true }).click()
  await expect(editor(page)).toBeEditable({ timeout: 20_000 })
  const { content } = await api.call<{ content: string }>('GET', url(slug))
  expect(content).not.toContain('Im anderen Tab')
  await expect(editor(page)).toHaveValue(content)
  await expect(outdated(page)).toHaveCount(0)
})

test('a check leaves a page that keeps unsaved notes as it is', async ({ page, api }) => {
  const { slug, input, issue } = await typedAndAccepted(page, api, 'notes')
  await api.call('POST', `${url(slug)}/reopen`)
  await issue.getByRole('button', { name: t('chapter.dismissIssue'), exact: true }).click()
  await expect(outdated(page)).toBeVisible()
  const loaded = page.waitForResponse((r) => r.url().endsWith(`/api${url(slug)}`) && r.request().method() === 'GET')
  await button(page, t('check.run')).click()
  await loaded
  await expect(button(page, t('check.again'))).toBeEnabled()
  await expect(outdated(page)).toBeVisible()
  await expect(button(page, t('chapter.reopen'))).toBeVisible()
  await expect(input).toHaveValue(HERE)
})

test('rejecting a proposal keeps what was typed for an issue that was dismissed elsewhere', async ({ page, api }) => {
  const { slug, issue, issueId } = await typedAndAccepted(page, api, 'notes')
  await api.call('POST', `/projects/${slug}/bible`, { type: 'place', name: 'Skarvik', description: 'Ein Hafen.', status: 'proposed', first_chapter: 1 })
  await api.call('POST', `${url(slug)}/reopen`)
  await page.reload()
  const instruction = issue.getByPlaceholder(t('autofix.instructionAgain'))
  await instruction.fill('Nur der erste Satz.')
  await api.call('POST', `/projects/${slug}/chapters/issues/${issueId}/dismiss`)
  await page.getByRole('tab', { name: new RegExp(`^${t('chapter.proposals')}`) }).click()
  const proposal = page.locator('.entity-list').getByRole('listitem').filter({ hasText: 'Skarvik' })
  await proposal.getByRole('button', { name: t('chapter.reject'), exact: true }).click()
  await expect(outdated(page)).toBeVisible()
  await expect(instruction).toHaveValue('Nur der erste Satz.')
})
