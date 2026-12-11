param([string] $WaveFile)
$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Add-Type -AssemblyName System.Speech
$engine = [System.Speech.Recognition.SpeechRecognitionEngine]::new()
try {
    $engine.InitialSilenceTimeout = [TimeSpan]::FromMinutes(10)
    $engine.BabbleTimeout = [TimeSpan]::FromMinutes(10)
    $engine.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
    $engine.SetInputToWaveFile($WaveFile)
    while ($result = $engine.Recognize()) {
        if ($result.Confidence -ge 0.55) { $result.Text }
    }
} finally {
    $engine.Dispose()
}

