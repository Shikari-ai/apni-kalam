# Speak text with a Windows OneCore voice (e.g. the Indian-English Heera / Ravi) into a WAV file.
# usage: powershell -File tests/e2e/winvoice.ps1 -Voice Heera -Out C:\path\list.json
# list.json: [{"text": "chaar", "file": "C:\\...\\x.wav"}, ...]   (test clips only; nothing leaves the laptop)
param([string]$Voice = "Heera", [string]$List)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType = WindowsRuntime]
$asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
function Await($op, [Type]$t) { $task = $asTask.MakeGenericMethod($t).Invoke($null, @($op)); $task.Wait(-1) | Out-Null; $task.Result }
$synth = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
$v = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.DisplayName -like "*$Voice*" } | Select-Object -First 1
if (-not $v) { Write-Error "voice $Voice not found"; exit 1 }
$synth.Voice = $v
$items = Get-Content -Raw -Encoding UTF8 $List | ConvertFrom-Json
foreach ($it in $items) {
    $stream = Await ($synth.SynthesizeTextToStreamAsync($it.text)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
    $reader = New-Object Windows.Storage.Streams.DataReader($stream.GetInputStreamAt(0))
    $n = [uint32]$stream.Size
    $null = Await ($reader.LoadAsync($n)) ([uint32])
    $bytes = New-Object byte[] $n
    $reader.ReadBytes($bytes)
    [System.IO.File]::WriteAllBytes($it.file, $bytes)
}
Write-Output "$($items.Count) clips with $($v.DisplayName)"
