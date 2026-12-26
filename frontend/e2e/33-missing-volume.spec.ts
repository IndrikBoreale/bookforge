// A series with a volume that is not on this computer (#486): the page names it, and so does the
// question before deleting.
import { renameSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { expect, t, tPattern, test } from './fixtures.ts'

test('a series with a missing volume is deleted after a question that names it', async ({ page, api }) => {
  const first = await api.newProject('Band eins')
  const { slug } = await api.call<{ slug: string }>('POST', '/series', { title: `Reihe ${first}`, from_project: first })
  const missing = `${first}-fehlt`
  await api.call('POST', `/series/${slug}/volumes/next`, { title: 'Band zwei', slug: missing })
  // With the default backup folder this is the data folder of this worker's backend
  const { resolved_folder } = await api.call<{ resolved_folder: string }>('GET', '/backup/settings')
  const data = dirname(resolved_folder)
  renameSync(join(data, 'projects', missing), join(data, missing))

  const asked: string[] = []
  page.removeAllListeners('dialog')
  page.on('dialog', (dialog) => {
    asked.push(dialog.message())
    void dialog.accept()
  })
  await page.goto(`/series/${slug}`)
  const row = page.getByRole('listitem').filter({ hasText: t('series.notHere') })
  await expect(row).toContainText(missing)
  await expect(row.getByRole('button', { name: t('series.removeVolume') })).toBeEnabled()

  await page.getByRole('button', { name: t('series.delete') }).click()
  await page.waitForURL((url) => url.pathname === '/')
  expect(asked).toHaveLength(1)
  expect(asked[0]).toMatch(tPattern('series.confirmDelete'))
  expect(asked[0]).toContain(t('series.confirmDeleteMissing', { count: 1, volumes: missing }))
  expect((await api.call<{ slug: string }[]>('GET', '/series')).map((s) => s.slug)).not.toContain(slug)
  expect((await api.call<{ series: string | null }>('GET', `/projects/${first}`)).series).toBeNull()
})
