// Genre recipes that switch off or add single rules: applying one keeps the author's own choices,
// and the settings show what it changed.
import type { Page } from '@playwright/test'
import { expect, openNew, openSections, t, test } from './fixtures.ts'

test.beforeEach(({ page }) => openSections(page))

type Project = {
  slug: string
  genre: string
  extra_genres: string[]
  genre_settings: { subgenre: string; disabled: string[]; custom: string[] }
}

const recipes = (page: Page) => page.locator('#genre-recipes')
const rule = (page: Page, text: string) => page.getByRole('checkbox', { name: text })
const ownRules = (page: Page) => page.getByRole('textbox', { name: t('settings.custom') })
const settingsForm = (page: Page) => page.locator('form').filter({ has: ownRules(page) })

async function apply(page: Page, label: string) {
  await recipes(page).getByRole('searchbox').fill(label)
  await recipes(page).getByRole('listitem').filter({ hasText: label }).getByRole('button', { name: t('genre.recipeApply') }).click()
}

test('a recipe switches off its rule and keeps the rules of the author', async ({ page, api }) => {
  const { slug } = await api.call<Project>('POST', '/projects', {
    title: 'Rezepte',
    genre: 'fantasy',
    genre_settings: { disabled: ['magic_cost'], custom: ['Magie heißt „das Weben“.'] },
  })
  const questions: string[] = []
  // The fixture accepts them
  page.on('dialog', (dialog) => void questions.push(dialog.message()))
  await page.goto(`/projects/${slug}/settings`)
  await recipes(page).locator('summary').click()

  // Fantasy moves from main to mixed-in genre: the rule the author switched off stays off.
  await apply(page, 'Paranormal Mystery')
  await expect(rule(page, 'Jede Anwendung von Magie hat einen spürbaren Preis')).not.toBeChecked()
  await expect(ownRules(page)).toHaveValue('Magie heißt „das Weben“.')
  expect(questions[0]).toContain(t('genre.recipeKeeps'))

  // What one recipe switched off or added is taken back by the next one.
  await apply(page, 'Reverse Harem')
  await expect(ownRules(page)).toHaveValue(/^Magie heißt „das Weben“\.\nMehrere Love Interests/)
  await apply(page, 'Erotischer Roman')
  await expect(ownRules(page)).toHaveValue('Magie heißt „das Weben“.')
  await expect(rule(page, 'Das Ende ist glücklich')).not.toBeChecked()
  await apply(page, 'Mafia-')
  await expect(rule(page, 'Das Ende ist glücklich')).toBeChecked()

  await apply(page, 'Erotischer Roman')
  const criterion = settingsForm(page).getByText('Bewegt sich das Buch weiter auf ein glückliches Ende zu?')
  await expect(criterion).toHaveCount(0)
  const save = settingsForm(page).getByRole('button', { name: t('common.save'), exact: true })
  await save.click()
  await expect(settingsForm(page).getByText(t('common.saved'), { exact: true })).toBeVisible()
  expect(await api.call<Project>('GET', `/projects/${slug}`)).toMatchObject({
    genre: 'romance',
    genre_settings: { subgenre: 'contemporary', disabled: ['hea'], custom: ['Magie heißt „das Weben“.'] },
  })

  // The author wants the happy end after all, and its criterion counts again.
  await rule(page, 'Das Ende ist glücklich').check()
  await expect(criterion).toHaveCount(1)
})

test('a new project takes the rules of the recipe in its own language', async ({ page, api }) => {
  await page.goto('/')
  await openNew(page, 'home.new.book')
  await recipes(page).locator('summary').click()
  await apply(page, 'Reverse Harem')
  const create = page.getByRole('button', { name: t('projects.create'), exact: true })
  const form = page.locator('form').filter({ has: create })
  await form.getByRole('combobox', { name: t('projects.bookLanguage') }).selectOption('en')
  await form.getByRole('textbox', { name: t('projects.title'), exact: true }).fill('Several Hearts')
  await create.click()
  await expect(page).toHaveURL(/\/projects\/several-hearts/)
  const slug = new URL(page.url()).pathname.split('/')[2]
  const project = await api.call<Project>('GET', `/projects/${slug}`)
  expect(project).toMatchObject({ genre: 'romance', genre_settings: { subgenre: 'contemporary', disabled: [] } })
  expect(project.genre_settings.custom).toEqual([expect.stringMatching(/^Several love interests/)])
})
