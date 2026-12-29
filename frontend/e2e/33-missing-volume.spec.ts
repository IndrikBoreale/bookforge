// A series with a volume that is not on this computer (#486): the page names it, and so does the
// question before deleting.
import { renameSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { expect, t, tPattern, test, unfold } from './fixtures.ts'

test('a series with a missing volume is deleted after a question that names it', async ({ page, api }) => {
  const first = await api.newProject('Band eins')
  const { slug } = await api.call<{ slug: string }>('POST', '/series', { title: `Reihe ${first}`, from_project: first })
  const missing = `${first}-fehlt`
  await api.call('POST', `/series/${slug}/volumes/next`, { title: 'Band zwei', slug: missing })
  // With the default backup folder this is the data folder of this worker's backend
  const { resolved_folder } = await api.call<{ resolved_folder: string }>('GET', '/backup/settings')
  const data = dirname(resolved_folder)
  const folder = join(data, 'projects', missing)
  const file = join(folder, 'project.yaml')

  const asked: string[] = []
  page.removeAllListeners('dialog')
  page.on('dialog', (dialog) => {
    asked.push(dialog.message())
    void dialog.accept()
  })
  // Its folder is here, only the file is gone: not missing, so it cannot be removed as if it were
  renameSync(file, `${file}.away`)
  await page.goto(`/series/${slug}`)
  const closed = page.getByRole('listitem').filter({ hasText: t('series.cannotOpen') })
  await expect(closed).toContainText(missing)
  await expect(closed.getByRole('button')).toHaveCount(0)
  renameSync(folder, join(data, missing))
  await page.reload()
  const row = page.getByRole('listitem').filter({ hasText: t('series.notHere') })
  await expect(row).toContainText(missing)
  await row.getByRole('button', { name: t('series.volumeMenu', { number: 2, title: missing }) }).click()
  await expect(row.getByRole('menuitem')).toHaveText([t('series.removeVolume')])
  await page.keyboard.press('Escape')

  await unfold(page, 'series.settingsHeading')
  await page.getByRole('button', { name: t('series.delete') }).click()
  await page.waitForURL((url) => url.pathname === '/')
  expect(asked).toHaveLength(1)
  expect(asked[0]).toMatch(tPattern('series.confirmDelete'))
  expect(asked[0]).toContain(t('series.confirmDeleteMissing', { count: 1, volumes: missing }))
  expect((await api.call<{ slug: string }[]>('GET', '/series')).map((s) => s.slug)).not.toContain(slug)
  expect((await api.call<{ series: string | null }>('GET', `/projects/${first}`)).series).toBeNull()
})
