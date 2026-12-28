// The folding cards that were there before M33 (`ui/Collapsible`): a save that fails opens a closed
// card and shows the error in it, and the closed heading says that input is not saved.
import type { Page } from '@playwright/test'
import { type Api, expect, t, test } from './fixtures.ts'

const TYPED = 'Getippt'
const section = (page: Page, heading: string) =>
  page.locator('section.collapsible').filter({ has: page.getByRole('heading', { name: t(heading), exact: true }) })
const head = (page: Page, heading: string) => section(page, heading).locator('.collapsible-toggle').first()
const question = (page: Page) => page.getByRole('alertdialog', { name: t('leave.title') })
const answer = (page: Page, key: 'save' | 'stay') => question(page).getByRole('button', { name: t(`leave.${key}`), exact: true })
const leave = (page: Page) => page.getByRole('complementary').getByRole('link', { name: t('nav.library'), exact: true }).click()
const textbox = (page: Page, name: string) => page.getByRole('textbox', { name, exact: true })

type Card = {
  url: string
  /** Its saves, relative to /api */
  saves: string
  field: (page: Page) => ReturnType<Page['getByRole']>
  /** Opens the form in the card */
  edit?: (page: Page) => Promise<void>
  /** Saved when the field loses the focus, which closing the card does: it opens again at once */
  onBlur?: boolean
}
const CARDS: Record<string, Card> = {
  'costs.advanced': {
    url: '/costs',
    saves: '/costs/ai-profiles',
    field: (page) => page.getByRole('combobox', { name: t('costs.aiModelLabel', { name: t('costs.profiles.draft') }) }),
  },
  'audiobook.title': {
    url: '/projects/{slug}/export',
    saves: '/projects/{slug}/audiobook',
    field: (page) => textbox(page, t('audiobook.narrator')),
  },
  'relations.title': {
    url: '/projects/{slug}/timeline',
    saves: '/projects/{slug}/relations/*',
    edit: (page) => section(page, 'relations.title').getByRole('button', { name: t('common.edit'), exact: true }).click(),
    field: (page) => section(page, 'relations.title').locator('li').getByRole('textbox', { name: t('relations.label'), exact: true }),
  },
  'appendix.title': {
    url: '/projects/{slug}/book-info',
    saves: '/projects/{slug}/appendix',
    field: (page) => textbox(page, t('appendix.text', { name: 'Mara' })),
    onBlur: true,
  },
  'contentNotes.title': {
    url: '/projects/{slug}/book-info',
    saves: '/projects/{slug}/content-notes',
    field: (page) => textbox(page, t('contentNotes.pageText')),
    onBlur: true,
  },
}

/** A book with something in every one of these cards. */
async function book(api: Api) {
  const slug = await api.newProject('Klappkarten')
  const base = `/projects/${slug}`
  const ids: number[] = []
  for (const name of ['Mara', 'Jonas']) {
    ids.push((await api.call<{ id: number }>('POST', `${base}/bible`, { type: 'character', name, description: 'Alt' })).id)
  }
  await api.call('POST', `${base}/chapters`, { title: 'Eins', brief: '' })
  await api.call('PUT', `${base}/chapters/1/content`, { content: 'Mara wartet auf Jonas.' })
  await api.approveChapter(slug, 1)
  await api.call('POST', `${base}/relations`, { a_id: ids[0], b_id: ids[1], kind: 'friendship', label: 'Alt', chapter: 1 })
  await api.call('PUT', `${base}/appendix`, { settings: { characters: true, places: false, glossary: false, previously: false } })
  await api.call('PUT', `${base}/content-notes`, { export: true, text: 'Alt' })
  return slug
}

for (const [heading, { url, saves, field, edit, onBlur }] of Object.entries(CARDS)) {
  test(`${heading}: a failed save opens the closed card and shows the error in it`, async ({ page, api }) => {
    const slug = await book(api)
    await page.route(`**/api${saves.replace('{slug}', slug)}`, (route) =>
      route.request().method() === 'GET' ? route.fallback() : route.fulfill({ status: 502, json: { detail: { code: 'llm.empty', params: {} } } }),
    )
    await page.goto(url.replace('{slug}', slug))
    const toggle = head(page, heading)
    const alert = section(page, heading).getByRole('alert')
    await expect(toggle).toBeVisible()
    if ((await toggle.getAttribute('aria-expanded')) === 'false') await toggle.click()
    await edit?.(page)
    await field(page).fill(TYPED)
    await toggle.click()
    if (!onBlur) {
      await expect(toggle).toHaveAttribute('aria-expanded', 'false')
      await expect(toggle).toContainText(t('workspace.rail.unsaved'))
    } else {
      await expect(alert).toBeVisible()
      await toggle.click()
      await expect(toggle).toContainText(t('workspace.rail.unsaved'))
    }

    await leave(page)
    await answer(page, 'save').click()
    await expect(question(page).getByRole('alert')).toHaveText(t('errors.llm.empty'))
    await answer(page, 'stay').click()
    await expect(toggle).toHaveAttribute('aria-expanded', 'true')
    await expect(alert.first()).toBeVisible()
    await expect(field(page)).toHaveValue(TYPED)
  })
}
