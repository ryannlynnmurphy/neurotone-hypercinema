# Windows' built-in speech recognizer. Input: a text file with one WAV path per line. Output: path<TAB>confidence<TAB>text per file.
param([string]$list)
Add-Type -AssemblyName System.Speech
foreach ($wav in (Get-Content $list)) {
  $e = New-Object System.Speech.Recognition.SpeechRecognitionEngine([Globalization.CultureInfo]'en-US')
  $e.LoadGrammar((New-Object System.Speech.Recognition.DictationGrammar))
  $e.BabbleTimeout = [TimeSpan]::FromSeconds(0); $e.InitialSilenceTimeout = [TimeSpan]::FromSeconds(0); $e.EndSilenceTimeout = [TimeSpan]::FromMilliseconds(800)
  $texts = @(); $conf = @()
  try {
    $e.SetInputToWaveFile($wav)
    while ($true) { $r = $e.Recognize(); if ($r -eq $null) { break }; $texts += $r.Text; $conf += $r.Confidence }
  } catch {}
  $c = 0; if ($conf.Count) { $c = ($conf | Measure-Object -Average).Average }
  "{0}`t{1:N2}`t{2}" -f $wav, $c, ($texts -join ' ')
  $e.Dispose()
}
