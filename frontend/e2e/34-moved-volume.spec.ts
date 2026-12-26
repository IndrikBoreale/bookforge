// After a volume was moved, the series page names the entries it no longer sees, once and until
// the author closes the note.
import { expect, t, tPattern, test } from './fixtures.ts'

test('moving a volume names the entries it no longer sees', async ({ page, api }) => {
  const first = await api.newProject('Band eins')
  const { slug } = await api.call<{ slug: string }>('POST', '/series', { title: `Reihe ${first}`, from_project: first })
  await api.call('POST', `/series/${slug}/volumes/next`, { title: 'Band zwei', slug: `${first}-zwei` })
  for (const [name, first_volume] of [['Magie', 1], ['Hafen', 2]] as const)
    await api.call('POST', `/series/${slug}/bible`, { type: 'term', name, first_volume })

  await page.goto(`/series/${slug}`)
  const row = (title: string) =>
    page.getByRole('listitem').filter({ has: page.getByRole('link', { name: title, exact: true }) })
  const notes = page.getByRole('status').filter({ hasText: t('series.movedHidden') })
  const close = notes.getByRole('button', { name: t('series.closeNote') })
  const hidden = (title: string, names: string) => t('series.movedHiddenIn', { number: 1, title, names })

  await row('Band zwei').getByRole('button', { name: '↑' }).click()
  await expect(notes).toContainText(hidden('Band zwei', 'Magie'))
  await expect(notes.getByRole('listitem')).toHaveCount(1)

  // Back again: the note of this move takes the place of the other one
  await row('Band zwei').getByRole('button', { name: '↓' }).click()
  await expect(notes).toContainText(hidden('Band eins', 'Hafen'))
  await expect(notes).toHaveCount(1)
  await expect(notes.getByRole('listitem')).toHaveCount(1)

  await close.click()
  await expect(notes).toHaveCount(0)
  await expect(page.getByText(tPattern('series.movedHiddenIn'))).toHaveCount(0)
})
