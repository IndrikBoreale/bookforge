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

## Out of scope
- An activity feed ("chapter 10 drafted", "beta report ready") needs a backend event log; a follow-up after slice 5.
