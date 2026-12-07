# Laptop benchmark, 7 Dec 2026 (option 2: at most 3 workers, so Windows keeps enough memory).
# Runs in its own PowerShell window, so it does not depend on any other program staying open.
$ErrorActionPreference = 'Continue'
$env:Path = 'C:\Program Files\Docker\Docker\resources\bin;' + $env:Path
$repo = 'I:\USM\Year4\Sem1\CST435-Cloud\Assignments\Assignment 2\arXiv-AI-Research-Trends'
Set-Location $repo
$logs = Join-Path $repo 'docs\logs'
$status = Join-Path $repo 'results\dev\bench-status.txt'

# Memory + paging every 10 s for the whole run (evidence for the report).
$mem = Start-Process typeperf -ArgumentList '"\Memory\Available MBytes"','"\Memory\Pages Input/sec"','-si','10','-o',('"' + (Join-Path $repo 'results\dev\bench-memory-2026-12-07.csv') + '"'),'-y' -WindowStyle Hidden -PassThru

"A started $(Get-Date -Format s)" | Out-File $status -Encoding utf8
python run.py bench --workers 1 2 3 --repeats 3 --dataset full --label laptop-i7-13700HX 2>&1 | Tee-Object -FilePath (Join-Path $logs '2026-12-07-bench-A-workers-full.txt')
"A exit $LASTEXITCODE $(Get-Date -Format s)" | Out-File $status -Append -Encoding utf8

python run.py bench --workers 3 --repeats 3 --dataset sample_10pct sample_25pct sample_50pct --label laptop-i7-13700HX 2>&1 | Tee-Object -FilePath (Join-Path $logs '2026-12-07-bench-B-datasize.txt')
"B exit $LASTEXITCODE $(Get-Date -Format s)" | Out-File $status -Append -Encoding utf8

Stop-Process -Id $mem.Id -ErrorAction SilentlyContinue
"DONE $(Get-Date -Format s)" | Out-File $status -Append -Encoding utf8
Write-Host "`nBenchmark finished. You can close this window."
