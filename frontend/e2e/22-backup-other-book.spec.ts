// A backup folder with the backups of two books (#395): the list names the book of each backup, and
// restoring the other book asks with both titles.
import type { Page } from '@playwright/test'
import { expect, t, test, tPattern } from './fixtures.ts'

const FORMER = 'Das alte Buch'
const CURRENT = 'Das neue Buch'

/** Clicks Restore on the backup of `title`; returns the question, which the fixture accepts. */
async function restore(page: Page, title: string): Promise<string> {
  const backup = page.getByRole('listitem').filter({ hasText: title })
  const asked = page.waitForEvent('dialog')
  await backup.getByRole('button', { name: t('backup.restore'), exact: true }).click()
  return (await asked).message()
}

test('restoring the backup of another book names both titles', async ({ page, api, request }) => {
  const slug = await api.newProject(FORMER)
  const other = await api.newProject(CURRENT)
  // The import puts the new book in the place of the former one, whose safety backup stays
  const archive = await request.post(`/api/projects/${other}/backup/export`)
  const file = { name: 'buch.bookforge.zip', mimeType: 'application/zip', buffer: await archive.body() }
  const imported = await request.post('/api/backup/import', { multipart: { file, slug, replace: 'true' } })
  expect(imported.ok(), await imported.text()).toBeTruthy()
  await api.call('POST', `/projects/${slug}/backups`)

  await page.goto(`/projects/${slug}/settings`)
  const badge = page.getByText(t('backup.otherBook'), { exact: true })
  const backups = page.getByRole('listitem').filter({ has: page.getByRole('button', { name: t('backup.restoreCopy') }) })
  await expect(backups).toHaveCount(2)
  await expect(backups.filter({ hasText: FORMER }).filter({ has: badge })).toHaveCount(1)
  await expect(backups.filter({ hasText: CURRENT }).filter({ has: badge })).toHaveCount(0)

  expect(await restore(page, CURRENT)).toMatch(tPattern('backup.confirmRestore'))
  // That restore made a safety backup of the new book, too
  await expect(backups).toHaveCount(3)

  const question = await restore(page, FORMER)
  expect(question).toMatch(tPattern('backup.confirmRestoreOther'))
  expect(question).toContain(`„${FORMER}“`)
  expect(question).toContain(`„${CURRENT}“`)
  await expect(page.locator('header.hero h1')).toHaveText(FORMER)
  // Now the backups of the new book are the other ones
  await expect(backups.filter({ hasText: CURRENT }).filter({ has: badge })).toHaveCount(3)
})
