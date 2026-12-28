// Deleting single backups (#388): the question names the backup, warns about a safety backup and
// about one of another book; only the chosen backup goes, and unsaved input stays.
import type { Page } from '@playwright/test'
import { type Api, expect, openSections, t, test, tPattern } from './fixtures.ts'

test.beforeEach(({ page }) => openSections(page))

const backups = (page: Page, reason: string) =>
  page
    .getByRole('listitem')
    .filter({ has: page.getByRole('button', { name: t('backup.restoreCopy') }) })
    .filter({ hasText: t(`backup.reason.${reason}`) })

/** Clicks Delete on the only backup made for `reason` and answers; returns the question. */
async function remove(page: Page, reason: string, answer: 'accept' | 'dismiss'): Promise<string> {
  let question = ''
  page.removeAllListeners('dialog')
  page.on('dialog', (dialog) => {
    question = dialog.message()
    void dialog[answer]()
  })
  await backups(page, reason).getByRole('button', { name: t('common.delete'), exact: true }).click()
  await expect.poll(() => question).not.toBe('')
  return question
}

type Backup = { name: string; reason: string }
const stored = async (api: Api, slug: string) => (await api.call<Backup[]>('GET', `/projects/${slug}/backups`)).map((b) => b.reason)

/** A project with a manual backup and the safety backup of a restore. */
async function withBackups(api: Api) {
  const slug = await api.newProject('Sicherungen')
  const { name } = await api.call<Backup>('POST', `/projects/${slug}/backups`)
  await api.call('POST', `/projects/${slug}/backups/${name}/restore`, { mode: 'replace' })
  return { slug, name }
}

test('a backup is deleted after a confirmation; all others and unsaved input stay', async ({ page, api }) => {
  const { slug } = await withBackups(api)
  await page.goto(`/projects/${slug}/settings`)
  const rules = page.getByRole('textbox', { name: t('settings.namingRules'), exact: true })
  const keep = page.getByRole('spinbutton', { name: t('backup.keep'), exact: true })
  await rules.fill('Ungespeichert')
  await keep.fill('42')

  const question = await remove(page, 'manual', 'dismiss')
  expect(question).toMatch(tPattern('backup.confirmDelete'))
  expect(question).toContain(t('backup.reason.manual'))
  expect(question).toMatch(/\d{2}\.\d{2}\.\d{4}, \d{2}:\d{2}/)
  await expect(backups(page, 'manual')).toHaveCount(1)
  expect(await stored(api, slug)).toEqual(['pre-restore', 'manual'])

  await remove(page, 'manual', 'accept')
  await expect(page.getByText(t('backup.deleted'), { exact: true })).toBeVisible()
  await expect(backups(page, 'manual')).toHaveCount(0)
  await expect(backups(page, 'pre-restore')).toHaveCount(1)
  expect(await stored(api, slug)).toEqual(['pre-restore'])

  // The way back from the restore: a clearer warning
  expect(await remove(page, 'pre-restore', 'accept')).toMatch(tPattern('backup.confirmDeleteSafety'))
  await expect(page.getByText(t('backup.none'), { exact: true })).toBeVisible()
  expect(await stored(api, slug)).toEqual([])
  await expect(rules).toHaveValue('Ungespeichert')
  await expect(keep).toHaveValue('42')
})

test('a backup of another book is named as such, whatever its reason', async ({ page, api, request }) => {
  // The same title: only the creation times tell the two apart
  const slug = await api.newProject('Dasselbe Buch')
  const other = await api.newProject('Dasselbe Buch')
  await api.call('POST', `/projects/${slug}/backups`)
  const archive = await request.post(`/api/projects/${other}/backup/export`)
  const file = { name: 'buch.bookforge.zip', mimeType: 'application/zip', buffer: await archive.body() }
  await request.post('/api/backup/import', { multipart: { file, slug, replace: 'true', other_book: 'true' } })

  await page.goto(`/projects/${slug}/settings`)
  for (const [reason, key] of [['pre-restore', 'confirmDeleteSafety'], ['manual', 'confirmDelete']]) {
    const question = await remove(page, reason, 'dismiss')
    expect(question).toMatch(tPattern(`backup.${key}`))
    expect(question).toMatch(tPattern('backup.confirmDeleteOther'))
    expect(question.match(/„Dasselbe Buch“ \(angelegt \d{2}\.\d{2}\.\d{4}, \d{2}:\d{2}\)/g)).toHaveLength(2)
  }
})

test('restoring says that typed backup settings go, too', async ({ page, api }) => {
  const { slug } = await withBackups(api)
  await page.goto(`/projects/${slug}/settings`)
  const asked: string[] = []
  page.removeAllListeners('dialog')
  page.on('dialog', (dialog) => {
    asked.push(dialog.message())
    void dialog.dismiss()
  })
  const restore = backups(page, 'manual').getByRole('button', { name: t('backup.restore'), exact: true })
  const keep = page.getByRole('spinbutton', { name: t('backup.keep'), exact: true })
  await restore.click()
  await keep.fill('42')
  await restore.click()
  await expect.poll(() => asked).toHaveLength(2)
  expect(asked[0]).not.toContain(t('backup.settingsUnsaved'))
  expect(asked[1]).toContain(t('backup.settingsUnsaved'))
  await expect(keep).toHaveValue('42')
})

test('a locked backup stays in the list, one that is gone leaves it', async ({ page, api }) => {
  const { slug, name } = await withBackups(api)
  await page.goto(`/projects/${slug}/settings`)
  const url = `**/api/projects/${slug}/backups/${name}`
  const detail = { code: 'backup.not_deleted', params: { name } }
  await page.route(url, (route) => route.fulfill({ status: 409, json: { detail } }))
  await remove(page, 'manual', 'accept')
  await expect(page.getByText(t('errors.backup.not_deleted', { name }))).toBeInViewport()
  await expect(backups(page, 'manual')).toHaveCount(1)

  await page.unroute(url)
  await api.call('DELETE', `/projects/${slug}/backups/${name}`)
  await remove(page, 'manual', 'accept')
  await expect(page.getByText(t('errors.backup.not_found', { name }))).toBeInViewport()
  await expect(backups(page, 'manual')).toHaveCount(0)
  await expect(backups(page, 'pre-restore')).toHaveCount(1)
})

test('a folder that cannot be reached is no empty list, and nothing is said to be gone', async ({ page, api }) => {
  const { slug, name } = await withBackups(api)
  const params = { folder: 'E:\\Sicherungen' }
  const answer = { status: 409, json: { detail: { code: 'backup.folder_unreachable', params } } }
  const unreachable = page.getByRole('alert').filter({ hasText: t('errors.backup.folder_unreachable', params) })

  // Unplugged while the list is shown: it stays, the files are fine
  await page.goto(`/projects/${slug}/settings`)
  await expect(backups(page, 'manual')).toHaveCount(1)
  await page.route(`**/api/projects/${slug}/backups/${name}`, (route) => route.fulfill(answer))
  await remove(page, 'manual', 'accept')
  await expect(unreachable).toBeVisible()
  await expect(backups(page, 'manual')).toHaveCount(1)

  const list = `**/api/projects/${slug}/backups`
  await page.route(list, (route) => route.fulfill(answer))
  await page.reload()
  await expect(unreachable).toBeVisible()
  await expect(page.getByText(t('backup.none'), { exact: true })).toHaveCount(0)
  await expect(page.getByRole('textbox', { name: t('backup.folder') })).toBeVisible()

  await page.unroute(list)
  await page.reload()
  await expect(backups(page, 'manual')).toHaveCount(1)
  await expect(unreachable).toHaveCount(0)
})
