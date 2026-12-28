// Editor round trip on the page of the whole book: upload a returned Word file, review its changes, accept some
// or reject all. How changes are placed is covered in detail by backend/tests/test_editor_import.py.
import { spawnSync } from 'node:child_process'
import { join } from 'node:path'
import type { APIRequestContext, Page } from '@playwright/test'
import { DEMO, expect, t, tPattern, test } from './fixtures.ts'

const CHAPTER = `/projects/${DEMO.project}/chapters/1`
// Two sentences of the fake's prose (backend/app/llm/fake.py), in different paragraphs
const UNTICKED = { old: 'Wendeltreppe', new: 'Eisentreppe' }
const ACCEPTED = { old: 'tief und fremd', new: 'leise und fremd' }
const CHANGES = [UNTICKED, ACCEPTED].map((c) => ['replace', c.old, c.old, c.new])
const COMMENT = 'Welcher Hafen? Bitte genauer.'

type Chapter = {
  content: string
  status: string
  versions: { version: number; kind: string }[]
  issues: { id: number; source: string }[]
}

let original: Chapter

test.beforeEach(async ({ api }) => {
  await api.approveChapter(DEMO.project, 1)
  const project = await api.call<{ book: Record<string, unknown> }>('GET', `/projects/${DEMO.project}`)
  await api.call('PATCH', `/projects/${DEMO.project}`, { book: { ...project.book, author: 'Ada Autorin' } })
  original = await api.call<Chapter>('GET', CHAPTER)
})

// The other specs share the demo: chapter 1 gets its text and approval back.
test.afterEach(async ({ api }) => {
  const chapter = await api.call<Chapter>('GET', CHAPTER)
  for (const issue of chapter.issues.filter((i) => i.source === 'editor')) {
    await api.call('POST', `/projects/${DEMO.project}/chapters/issues/${issue.id}/dismiss`)
  }
  if (chapter.content !== original.content) {
    await api.call('PUT', `${CHAPTER}/content`, { content: original.content })
  }
  await api.approveChapter(DEMO.project, 1)
})

async function exportDocx(request: APIRequestContext): Promise<Buffer> {
  const exported = await request.post(`/api/projects/${DEMO.project}/book/export/docx`)
  expect(exported.ok()).toBeTruthy()
  return exported.body()
}

/** The file as an editor returns it: `edits` are calls of DocxEditor (tests/helpers/docx_edits.py). */
function editDocx(docx: Buffer, edits: string[][]): Buffer {
  const result = spawnSync('uv', ['run', 'python', '-m', 'tests.helpers.docx_edits'], {
    cwd: join(import.meta.dirname, '..', '..', 'backend'),
    input: JSON.stringify({ docx: docx.toString('base64'), edits }),
    maxBuffer: 32 * 1024 * 1024,
  })
  expect(result.status, String(result.error ?? result.stderr)).toBe(0)
  return result.stdout
}

/** Uploads `buffer` on the page of the whole book; returns the card. */
async function upload(page: Page, buffer: Buffer) {
  await page.goto(`/projects/${DEMO.project}/book`)
  const card = page.locator('.editor-import')
  if (!(await card.isVisible())) await page.getByRole('button', { name: t('editorImport.title') }).click()
  await card.getByLabel(t('editorImport.file')).setInputFiles({
    name: 'lektorat.docx',
    mimeType: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
    buffer,
  })
  await expect(card.getByText(tPattern('editorImport.imported'))).toBeVisible()
  return card
}

test('upload a returned Word file without tracked changes', async ({ page, request }) => {
  const card = await upload(page, await exportDocx(request))
  await expect(card.getByText(t('editorImport.noTracked'))).toBeVisible()
})

test('accept one of two changes; the comment becomes a finding', async ({ page, request, api }) => {
  const edits = [...CHANGES, ['comment', 'Jonas Brekke', COMMENT]]
  const card = await upload(page, editDocx(await exportDocx(request), edits))
  const chapter = card.getByRole('listitem').filter({ hasText: t('editorImport.chapter', { n: 1 }) })
  await expect(chapter.getByText(t('editorImport.status.pending'), { exact: true })).toBeVisible()
  await expect(chapter.getByText(t('editorImport.comments', { count: 1 }))).toBeVisible()

  await chapter.getByRole('button', { name: t('editorImport.review', { count: 2 }) }).click()
  const changes = chapter.locator('.editor-change')
  await expect(changes).toHaveCount(2)
  for (const change of [UNTICKED, ACCEPTED]) {
    const row = changes.filter({ hasText: change.new })
    await expect(row.locator('.old')).toContainText(change.old)
    await expect(row.getByRole('checkbox')).toBeChecked()
  }
  await changes.filter({ hasText: UNTICKED.new }).getByRole('checkbox').uncheck()
  await chapter.getByRole('button', { name: t('editorImport.apply', { count: 1 }) }).click()
  await expect(chapter.getByText(t('editorImport.status.applied'), { exact: true })).toBeVisible()
  await expect(changes).toHaveCount(0)

  // One new version, with only the accepted change (each phrase's first occurrence was edited)
  const expected = original.content.replace(ACCEPTED.old, ACCEPTED.new)
  expect(expected).not.toBe(original.content)
  const saved = await api.call<Chapter>('GET', CHAPTER)
  expect(saved.content).toBe(expected)
  expect(saved.versions).toHaveLength(original.versions.length + 1)

  // The chapter view shows the text, the comment as an open issue and the new version
  await chapter.getByRole('link').click()
  await expect(page.getByRole('textbox', { name: t('chapter.text') })).toHaveValue(expected)
  await page.goto(`${CHAPTER}?panel=check`)
  const issue = page.locator('.issues-card').getByRole('listitem').filter({ hasText: COMMENT })
  await expect(issue.getByText(t('findingCategory.editor_comment'), { exact: true })).toBeVisible()
  await expect(issue.getByRole('button', { name: t('chapter.dismissIssue') })).toBeVisible()
  await page.goto(`${CHAPTER}?panel=versions`)
  const versions = page.locator('.version-list').getByRole('listitem')
  await expect(versions).toHaveCount(saved.versions.length)
  // By number: a retry finds the version of the first attempt in the history too
  const v = Math.max(...saved.versions.map((version) => version.version))
  const added = versions.filter({
    has: page.getByRole('button', { name: t('chapter.version', { v }), exact: true }),
  })
  await expect(added).toContainText('lektorat.docx')
  await expect(added.getByText(t('versionKind.editor'), { exact: true })).toBeVisible()
})

test('reject all changes; the chapter stays as it is', async ({ page, request, api }) => {
  const card = await upload(page, editDocx(await exportDocx(request), CHANGES))
  await card.getByRole('button', { name: t('editorImport.review', { count: 2 }) }).click()
  await card.getByRole('button', { name: t('editorImport.rejectAll') }).click()
  await expect(card.getByText(t('editorImport.status.discarded'), { exact: true })).toBeVisible()

  const chapter = await api.call<Chapter>('GET', CHAPTER)
  expect(chapter.content).toBe(original.content)
  expect(chapter.versions).toHaveLength(original.versions.length)
  expect(chapter.status).toBe('approved')
})
