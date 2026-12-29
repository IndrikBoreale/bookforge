// The cost display in the sidebar follows what is open and stays up to date (M33).
import type { Page } from '@playwright/test'
import { DEMO, expect, pollUntil, t, tPattern, test, volumeAction, type Api } from './fixtures.ts'

type Kind = 'book' | 'series' | 'all'
/** The display; its name is the label, the amount and the budget. */
const display = (page: Page, kind: Kind) =>
  page.getByRole('complementary').getByRole('link', { name: new RegExp(`^${t(`shell.cost.${kind}`)}`) })
const usd = (value: number) =>
  new Intl.NumberFormat('de', {
    style: 'currency',
    currency: 'USD',
    ...(value > 0 && value < 0.01 ? { maximumSignificantDigits: 2 } : { minimumFractionDigits: 2, maximumFractionDigits: 2 }),
  }).format(value)
const named = (kind: Kind, value: number) => `${t(`shell.cost.${kind}`)}: ${usd(value)}`

const spentOnBook = async (api: Api, slug: string) =>
  (await api.call<{ total: { cost_usd: number } }>('GET', `/projects/${slug}/costs`)).total.cost_usd
const spentOnSeries = async (api: Api, slug: string) =>
  (await api.call<{ cost_usd: number }>('GET', `/series/${slug}/costs`)).cost_usd

/** A series with one volume that has an accepted chapter, so its recap can be written. */
async function seriesWithChapter(api: Api) {
  const volume = await api.newProject('Band eins')
  await api.call('POST', `/projects/${volume}/chapters`, { title: 'Eins' })
  await api.call('PUT', `/projects/${volume}/chapters/1/content`, { content: 'Mara hielt das Licht. Der Nebel kam näher.' })
  await api.approveChapter(volume, 1)
  const { slug } = await api.call<{ slug: string }>('POST', '/series', { title: `Reihe ${volume}`, from_project: volume })
  return { volume, series: slug }
}

test('it shows the open book, the open series or all books and leads to the details', async ({ page, api }) => {
  await api.call('PUT', `/projects/${DEMO.project}/costs/budget`, { limit_usd: 40 })
  try {
    await page.goto(`/projects/${DEMO.project}/chapters`)
    const book = display(page, 'book')
    await expect(book).toHaveAccessibleName(
      `${named('book', await spentOnBook(api, DEMO.project))} ${t('shell.cost.ofBudget', { limit: usd(40) })}`,
    )
    await book.click()
    await expect(page).toHaveURL(new RegExp(`/projects/${DEMO.project}/costs$`))
  } finally {
    await api.call('PUT', `/projects/${DEMO.project}/costs/budget`, { limit_usd: null })
  }

  await page.goto(`/series/${DEMO.series}`)
  await expect(display(page, 'series')).toHaveAccessibleName(named('series', await spentOnSeries(api, DEMO.series)))
  await display(page, 'series').click()
  await expect(page).toHaveURL(new RegExp(`/series/${DEMO.series}#costs$`))
  await expect(page.getByText(t('series.costTotal'))).toBeInViewport()

  await page.goto('/')
  await expect(display(page, 'all')).toHaveAccessibleName(new RegExp(`^${t('shell.cost.all')}: \\d`))
  await display(page, 'all').click()
  await expect(page).toHaveURL(/\/costs$/)
})

test('a recap written on the series page raises the series, its volume and the display at once', async ({ page, api }) => {
  const { volume, series } = await seriesWithChapter(api)
  const before = await spentOnSeries(api, series)
  await page.goto(`/series/${series}`)
  await expect(display(page, 'series')).toHaveAccessibleName(named('series', before))
  const row = page.getByRole('listitem').filter({ hasText: 'Band eins' })
  await volumeAction(row, 'series.recap')
  await row.getByRole('button', { name: t('series.generateSummary') }).click()
  await expect(display(page, 'series')).not.toHaveAccessibleName(named('series', before))
  const after = await spentOnSeries(api, series)
  expect(after).toBeGreaterThan(before)
  expect(await spentOnBook(api, volume)).toBeCloseTo(after, 10)
  await expect(display(page, 'series')).toHaveAccessibleName(named('series', after))
  await expect(row).toContainText(t('series.cost', { cost: usd(after) }))
})

