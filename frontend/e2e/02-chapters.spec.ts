// The chapter workflow on the seeded demo: scene plan and clarifying questions (chapter 3),
// streamed draft, revision, craft review and passage rewrite (chapter 2), check and approval
// (chapter 1). Covers TD-003, TD-006, TD-023, TD-024 and TD-034 as far as the fake allows.
import type { Page } from '@playwright/test'
import { DEMO, expect, t, tPattern, test } from './fixtures.ts'

const chapter = (page: Page, number: number) =>
  page.goto(`/projects/${DEMO.project}/chapters/${number}`)

// Chapters are written in order (chapter 2 needs chapter 1 accepted), so the tests build on
// each other.
test.describe.configure({ mode: 'serial' })

test('check a drafted chapter and approve it', async ({ page }) => {
  await chapter(page, 1)
  const approve = page.getByRole('button', { name: t('chapter.approve') })
  await expect(approve).toBeDisabled()
  await page.getByRole('button', { name: t('check.run') }).click()
  await expect(page.getByRole('button', { name: t('check.again') })).toBeVisible()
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
  await page.getByRole('button', { name: t('chapter.approvePlan') }).click()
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

test('draft a chapter live, revise it and review its craft', async ({ page }) => {
  await chapter(page, 2)
  const text = page.getByRole('textbox', { name: t('chapter.text') })
  await page.getByRole('button', { name: t('chapter.write') }).click()
  // The streamed draft fills the editor (TD-023), then the chapter can be checked.
  await expect(page.getByRole('button', { name: t('check.run') })).toBeVisible({ timeout: 30_000 })
  await expect(text).not.toBeEmpty()
  await expect(page.getByText(t('chapter.noText'))).toBeHidden()

  // Revision with feedback creates a second version (TD-003).
  await page.getByPlaceholder(t('chapter.feedbackPlaceholder')).fill('Mehr Spannung in Szene 2.')
  await page.getByRole('button', { name: t('chapter.rewrite') }).click()
  await expect(page.getByRole('button', { name: t('chapter.rewrite') })).toBeDisabled()
  await expect(page.getByRole('button', { name: t('chapter.rewriteFresh') })).toBeEnabled({
    timeout: 30_000,
  })
  await page.getByRole('button', { name: t('chapter.versions') }).click()
  // Visible only: hidden info tip texts also mention versions
  await expect(page.getByText(tPattern('chapter.version')).filter({ visible: true }).nth(1)).toBeVisible()

  // The chapter is far below its word target: "Expand" lengthens it (TD-019).
  const words = page.getByText(tPattern('chapter.wordsOfTarget'))
  const shortVersion = await words.textContent()
  await page.getByRole('button', { name: t('lengthLimits.expand') }).click()
  await expect(words).not.toHaveText(shortVersion ?? '', { timeout: 30_000 })

  // Craft review (TD-003).
  await page.getByRole('button', { name: t('craft.heading') }).click()
  await page.getByRole('button', { name: t('craft.review') }).click()
  await expect(page.getByRole('button', { name: t('craft.reviewAgain') })).toBeVisible()

  // Passage rewrite of a selected passage (TD-003): the variant replaces the selection.
  const before = await text.inputValue()
  await text.click()
  await page.keyboard.press('Control+Home')
  await page.keyboard.press('Shift+End')
  await page.getByRole('button', { name: t('passage.rewrite') }).click()
  await page.getByRole('button', { name: t('passage.accept'), exact: true }).click()
  await expect(text).not.toHaveValue(before)
})

test('let the autopilot write the next chapter', async ({ page, api }) => {
  // Chapter 3 (plan approved above) can be written once chapter 2 is accepted.
  await api.approveChapter(DEMO.project, 2)
  await chapter(page, 3)
  await page.getByRole('button', { name: t('autopilot.heading') }).click()
  await page.getByRole('button', { name: t('autopilot.startDraft') }).click()
  await expect(page.getByText(t('autopilot.approveHint'))).toBeVisible({ timeout: 45_000 })
  await expect(page.getByRole('textbox', { name: t('chapter.text') })).not.toBeEmpty()
})
