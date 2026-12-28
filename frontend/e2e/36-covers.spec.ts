// Cover of a book (M33): upload under Book info, shown in the overview, sidebar, home page and series,
// refusal by content, the note about a small picture, removal. Pictures are generated here.
import { crc32, deflateSync } from 'node:zlib'
import type { Locator, Page } from '@playwright/test'
import { DEMO, expect, hold, openArea, openTab, t, tPattern, test } from './fixtures.ts'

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
  await page.goto(`/projects/${slug}/book-info`)
  const area = card(page)
  await expect(pictures(page.locator('body'), slug)).toHaveCount(0)

  // Unsaved book details stay while the cover changes
  const author = page.getByRole('textbox', { name: t('book.author') })
  await author.fill('Ada Autorin')
  await area.getByLabel(t('covers.upload')).setInputFiles(file(png(600, 960, [150, 40, 40])))
  const image = area.getByRole('img', { name: t('covers.alt', { title: 'Buch mit Cover' }) })
  await shown(image)
  await expect(area.getByText(t('covers.small'))).toBeVisible()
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
  await expect(author).toHaveValue('Ada Autorin')
  // Still unsaved: it was neither dropped nor stored along with the cover
  const { book } = await api.call<{ book: { author: string } }>('GET', `/projects/${slug}`)
  expect(book.author).toBe('')
})

test('the overview shows the cover, replaces it and learns of one uploaded late on the other page', async ({ page, api }) => {
  const slug = await api.newProject('Cover und Übersicht')
  await page.goto(`/projects/${slug}/overview`)
  const top = page.locator('.overview-top')
  await top.getByLabel(t('covers.action')).setInputFiles(file(png(600, 960, [150, 40, 40])))
  const image = top.getByRole('img', { name: t('covers.alt', { title: 'Cover und Übersicht' }) })
  await shown(image)
  await shown(pictures(page.getByRole('complementary'), slug))
  await expect(top.getByText(t('covers.small'))).toBeVisible()
  await top.getByLabel(t('covers.action')).setInputFiles(file(Buffer.from('kein Bild')))
  await expect(top.getByText(t('errors.covers.invalid_type'))).toBeVisible()
  await shown(image)

  const before = await image.getAttribute('src')
  await openArea(page, 'publish')
  const uploading = await hold(page, 'POST', `/projects/${slug}/cover`)
  await card(page).getByLabel(t('covers.replace')).setInputFiles(file(png(800, 1280, [30, 60, 160])))
  await uploading.arrived
  await openArea(page, 'overview')
  await expect(image).toHaveAttribute('src', before ?? '')
  await uploading.release()
  await expect(image).not.toHaveAttribute('src', before ?? '')
  await shown(image)
})

test('the export page knows of a cover changed on the other page', async ({ page, api }) => {
  const slug = await api.newProject('Cover und Export')
  await page.goto(`/projects/${slug}/export`)
  const summary = page.getByText(tPattern('book.exportSummary'))
  const noCover = page.getByText(t('errors.export.no_cover'))
  await expect(noCover).toBeVisible()
  await openTab(page, 'bookInfo')
  await card(page).getByLabel(t('covers.upload')).setInputFiles(file(png(640, 1024, [90, 90, 40])))
  await shown(pictures(card(page), slug))
  await openTab(page, 'export')
  await expect(summary).toBeVisible()
  await expect(noCover).toBeHidden()
  await openTab(page, 'bookInfo')
  await card(page).getByRole('button', { name: t('covers.remove') }).click()
  await expect(pictures(card(page), slug)).toHaveCount(0)
  await openTab(page, 'export')
  await expect(noCover).toBeVisible()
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

test('the open export page learns of a cover whose upload ends late', async ({ page, api }) => {
  const slug = await api.newProject('Langsames Cover')
  await page.goto(`/projects/${slug}/book-info`)
  const uploading = await hold(page, 'POST', `/projects/${slug}/cover`)
  await card(page).getByLabel(t('covers.upload')).setInputFiles(file(png(640, 1024, [20, 90, 90])))
  await uploading.arrived
  await openTab(page, 'export')
  await expect(page.getByText(t('errors.export.no_cover'))).toBeVisible()
  await uploading.release()
  await expect(page.getByText(t('errors.export.no_cover'))).toBeHidden()
  await expect(page.locator('.preflight').getByText(t('errors.export.no_chapters'))).toBeVisible()
})
