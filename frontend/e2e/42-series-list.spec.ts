// The volumes of a series as a list (M33): order, recap and removing are in a menu per volume, the
// Series Bible and the settings follow closed.
import type { Page } from '@playwright/test'
import { type Api, expect, t, test, tPattern, unfold, volumeAction } from './fixtures.ts'

type Series = { volumes: string[] }

async function twoVolumes(api: Api) {
  const first = await api.newProject('Band eins')
  const { slug } = await api.call<{ slug: string }>('POST', '/series', { title: `Reihe ${first}`, from_project: first })
  const second = `${first}-zwei`
  await api.call('POST', `/series/${slug}/volumes/next`, { title: 'Band zwei', slug: second })
  return { series: slug, first, second }
}
const row = (page: Page, title: string) =>
  page.getByRole('listitem').filter({ has: page.getByRole('link', { name: title, exact: true }) })
const menuButton = (page: Page, number: number, title: string) =>
  page.getByRole('button', { name: t('series.volumeMenu', { number, title }), exact: true })

test('each volume shows cover, title, state and cost, the rest is closed', async ({ page, api }) => {
  const { series, second } = await twoVolumes(api)
  await api.call('PATCH', `/projects/${second}`, { finished: true })
  await page.goto(`/series/${series}`)
  await expect(row(page, 'Band eins')).toContainText(t('series.chapterCount', { approved: 0, total: 0 }))
  await expect(row(page, 'Band eins')).toContainText(tPattern('series.cost'))
  await expect(row(page, 'Band zwei')).toContainText(t('series.finished'))
  await expect(page.locator('.volume-row .cover-placeholder')).toHaveCount(2)
  await expect(page.getByRole('button', { name: t('bible.add') })).toBeHidden()
  await expect(page.getByRole('button', { name: t('series.delete') })).toBeHidden()
})

test('the menu by keyboard: the ends of the list cannot be moved further', async ({ page, api }) => {
  const { series, first, second } = await twoVolumes(api)
  await page.goto(`/series/${series}`)
  await menuButton(page, 1, 'Band eins').focus()
  await page.keyboard.press('Enter')
  const item = (key: string) => page.getByRole('menuitem', { name: t(key), exact: true })
  await expect(item('series.moveUp')).toBeDisabled()
  await expect(item('series.recap')).toBeFocused()
  await page.keyboard.press('ArrowDown')
  await expect(item('series.moveDown')).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(menuButton(page, 2, 'Band eins')).toBeFocused()
  expect((await api.call<Series>('GET', `/series/${series}`)).volumes).toEqual([second, first])
  await page.keyboard.press('Enter')
  await expect(item('series.moveDown')).toBeDisabled()
  await page.keyboard.press('Escape')
  await expect(menuButton(page, 2, 'Band eins')).toBeFocused()
  await expect(page.getByRole('menu')).toHaveCount(0)
})

test('removing asks and says what happens to the book; refusing changes nothing', async ({ page, api }) => {
  const { series, first, second } = await twoVolumes(api)
  const asked: string[] = []
  let accept = false
  page.removeAllListeners('dialog')
  page.on('dialog', (dialog) => {
    asked.push(dialog.message())
    void (accept ? dialog.accept() : dialog.dismiss())
  })
  await page.goto(`/series/${series}`)
  await volumeAction(row(page, 'Band eins'), 'series.removeVolume')
  expect(asked).toEqual([t('series.confirmRemoveVolume', { title: 'Band eins' })])
  await page.reload()
  await expect(row(page, 'Band eins')).toBeVisible()
  expect((await api.call<Series>('GET', `/series/${series}`)).volumes).toEqual([first, second])

  accept = true
  await volumeAction(row(page, 'Band eins'), 'series.removeVolume')
  await expect(row(page, 'Band eins')).toHaveCount(0)
  expect((await api.call<Series>('GET', `/series/${series}`)).volumes).toEqual([second])
  expect((await api.call<{ series: string | null }>('GET', `/projects/${first}`)).series).toBeNull()
})

