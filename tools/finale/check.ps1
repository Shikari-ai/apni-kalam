# Apni Kalam: a two-minute check before a demo (Windows, PowerShell).
#
#   powershell -ExecutionPolicy Bypass -File tools\finale\check.ps1
#
# Checks the app answers, which ears and voices are loaded, the GPU temperature, free disk and RAM,
# that every model file is present (fetch_models --verify), and runs the fast unit tests.
# Prints OK / PROBLEM lines; for each PROBLEM see tools\finale\FIXIT.md.
# Room mode (APP_TLS=1) is found by itself: the same port then speaks https. Another port: $env:APP_PORT.
$root = Resolve-Path (Join-Path $PSScriptRoot '..\..')
Set-Location $root
$bad = 0
function Ok($m) { Write-Host "OK       $m" }
function Bad($m) { Write-Host "PROBLEM  $m" -ForegroundColor Yellow; $script:bad++ }

$port = if ($env:APP_PORT) { $env:APP_PORT } else { '8790' }
$base = "http://localhost:$port"
try { Invoke-RestMethod -Uri "$base/api/health" -TimeoutSec 5 | Out-Null } catch {
    # room mode (APP_TLS=1): https with this laptop's own certificate, which this check trusts.
    # (A scriptblock callback fails in PowerShell 5.1: "no Runspace available"; a small C# policy works.)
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
    try { Invoke-RestMethod -Uri "https://localhost:$port/api/health" -TimeoutSec 5 | Out-Null; $base = "https://localhost:$port" } catch { }
}
if ($base -like 'https*') { Ok "room mode: https on port $port (other devices open https://<this laptop's Wi-Fi address>:$port)" }
# Room mode = other devices can reach the app (https, or Docker publishes the port on every address).
# Then the teacher PIN is what keeps students out of the papers and other students' answers.
$published = "$(docker compose port kalam 8790 2>$null)"
$room = ($base -like 'https*') -or ($published -like '0.0.0.0:*')
try {
    $tp = Invoke-RestMethod -Uri "$base/api/teacher" -TimeoutSec 5
    if ($room -and -not $tp.pin_set) { Bad 'room mode is on but no teacher PIN is set: anyone on this Wi-Fi can open the Teacher page (Teacher -> Teacher PIN; see FIXIT: Room mode)' }
    elseif ($room) { Ok 'room mode: a teacher PIN is set' }
} catch { }

try {
    $h = Invoke-RestMethod -Uri "$base/api/health" -TimeoutSec 5
    if ($h.asr.ready) { Ok ("app answers; ears: {0}, answers: {1}, Hindi: {2}, device: {3}" -f $h.asr.model, $h.asr.answer_model, $h.asr.hindi_model, $h.asr.answer_device) }
    else { Bad 'app answers but the ears are not ready (still loading? wait a minute)' }
    if ($h.tts.ready) { Ok ("voice: {0}" -f $h.tts.engine) } else { Bad 'Kalam''s voice is not ready' }
    # 4 Dec: on the CPU Hindi answers (Koyal) come back in about 1 s, English and maths in about 7 s
    if ($h.asr.answer_device -ne 'cuda') { Bad 'answers run on the CPU: Hindi is fine (about 1 s), English and maths answers wait about 7 s (see FIXIT: CPU)' }
    if ($h.asr.hindi_model -and $h.asr.hindi_model -notlike 'koyal*') { Bad ("Hindi ear is {0}, not Koyal (Koyal files missing? see FIXIT: Koyal)" -f $h.asr.hindi_model) }
    elseif ($h.asr.hindi_model) {
        $hot = if ($h.asr.paper_hotwords) { "; listens for the paper's words: {0}" -f $h.asr.paper_hotwords } else { '' }
        Ok ("Hindi ear: {0}; English words in Hindi answers: {1}; paper words: {2}{3}" -f $h.asr.hindi_model, $h.asr.english_words, $h.asr.paper_words, $hot)
        # the GPU stalled once (a game on it?) and the Hindi ear moved to the CPU for this run
        if ($h.asr.answer_device -eq 'cuda' -and $h.asr.hindi_device -eq 'cpu') { Bad 'the Hindi ear moved to the CPU after the GPU stalled (another program on the GPU?): Hindi still about 1 s. Close that program, then docker compose down and start.ps1 (see FIXIT: GPU stalled)' }
    }
    # no Hindi ear: say why (failed, or still loading right after a start)
    elseif ($h.asr.hindi_error) { Bad ("no Hindi ear ({0}): Hindi answers are slower and less accurate (see FIXIT: Koyal)" -f $h.asr.hindi_error) }
    else { Bad 'the Hindi ear is still loading: wait 30 s, then run check.ps1 again' }
} catch { Bad "the app does not answer on $base (run tools\finale\start.ps1)" }

