# Runs the CI checks locally, but only for the parts this branch changes
# (compared with origin/main, including uncommitted and untracked files).
# Usage: scripts/check.ps1 [--all]
param([switch]$All)
if ($args -contains '--all') { $All = $true }
$unknown = $args | Where-Object { $_ -ne '--all' }
if ($unknown) { Write-Error "Unknown argument: $unknown"; exit 2 }

$ErrorActionPreference = 'Continue'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$script:Failed = @()
$script:Passed = @()

# Runs a script block quietly in a sub folder; prints its output only on failure.
function Invoke-Step([string]$Name, [string]$Dir, [scriptblock]$Command) {
    Write-Host ('  {0,-28}' -f $Name) -NoNewline
    Push-Location (Join-Path $Root $Dir)
    try {
        $global:LASTEXITCODE = 0
        $output = & $Command 2>&1 | Out-String
        $ok = $LASTEXITCODE -eq 0
    } catch {
        $output = $_ | Out-String
        $ok = $false
    } finally {
        Pop-Location
    }
    if ($ok) {
        Write-Host 'ok'
        $script:Passed += "$script:Area/$Name"
    } else {
        Write-Host 'FAILED' -ForegroundColor Red
        ($output -split "`r?`n" | Select-Object -Last 40) | ForEach-Object { Write-Host "      $_" }
        $script:Failed += "$script:Area/$Name"
    }
}

$backend = $frontend = $finetune = [bool]$All
if (-not $All) {
    git fetch -q origin main 2>$null
    if ($LASTEXITCODE -ne 0) { Write-Host 'warning: git fetch failed, comparing with the last known origin/main' }
    $changed = @(
        git diff --name-only origin/main...HEAD
        git diff --name-only HEAD 2>$null
        git ls-files --others --exclude-standard
    ) | Where-Object { $_ }
    if (-not $changed) {
        Write-Host 'No changes against origin/main. Use --all to run every check.'
        exit 0
    }
    if ($changed -match '^(\.github/workflows/ci\.yml|frontend/scripts/check-size\.mjs|scripts/check\.(sh|ps1))$') {
        $backend = $frontend = $finetune = $true
    }
    if ($changed -match '^backend/') { $backend = $frontend = $true }
    if ($changed -match '^frontend/') { $frontend = $true }
    if ($changed -match '^finetune/') { $finetune = $true }
}

if (-not ($backend -or $frontend -or $finetune)) {
    Write-Host 'No backend, frontend or finetune changes: nothing to check.'
    exit 0
}

if ($backend) {
    $script:Area = 'backend'; Write-Host $script:Area
    Invoke-Step 'ruff format' backend { uv run ruff format --check . }
    Invoke-Step 'ruff check' backend { uv run ruff check . }
    Invoke-Step 'pytest' backend { uv run pytest -q -n auto }
}

if ($frontend) {
    $script:Area = 'frontend'; Write-Host $script:Area
    if (-not (Test-Path frontend/node_modules)) { Invoke-Step 'npm ci' frontend { npm ci } }
    Invoke-Step 'lint' frontend { npm run lint }
    Invoke-Step 'build' frontend { npm run build }
    Invoke-Step 'api.gen.ts up to date' frontend {
        $before = git hash-object src/api.gen.ts
        $backup = New-TemporaryFile
        Copy-Item src/api.gen.ts $backup -Force
        npm run gen:api
        if ($LASTEXITCODE -ne 0) { Remove-Item $backup; return }
        $same = (git hash-object src/api.gen.ts) -eq $before
        # Same content: put the original back so only line endings never show as a change.
        if ($same) { Copy-Item $backup src/api.gen.ts -Force }
        Remove-Item $backup
        if (-not $same) {
            'src/api.gen.ts was stale and has been regenerated: review and commit it.'
            $global:LASTEXITCODE = 1
        }
    }
}

if ($finetune) {
    $script:Area = 'finetune'; Write-Host $script:Area
    $ft = @('run', '--no-project', '--python', '3.12', '--with', 'pytest', '--with', 'ruff', '--with', 'pyyaml')
    Invoke-Step 'ruff check' finetune { uv @ft ruff check . }
    Invoke-Step 'ruff format' finetune { uv @ft ruff format --check . }
    Invoke-Step 'pytest' finetune { uv @ft python -m pytest -q tests }
    Invoke-Step 'py_compile' finetune { uv @ft python -m py_compile train.py serve.py }
}

Write-Host ''
if ($script:Failed.Count -eq 0) {
    Write-Host "All $($script:Passed.Count) checks passed." -ForegroundColor Green
    exit 0
}
$total = $script:Passed.Count + $script:Failed.Count
Write-Host "$($script:Failed.Count) of $total checks failed: $($script:Failed -join ', ')" -ForegroundColor Red
exit 1
