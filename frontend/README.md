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

All UI texts live in `src/i18n/de.json` and `src/i18n/en.json`. Never hard-code visible text in components; add a key to both files instead. Backend errors arrive as `{code, params}` and are translated via the `errors.*` keys.
