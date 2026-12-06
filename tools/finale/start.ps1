# Apni Kalam: start everything for a demo, in one go (Windows, PowerShell).
#
#   powershell -ExecutionPolicy Bypass -File tools\finale\start.ps1          # GPU if there is one
#   powershell -ExecutionPolicy Bypass -File tools\finale\start.ps1 -Cpu     # force the CPU build
#
# 1. starts Docker Desktop if it is not running and waits for it,
# 2. starts the app (GPU compose file when nvidia-smi works, else CPU),
# 3. waits until the ears are loaded (the Hindi model too, on a GPU),
# 4. opens http://localhost:8790 in the default browser (https://... in room mode, APP_TLS=1).
# Nothing here needs the internet once the images are built (see FIXIT.md).
# -NoBrowser: do everything but open the browser.
param([switch]$Cpu, [int]$WaitSeconds = 600, [switch]$NoBrowser)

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
if ($gpu) { Write-Host 'GPU found: starting the GPU build.'; $files = @('-f', 'docker-compose.yml', '-f', 'docker-compose.gpu.yml') }
else { Write-Host 'No GPU (or -Cpu): starting the CPU build.'; $files = @() }
# 5 Dec: right after the app stops (a restart, room mode on or off) Docker can hold port 8790 for a few
# more seconds, and "up" fails with "ports are not available". Wait and try again.
$up = $false
for ($try = 1; $try -le 6 -and -not $up; $try++) {
    $ErrorActionPreference = 'Continue'
    $out = (& docker compose @files up -d 2>&1 | ForEach-Object { "$_" }) -join "`n"
    $code = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($code -eq 0) { $up = $true; break }
    if ($out -match 'ports are not available|port is already allocated|address already in use|Only one usage') {
        Write-Host "Port 8790 is not free yet: trying again in 5 s ($try/6)..."
        Start-Sleep -Seconds 5
    } else {
        Write-Host $out
        break
    }
}
if (-not $up) { Write-Host 'docker compose failed: see tools\finale\FIXIT.md (Compose; port 8790 in use).'; exit 1 }

Write-Host 'Waiting for the ears to load...'
# Room mode (APP_TLS=1) speaks https on the same port, with this laptop's own certificate.
    [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
    if (-not ('KalamTrustOwnCert' -as [type])) {
        Add-Type -TypeDefinition @'
using System.Net;
using System.Security.Cryptography.X509Certificates;
public class KalamTrustOwnCert : ICertificatePolicy {
    public bool CheckValidationResult(ServicePoint sp, X509Certificate cert, WebRequest req, int problem) { return true; }
}
'@
    }
    [Net.ServicePointManager]::CertificatePolicy = New-Object KalamTrustOwnCert
$base = 'http://localhost:8790'
$t0 = Get-Date
$t1 = $null
while ($true) {
    try {
        try { $h = Invoke-RestMethod -Uri "$base/api/health" -TimeoutSec 5 }
        catch { $base = if ($base -like 'https*') { 'http://localhost:8790' } else { 'https://localhost:8790' }; throw }
        $a = $h.asr
        # the Hindi ear too: Koyal loads in about 1 s on a CPU, 15-60 s on a GPU. On a CPU go on after 60 s
        # without one (ASR_HINDI_MODEL=none never loads one).
        if ($a.ready -and -not $t1) { $t1 = Get-Date }
        $ready = $a.ready -and ($a.hindi_model -or $a.hindi_error -or (-not $gpu -and ((Get-Date) - $t1).TotalSeconds -gt 60))
        if ($ready) { break }
    } catch { }
    if (((Get-Date) - $t0).TotalSeconds -gt $WaitSeconds) { Write-Host 'The app did not get ready: see tools\finale\FIXIT.md (Not ready).'; exit 1 }
    Start-Sleep -Seconds 3
}
Write-Host ("Ready: ears {0} / answers {1} / Hindi {2} on {3}; voice {4}" -f $a.model, $a.answer_model, $a.hindi_model, $a.answer_device, $h.tts.engine)
if ($base -like 'https*') { Write-Host "Room mode: other devices open https://<this laptop's Wi-Fi address>:8790" }
if (-not $NoBrowser) { Start-Process $base }
