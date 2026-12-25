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
    Write-Host "Starting LanguageTool (spell check). The first start downloads several hundred MB and can take some minutes."
    # Docker reports the download on stderr: never hide it, or the window stays empty meanwhile.
    # Windows PowerShell can turn stderr into error records, which "Stop" would make fatal;
    # Docker not running must only disable the spell check.
    $ErrorActionPreference = "Continue"
    docker compose up -d languagetool
    $dockerExit = $LASTEXITCODE
    $ErrorActionPreference = "Stop"
    if ($dockerExit -ne 0) {
        Write-Warning "LanguageTool could not be started (is Docker Desktop running?). Spell check is disabled."
    }
} else {
    Write-Warning "Docker not found, spell check is disabled."
}

# Install backend packages before both processes start: the backend and the frontend's
# predev step (which generates src/api.gen.ts from the backend) both use this environment.
Write-Host "Checking the backend packages. After an update, new ones are downloaded."
uv sync --directory backend
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "Starting BookForge. The browser opens by itself."
$backend = Start-Process -PassThru -NoNewWindow -WorkingDirectory backend `
    -FilePath uv -ArgumentList "run", "uvicorn", "app.main:app", "--port", "8000"

try {
    Set-Location frontend
    # Install when node_modules is missing or older than package.json / package-lock.json
    # (npm writes node_modules/.package-lock.json on every install). "npm ci", not "npm install":
    # that one can rewrite package-lock.json, and the next "git pull" then refuses to update.
    $stamp = "node_modules/.package-lock.json"
    $stale = -not (Test-Path $stamp)
    if (-not $stale) {
        $installed = (Get-Item $stamp).LastWriteTime
        $stale = @("package.json", "package-lock.json") |
            Where-Object { (Test-Path $_) -and (Get-Item $_).LastWriteTime -gt $installed }
    }
    if ($stale) {
        npm ci
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
    npm run dev -- --open
} finally {
    Stop-Process -Id $backend.Id -ErrorAction SilentlyContinue
}
