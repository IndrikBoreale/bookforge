// An automatic backup that fails after an approval is told on every tab until a backup works (#488).
import { mkdirSync, mkdtempSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { expect, t, tPattern, test } from './fixtures.ts'

test('a failed automatic backup is told on every tab until a backup works', async ({ page, api }) => {
  const slug = await api.newProject('Ohne Sicherung')
  await api.call('POST', `/projects/${slug}/chapters`, { title: 'Eins' })
  const chapter = `/projects/${slug}/chapters/1`
  await api.call('PATCH', chapter, { beats: '1. Szene: Mara am Leuchtturm.' })
  await api.call('POST', `${chapter}/plan/approve`)
  await api.call('PUT', `${chapter}/content`, { content: 'Mara hütet den Leuchtturm.' })
  await api.call('POST', `${chapter}/check`)

  // The drive is unplugged once the settings are saved. They hold for all projects of this worker.
  const folder = mkdtempSync(join(tmpdir(), 'bookforge-drive-'))
  await api.call('PUT', '/backup/settings', { enabled: true, folder, keep: 10 })
  rmSync(folder, { recursive: true })
  try {
    const note = page.getByRole('status').filter({ hasText: tPattern('backup.failed') })
    await page.goto(chapter)
    await expect(page.getByRole('button', { name: t('chapter.approve') })).toBeEnabled()
    await expect(note).toHaveCount(0)
    await page.getByRole('button', { name: t('chapter.approve') }).click()
    await expect(note).toContainText(t('errors.backup.folder_unreachable', { folder }))
    await page.reload()
    await expect(note).toBeVisible()

    await note.getByRole('link', { name: t('backup.toCard') }).click()
    const backupNow = page.getByRole('button', { name: t('backup.backupNow') })
    await expect(backupNow).toBeInViewport()
    await expect(note).toHaveCount(1)
    mkdirSync(folder)
    await backupNow.click()
    await expect(page.getByText(t('backup.createdNow'), { exact: true })).toBeVisible()
    await expect(note).toHaveCount(0)
  } finally {
    await api.call('PUT', '/backup/settings', { enabled: true, folder: '', keep: 10 })
    rmSync(folder, { recursive: true, force: true })
  }
})
