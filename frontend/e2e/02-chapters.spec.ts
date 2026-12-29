// The chapter workflow on a book of its own: scene plan and clarifying questions (chapter 3),
// streamed draft, revision, craft review and passage rewrite (chapter 2), check and approval
// (chapter 1). Covers TD-003, TD-006, TD-023, TD-024 and TD-034 as far as the fake allows.
import type { Page } from '@playwright/test'
import { type Api, expect, openFromRail, t, tPattern, test } from './fixtures.ts'

// Set by the first test. A retry runs the whole block again and so writes a new book: the old one
// has its chapters approved already.
let slug: string
const chapter = (page: Page, number: number) => page.goto(`/projects/${slug}/chapters/${number}`)
// The step bar above the chapter carries the current step's main action (M30)
const steps = (page: Page) => page.getByRole('navigation', { name: t('workspace.steps.label') })
// Tools open as tabs of the rail next to the editor, one at a time (M30)
const tool = (page: Page, key: string) => page.getByRole('tab', { name: t(key) }).click()

// Chapters are written in order (chapter 2 needs chapter 1 accepted), so the tests build on
// each other.
test.describe.configure({ mode: 'serial' })

/** Chapter 1 drafted, the scene plan of chapter 2 approved, chapter 3 planned. */
async function newBook(api: Api): Promise<string> {
  const slug = await api.newProject('Kapitelfolge')
  await api.prepareScript(slug)
  const base = `/projects/${slug}`
  const entries = ['Das Feuer', 'Fremde Segel', 'Die Graue Laterne'].map((title) => ({
    title,
    goal: title,
    events: title,
    pov: 'Mara',
  }))
  await api.call('PUT', `${base}/outline`, { entries, target_chapters: entries.length })
  await api.call('POST', `${base}/chapters/planning`)
  for (const n of [1, 2]) {
    await api.call('POST', `${base}/chapters/${n}/beats`)
    await api.call('POST', `${base}/chapters/${n}/plan/approve`)
  }
  const content = 'Mara Lindqvist hält das Licht allein.'
  await api.call('PUT', `${base}/chapters/1/content`, { content })
  return slug
}

test('check a drafted chapter and approve it', async ({ page, api }) => {
  slug = await newBook(api)
  await chapter(page, 1)
  const approve = steps(page).getByRole('button', { name: t('chapter.approve') })
  const check = steps(page).getByRole('button', { name: t('workspace.steps.runCheck') })
  // Either button shows that the chapter has loaded: before that, both are missing anyway
  await expect(check.or(approve)).toBeVisible()
  await expect(approve).toBeHidden()
  // The step action opens the check panel and runs the check; approval is the next step
  await check.click()
  await expect(page.getByRole('button', { name: t('check.again') })).toBeVisible()
  await expect(page).toHaveURL(/panel=check/)
  await approve.click()
  await expect(page.getByRole('button', { name: t('chapter.reopen') })).toBeVisible()
  await expect(page.getByRole('heading', { name: t('chapter.summary') })).toBeVisible()
})

test('generate, rearrange and approve a scene plan, then answer clarifying questions', async ({
  page,
}) => {
  await chapter(page, 3)
  await page.getByRole('button', { name: t('chapter.generateBeats') }).click()
  await expect(page.getByRole('button', { name: t('chapter.regenerateBeats') })).toBeEnabled()

  // Scene board (TD-034): scene 2 gets a new title and moves to the front.
  // The board's cards (class names, as the cards have no accessible name of their own).
  const cards = page.locator('.scene-cards > .scene-card:not(.scene-add)')
  await page.getByRole('button', { name: t('storyOverview.board.edit', { n: 2 }) }).click()
  await page.getByRole('textbox', { name: t('storyOverview.scene.title') }).fill('Die Laterne')
  await page.getByRole('button', { name: t('storyOverview.board.earlier') }).click()
  await page.getByRole('button', { name: t('storyOverview.board.done') }).click()
  await expect(cards.first().getByRole('strong')).toHaveText('Die Laterne')
  await page.getByRole('button', { name: t('common.save'), exact: true }).click()
  await steps(page).getByRole('button', { name: t('chapter.approvePlan') }).click()
  // The approved plan makes room for the text; it opens from the tool rail (M33)
  await openFromRail(page, 'plan')
  await expect(page.getByText(t('chapter.planLocked'))).toBeVisible()
  await page.reload()
  await expect(cards.first().getByRole('strong')).toHaveText('Die Laterne')

  // Clarifying questions (TD-024): answer each with its first option.
  await page.getByRole('button', { name: t('clarify.ask') }).click()
  const options = page.getByRole('radiogroup', { name: t('clarify.options') })
  await expect(options.first()).toBeVisible()
  while ((await options.count()) > 0) {
    const before = await options.count()
    await options.first().getByRole('radio').first().click()
    await page.getByRole('button', { name: t('clarify.save'), exact: true }).first().click()
    await expect(options).toHaveCount(before - 1)
  }
  await expect(page.getByText(t('clarify.allAnswered'))).toBeVisible()
})

