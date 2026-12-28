// From a new script to planned chapters: script analysis with contradictions, Story Bible
// adoption, outline, plot threads and setups, chapters and scene plans (TD-005, TD-006, TD-034).
import { expect, openArea, t, test, tPattern } from './fixtures.ts'

test('analyse a script, resolve its contradictions and adopt its names', async ({ page, api }) => {
  const slug = await api.newProject('Skript-Analyse')
  await page.goto(`/projects/${slug}/script`)
  await expect(page.getByText(t('scriptReview.status.not_analyzed'))).toBeVisible()

  await page.getByRole('button', { name: t('scriptReview.analyze') }).click()
  await expect(page.getByRole('button', { name: t('scriptReview.reanalyze') })).toBeEnabled()
  const open = page.getByRole('listitem').filter({ hasText: t('scriptReview.state.open') })
  const count = await open.count()
  expect(count).toBeGreaterThan(1)
  await expect(page.getByText(t('scriptReview.status.needs_resolution', { count }))).toBeVisible()

  // One contradiction gets a proposed resolution, the others are kept on purpose.
  await open.first().getByRole('radio').first().check()
  await open.first().getByRole('button', { name: t('scriptReview.resolve') }).click()
  await expect(page.getByText(t('scriptReview.state.resolved'), { exact: true })).toBeVisible()
  await expect(open).toHaveCount(count - 1)
  for (let left = count - 2; left >= 0; left--) {
    await open.first().getByRole('button', { name: t('scriptReview.dismiss') }).click()
    await expect(open).toHaveCount(left)
  }
  await expect(page.getByText(t('scriptReview.status.ready'))).toBeVisible()

  // The recognised names go into the Story Bible.
  await page.getByRole('button', { name: t('scriptReview.selectAll') }).click()
  await page.getByRole('button', { name: tPattern('scriptReview.adopt', 'other') }).click()
  await expect(page.getByText(tPattern('scriptReview.adopted'))).toBeVisible()
  await page.getByRole('link', { name: t('tabs.bible') }).click()
  await expect(page.getByText('Mara Lindqvist').first()).toBeVisible()
})