# One real answer, end to end: Kalam's own Hindi voice says a line, the ear writes it down.
try {
    # a Hindi line about photosynthesis, as base64 (PowerShell 5.1 reads this file as ANSI)
    $line = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('4KSq4KWN4KSw4KSV4KS+4KS2IOCkuOCkguCktuCljeCksuClh+Ckt+CkoyDgpK7gpYfgpIIg4KSq4KWM4KSn4KWHIOCkuOClguCksOCknCDgpJXgpYAg4KSw4KWL4KS24KSo4KWAIOCkuOClhyDgpIXgpKrgpKjgpL4g4KSW4KS+4KSo4KS+IOCkrOCkqOCkvuCkpOClhyDgpLngpYjgpII='))
    $body = @{ text = $line; lang = 'hi' } | ConvertTo-Json
    $wav = Join-Path $env:TEMP 'kalam_check.wav'
    Invoke-WebRequest -Uri "$base/api/tts" -Method Post -ContentType 'application/json; charset=utf-8' `
        -Body ([Text.Encoding]::UTF8.GetBytes($body)) -OutFile $wav -TimeoutSec 30 | Out-Null
    $sw = [Diagnostics.Stopwatch]::StartNew()
    $resp = Invoke-WebRequest -Uri "$base/api/stt?lang=hi&mode=answer" -Method Post -ContentType 'audio/wav' -InFile $wav -TimeoutSec 60 -UseBasicParsing
    $sw.Stop()
    # PowerShell 5.1 reads the reply as Latin-1: decode the bytes as UTF-8 ourselves
    $r = [Text.Encoding]::UTF8.GetString($resp.RawContentStream.ToArray()) | ConvertFrom-Json
    $s = [math]::Round($sw.Elapsed.TotalSeconds, 1)
    $said = ($line -replace '[^\p{L}\p{M}\p{N} ]', '').Split(' ', [StringSplitOptions]::RemoveEmptyEntries)
    $heard = ([string]$r.text -replace '[^\p{L}\p{M}\p{N} ]', '').Split(' ', [StringSplitOptions]::RemoveEmptyEntries)
    $same = (($said -join ' ') -eq ($heard -join ' '))
    $what = if ($same) { 'word for word' } else { "{0} words heard for {1} said, not word for word" -f $heard.Count, $said.Count }
    if (-not $r.text) { Bad "a test answer came back empty ($s s)" }
    elseif ($s -le 2.5) { Ok "a test answer took $s s, $what" }
    else { Bad "a test answer took $s s (want 2.5 s or less), $what`: close other GPU programs, see FIXIT: slow" }
} catch { Bad 'the test answer failed (is the app up? is the voice ready?)' }

