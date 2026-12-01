# BookForge frontend

The BookForge user interface: React + TypeScript, built with Vite and linted with Oxlint.

You normally don't start it on its own. The start scripts in the repository root (`start.sh`, `start.cmd`, `start.ps1`) start the backend and the frontend together. See the [main README](../README.md).

## Development

```bash
npm install
npm run dev      # dev server at http://localhost:5173, expects the backend at http://localhost:8000
npm run lint
npm run build
```

## Translations

All UI texts live in per-feature files under `src/i18n/de/` and `src/i18n/en/` (merged in `src/i18n/index.ts`). Never hard-code visible text in components; add the key to the matching file in both languages instead (`npm run lint` checks that the key sets match). Backend errors arrive as `{code, params}` and are translated via the `errors.*` keys.