test('draft a chapter live, revise it and review its craft', async ({ page, api }) => {
  await chapter(page, 2)
  const text = page.getByRole('textbox', { name: t('chapter.text') })
  await steps(page).getByRole('button', { name: t('chapter.write') }).click()
  // The streamed draft fills the editor (TD-023), then the chapter can be checked.
  await expect(steps(page).getByRole('button', { name: t('workspace.steps.runCheck') })).toBeVisible({
    timeout: 30_000,
  })
  await expect(text).not.toBeEmpty()
  await expect(page.getByText(t('chapter.noText'))).toBeHidden()

  // Revision with feedback creates a second version (TD-003).
  await tool(page, 'chapter.revise')
  await page.getByPlaceholder(t('chapter.feedbackPlaceholder')).fill('Mehr Spannung in Szene 2.')
  await page.getByRole('button', { name: t('chapter.rewrite') }).click()
  // The tool is hidden while the text streams in, so only the end of the rewrite can be waited for:
  // the feedback is cleared with it, which turns the button off.
  await expect(page.getByRole('button', { name: t('chapter.rewrite') })).toBeDisabled({ timeout: 30_000 })
  await expect(page.getByRole('button', { name: t('chapter.rewriteFresh') })).toBeEnabled()
  await tool(page, 'chapter.versions')
  // Visible only: hidden info tip texts also mention versions
  await expect(page.getByText(tPattern('chapter.version')).filter({ visible: true }).nth(1)).toBeVisible()

  // The chapter is far below its word target: "Expand" lengthens it (TD-019).
  // The fake always writes the same text, so the new version shows it, not the word count.
  const versions = async () =>
    (await api.call<{ versions: unknown[] }>('GET', `/projects/${slug}/chapters/2`)).versions.length
  const before = await versions()
  const expand = page.getByRole('button', { name: t('lengthLimits.expand') })
  await expand.click()
  await expect.poll(versions, { timeout: 30_000 }).toBe(before + 1)
  // The page shows it too: otherwise the next save would bring the old text back
  await expect(page.locator('.version-list').getByRole('listitem')).toHaveCount(before + 1)
  await expect(expand).toBeEnabled()

  // Craft review (TD-003).
  await tool(page, 'craft.heading')
  await page.getByRole('button', { name: t('craft.review') }).click()
  await expect(page.getByRole('button', { name: t('craft.reviewAgain') })).toBeVisible()

  // Passage rewrite of a selected passage (TD-003): the variant replaces the selection.
  const passage = await text.inputValue()
  await text.click()
  await page.keyboard.press('Control+Home')
  await page.keyboard.press('Shift+End')
  await page.getByRole('button', { name: t('passage.rewrite') }).click()
  await page.getByRole('button', { name: t('passage.accept'), exact: true }).click()
  await expect(text).not.toHaveValue(passage)
})

test('let the autopilot write the next chapter', async ({ page, api }) => {
  // Chapter 3 (plan approved above) can be written once chapter 2 is accepted.
  await api.approveChapter(slug, 2)
  await chapter(page, 3)
  await openFromRail(page, 'more')
  await tool(page, 'autopilot.heading')
  await page.getByRole('button', { name: t('autopilot.startDraft') }).click()
  await expect(page.getByText(t('autopilot.approveHint'))).toBeVisible({ timeout: 45_000 })
  await expect(page.getByRole('textbox', { name: t('chapter.text') })).not.toBeEmpty()
})
