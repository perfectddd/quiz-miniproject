param(
    [Parameter(Mandatory = $true)]
    [string]$PdfPath,

    [int]$MaxPages = 10
)

$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Runtime.WindowsRuntime

function Await-WinRT {
    param(
        [Parameter(Mandatory = $true)] $Operation,
        [Parameter(Mandatory = $true)] [Type]$ResultType
    )

    $method = [System.WindowsRuntimeSystemExtensions].GetMethods() |
        Where-Object { $_.Name -eq "AsTask" -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 } |
        Select-Object -First 1
    $generic = $method.MakeGenericMethod($ResultType)
    $task = $generic.Invoke($null, @($Operation))
    $task.Wait()
    return $task.Result
}

function Await-Action {
    param(
        [Parameter(Mandatory = $true)] $Operation
    )

    $method = [System.WindowsRuntimeSystemExtensions].GetMethods() |
        Where-Object { $_.Name -eq "AsTask" -and -not $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 } |
        Select-Object -First 1
    $task = $method.Invoke($null, @($Operation))
    $task.Wait() | Out-Null
}

$StorageFile = [type]::GetType("Windows.Storage.StorageFile, Windows, ContentType=WindowsRuntime")
$PdfDocument = [type]::GetType("Windows.Data.Pdf.PdfDocument, Windows, ContentType=WindowsRuntime")
$BitmapDecoder = [type]::GetType("Windows.Graphics.Imaging.BitmapDecoder, Windows, ContentType=WindowsRuntime")
$SoftwareBitmap = [type]::GetType("Windows.Graphics.Imaging.SoftwareBitmap, Windows, ContentType=WindowsRuntime")
$InMemoryRandomAccessStream = [type]::GetType("Windows.Storage.Streams.InMemoryRandomAccessStream, Windows, ContentType=WindowsRuntime")
$OcrEngine = [type]::GetType("Windows.Media.Ocr.OcrEngine, Windows, ContentType=WindowsRuntime")
$OcrResult = [type]::GetType("Windows.Media.Ocr.OcrResult, Windows, ContentType=WindowsRuntime")
$BitmapPixelFormat = [type]::GetType("Windows.Graphics.Imaging.BitmapPixelFormat, Windows, ContentType=WindowsRuntime")
$BitmapAlphaMode = [type]::GetType("Windows.Graphics.Imaging.BitmapAlphaMode, Windows, ContentType=WindowsRuntime")

$availableLanguages = @([Windows.Media.Ocr.OcrEngine]::AvailableRecognizerLanguages | ForEach-Object { $_.LanguageTag })
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if ($null -eq $engine) {
    throw "Windows OCR engine is not available for the current user profile."
}

$file = Await-WinRT ($StorageFile::GetFileFromPathAsync($PdfPath)) $StorageFile
$pdf = Await-WinRT ($PdfDocument::LoadFromFileAsync($file)) $PdfDocument
$pageCount = [Math]::Min($pdf.PageCount, [Math]::Max($MaxPages, 1))
$bgra = [Enum]::Parse($BitmapPixelFormat, "Bgra8")
$premultiplied = [Enum]::Parse($BitmapAlphaMode, "Premultiplied")
$chunks = New-Object System.Collections.Generic.List[string]

for ($index = 0; $index -lt $pageCount; $index++) {
    $page = $pdf.GetPage($index)
    try {
        $stream = [Activator]::CreateInstance($InMemoryRandomAccessStream)
        Await-Action ($page.RenderToStreamAsync($stream))
        $decoder = Await-WinRT ($BitmapDecoder::CreateAsync($stream)) $BitmapDecoder
        $bitmap = Await-WinRT ($decoder.GetSoftwareBitmapAsync()) $SoftwareBitmap
        $bitmap = $SoftwareBitmap::Convert($bitmap, $bgra, $premultiplied)
        $result = Await-WinRT ($engine.RecognizeAsync($bitmap)) $OcrResult
        if ($result.Text) {
            $chunks.Add($result.Text.Trim())
        }
    }
    finally {
        $page.Dispose()
    }
}

$payload = [ordered]@{
    text = ($chunks -join "`n").Trim()
    pageCount = [int]$pageCount
    language = $engine.RecognizerLanguage.LanguageTag
    availableLanguages = $availableLanguages
}
$payload | ConvertTo-Json -Depth 4 -Compress
