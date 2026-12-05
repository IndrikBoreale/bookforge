// Live: script analysis with the real Claude finds the named characters and the place, and the
// recognised names go into the Story Bible. Replaces the analysis part of TD-005 (#113).
import { CHARACTERS, SCRIPT } from './story.ts'
import { expect, t, test, tPattern } from './fixtures.ts'

type Review = {
  analysis: { extraction: { entities: { type: string; name: string }[]; plot_points: string[] } }
}

test('analyse a script and find its characters', async ({ page, api }) => {
  const slug = await api.liveProject('Live: Skript-Analyse', SCRIPT)
  await page.goto(`/projects/${slug}/script`)
  await page.getByRole('button', { name: t('scriptReview.analyze') }).click()
  await expect(page.getByRole('button', { name: t('scriptReview.reanalyze') })).toBeEnabled({
    timeout: 5 * 60_000,
  })

  const review = await api.call<Review>('GET', `/projects/${slug}/script-review`)
  const { entities, plot_points } = review.analysis.extraction
  const characters = entities.filter((e) => e.type === 'character').map((e) => e.name)
  for (const name of CHARACTERS) {
    expect(characters.some((found) => found.includes(name.split(' ')[0])), name).toBeTruthy()
  }
  expect(entities.some((e) => e.name.includes('Skarvik'))).toBeTruthy()
  expect(plot_points.length).toBeGreaterThan(1)

  // The recognised names go into the Story Bible.
  await page.getByRole('button', { name: t('scriptReview.selectAll') }).click()
  await page.getByRole('button', { name: tPattern('scriptReview.adopt', 'other') }).click()
  await expect(page.getByText(tPattern('scriptReview.adopted'))).toBeVisible()
  await page.getByRole('link', { name: t('tabs.bible') }).click()
  for (const name of CHARACTERS) await expect(page.getByText(name).first()).toBeVisible()
})
