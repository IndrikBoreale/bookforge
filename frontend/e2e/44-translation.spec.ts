// The Translation tab: what a batch translation sends, and what it leaves out.
import type { Page } from '@playwright/test'
import { type Api, expect, t, test } from './fixtures.ts'

/** A translation of a book with two chapters, both translated by a batch. */
async function translated(api: Api): Promise<string> {
  const source = await api.newProject('Zweimal bezahlt')
  for (const number of [1, 2]) {
    const path = `/projects/${source}/chapters`
    await api.call('POST', path, { title: `Kapitel ${number}`, brief: 'Notiz' })
    await api.call('POST', `${path}/${number}/plan/approve`)
    await api.call('PUT', `${path}/${number}/content`, { content: 'Mara hielt das Licht am Brennen.' })
    await api.approveChapter(source, number)
  }
  const { slug } = await api.call<{ slug: string }>('POST', `/projects/${source}/translations`)
  await api.call('POST', `/projects/${slug}/translation/start`)
  await ended(api, slug)
  return slug
}

async function ended(api: Api, slug: string) {
  const job = () => api.call<{ status: string }>('GET', `/projects/${slug}/translation/job`)
  await expect.poll(async () => (await job()).status).toBe('ended')
}

const startButton = (page: Page) => page.getByRole('button', { name: t('translation.startAgain') })

test('a chapter approved in the translation is left out, and nothing starts without one', async ({ page, api }) => {
  const slug = await translated(api)
  await api.call('POST', `/projects/${slug}/chapters/1/approve`)
  await page.goto(`/projects/${slug}/translation`)
  await expect(page.getByText(t('translation.translateIntro', { n: 1 }))).toBeVisible()
  await expect(page.getByText(t('translation.leftOut_one', { count: 1 }))).toBeVisible()

  const answer = page.waitForResponse((response) => response.url().endsWith('/translation/start'))
  await startButton(page).click()
  expect(Object.keys((await (await answer).json()).chapters)).toEqual(['2'])
  await ended(api, slug)

  await api.call('POST', `/projects/${slug}/chapters/2/approve`)
  await page.reload()
  await expect(page.getByText(t('translation.leftOut_other', { count: 2 }))).toBeVisible()
  await expect(startButton(page)).toBeDisabled()

  // Unless the last batch failed: Claude may have its results again, and they are paid already
  await page.route(`**/api/projects/${slug}/translation`, async (route) => {
    const response = await route.fetch()
    const overview = await response.json()
    await route.fulfill({ response, json: { ...overview, job: { ...overview.job, status: 'failed' } } })
  })
  await page.reload()
  await expect(page.getByText(t('translation.failedText'))).toBeVisible()
  await expect(startButton(page)).toBeEnabled()
})
