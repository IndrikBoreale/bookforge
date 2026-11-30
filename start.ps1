# Startet LanguageTool (Docker), Backend und Frontend unter Windows.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

if (-not (Test-Path .env)) {
    Copy-Item .env.example .env
    Write-Host "Hinweis: .env angelegt. Bitte ANTHROPIC_API_KEY eintragen."
}

if (Get-Command docker -ErrorAction SilentlyContinue) {
    docker compose up -d languagetool
} else {
    Write-Warning "Docker nicht gefunden, Rechtschreibprüfung ist deaktiviert."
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
