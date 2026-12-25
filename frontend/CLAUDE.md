# Frontend conventions (React 19, Vite, TypeScript)

## Commands
- In `frontend/`: `npm run lint && npm run build` (oxlint, i18n and file-size checks, type check). End-to-end: `npm run e2e` (offline, fake Claude, `e2e/`); `npm run e2e:live` costs money and only the owner runs it.
- e2e locators: find controls by role and name (`getByRole('combobox', { name: t('...') })`) or inside their region (dialog, card, form, `header`), never by a page-wide `page.getByRole(...)` without a name or by `.nth()`: a page that gains a second control of that kind breaks the spec.
- e2e tests are split one by one between workers and CI parts, so each must pass alone on the freshly seeded demo: arrange what it needs through `api`. Tests that build on each other need `test.describe.configure({ mode: 'serial' })` and then run as one block: keep it short.
- Dev server: `npm run dev` (Vite on 5173, `/api` proxied), normally started by `start.cmd`/`start.ps1`/`start.sh`.

## Layout
- `src/api.ts`: shared types (`Model<'Name'>` responses, `Body<'Name'>` request bodies, `Project`, `GENRES`), `ApiError`, transport helpers (`request`, `post`, `del`, `upload`, `json`, `p(slug)`, `download`, `fetchOrThrow`, `readSse`) and the budget confirmation. Feature PRs normally do not touch it.
- `src/<feature>Api.ts`: one file per backend feature with its type aliases and an `export const <feature>Api = {...}` object (template `src/timelineApi.ts`). A type lives in the file of the feature that owns the model. There is deliberately no combined `api` object.
- Pages register themselves: a `pages/*.tsx` exporting `page: Page = { path, labelKey, icon, navOrder }` (`src/page.ts`) becomes a route; with `navOrder` it also appears in the sidebar and the Ctrl+K palette. Never edit `App.tsx` or `nav.ts` for a page.
- Project tabs register themselves: a `components/*Tab.tsx` exporting `tab: ProjectTab = { path, labelKey, order, group, icon, visible?, commands?, render }` (`src/projectTab.ts`); `commands` are `Ctrl+K` palette actions (`src/paletteCommand.ts`). `group` is `write`, `review`, `publish` or `meta`; pick a free `order` (`grep -h "order:" src/components/*Tab.tsx`). Never edit `ProjectPage.tsx` for a tab.
- `components/`: one default-exported component per file (`*Tab`, `*Panel` inside the chapter view, `*Card`). Shared primitives in `components/ui/` (`KpiCard`, `EmptyState`, `Skeleton`, `InfoTip`, `Collapsible`, `JobProgress`). Icons from `lucide-react` only.
- Styles: base classes in `styles/tokens.css`, `layout.css`, `components.css`, `ui.css` (`stack`, `row spread`, `muted`, `hint`, `badge`, `small secondary`, `table compact`, `meter`, ...), reuse them instead of inline styles. Feature rules in `styles/<feature>.css`, imported by the owning component and scoped under a feature class.

## Calling the backend
- Add calls to the feature's `<feature>Api.ts` with `request<T>(path, init)` or the shorthands `post<T>(path, data?)`, `del(path)`, `upload<T>(...)`; `p(slug)` for project URLs, `json(method, data)` for other JSON bodies, `download(path, name)` for files.
- `request` throws `ApiError(code, params)` (`network`, `validation` for 422, `unknown`, or the backend code); 204 returns `undefined`.
- Streamed endpoints use `fetchOrThrow` plus `readSse<Event>(response, onEvent)` (see `streamChapterOnce` in `chaptersApi.ts`); never copy the reader loop.

## Component pattern
- Template `src/components/SeriesCard.tsx`. Load with `useApiData(() => xApi.list(slug), [slug])` (`data`, `loading`, `error`, `reload`, `setData`); act with `const { run, busy, error } = useAction({ reload })` (a truthy result means success). All from `src/useApi.ts`. Never hand-write `setInterval`, a reload wrapper around `run` or a `useEffect` fetch.
- Background jobs: `useJob({ load, deps, isRunning, ms, onFinished, cost? })` (`src/useJob.ts`) loads, polls while running, shows the cost `hint` and `start`s after the budget check; the feature's `isRunning(job)` lives in its `<feature>Api.ts`. Plain `usePolling` only for polls without a job.
- Chapter view: `useChapterDraft` holds the loaded chapter, its editable fields and what is unsaved, `ChapterView` the other state and the wiring, `ChapterWorkspace` the layout (step bar `ChapterSteps`, plan card, editor, tool rail `ChapterToolRail`). Rail tools register themselves: a file `components/chapterPanels/<id>.tsx` exports `panel: ChapterPanel` (`{ id, order, icon, titleKey, tipKey, badge?, when, render, commands? }`, type in `chapterPanel.ts`), collected by `components/ChapterPanels.tsx` (`?panel=<id>` opens one) and read the chapter via `useChapter()` (`chapterContext.ts`). Before an action that reads the saved chapter call its one `ensureSaved()`; never save dirty text by hand.
- Own `busy` state only in streamed flows (`useChapterWriting`, which follows the background job that writes the chapter, and `PassageRewrite`).
- Forms with a "save": `const form = useEdits(savedValues)` (`src/useEdits.ts`: `values`, `dirty`, `edit(patch)`, `discard()`, `stored(sent)`), one `store()` that rejects on failure, `run(store)` for the button and `useUnsavedInput({ dirty, busy, onSave: () => attempt(store), onDiscard: form.discard, form: formRef })` (`src/useUnsavedInput.ts`), which asks before the page is left, reloaded or closed. Any number per page; template `src/components/ContextBudgetCard.tsx`. A form that opens for editing and closes once saved: `useEditForm` (`src/useEditForm.ts`), template `BetaPersonaForm.tsx`. Input that nothing stores (typed for Claude in the chapter view): the same without `onSave`; `temporary` for a form that goes when the chapter moves on (tools, questions).
- Errors: `<ErrorMessage error={[action.error, data.error]} />` (first set one wins), or `useErrorText()` inside other UI.
- Lists edited inline (add form below, edit, delete, proposed badge with Confirm): `useCrudList` (`src/useCrudList.ts`) plus `<EditableList>`, which asks for unsaved input on its own.
- Formatting: `useFormat()` (`number`, `percent`, `date`, `money`); never build `Intl` formatters in a component. Costly actions: `useCostEstimate`/`useBudgetConfirm` from `components/useCosts.tsx` (built into `useJob`).
- Props: tabs get `project` (plus `onSaved`) or `slug`; chapter panels get `slug` and `number` (or `useChapter()`).

## i18n
- Every visible text via `useTranslation()` and a key in both `src/i18n/de/<feature>.json` and `src/i18n/en/<feature>.json`. Files are merged recursively, so a new file needs no registration; lint fails if de and en differ or a key is defined twice.
- Backend error texts: `errors.<area>.<reason>` with `{{param}}` placeholders, in the feature's own file (`{"autofix": {...}, "errors": {"autofix": {...}}}`). The shared `errors.json` keeps only generic codes (`network`, `validation`, `unknown`, `llm.*`, `batch.*`). Lint checks that every backend code has a text.
- Enum values use dynamic keys, e.g. ``t(`entityType.${type}`)``. The UI language is separate from the book language (`project.language`).