test('a used-up budget of the volume asks before the recap is written', async ({ page, api }) => {
  const { volume, series } = await seriesWithChapter(api)
  await api.call('PUT', `/projects/${volume}/costs/budget`, { limit_usd: 0 })
  const before = await spentOnSeries(api, series)
  const asked: string[] = []
  let accept = false
  page.removeAllListeners('dialog')
  page.on('dialog', (dialog) => {
    asked.push(dialog.message())
    void (accept ? dialog.accept() : dialog.dismiss())
  })
  await page.goto(`/series/${series}`)
  const row = page.getByRole('listitem').filter({ hasText: 'Band eins' })
  await volumeAction(row, 'series.recap')
  const write = row.getByRole('button', { name: t('series.generateSummary') })
  await write.click()
  await expect(page.getByText(tPattern('errors.costs.budget_exceeded'))).toBeVisible()
  expect(asked).toEqual([expect.stringMatching(tPattern('costs.budgetConfirm'))])
  expect(await spentOnSeries(api, series)).toBe(before)

  accept = true
  await write.click()
  await expect(row.getByText(t('series.noSummary'))).toBeHidden()
  expect(asked).toHaveLength(2)
  expect(await spentOnSeries(api, series)).toBeGreaterThan(before)
})

test('it follows a background job that the page did not start', async ({ page, api }) => {
  const slug = await api.newProject('Im Hintergrund')
  await api.prepareScript(slug)
  // Enough scene plans to change the amount by more than it is rounded
  for (const title of ['Eins', 'Zwei', 'Drei', 'Vier']) await api.call('POST', `/projects/${slug}/chapters`, { title })
  const before = named('book', await spentOnBook(api, slug))
  await page.clock.install()
  await page.goto(`/projects/${slug}/chapters`)
  await expect(display(page, 'book')).toHaveAccessibleName(before)
  await api.call('POST', `/projects/${slug}/chapters/planning/beats`)
  await pollUntil(page, () =>
    expect(display(page, 'book')).not.toHaveAccessibleName(before, { timeout: 500 }),
  )
  await pollUntil(page, async () =>
    expect(display(page, 'book')).toHaveAccessibleName(named('book', await spentOnBook(api, slug)), { timeout: 500 }),
  )
})

test('an unknown amount is a dash, and the last known one stays when loading fails', async ({ page, api }) => {
  const { volume, series } = await seriesWithChapter(api)
  const path = `**/api/projects/${volume}/costs`
  await page.route(path, (route) => route.abort())
  await page.goto(`/projects/${volume}/chapters`)
  await expect(display(page, 'book')).toHaveAccessibleName(`${t('shell.cost.book')}: ${t('shell.cost.unknown')}`)
  await expect(display(page, 'book')).toContainText('–')
  await page.unroute(path)
  await page.reload()
  const spent = named('book', await spentOnBook(api, volume))
  await expect(display(page, 'book')).toHaveAccessibleName(spent)

  await page.goto(`/series/${series}`)
  const known = named('series', await spentOnSeries(api, series))
  await expect(display(page, 'series')).toHaveAccessibleName(known)
  await page.route(`**/api/series/${series}/costs`, (route) => route.abort())
  const failed = page.waitForEvent('requestfailed', (r) => r.url().endsWith(`/series/${series}/costs`))
  const row = page.getByRole('listitem').filter({ hasText: 'Band eins' })
  await volumeAction(row, 'series.recap')
  await row.getByRole('button', { name: t('series.generateSummary') }).click()
  await failed
  await expect(row.getByText(t('series.noSummary'))).toBeHidden()
  await expect(display(page, 'series')).toHaveAccessibleName(known)
})

test('the narrow sidebar shows the amount alone', async ({ page, api }) => {
  await page.setViewportSize({ width: 880, height: 800 })
  // Answered without the backend: the page may ask once more while the test ends
  const costs = await api.call<object>('GET', `/projects/${DEMO.project}/costs`)
  const budget = { limit_usd: 20_000, spent_usd: 12_345.67, remaining_usd: 7654, state: 'ok' }
  await page.route(`**/api/projects/${DEMO.project}/costs`, (route) => route.fulfill({ json: { ...costs, budget } }))
  await page.goto(`/projects/${DEMO.project}/chapters`)
  const amount = display(page, 'book').getByText('12.346')
  await expect(amount).toBeVisible()
  await expect(display(page, 'book').getByText(t('shell.cost.book'))).toBeHidden()
  const [text, sidebar] = [(await amount.boundingBox())!, (await page.getByRole('complementary').boundingBox())!]
  expect(text.x).toBeGreaterThanOrEqual(sidebar.x)
  expect(text.x + text.width).toBeLessThanOrEqual(sidebar.x + sidebar.width)
})
