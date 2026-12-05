// Live: the translation of an accepted German chapter through glossary and Batch API is English
// and keeps the names. Replaces the translation part of TD-008 (#116).
// The Batch API usually answers within minutes, at most within an hour.
import { CHAPTER_1, OUTLINE, SCRIPT } from './story.ts'
import { CAP_USD, ENGLISH, GERMAN, countWords, expect, t, tPattern, test, words } from './fixtures.ts'

test('translate an accepted chapter into English', async ({ page, api }) => {
  test.setTimeout(75 * 60_000)
  const slug = await api.liveProject('Live: Übersetzung', SCRIPT)
  await api.prepareScript(slug)
  await api.plan(slug, OUTLINE.slice(0, 1))
  await api.writeAndApprove(slug, 1, CHAPTER_1)
  const translation = await api.call<{ slug: string }>('POST', `/projects/${slug}/translations`)
  await api.call('PUT', `/projects/${translation.slug}/costs/budget`, { limit_usd: CAP_USD })

  await page.goto(`/projects/${translation.slug}/translation`)
  const start = page.getByRole('button', { name: t('translation.start') })
  await page.getByRole('button', { name: t('translation.generateGlossary') }).click()
  await expect(page.getByRole('button', { name: t('translation.regenerateGlossary') })).toBeVisible({
    timeout: 5 * 60_000,
  })
  const confirmAll = page.getByRole('button', { name: tPattern('translation.confirmAll') })
  if (await confirmAll.isVisible()) await confirmAll.click()
  await expect(start).toBeEnabled()
  await start.click()

  // Wait for the batch, refreshing every minute.
  const ended = page.getByText(t('translation.ended'))
  const refresh = page.getByRole('button', { name: t('translation.refresh') })
  await expect(async () => {
    if (await refresh.isVisible()) await refresh.click()
    await expect(ended).toBeVisible({ timeout: 5_000 })
  }).toPass({ intervals: [60_000], timeout: 70 * 60_000 })

  const english = await api.content(translation.slug, 1)
  expect(words(english)).toBeGreaterThan(words(CHAPTER_1) * 0.7)
  expect(countWords(english, ENGLISH)).toBeGreaterThan(3 * countWords(english, GERMAN))
  for (const name of ['Mara', 'Jonas', 'Skarvik']) expect(english).toContain(name)
  expect(english).toMatch(/^\s*(\*\s*){3}\s*$/m)
})
