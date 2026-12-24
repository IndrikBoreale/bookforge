// Leaving a chapter while Claude rewrites it, apart from the other cases of leaving (24-...): the
// first file, because half a minute of waiting (#438) would otherwise hold up the end of its part.
// Here the other worker goes on with the next tests meanwhile.
import { type Api, expect, t, test } from './fixtures.ts'
import { atBible, browserQuestions, button, load, openForRewrite, question, toBible } from './leaving.ts'

/** The usage of a rewrite is booked when Claude's stream has ended, completely or not. A cancelled
 * one ends only when Python collects its garbage, in CI after about 30 seconds (#438). */
const rewriteEnded = (api: Api, slug: string) =>
  expect
    .poll(
      async () => {
        const costs = await api.call<{ by_action: { key: string }[] }>('GET', `/projects/${slug}/costs`)
        return costs.by_action.some((a) => a.key === 'rewrite')
      },
      { timeout: 40_000 },
    )
    .toBe(true)

test('leaving while Claude writes asks nothing and keeps the last saved version', async ({ page, api }) => {
  const { slug, calls, aborted } = await openForRewrite(page, api, 'Schreiben verlassen')
  const asked = browserQuestions(page)
  const before = await load(api, slug)
  await button(page, t('chapter.rewrite')).click()
  await expect(page.locator('.live-text')).toContainText('Der Wind trug den Geruch')
  await toBible(page, slug).click()
  await atBible(page, slug)
  await expect(question(page)).toBeHidden()
  expect(asked).toEqual([])

  await expect.poll(() => aborted.length).toBe(1)
  expect(calls).toHaveLength(1)
  await rewriteEnded(api, slug)
  expect(await load(api, slug)).toEqual(before)
})
