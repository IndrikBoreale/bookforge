// Plot variants (M31): branch a volume at chapter 2, write there with the offline fake, and see
// that the shared chapter is locked, the series is only read, both versions can be compared and the
// original stays as it was. Then a shared chapter changes in the original and is taken over, and
// both variants are discarded.
import type { Page } from '@playwright/test'
import { expect, t, test } from './fixtures.ts'

const NAME = 'Mara flieht'
const steps = (page: Page) => page.getByRole('navigation', { name: t('workspace.steps.label') })

test('branch a book, write another turn and keep the original', async ({ page, api }) => {
  const title = 'Das Licht von Skarvik'
  const slug = await api.newProject(title)
  await api.prepareScript(slug)
  await api.call('POST', '/series', { title: 'Skarvik-Reihe', from_project: slug })
  const base = `/projects/${slug}`
  for (const [i, name] of ['Der Turm', 'Der Verrat'].entries()) {
    const number = i + 1
    await api.call('POST', `${base}/chapters`, { title: name, brief: 'Notiz' })
    await api.call('PATCH', `${base}/chapters/${number}`, { beats: '1. Szene: Mara am Turm.' })
    await api.call('POST', `${base}/chapters/${number}/plan/approve`)
    await api.call('PUT', `${base}/chapters/${number}/content`, { content: `Original ${number}.` })
    await api.approveChapter(slug, number)
  }

  await page.goto(`${base}/chapters`)
  await page.getByRole('link', { name: t('tabs.variants'), exact: true }).click()
  await expect(page.getByText(t('variants.empty'))).toBeVisible()
  await page.getByRole('textbox', { name: t('variants.name') }).fill(NAME)
  await page.getByRole('combobox', { name: t('variants.from') }).selectOption('2')
  await page.getByRole('button', { name: t('variants.create') }).click()

  // The variant opens; its banner leads back to the original
  await expect(page.getByRole('heading', { name: NAME, level: 1 })).toBeVisible()
  await expect(page).toHaveURL(new RegExp(`${slug}-v1/chapters$`))
  await expect(page.getByText(t('variants.shared', { count: 1, start: 2 }))).toBeVisible()
  const variant = `${base}-v1`

  // Chapter 1 is shared and locked
  await page.goto(`${variant}/chapters/1`)
  await expect(page.getByText(t('variants.chapterShared'))).toBeVisible()
  await expect(page.getByRole('button', { name: t('chapter.reopen') })).toBeHidden()

  await api.call('PATCH', `${variant}/chapters/2`, { brief: 'Mara flieht.' })
  await api.call('POST', `${variant}/chapters`, { title: 'Die Flucht' })

  // Chapter 2 starts with its notes only and is written like any other
  await page.goto(`${variant}/chapters/2`)
  await steps(page).getByRole('button', { name: t('chapter.approvePlan') }).click()
  await steps(page).getByRole('button', { name: t('chapter.write') }).click()
  await expect(steps(page).getByRole('button', { name: t('workspace.steps.runCheck') })).toBeVisible({
    timeout: 30_000,
  })
  await expect(page.getByRole('textbox', { name: t('chapter.text') })).not.toHaveValue(/Original 2/)

  // The series Bible is shown without its actions
  await page.goto(`${variant}/bible`)
  await expect(page.getByText(t('variants.seriesReadOnly'))).toBeVisible()
  await expect(page.getByRole('button', { name: t('series.promoteAll') })).toBeHidden()

  // Compared with the original: chapter 2 differs, chapter 3 is the variant's own
  await page.goto(`${variant}/chapters`)
  await page.getByRole('link', { name: t('variants.compare.with'), exact: true }).click()
  const comparison = page.getByRole('region', {
    name: t('variants.compare.title', { variant: NAME, original: title }),
  })
  const second = comparison.getByRole('group').filter({ hasText: t('chapters.label', { number: 2 }) })
  await expect(second.getByText(t('variants.compare.changed'), { exact: true })).toBeVisible()
  await expect(second.getByText('Mara flieht.', { exact: true })).toBeVisible()
  await expect(comparison.getByText(t('variants.compare.onlyVariant'), { exact: true })).toBeVisible()
  // Texts and reports load only on request
  await expect(second.getByText('Original 2.')).toBeHidden()
  await second.getByRole('button', { name: t('variants.compare.showTexts') }).click()
  await expect(second.getByText('Original 2.')).toBeVisible()
  const differences = second.getByRole('checkbox', { name: t('variants.compare.mark') })
  await differences.check()
  await expect(second.locator('ins').first()).toBeVisible()
  // The original has a report, the variant none: a reading run is not needed to show that
  const verdict = 'Ich konnte nicht aufhören.'
  await page.route(`**/api/projects/${slug}/beta-readers/report`, (route) =>
    route.fulfill({
      json: {
        job_id: 1,
        model: 'm',
        created_at: '2026-01-01T00:00:00Z',
        chapters: [1, 2],
        curves: [
          {
            persona_id: 1,
            name: 'Anna',
            points: [1, 2].map((chapter) => ({ chapter, engagement: 7, would_continue: 'yes' })),
          },
        ],
        personas: [{ persona_id: 1, name: 'Anna', stars: 4, would_recommend: true, would_buy_next: true, review: verdict }],
        twists: [],
        characters: [],
        ending: { payoff: '', open_questions: [] },
        top_findings: [],
      },
    }),
  )
  await comparison.getByRole('button', { name: t('variants.compare.showReports') }).click()
  await expect(comparison.getByText(verdict)).toBeVisible()
  await expect(comparison.getByText(t('variants.compare.noReport'))).toHaveCount(1)

  // The original's own Variants tab opens the same comparison
  await page.goto(`${base}/variants`)
  await page.getByRole('link', { name: t('variants.compare.withNamed', { title: NAME }) }).click()
  await expect(comparison).toBeVisible()

  // Restored as a copy, a backup becomes a second variant
  await page.goto(`${variant}/settings`)
  await page.getByRole('button', { name: t('backup.backupNow') }).click()
  await page.getByRole('button', { name: t('backup.restoreCopy') }).first().click()
  const versions = async () =>
    (await api.call<{ variants: unknown[] }>('GET', `${base}/variants`)).variants.length
  await expect.poll(versions).toBe(2)

  // The original still has its own chapter 2
  await page.goto(`${variant}/variants`)
  await page.getByRole('main').getByRole('link', { name: title, exact: true }).last().click()
  await expect(page.getByRole('heading', { name: title, level: 1 })).toBeVisible()
  await page.goto(`${base}/chapters/2`)
  await expect(page.getByRole('textbox', { name: t('chapter.text') })).toHaveValue('Original 2.')

  // The original changes the shared chapter: the variant says so and takes it over on a click
  await api.call('POST', `${base}/chapters/2/reopen`)
  await api.call('DELETE', `${base}/chapters/2`)
  await api.call('POST', `${base}/chapters/1/reopen`)
  await api.call('PUT', `${base}/chapters/1/content`, { content: 'Original 1, neu.' })
  await page.goto(`${variant}/variants?compare=${slug}-v1`)
  const banner = page.getByText(t('variants.update.banner', { count: 1, numbers: '1' }))
  await expect(banner).toBeVisible()
  const changes = page.getByRole('region', { name: t('variants.update.heading', { title: NAME }), exact: true }).first()
  const take = changes.getByRole('button', { name: t('variants.update.run') })
  await expect(take).toBeDisabled() // not approved yet
  await api.approveChapter(slug, 1)
  await page.reload()
  await expect(comparison).toBeVisible()
  await take.click()
  await expect(page.getByRole('status').getByText(t('variants.update.done', { title: NAME }))).toBeVisible()
  await expect(banner).toBeHidden()
  await expect(comparison).toBeVisible()
  await page.goto(`${variant}/chapters/1`)
  await expect(page.getByRole('textbox', { name: t('chapter.text') })).toHaveValue('Original 1, neu.')

  // Discarding the open variant leads back to the original, on a narrow window too
  await page.setViewportSize({ width: 400, height: 800 })
  await page.goto(`${variant}/variants`)
  const discard = page.getByRole('button', { name: t('variants.discard.named', { title: NAME }) })
  const row = page.getByRole('row').filter({ hasText: t('variants.current') })
  await row.getByRole('button', { name: t('variants.discard.named', { title: NAME }) }).click()
  await expect(page).toHaveURL(new RegExp(`${slug}/variants$`))
  await expect(page.getByRole('heading', { name: title, level: 1 })).toBeVisible()
  await expect(page.getByRole('status').getByText(/_pre-discard\.bookforge\.zip/)).toBeVisible()
  await expect(discard).toHaveCount(1)
  await discard.click()
  await expect(page.getByText(t('variants.empty'))).toBeVisible()
})
