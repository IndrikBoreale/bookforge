// Relationship graph and places in the Timeline tab: add a relationship, step through the
// chapters, let the offline fake propose more and confirm them.
import { type Api, expect, t, tPattern, test } from './fixtures.ts'
import type { Page } from '@playwright/test'

const openCard = async (page: Page, title: string) => {
  const toggle = page.getByRole('button', { name: title, exact: true })
  if ((await toggle.getAttribute('aria-expanded')) !== 'true') await toggle.click()
}
type Relations = { relations: { id: number }[] }

/** A project of its own with three chapters, the first one approved, and no relationships yet. In the
 * demo the approval of another spec could still propose some in the background. */
async function newProject(api: Api): Promise<string> {
  const base = `/projects/${await api.newProject('Beziehungen')}`
  for (const [type, name] of [['character', 'Mara Lindqvist'], ['character', 'Jonas Brekke'], ['place', 'Skarvik']]) {
    await api.call('POST', `${base}/bible`, { type, name, description: name })
  }
  for (const n of [1, 2, 3]) await api.call('POST', `${base}/chapters`, { title: `Kapitel ${n}`, brief: '' })
  const content = 'Mara Lindqvist wartet in Skarvik auf Jonas Brekke.'
  await api.call('PUT', `${base}/chapters/1/content`, { content })
  await api.call('POST', `${base}/chapters/1/check`)
  await api.call('POST', `${base}/chapters/1/approve`)
  // The approval proposes relationships in the background; wait before cleaning up
  const list = async () => (await api.call<Relations>('GET', `${base}/relations`)).relations
  await expect.poll(async () => (await list()).length).toBeGreaterThan(0)
  for (const { id } of await list()) await api.call('DELETE', `${base}/relations/${id}`)
  return base
}

test('follow a relationship through the chapters and confirm proposals', async ({ page, api }) => {
  const base = await newProject(api)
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
  await expect(confirm).toBeVisible()

  // New proposals would replace the one that is being edited: asks first (#465)
  const proposal = page.locator('.relation-list li.proposed')
  await proposal.first().getByRole('button', { name: t('common.edit'), exact: true }).click()
  const label = page.locator('.relation-list li').getByRole('textbox', { name: t('relations.label'), exact: true })
  await label.fill('Getippt')
  const asked: string[] = []
  page.removeAllListeners('dialog')
  page.once('dialog', (dialog) => {
    asked.push(dialog.message())
    void dialog.dismiss()
  })
  const suggest = page.getByRole('button', { name: t('relations.suggest') })
  await suggest.click()
  await expect(suggest).toBeEnabled()
  await expect(label).toHaveValue('Getippt')
  expect(asked).toEqual([t('leave.replacesProposal')])
  await page.locator('.relation-list li').getByRole('button', { name: t('common.cancel'), exact: true }).click()

  await confirm.click()
  await expect(confirm).toBeHidden()

  await openCard(page, t('relations.places.title'))
  const place = page.getByRole('row').filter({ has: page.getByText('Skarvik', { exact: true }) })
  await place.getByRole('link', { name: '1', exact: true }).click()
  await expect(page).toHaveURL(/\/chapters\/1$/)
})
