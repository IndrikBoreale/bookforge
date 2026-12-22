// Relationship graph and places in the Timeline tab: add a relationship, step through the
// chapters, let the offline fake propose more and confirm them; on the seeded demo.
import { DEMO, expect, t, tPattern, test } from './fixtures.ts'
import type { Page } from '@playwright/test'

const base = `/projects/${DEMO.project}`
const openCard = async (page: Page, title: string) => {
  const toggle = page.getByRole('button', { name: title, exact: true })
  if ((await toggle.getAttribute('aria-expanded')) !== 'true') await toggle.click()
}
const removeAll = async (api: { call: <T>(method: string, path: string) => Promise<T> }) => {
  const { relations } = await api.call<{ relations: { id: number }[] }>('GET', `${base}/relations`)
  for (const { id } of relations) await api.call('DELETE', `${base}/relations/${id}`)
}

test.beforeEach(async ({ api }) => {
  const { status } = await api.call<{ status: string }>('GET', `${base}/chapters/1`)
  await api.approveChapter(DEMO.project, 1)
  if (status !== 'approved') {
    // The approval proposes relationships in the background; wait before cleaning up
    const count = async () => (await api.call<{ relations: unknown[] }>('GET', `${base}/relations`)).relations.length
    await expect.poll(count).toBeGreaterThan(0)
  }
  await removeAll(api)
})
test.afterEach(({ api }) => removeAll(api))

test('follow a relationship through the chapters and confirm proposals', async ({ page }) => {
  await page.goto(`${base}/timeline`)
  await openCard(page, t('relations.title'))
  const form = page.locator('.relation-list form').last()
  const add = async (kind: string, chapter: number) => {
    await form.getByRole('combobox', { name: t('relations.a'), exact: true }).selectOption('Mara Lindqvist')
    await form.getByRole('combobox', { name: t('relations.b'), exact: true }).selectOption('Jonas Brekke')
    await form.getByRole('combobox', { name: t('relations.kindLabel') }).selectOption(kind)
    await form.getByRole('spinbutton', { name: t('relations.from') }).fill(String(chapter))
    await form.getByRole('button', { name: t('relations.add') }).click()
    // Saved, and the form is empty again
    await expect(form.getByRole('combobox', { name: t('relations.a'), exact: true })).toHaveValue('')
  }
  await add('friendship', 2)
  await add('enmity', 3)

  // The last chapter first, then one back
  const graph = page.locator('.relation-graph svg')
  await expect(graph.locator('.edge.conflict')).toHaveCount(1)
  await page.getByRole('slider', { name: t('relations.asOf') }).fill('2')
  await expect(graph.locator('.edge.bond')).toHaveCount(1)
  await expect(graph.locator('.edge.conflict')).toHaveCount(0)
  await graph.getByRole('button', { name: 'Mara Lindqvist' }).click()
  await expect(graph.getByText(t('relations.kind.friendship'), { exact: true })).toBeVisible()

  await page.getByRole('button', { name: t('relations.suggest') }).click()
  const confirm = page
    .getByRole('button', { name: tPattern('relations.confirmAll', 'one') })
    .or(page.getByRole('button', { name: tPattern('relations.confirmAll', 'other') }))
  await confirm.click()
  await expect(confirm).toBeHidden()

  await openCard(page, t('relations.places.title'))
  const place = page.getByRole('row').filter({ has: page.getByText('Skarvik', { exact: true }) })
  await place.getByRole('link', { name: '1', exact: true }).click()
  await expect(page).toHaveURL(/\/chapters\/1$/)
})
