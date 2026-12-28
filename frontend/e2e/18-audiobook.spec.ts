// Audiobook preparation on the Export page: suggest pronunciations with the offline fake, edit
// them and export the recording script; on the seeded demo.
import { DEMO, expect, t, tPattern, test } from './fixtures.ts'

const audiobook = `/projects/${DEMO.project}/audiobook`

test.beforeEach(async ({ api }) => {
  await api.approveChapter(DEMO.project, 1)
  await api.call('PUT', audiobook, { lexicon: [], narrator: '' })
})

test('suggest, edit and export pronunciations', async ({ page, api }) => {
  await page.goto(`/projects/${DEMO.project}/export`)
  const card = page.locator('.audiobook')
  if (!(await card.isVisible())) await page.getByRole('button', { name: t('audiobook.title'), exact: true }).click()

  await card.getByRole('button', { name: t('audiobook.suggest') }).click()
  await expect(
    card.getByText(tPattern('audiobook.suggested', 'one')).or(card.getByText(tPattern('audiobook.suggested', 'other'))),
  ).toBeVisible()
  await expect(card.getByRole('textbox', { name: tPattern('audiobook.term') }).first()).toHaveValue(/\S/)
  await card.getByRole('button', { name: t('audiobook.add') }).click()
  const word = card.getByRole('textbox', { name: tPattern('audiobook.term') }).last()
  await word.fill('Skarvik')
  await card
    .getByRole('textbox', { name: t('audiobook.fieldOf', { field: t('audiobook.spoken'), term: 'Skarvik' }) })
    .last()
    .fill('SKAR-wik')

  // The export saves unsaved entries first
  const download = page.waitForEvent('download')
  await card.getByRole('button', { name: t('audiobook.export.ssml') }).click()
  expect((await download).suggestedFilename()).toMatch(/\.zip$/)
  await expect(card.getByText(t('audiobook.unsaved'))).toBeHidden()
  const { lexicon } = await api.call<{ lexicon: { term: string; spoken: string }[] }>('GET', audiobook)
  expect(lexicon.find((entry) => entry.term === 'Skarvik')?.spoken).toBe('SKAR-wik')
})
