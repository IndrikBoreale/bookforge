// Cover of a book (M33): upload in the Book tab, shown in the header, sidebar, home page and series,
// refusal by content, the note about a small picture, removal. Pictures are generated here.
import { crc32, deflateSync } from 'node:zlib'
import type { Locator, Page } from '@playwright/test'
import { DEMO, expect, t, test } from './fixtures.ts'

/** A PNG in one colour. */
function png(width: number, height: number, rgb: [number, number, number]): Buffer {
  const chunk = (type: string, data: Buffer) => {
    const body = Buffer.concat([Buffer.from(type), data])
    const out = Buffer.alloc(body.length + 8)
    out.writeUInt32BE(data.length)
    body.copy(out, 4)
    out.writeUInt32BE(crc32(body), body.length + 4)
    return out
  }
  const head = Buffer.alloc(13)
  head.writeUInt32BE(width, 0)
  head.writeUInt32BE(height, 4)
  head.set([8, 2], 8)
  const row = Buffer.concat([Buffer.from([0]), Buffer.alloc(width * 3, Buffer.from(rgb))])
  const pixels = deflateSync(Buffer.concat(Array<Buffer>(height).fill(row)))
  const signature = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a])
  return Buffer.concat([signature, chunk('IHDR', head), chunk('IDAT', pixels), chunk('IEND', Buffer.alloc(0))])
}

const file = (buffer: Buffer, name = 'cover.png') => ({ name, mimeType: 'image/png', buffer })
const card = (page: Page) =>
  page.locator('section').filter({ has: page.getByRole('heading', { name: t('covers.heading'), exact: true }) })
const pictures = (area: Locator, slug: string) => area.locator(`img[src*="/projects/${slug}/cover"]`)

/** The picture is there and complete, not only its element. */
async function shown(picture: Locator) {
  await expect(picture).toBeVisible()
  await expect(picture).toHaveJSProperty('complete', true)
  await expect(picture).not.toHaveJSProperty('naturalWidth', 0)
}

test('upload, replace and remove the cover', async ({ page, api }) => {
  const slug = await api.newProject('Buch mit Cover')
  await page.goto(`/projects/${slug}/book`)
  const area = card(page)
  await expect(page.getByText(t('errors.export.no_cover'))).toBeVisible()
  await expect(pictures(page.locator('body'), slug)).toHaveCount(0)

  // Unsaved book details stay while the cover changes
  const author = page.getByRole('textbox', { name: t('book.author') })
  await author.fill('Ada Autorin')
  await area.getByLabel(t('covers.upload')).setInputFiles(file(png(600, 960, [150, 40, 40])))
  const image = area.getByRole('img', { name: t('covers.alt', { title: 'Buch mit Cover' }) })
  await shown(image)
  await expect(area.getByText(t('covers.small'))).toBeVisible()
  await expect(page.getByText(t('errors.export.no_cover'))).toBeHidden()
  await shown(pictures(page.locator('header'), slug))
  await shown(pictures(page.getByRole('complementary'), slug))
  await expect(author).toHaveValue('Ada Autorin')

  const before = await image.getAttribute('src')
  await area.getByLabel(t('covers.replace')).setInputFiles(file(png(800, 1280, [30, 60, 160])))
  await expect(image).not.toHaveAttribute('src', before ?? '')
  await expect(area.getByText(t('covers.small'))).toBeHidden()

  // Refused by content, whatever the name says; the cover stays
  await area.getByLabel(t('covers.replace')).setInputFiles(file(Buffer.from('kein Bild')))
  await expect(area.getByText(t('errors.covers.invalid_type'))).toBeVisible()
  await shown(image)

  await area.getByRole('button', { name: t('covers.remove') }).click()
  await expect(pictures(page.locator('body'), slug)).toHaveCount(0)
  await expect(page.getByText(t('errors.export.no_cover'))).toBeVisible()
  await expect(author).toHaveValue('Ada Autorin')
  // Still unsaved: it was neither dropped nor stored along with the cover
  const { book } = await api.call<{ book: { author: string } }>('GET', `/projects/${slug}`)
  expect(book.author).toBe('')
})

test('the home page and the series show the cover', async ({ page, api }) => {
  await page.goto(`/projects/${DEMO.project}/book#cover`)
  await card(page).locator('input[type=file]').setInputFiles(file(png(640, 1024, [40, 110, 70])))
  await shown(pictures(card(page), DEMO.project))
  await page.goto('/')
  await shown(pictures(page.getByRole('main').locator('.project-grid'), DEMO.project))
  await page.goto(`/series/${DEMO.series}`)
  await shown(pictures(page.getByRole('main'), DEMO.project))
  await api.call('DELETE', `/projects/${DEMO.project}/cover`)
})
