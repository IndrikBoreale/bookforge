# Waits until a pull request is merged or closed (multi-pr skill, orchestrator loop).
# Usage: scripts/wait-merge.ps1 <pr-number> [interval-seconds]
# Exit codes: 0 merged, 1 closed without merge, 2 gh error.
param(
    [Parameter(Mandatory = $true)][int]$Pr,
    [int]$Interval = 180
)

while ($true) {
    $state = gh pr view $Pr --json state --jq .state
    if ($LASTEXITCODE -ne 0) { exit 2 }
    switch ($state) {
        'MERGED' { Write-Output "PR #$Pr merged"; exit 0 }
        'CLOSED' { Write-Output "PR #$Pr closed without merge"; exit 1 }
    }
    Start-Sleep -Seconds $Interval
}