# Other programs on the GPU: renders, recorders and games slow the ear or run it out of memory (4 GB)
$heavy = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match '^(blender|obs64|obs32|ffmpeg.*|Resolve|cs2|GTA5|FiveM.*|FortniteClient.*|RobloxPlayer.*|steam)$' }
if ($heavy) { Bad ("heavy programs running: {0} (close them before the demo)" -f (($heavy.ProcessName | Sort-Object -Unique) -join ', ')) }
else { Ok 'no renders, recorders or games running' }
# Any other program that is using the GPU right now, by Windows' own GPU counters (any name: a game that
# shares the 4 GB card can stall the ears for minutes, measured 6 Dec). The app itself runs inside WSL.
try {
    $own = '^(Idle|System|dwm|explorer|vmmem.*|com\.docker.*|wsl.*|Docker Desktop|csrss|powershell|pwsh)$'
    $gpuUse = (Get-Counter '\GPU Engine(*)\Utilization Percentage' -ErrorAction Stop).CounterSamples |
        Where-Object { $_.InstanceName -match '^pid_(\d+)_' } |
        Group-Object { [int]($_.InstanceName -replace '^pid_(\d+)_.*', '$1') } |
        ForEach-Object { [pscustomobject]@{ Id = [int]$_.Name; Pct = ($_.Group | Measure-Object CookedValue -Sum).Sum } } |
        Where-Object { $_.Pct -ge 5 } |
        ForEach-Object { $p = Get-Process -Id $_.Id -ErrorAction SilentlyContinue
            if ($p -and $p.ProcessName -notmatch $own) { '{0} {1:N0}%' -f $p.ProcessName, $_.Pct } }
    if ($gpuUse) { Bad ("other programs are using the GPU: {0} (close them: they share its 4 GB with Kalam's ears)" -f ($gpuUse -join ', ')) }
    else { Ok 'no other program is using the GPU' }
} catch { }

try {
    $t = (nvidia-smi --query-gpu=temperature.gpu,memory.used,memory.total --format=csv,noheader 2>$null)
    if ($t) { $c = [int]($t.Split(',')[0]); if ($c -le 83) { Ok "GPU $t" } else { Bad "GPU is hot: $t (let it cool, check the fan)" } }
} catch { }

$d = Get-PSDrive -Name ($root.Path.Substring(0, 1))
if ($d.Free -gt 5GB) { Ok ("disk: {0:N1} GB free" -f ($d.Free / 1GB)) } else { Bad ("disk: only {0:N1} GB free" -f ($d.Free / 1GB)) }
$os = Get-CimInstance Win32_OperatingSystem
$free = $os.FreePhysicalMemory * 1KB
$dockerUp = $false
if ($free -le 3GB) { docker info --format '{{.ServerVersion}}' *> $null; $dockerUp = ($LASTEXITCODE -eq 0) }
if ($dockerUp) {
    # Docker's Linux VM keeps file cache it no longer needs (5 Dec: 4.9 GB of it, 0.7 GB free for Windows).
    # Dropping that cache stops no program; Windows gets the memory back within seconds.
    wsl.exe -d docker-desktop -e sh -c 'sync; echo 1 > /proc/sys/vm/drop_caches' *> $null
    if ($LASTEXITCODE -eq 0) {
        $before = $free
        for ($i = 0; $i -lt 10 -and $free -le 3GB; $i++) {
            Start-Sleep -Seconds 2
            $free = (Get-CimInstance Win32_OperatingSystem).FreePhysicalMemory * 1KB
        }
        Write-Host ("         RAM: cleared Docker's file cache, {0:N1} -> {1:N1} GB free" -f ($before / 1GB), ($free / 1GB))
    }
}
if ($free -gt 3GB) { Ok ("RAM: {0:N1} GB free" -f ($free / 1GB)) } else { Bad ("RAM: only {0:N1} GB free (close Chrome tabs, other Claude sessions, renders; see FIXIT: RAM)" -f ($free / 1GB)) }

python server\fetch_models.py --verify *> $env:TEMP\kalam_verify.txt
if ($LASTEXITCODE -eq 0) { Ok 'all model files present (fetch_models --verify)' } else { Bad "a model file is missing: see $env:TEMP\kalam_verify.txt" }

# node marks its totals with a non-ASCII sign that PowerShell 5.1 can read as 1-3 odd characters
$n = node --test tests/core.test.mjs tests/math.test.mjs tests/paper.test.mjs tests/guess.test.mjs tests/audio.test.mjs 2>&1 | ForEach-Object { if ("$_" -match '^\S{1,4} ((pass|fail) \d+)\s*$') { $Matches[1] } }
if (($n -join ' ') -match 'pass [1-9]' -and ($n -join ' ') -match 'fail 0') { Ok ("unit tests: " + ($n -join ', ')) } else { Bad ("unit tests: " + ($n -join ', ')) }

if ($bad -eq 0) { Write-Host "`nAll good." } else { Write-Host "`n$bad problem(s): see tools\finale\FIXIT.md" }
