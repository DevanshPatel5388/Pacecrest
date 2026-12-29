# Reads text in pictures with the text recognition of Windows.
# Without a switch: one picture as Base64 on the input, its text on the output.
# With -Pages: {"files": [...], "target": "..."} on the input. Lines and their places go to the target file.
param([switch]$Pages)
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Graphics.Imaging.BitmapDecoder,Windows.Foundation,ContentType=WindowsRuntime]
$null = [Windows.Storage.Streams.InMemoryRandomAccessStream,Windows.Foundation,ContentType=WindowsRuntime]
$method = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
} | Select-Object -First 1
function Wait-PacecrestOperation($op, $type) {
    $task = $method.MakeGenericMethod($type).Invoke($null, @($op))
    return $task.GetAwaiter().GetResult()
}
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if (!$engine) { throw 'Missing OCR language' }
function Read-PacecrestPicture([byte[]]$bytes) {
    $stream = [Windows.Storage.Streams.InMemoryRandomAccessStream]::new()
    $out = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForWrite($stream)
    $out.Write($bytes,0,$bytes.Length)
    $out.Flush()
    $null = $stream.Seek(0)
    $decoder = Wait-PacecrestOperation ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Wait-PacecrestOperation ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    return Wait-PacecrestOperation ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
}
if ($Pages) {
    $order = [Console]::In.ReadToEnd() | ConvertFrom-Json
    $read = foreach ($file in $order.files) {
        $result = Read-PacecrestPicture ([IO.File]::ReadAllBytes($file))
        $lines = foreach ($line in $result.Lines) {
            $boxes = @($line.Words | ForEach-Object { $_.BoundingRect })
            $left = ($boxes | ForEach-Object { $_.X } | Measure-Object -Minimum).Minimum
            $top = ($boxes | ForEach-Object { $_.Y } | Measure-Object -Minimum).Minimum
            $right = ($boxes | ForEach-Object { $_.X + $_.Width } | Measure-Object -Maximum).Maximum
            $bottom = ($boxes | ForEach-Object { $_.Y + $_.Height } | Measure-Object -Maximum).Maximum
            @{ text = $line.Text; box = @($left, $top, ($right - $left), ($bottom - $top)) }
        }
        @{ lines = @($lines | Where-Object { $_ }) }
    }
    $json = @{ pages = @($read) } | ConvertTo-Json -Depth 6 -Compress
    [IO.File]::WriteAllText($order.target, $json, [Text.UTF8Encoding]::new($false))
    exit 0
}
$result = Read-PacecrestPicture ([Convert]::FromBase64String([Console]::In.ReadToEnd()))
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
[Console]::Write($result.Text)