test('generate and reorder an outline, derive threads, plan the chapters', async ({ page, api }) => {
  const slug = await api.newProject('Buchplan')
  await api.prepareScript(slug)

  await page.goto(`/projects/${slug}/outline`)
  await expect(page.getByText(t('outline.empty'))).toBeVisible()
  // No story matrix before the outline, and no way to generate one
  const matrix = page.locator('section').filter({ has: page.getByRole('heading', { name: t('storyOverview.matrix.title') }) })
  const regenerate = matrix.getByRole('button', { name: t('outline.derive') })
  await expect(matrix.getByText(t('storyOverview.matrix.empty'))).toBeVisible()
  await expect(regenerate).toBeDisabled()
  await expect(matrix.getByText(t('outline.deriveNeeds.none'))).toBeVisible()
  await page.getByRole('button', { name: t('outline.generate') }).click()
  const outline = page
    .locator('section')
    .filter({ has: page.getByRole('heading', { name: t('outline.heading'), exact: true }) })
  const titles = outline.getByRole('textbox', { name: t('outline.title'), exact: true })
  await expect(page.getByText(t('outline.empty'))).toBeHidden()
  await expect(page.getByRole('button', { name: t('outline.generate') })).toBeEnabled()
  const generated = await titles.count()
  // The matrix comes with it: every planned chapter and Claude's proposals
  const columns = matrix.getByRole('columnheader', { name: /^\d+$/ })
  await expect(columns).toHaveCount(generated)
  await expect(matrix.locator('tr.proposed').first()).toBeVisible()

  // Add a chapter and move it to the top (TD-022); the order survives a reload.
  await outline.getByRole('button', { name: t('outline.add') }).click()
  await expect(titles).toHaveCount(generated + 1)
  await titles.last().fill('Prolog im Nebel')
  await expect(regenerate).toBeDisabled()
  await expect(matrix.getByText(t('outline.deriveNeeds.unsaved'))).toBeVisible()
  for (let i = generated; i > 0; i--) {
    await outline.getByRole('button', { name: t('outline.up') }).nth(i).click()
  }
  await expect(titles.first()).toHaveValue('Prolog im Nebel')
  await outline.getByRole('button', { name: t('common.save'), exact: true }).click()
  await expect(page.getByText(t('outline.saved'))).toBeVisible()
  await expect(columns).toHaveCount(generated + 1)
  await page.reload()
  await expect(titles.first()).toHaveValue('Prolog im Nebel')

  // Pinned chapters stay when Claude proposes the outline again, also a pin not saved yet.
  const pins = outline.getByRole('button', { name: t('outline.pinned'), exact: true })
  await titles.nth(1).fill('Bleibt nicht')
  await outline.getByRole('listitem').first().getByRole('button', { name: t('outline.pin'), exact: true }).click()
  await expect(pins).toHaveCount(1)
  await page.getByRole('button', { name: t('outline.generate') }).click()
  await expect(titles.nth(1)).not.toHaveValue('Bleibt nicht')
  await expect(titles.first()).toHaveValue('Prolog im Nebel')
  await page.reload()
  await expect(titles.first()).toHaveValue('Prolog im Nebel')
  await expect(pins).toHaveCount(1)

  // With every chapter pinned there is nothing to plan: said without asking Claude.
  await outline.getByRole('button', { name: t('outline.pinAll') }).click()
  await page.getByRole('button', { name: t('outline.generate') }).click()
  await expect(page.getByText(t('errors.outline.nothing_to_plan'))).toBeVisible()
  await outline.getByRole('button', { name: t('outline.unpinAll') }).click()
  await outline.getByRole('button', { name: t('common.save'), exact: true }).click()
  await expect(page.getByText(t('outline.saved'))).toBeVisible()

  // The matrix again: new plot threads and setups from script and outline.
  await regenerate.click()
  await expect(page.getByText(tPattern('outline.derived'))).toBeVisible()

  // The thread list (useCrudList + EditableList): confirm a proposal, edit it, add and delete one.
  const threads = page.locator('section').filter({ has: page.getByRole('heading', { name: t('outline.threads') }) })
  const proposed = threads.getByRole('button', { name: t('common.confirm') })
  const before = await proposed.count()
  await proposed.first().click()
  await expect(proposed).toHaveCount(before - 1)
  await threads.getByRole('button', { name: t('common.edit') }).first().click()
  const editForm = threads.locator('li form')
  await editForm.getByLabel(t('outline.title')).fill('Der Leuchtturm schweigt')
  await editForm.getByRole('button', { name: t('common.save') }).click()
  await expect(threads.getByText('Der Leuchtturm schweigt', { exact: true })).toBeVisible()
  const addForm = threads.locator('form').last()
  await addForm.getByLabel(t('outline.title')).fill('Neuer Faden')
  await addForm.getByRole('button', { name: t('outline.addThread') }).click()
  const added = threads.getByRole('listitem').filter({ hasText: 'Neuer Faden' })
  await expect(added).toHaveCount(1)
  await added.getByRole('button', { name: t('common.delete') }).click()
  await expect(added).toHaveCount(0)

  // Chapters from the outline, then the scene plans for all of them (TD-006, TD-034).
  await openArea(page, 'write')
  await page.getByRole('button', { name: t('planning.create') }).click()
  await expect(page.getByText(t('planning.allPlanned'))).toBeVisible()
  await page.getByRole('button', { name: tPattern('planning.beats', 'other') }).click()
  await expect(page.getByText(t('planning.done'))).toBeVisible()
})

test('analyse a script too long for one call in parts', async ({ page, api }) => {
  // Over 200,000 characters (CHUNK_CHARS in script_review/chunks.py): analysed in parts (TD-021).
  const paragraph = 'Mara Lindqvist hütet den Leuchtturm von Skarvik, und der Nebel kommt näher. '
  const slug = await api.newProject('Langes Skript', `# Lang\n\n${`${paragraph.repeat(10)}\n\n`.repeat(400)}`)
  await page.goto(`/projects/${slug}/script`)
  await page.getByRole('button', { name: t('scriptReview.analyze') }).click()
  await expect(page.getByRole('button', { name: t('scriptReview.reanalyze') })).toBeEnabled({
    timeout: 30_000,
  })
  await expect(page.getByRole('heading', { name: tPattern('scriptReview.contradictions', 'other') })).toBeVisible()
  await expect(page.getByText(t('scriptReview.status.not_analyzed'))).toBeHidden()
})
