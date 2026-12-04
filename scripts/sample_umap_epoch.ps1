# Sample the seeded optimizer in this checkout's running Windows study. Only three integer locals leave the profiler.
# https://github.com/benfred/py-spy and https://umap-learn.readthedocs.io/en/latest/_modules/umap/layouts.html
param([Parameter(Mandatory)][string]$Snapshot, [Parameter(Mandatory)][int]$WorkerId)
$ErrorActionPreference = 'Stop'
if ($Snapshot -notmatch '^[A-Za-z0-9_-]+$') { return }
$checkout = Split-Path -Parent $PSScriptRoot
$folder = Join-Path $checkout "results/$Snapshot"
$state = Get-Content -Raw -LiteralPath (Join-Path $checkout 'results/progress.json') | ConvertFrom-Json
if ($state.snapshot -ne $Snapshot -or $state.stage -ne 'UMAP in 10 dimensions' -or $state.seed -ne 42) { return }
$worker = Get-CimInstance Win32_Process -Filter "ProcessId=$WorkerId"
if (-not $worker -or $worker.Name -ne 'python.exe') { return }
$parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($worker.ParentProcessId)"
$suffix = 'atlas\.cli refresh --all-papers --snapshot ' + [regex]::Escape($Snapshot) + ' --through main$'
if ($parent.ExecutablePath -ne (Join-Path $checkout '.venv/Scripts/python.exe' | Resolve-Path).Path -or
    $worker.CommandLine -notmatch $suffix -or $parent.CommandLine -notmatch $suffix) { return }

# Suppress the raw stack and surrounding frames, including on an unsuccessful sample.
$raw = (& uvx --offline --quiet --from py-spy py-spy dump --pid $WorkerId --nonblocking --locals --json 2>$null | Out-String)
if ($LASTEXITCODE -ne 0 -or -not $raw) { return }
$stacks = ConvertFrom-Json -InputObject $raw
$frame = @($stacks.frames | Where-Object { $_.filename -match '[\\/]umap[\\/]layouts\.py$' -and $_.name -eq 'optimize_layout_euclidean' }) | Select-Object -First 1
$counts = @{}
foreach ($v in $frame.locals) {
    if ($v.name -in @('n','n_epochs','dim') -and $v.repr -match '^\d+$') { $counts[$v.name] = [int]$v.repr }
}
if ($counts.Count -ne 3 -or $counts.dim -ne 10 -or $counts.n -ge $counts.n_epochs) { return }
# n is the current zero-based epoch, hence also the number of whole epochs already finished.
$row = [ordered]@{
    observed_at = [DateTimeOffset]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ss.fffZ')
    stage_started_at = ([DateTimeOffset]$state.updated_at).UtcDateTime.ToString('yyyy-MM-ddTHH:mm:ssZ')
    seed = [int]$state.seed
    dimensions = $counts.dim
    completed_epochs = $counts.n
    total_epochs = $counts.n_epochs
    worker_started_at = $worker.CreationDate.ToUniversalTime().ToString('yyyy-MM-ddTHH:mm:ssZ')
}
$line = $row | ConvertTo-Json -Compress
[IO.File]::AppendAllText((Join-Path $folder 'work/umap-epoch-observations.jsonl'), $line + [Environment]::NewLine,
    [Text.UTF8Encoding]::new($false))
Write-Output $line
