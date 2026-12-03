# Frontend conventions (React 19, Vite, TypeScript)

Root rules and where code lives: [../CLAUDE.md](../CLAUDE.md). New feature: the `new-feature` skill.

## Commands
- Lint and build (type check): `npm run lint && npm run build` (run in `frontend/`). Lint is oxlint (`.oxlintrc.json`). There are no frontend tests.
- Dev server: `npm run dev` (Vite on port 5173, `/api` is proxied to the backend). Normally started by `start.cmd`/`start.ps1`/`start.sh` in the repo root.

## Layout
- `src/api.gen.ts`: generated from the backend's OpenAPI schema by `npm run gen:api` (needs `uv`), which `npm run dev` and `npm run build` run first. Not committed (`.gitignore`); never edit or read it. After changing backend models or routes while the dev server runs, run `npm run gen:api` again.
- `src/api.ts`: only what all features share: the `Model<'Name'>` (response with every field present) and `Body<'Name'>` (request body) aliases of the generated schemas, `Project`/`BookLanguage`/`Genre`/`SharedField` with `GENRES`/`SHARED_FIELDS`, the `ApiError` class and the helpers `request<T>()`, `json()`, `p(slug)`, `download()`, `saveBlob()` and the budget confirmation. Feature PRs normally do not touch it.
- `src/<feature>Api.ts` (`chaptersApi.ts`, `timelineApi.ts`, `seriesApi.ts`, ...): one file per backend feature with that feature's type aliases and an `export const <feature>Api = {...}` object of calls. A type lives in the file of the backend feature its model belongs to; other feature files import it from there. Only dict routes and streamed events are hand-written types.
- `src/App.tsx`: app shell (grid `sidebar | main`, full width) and top-level routes (`pages/Dashboard`, `LibraryPage`, `LearningPage`, `StyleModelPage`, `CostsPage`, `SeriesPage`, `ProjectPage`). `components/AppSidebar.tsx` holds the logo, the main nav with lucide icons, the project counter, recent projects, the budget meter and the theme and language switches; below 900 px it collapses to icons. Icons come from `lucide-react` only.
- `src/pages/ProjectPage.tsx`: project tab bar and routes. It collects every `components/*Tab.tsx` that exports `tab` (via `import.meta.glob`) and builds a `NavLink` and a `Route` for each, sorted by `order`; only the index redirect and `chapters/:number` are listed by hand. Add a tab by exporting `export const tab: ProjectTab = { path, labelKey, order, group, icon, visible?, render }` from its component file (type and docs in `src/projectTab.ts`), never by editing `ProjectPage.tsx`. Current orders: chapters 10, script 20, outline 30, bible 40, timeline 50, translation/style 60, book 70, marketing 80, settings 90, costs 100; pick a free number in between. `group` places it in the tab bar of `components/ProjectHero.tsx`: `write` (chapters, script, outline, bible, timeline), `review` (style/translation, beta readers, book), `publish` (marketing) or `meta` (settings, costs; shown as icon buttons in the hero, not in the bar). `icon` is a lucide-react component. The bar never wraps; it scrolls horizontally as a fallback. `visible(project)` hides only the NavLink (e.g. `!project.translation_of` for tabs that make no sense for translation projects); the route stays reachable.
- `src/components/`: one default-exported component per file (`*Tab.tsx` for project tabs, `*Panel.tsx` for panels inside the chapter view).
- `src/styles/tokens.css` (colour variables, resets), `layout.css` and `components.css`: the base classes. Reuse them (`stack`, `row spread`, `muted`, `hint`, `good`, `issue-list`, `badge`, button classes `small secondary`, ...) instead of inline styles. Feature rules live in `src/styles/<feature>.css` (`shell.css` for sidebar and project hero, `marketing.css`, `outline.css`, `timeline.css`, `diff.css`, `craft.css`, `autopilot.css`). A new stylesheet is imported in `src/main.tsx` after the existing ones, so the cascade order stays the same.

## Calling the backend
- Add a call to the feature's object in `src/<feature>Api.ts` (create the file for a new feature) using `request<T>(path, init)`; components import it directly (`import { chaptersApi } from '../chaptersApi'`). There is deliberately no combined `api` object, so parallel features never edit the same file. Use the `p(slug)` helper for project URLs and `json(method, data)` for JSON bodies.
- `request` throws `ApiError(code, params)`: the backend's `{code, params}`, `network` when the backend is unreachable, `validation` for 422, otherwise `unknown`. 204 returns `undefined`.
- Streamed endpoints (draft, passage rewrite) use `fetch` with a body reader and parse `data: <json>` events (see `streamDraft`/`streamPassage` in `chaptersApi.ts`).

## Component pattern
- New and reworked components use the hooks below. Template: `src/components/SeriesCard.tsx` (load with `useApiData`, create with `useAction`, one `<ErrorMessage>`); further examples: `StateCheckPanel.tsx` (action only), `ScriptTab.tsx` (several actions), `pages/LearningPage.tsx`.
- Only the streamed flows (`ChapterView` draft, `PassageRewrite`) and the scene-plan loop with progress and stop in `ChaptersTab` keep their own `busy` state; everything else uses the hooks. Such a loop can still report into a `useAction` error slot via its `setError`.
- Loading data: `useApiData(() => xApi.list(slug), [slug])` from `src/useApi.ts` gives `data`, `loading`, `error`, `reload`, `setData`. Buttons and forms: `const { run, busy, error } = useAction()`; `await run(() => xApi.save(...))` returns the result or `undefined` on failure. Streaming or multi-step flows keep their own `useState` for `busy` and `error: unknown`.
- Show errors with `<ErrorMessage error={error} />`; for an error text inside other UI use `useErrorText()`. Both translate `ApiError` codes via `errors.<code>`.
- Props: project tabs get `project` (and `onSaved` when they change it) or just `slug`; chapter panels get `slug` and `number`.

## i18n
- Every visible text goes through `const { t } = useTranslation()` and a key in **both** `src/i18n/de/<feature>.json` and `src/i18n/en/<feature>.json`. Never hard-code UI text.
- `src/i18n/index.ts` merges all files of a language recursively (`import.meta.glob`), so a new file needs no registration and a section may span several files. `npm run lint` runs `scripts/check-i18n.mjs`, which fails if de and en differ in file names or merged keys, or if a key is defined in two files of one language.
- Keys are grouped by area (`chapter.*`, `timeline.*`, `marketing.*`, ...). Backend error texts live under `errors.<area>.<reason>` and use `{{param}}` placeholders matching the backend params.
- A new feature keeps its error texts in its own file next to its UI section, e.g. `autofix.json` → `{"autofix": {...}, "errors": {"autofix": {...}}}`, instead of appending to the shared `errors.json` (a merge-conflict hotspot). Existing entries in `errors.json` stay there until moved in a mechanical PR.
- Enum-like values are translated with dynamic keys, e.g. ``t(`entityType.${type}`)``.
- The UI language (de/en) is stored in `localStorage` (`src/i18n/index.ts`); the book language is separate (`project.language`).
