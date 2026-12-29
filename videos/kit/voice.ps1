# Speaks lines of text with a voice that is built into Windows (OneCore), into WAV files. Nothing leaves the PC.
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File voice.ps1 -Jobs jobs.json
# jobs.json: a list of { voice, ssml, file }. Without -Jobs it lists the English voices, one name a line.
# Windows PowerShell 5.1 runs it (the newer PowerShell cannot load these Windows types): plain ASCII, old syntax.
param([string]$Jobs)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType = WindowsRuntime]
$null = [Windows.Storage.Streams.DataReader, Windows.Storage.Streams, ContentType = WindowsRuntime]
$voices = [Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | Where-Object { $_.Language -like 'en-*' }
if (-not $Jobs) {
    $voices | ForEach-Object { $_.DisplayName }
    exit 0
}

$wait = [WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1

function Wait-Async($Operation, [type]$Gives) {
    $task = $wait.MakeGenericMethod($Gives).Invoke($null, @($Operation))
    $task.Wait()
    return $task.Result
}

$speaker = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
foreach ($job in (Get-Content -Raw -Encoding UTF8 -LiteralPath $Jobs | ConvertFrom-Json)) {
    $voice = $voices | Where-Object { $_.DisplayName -eq $job.voice } | Select-Object -First 1
    if (-not $voice) { throw "This Windows has no voice called '$($job.voice)'. It has: $(($voices | ForEach-Object { $_.DisplayName }) -join ', ')." }
    $speaker.Voice = $voice
    $stream = Wait-Async ($speaker.SynthesizeSsmlToStreamAsync($job.ssml)) ([Windows.Media.SpeechSynthesis.SpeechSynthesisStream])
    $reader = New-Object Windows.Storage.Streams.DataReader ($stream.GetInputStreamAt(0))
    $size = [uint32]$stream.Size
    $null = Wait-Async ($reader.LoadAsync($size)) ([uint32])
    $bytes = New-Object byte[] $size
    $reader.ReadBytes($bytes)
    [IO.File]::WriteAllBytes($job.file, $bytes)
    $reader.Dispose()
    $stream.Dispose()
}
