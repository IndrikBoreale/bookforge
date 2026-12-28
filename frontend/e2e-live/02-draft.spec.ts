// Live: a chapter drafted by the real Claude from an approved scene plan reaches most of its word
// target, keeps the scene break and its characters; a passage rewrite replaces the selection.
// Replaces the drafting parts of TD-003 (#111), TD-006 (#114) and TD-023 (#174).
import { OUTLINE, SCENES, SCRIPT } from './story.ts'
import { expect, t, test, words } from './fixtures.ts'

const TARGET = 600

test('draft a chapter from its scene plan and rewrite a passage', async ({ page, api }) => {
  const slug = await api.liveProject('Live: Kapitel schreiben', SCRIPT)
  await api.prepareScript(slug)
  await api.plan(slug, OUTLINE, TARGET)
  await api.call('PATCH', `/projects/${slug}/chapters/1`, { beats: SCENES })
  await api.call('POST', `/projects/${slug}/chapters/1/plan/approve`)

  await page.goto(`/projects/${slug}/chapters/1`)
  const text = page.getByRole('textbox', { name: t('chapter.text') })
  // The step bar carries the chapter's next action, whatever tool panel is open.
  const steps = page.getByRole('navigation', { name: t('workspace.steps.label') })
  await steps.getByRole('button', { name: t('chapter.write') }).click()
  // The live writing view (TD-023) shows the text while Claude writes; the editor follows after it.
  const live = page.locator('.live-text')
  await expect(live).toBeVisible()
  await expect(live).not.toHaveText(t('chapter.waiting'), { timeout: 3 * 60_000 })
  // The draft is stored: the next step is the check.
  await expect(steps.getByRole('button', { name: t('workspace.steps.runCheck') })).toBeVisible({
    timeout: 10 * 60_000,
  })
  await expect(text).not.toBeEmpty()

  const draft = await api.content(slug, 1)
  expect(words(draft), 'share of the word target').toBeGreaterThan(TARGET * 0.6)
  expect(draft, 'scene break between the two scenes').toMatch(/^\s*(\*\s*){3}\s*$/m)
  expect(draft).toContain('Mara')
  expect(draft).toContain('Jonas')
  expect(draft, 'no Markdown headings or notes in the prose').not.toMatch(/^#{1,3}\s/m)

  // Passage rewrite of the first line (TD-003): the variant replaces the selection.
  const passage = await text.inputValue()
  await text.click()
  await page.keyboard.press('Control+Home')
  await page.keyboard.press('Shift+End')
  await page.getByRole('button', { name: t('passage.rewrite') }).click()
  const accept = page.getByRole('button', { name: t('passage.accept'), exact: true })
  await expect(accept).toBeEnabled({ timeout: 3 * 60_000 })
  await accept.click()
  await expect(text).not.toHaveValue(passage)
  expect(await api.content(slug, 1), 'the rewrite is stored').not.toBe(draft)
})
