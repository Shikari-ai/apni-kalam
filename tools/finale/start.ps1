# Apni Kalam: start everything for a demo, in one go (Windows, PowerShell).
#
#   powershell -ExecutionPolicy Bypass -File tools\finale\start.ps1          # GPU if there is one
#   powershell -ExecutionPolicy Bypass -File tools\finale\start.ps1 -Cpu     # force the CPU build
#
# 1. starts Docker Desktop if it is not running and waits for it,
# 2. starts the app (GPU compose file when nvidia-smi works, else CPU),
# 3. waits until the ears are loaded (the Hindi model too, on a GPU),
# 4. opens http://localhost:8790 in the default browser.
# Nothing here needs the internet once the images are built (see FIXIT.md).
param([switch]$Cpu, [int]$WaitSeconds = 600)

$ErrorActionPreference = 'Stop'
$root = Resolve-Path (Join-Path $PSScriptRoot '..\..')
Set-Location $root

function Test-Docker { try { docker info --format '{{.ServerVersion}}' 2>$null | Out-Null; return $LASTEXITCODE -eq 0 } catch { return $false } }

if (-not (Test-Docker)) {
    Write-Host 'Docker is not running: starting Docker Desktop...'
    # per-machine or per-user install (this laptop: per-user, AppData\Local\Programs\DockerDesktop)
    $exe = @((Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe'),
             (Join-Path $env:LOCALAPPDATA 'Programs\DockerDesktop\Docker Desktop.exe')) | Where-Object { Test-Path $_ } | Select-Object -First 1
    if ($exe) { Start-Process $exe } else { Write-Host 'Start Docker Desktop yourself (Start menu), then run this again.'; exit 1 }
    $t0 = Get-Date
    while (-not (Test-Docker)) {
        if (((Get-Date) - $t0).TotalSeconds -gt 180) { Write-Host 'Docker did not start in 3 minutes: see tools\finale\FIXIT.md (Docker).'; exit 1 }
        Start-Sleep -Seconds 3
    }
}
Write-Host 'Docker is running.'

$gpu = $false
if (-not $Cpu) { try { nvidia-smi -L 2>$null | Out-Null; $gpu = ($LASTEXITCODE -eq 0) } catch { $gpu = $false } }
if ($gpu) {
    Write-Host 'GPU found: starting the GPU build.'
    docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d
} else {
    Write-Host 'No GPU (or -Cpu): starting the CPU build.'
    docker compose up -d
}
if ($LASTEXITCODE -ne 0) { Write-Host 'docker compose failed: see tools\finale\FIXIT.md (Compose).'; exit 1 }

Write-Host 'Waiting for the ears to load...'
$t0 = Get-Date
while ($true) {
    try {
        $h = Invoke-RestMethod -Uri 'http://localhost:8790/api/health' -TimeoutSec 5
        $a = $h.asr
        $ready = $a.ready -and (-not $gpu -or $a.hindi_model -or $a.hindi_error)
        if ($ready) { break }
    } catch { }
    if (((Get-Date) - $t0).TotalSeconds -gt $WaitSeconds) { Write-Host 'The app did not get ready: see tools\finale\FIXIT.md (Not ready).'; exit 1 }
    Start-Sleep -Seconds 3
}
Write-Host ("Ready: ears {0} / answers {1} / Hindi {2} on {3}; voice {4}" -f $a.model, $a.answer_model, $a.hindi_model, $a.answer_device, $h.tts.engine)
Start-Process 'http://localhost:8790'
