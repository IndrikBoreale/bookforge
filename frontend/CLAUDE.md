# Frontend conventions (React 19, Vite, TypeScript)

Root rules and the module map: [../CLAUDE.md](../CLAUDE.md).

## Commands
- Lint and build (type check): `npm run lint && npm run build` (run in `frontend/`). Lint is oxlint (`.oxlintrc.json`). There are no frontend tests.
- Dev server: `npm run dev` (Vite on port 5173, `/api` is proxied to the backend). Normally started by `start.cmd`/`start.ps1`/`start.sh` in the repo root.

## Layout
- `src/api.gen.ts`: generated from the backend's OpenAPI schema by `npm run gen:api` (needs `uv`; CI fails if the file is stale). Never edit it by hand.
- `src/api.ts`: backend types and calls. Types first, as aliases of the generated schemas (`Model<'Name'>` for responses with every field present, `Body<'Name'>` for request bodies; only dict routes and streamed events are hand-written), then the `ApiError` class, the exported `request<T>()` and `json()` helpers and the `export const api = {...}` object. Series calls live separately in `src/seriesApi.ts` (`seriesApi`), built on the same helpers.
- `src/App.tsx`: top bar, language switch and top-level routes (`pages/Dashboard`, `LibraryPage`, `LearningPage`, `StyleModelPage`, `SeriesPage`, `ProjectPage`).
- `src/pages/ProjectPage.tsx`: project tabs. Each tab is a `NavLink` plus a `Route`; tabs that make no sense for translation projects are hidden via `project.translation_of`.
- `src/components/`: one default-exported component per file (`*Tab.tsx` for project tabs, `*Panel.tsx` for panels inside the chapter view).
- `src/index.css`: the only stylesheet. Reuse its classes (`stack`, `row spread`, `muted`, `hint`, `good`, `issue-list`, `badge`, button classes `small secondary`, ...) instead of inline styles.

## Calling the backend
- Add a call to `api` in `api.ts` using `request<T>(path, init)`. Use the `p(slug)` helper for project URLs and `json(method, data)` for JSON bodies.
- `request` throws `ApiError(code, params)`: the backend's `{code, params}`, `network` when the backend is unreachable, `validation` for 422, otherwise `unknown`. 204 returns `undefined`.
- Streamed endpoints (draft, passage rewrite) use `fetch` with a body reader and parse `data: <json>` events (see `streamDraft`/`streamPassage`).

## Component pattern
- New and reworked components use the hooks below. Template: `src/components/SeriesCard.tsx` (load with `useApiData`, create with `useAction`, one `<ErrorMessage>`); further examples: `StateCheckPanel.tsx` (action only), `ScriptTab.tsx` (several actions), `pages/LearningPage.tsx`.
- Only the streamed flows (`ChapterView` draft, `PassageRewrite`) and the scene-plan loop with progress and stop in `ChaptersTab` keep their own `busy` state; everything else uses the hooks. Such a loop can still report into a `useAction` error slot via its `setError`.
- Loading data: `useApiData(() => api.x(slug), [slug])` from `src/useApi.ts` gives `data`, `loading`, `error`, `reload`, `setData`. Buttons and forms: `const { run, busy, error } = useAction()`; `await run(() => api.y(...))` returns the result or `undefined` on failure. Streaming or multi-step flows keep their own `useState` for `busy` and `error: unknown`.
- Show errors with `<ErrorMessage error={error} />`; for an error text inside other UI use `useErrorText()`. Both translate `ApiError` codes via `errors.<code>`.
- Props: project tabs get `project` (and `onSaved` when they change it) or just `slug`; chapter panels get `slug` and `number`.

## i18n
- Every visible text goes through `const { t } = useTranslation()` and a key in **both** `src/i18n/de/<feature>.json` and `src/i18n/en/<feature>.json`. Never hard-code UI text.
- Each feature file holds whole top-level sections; `src/i18n/index.ts` merges all files of a language (`import.meta.glob`), so a new file needs no registration. `npm run lint` runs `scripts/check-i18n.mjs`, which fails if de and en differ in files or keys, or if a section appears in two files.
- Keys are grouped by area (`chapter.*`, `timeline.*`, `marketing.*`, ...). Backend error texts live under `errors.<area>.<reason>` and use `{{param}}` placeholders matching the backend params.
- Enum-like values are translated with dynamic keys, e.g. ``t(`entityType.${type}`)``.
- The UI language (de/en) is stored in `localStorage` (`src/i18n/index.ts`); the book language is separate (`project.language`).
