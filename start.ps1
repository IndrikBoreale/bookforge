# Startet LanguageTool (Docker), Backend und Frontend unter Windows.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

foreach ($tool in @("uv", "npm")) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        Write-Host "Fehler: '$tool' ist nicht installiert oder nicht im PATH." -ForegroundColor Red
        Write-Host "uv: https://docs.astral.sh/uv/  |  Node.js (enthaelt npm): https://nodejs.org"
        Write-Host "Nach der Installation dieses Fenster schliessen und neu starten."
        exit 1
    }
}

if (-not (Test-Path .env)) {
    Set-Content -Path .env -Encoding ascii -Value "ANTHROPIC_API_KEY="
    Write-Host "Hinweis: .env angelegt. Bitte ANTHROPIC_API_KEY eintragen (Datei .env im Editor oeffnen)."
}

if (Get-Command docker -ErrorAction SilentlyContinue) {
    docker compose up -d languagetool
} else {
    Write-Warning "Docker nicht gefunden, Rechtschreibpruefung ist deaktiviert."
}

$backend = Start-Process -PassThru -NoNewWindow -WorkingDirectory backend `
    -FilePath uv -ArgumentList "run", "uvicorn", "app.main:app", "--port", "8000"

try {
    Set-Location frontend
    if (-not (Test-Path node_modules)) { npm install }
    npm run dev -- --open
} finally {
    Stop-Process -Id $backend.Id -ErrorAction SilentlyContinue
}
