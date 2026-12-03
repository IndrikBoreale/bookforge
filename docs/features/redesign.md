# Frontend redesign (M23)

## Goal
BookForge should look like a finished desktop product, not a hobby project. Today everything sits in a 960 px column (the eleven project tabs wrap), Georgia is the UI font, there are only seven colour variables and several hard-coded colours, and there are no icons, empty states, loading skeletons or app shell.

## Direction (chosen by the owner from mockups)
- **Platform look ("style E")**, inspired by Steam/Battle.net, getquin/Parqet, GitHub and Intercom/Customer.io: navy-slate dark theme and GitHub-grey light theme, one bright blue accent, left sidebar with counters and a budget meter, a project hero with a cover, KPI cards with trend and sparkline, GitHub-style labels and tables.
- **Linear-like density ("style A")**: compact rows, keyboard-first, `Ctrl+K` command palette.
- Light and dark are designed equally: system default plus a manual toggle (system, light, dark).
- Serif (Georgia) stays only for book text: editor, live text, previews, summaries, issue context.
- No Tailwind and no UI framework. New dependencies: `lucide-react` (icons), `@fontsource-variable/inter` (self-hosted, works offline).

## Approach
Restyle through tokens and the existing class names first, so most components change their look without code edits. Then add a few primitives (`components/ui/`) and touch components only where the layout is wrong.

## Slices
Merge strictly in this order. A slice starts from `main` only after its predecessor is merged.

| # | Slice | Contains | Depends on | Branch |
|---|---|---|---|---|
| 1 | Spec and CSS split | this file, ROADMAP row; split `styles/base.css` into `tokens.css`, `layout.css`, `components.css` in the same rule order, no behaviour change (~0 LoC) | – | claude/redesign-1-split-css |
| 2 | Tokens, Inter, theme toggle | token set in `tokens.css` (surfaces, line, text, accent, ok/warn/bad with tints, radius, spacing, shadow scales); dark navy and light GitHub-grey via `:root[data-theme]` with `prefers-color-scheme` fallback; every hard-coded colour in `styles/*.css` replaced by tokens; Inter for the UI; theme switch stored in `localStorage` next to the language select, i18n `theme.*`; restyled buttons, inputs, badges, cards, tables, hints (~150 LoC) | 1 | claude/redesign-2-tokens |
| 3 | App shell, grouped project tabs | `components/AppSidebar.tsx` (logo, nav with lucide icons, project counter, recent projects, budget meter via `useCosts`, theme and language at the bottom); `App.tsx` as grid `sidebar | main`, full width; `ProjectTab` gets `group` (`write`, `review`, `publish`, `meta`) and `icon`, set in every `*Tab.tsx`; `components/ProjectHero.tsx` (cover placeholder, title, genre/series/language labels, "continue writing" action, grouped tab bar without wrapping, settings and costs as icon buttons); banners below the hero; `frontend/CLAUDE.md` updated (~400 LoC) | 2 | claude/redesign-3-shell |
| 4 | Primitives, dashboard, Ctrl+K | `components/ui/` `KpiCard` (value, trend, sparkline), `EmptyState`, `Skeleton`, compact table rows (32 px, numbers right-aligned); Dashboard as overview (last project hero, KPI row, project grid with covers); chapters tab as compact table (number, title, status label, words, progress); `CommandPalette.tsx` on `Ctrl+K` for projects, project tabs, chapters and pages from existing APIs; i18n `ui.json`, `palette.json` (~500 LoC) | 3 | claude/redesign-4-dashboard |
| 5 | Page sweep and display fixes | every page and tab in both themes at 1440 and 1024 px: stray line breaks, overflow, squashed grids (`.split`, `.two-col`, `.metrics`, tables), inline styles to classes, loading `…` to `Skeleton`, empty lists to `EmptyState`; chapter view with a centred reading column and collapsible side panels (~300 LoC) | 4 | claude/redesign-5-sweep |

## Out of scope
- An activity feed ("chapter 10 drafted", "beta report ready") needs a backend event log; a follow-up after slice 5.
