# Starts LanguageTool (Docker), backend and frontend on Windows.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

foreach ($tool in @("uv", "npm")) {
    if (-not (Get-Command $tool -ErrorAction SilentlyContinue)) {
        Write-Host "Error: '$tool' is not installed or not in PATH." -ForegroundColor Red
        Write-Host "uv: https://docs.astral.sh/uv/  |  Node.js (includes npm): https://nodejs.org"
        Write-Host "After installing, close this window and start again."
        exit 1
    }
}

if (-not (Test-Path .env)) {
    Set-Content -Path .env -Encoding ascii -Value "ANTHROPIC_API_KEY="
    Write-Host "Note: .env created. Please add your ANTHROPIC_API_KEY (open the .env file in Notepad), then start again."
}

if (Get-Command docker -ErrorAction SilentlyContinue) {
    docker compose up -d languagetool
} else {
    Write-Warning "Docker not found, spell check is disabled."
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