test('a typed recap stays while volumes move, and nothing hides it', async ({ page, api }) => {
  const { series } = await twoVolumes(api)
  await page.goto(`/series/${series}`)
  await volumeAction(row(page, 'Band eins'), 'series.recap')
  await row(page, 'Band eins').getByRole('button', { name: t('series.editSummary') }).click()
  const text = row(page, 'Band eins').getByRole('textbox', { name: t('series.editSummary') })
  await text.fill('Getippt')
  await expect(row(page, 'Band eins').getByRole('button', { name: t('series.closeRecap'), exact: true })).toHaveCount(0)
  await volumeAction(row(page, 'Band zwei'), 'series.moveUp')
  await expect(menuButton(page, 2, 'Band eins')).toBeVisible()
  await expect(text).toHaveValue('Getippt')
  await row(page, 'Band eins').getByRole('button', { name: t('common.save') }).click()
  await expect(row(page, 'Band eins').getByText('Getippt')).toBeVisible()
})

test('leaving asks for input in the closed settings of the series and for the title of the next volume', async ({ page, api }) => {
  const { series } = await twoVolumes(api)
  const question = page.getByRole('alertdialog', { name: t('leave.title') })
  const leave = () => page.getByRole('link', { name: t('nav.library'), exact: true }).click()
  await page.goto(`/series/${series}`)
  await unfold(page, 'series.settingsHeading')
  await page.getByRole('textbox', { name: t('series.description') }).fill('Neu')
  await page.getByRole('button', { name: t('series.settingsHeading') }).click()
  await leave()
  await question.getByRole('button', { name: t('leave.stay'), exact: true }).click()
  await expect(question).toBeHidden()
  await page.getByRole('textbox', { name: t('series.nextVolumeTitle') }).fill('Band drei')
  await leave()
  await question.getByRole('button', { name: t('leave.save'), exact: true }).click()
  await expect(page).toHaveURL('/library')
  expect(await api.call('GET', `/series/${series}`)).toMatchObject({ description: 'Neu', volume_info: [{}, {}, { title: 'Band drei' }] })
})

test('the closed sections say what is not saved, and a refused save opens them again', async ({ page, api }) => {
  const { series } = await twoVolumes(api)
  const toggle = (key: string) => page.getByRole('button', { name: new RegExp(`^${t(key)}`) }).and(page.locator('.collapsible-toggle'))
  await page.goto(`/series/${series}`)
  await expect(toggle('series.bibleHeading')).toContainText(t('series.bibleState', { count: 0 }))
  await unfold(page, 'series.bibleHeading')
  await page.getByRole('button', { name: t('bible.add') }).click()
  await page.locator('form.entity-form').getByRole('textbox', { name: t('bible.name') }).fill('Hafen')
  await toggle('series.bibleHeading').click()
  await expect(toggle('series.bibleHeading')).toContainText(t('workspace.rail.unsaved'))
  await unfold(page, 'series.settingsHeading')
  await page.getByRole('textbox', { name: t('series.description') }).fill('Neu')
  await toggle('series.settingsHeading').click()
  await expect(toggle('series.settingsHeading')).toContainText(t('workspace.rail.unsaved'))

  await page.route(`**/api/series/${series}`, (route) => (route.request().method() === 'PATCH' ? route.abort() : route.fallback()))
  await page.getByRole('link', { name: t('nav.library'), exact: true }).click()
  await page.getByRole('alertdialog', { name: t('leave.title') }).getByRole('button', { name: t('leave.save'), exact: true }).click()
  await expect(page.getByRole('textbox', { name: t('series.description') })).toBeVisible()
  await expect(page.getByRole('textbox', { name: t('series.description') })).toHaveValue('Neu')
  await expect(page).toHaveURL(`/series/${series}`)
})

test('the link in the Story Bible of a volume opens the Series Bible', async ({ page, api }) => {
  const { series, first } = await twoVolumes(api)
  await page.goto(`/projects/${first}/bible`)
  await page.getByRole('main').getByRole('link', { name: t('series.openSeries') }).click()
  await expect(page).toHaveURL(`/series/${series}#series-bible`)
  await expect(page.getByRole('button', { name: t('bible.add') })).toBeVisible()
  await expect(page.getByRole('button', { name: t('series.delete') })).toBeHidden()
})
