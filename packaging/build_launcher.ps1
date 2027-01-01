param(
    [string]$Destination = (Join-Path $PSScriptRoot '..\..\UMAPStudio_Portable'),
    [switch]$WindowCheck
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing

function Get-SvgNumber([Xml.XmlElement]$Element, [string]$Key) {
    [single]::Parse($Element.GetAttribute($Key), [Globalization.CultureInfo]::InvariantCulture)
}

# Repaint the rounded rectangle and circles from the app's own SVG at each size.
function New-StudioBitmap([Xml.XmlElement]$Svg, [int]$Size) {
    $n = $Size * 4
    $large = [Drawing.Bitmap]::new($n, $n)
    $g = [Drawing.Graphics]::FromImage($large)
    $shape = [Drawing.Drawing2D.GraphicsPath]::new()
    try {
        $g.SmoothingMode = [Drawing.Drawing2D.SmoothingMode]::AntiAlias
        $g.PixelOffsetMode = [Drawing.Drawing2D.PixelOffsetMode]::HighQuality
        $rect = $Svg.GetElementsByTagName('rect')[0]
        $width = Get-SvgNumber $rect 'width'
        $d = 2 * (Get-SvgNumber $rect 'rx')
        $g.ScaleTransform(($n / $width), ($n / $width))
        $shape.AddArc(0, 0, $d, $d, 180, 90)
        $shape.AddArc(($width - $d), 0, $d, $d, 270, 90)
        $shape.AddArc(($width - $d), ($width - $d), $d, $d, 0, 90)
        $shape.AddArc(0, ($width - $d), $d, $d, 90, 90)
        $shape.CloseFigure()
        $brush = [Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml($rect.GetAttribute('fill')))
        try { $g.FillPath($brush, $shape) } finally { $brush.Dispose() }
        foreach ($group in $Svg.GetElementsByTagName('g')) {
            $brush = [Drawing.SolidBrush]::new([Drawing.ColorTranslator]::FromHtml($group.GetAttribute('fill')))
            try {
                foreach ($dot in $group.GetElementsByTagName('circle')) {
                    $x = Get-SvgNumber $dot 'cx'
                    $y = Get-SvgNumber $dot 'cy'
                    $r = Get-SvgNumber $dot 'r'
                    $g.FillEllipse($brush, ($x-$r), ($y-$r), (2*$r), (2*$r))
                }
            } finally { $brush.Dispose() }
        }
        $small = [Drawing.Bitmap]::new($Size, $Size)
        $target = [Drawing.Graphics]::FromImage($small)
        $attrs = [Drawing.Imaging.ImageAttributes]::new()
        try {
            $target.InterpolationMode = [Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
            $target.PixelOffsetMode = [Drawing.Drawing2D.PixelOffsetMode]::HighQuality
            $attrs.SetWrapMode([Drawing.Drawing2D.WrapMode]::TileFlipXY)
            $target.DrawImage($large, [Drawing.Rectangle]::new(0,0,$Size,$Size), 0,0,$n,$n,
                              [Drawing.GraphicsUnit]::Pixel, $attrs)
        } finally { $attrs.Dispose(); $target.Dispose() }
        return $small
    } finally { $shape.Dispose(); $g.Dispose(); $large.Dispose() }
}

function Get-IconFrame([Drawing.Bitmap]$Bitmap) {
    $size = $Bitmap.Width
    $stream = [IO.MemoryStream]::new()
    $writer = [IO.BinaryWriter]::new($stream)
    try {
        if ($size -gt 64) {
            $Bitmap.Save($stream, [Drawing.Imaging.ImageFormat]::Png)
        } else {
            # A 32-bit DIB with a separate alpha mask also works in legacy icon readers.
            $stride = [int][Math]::Ceiling($size / 32.0) * 4
            $mask = [byte[]]::new($size * $stride)
            $writer.Write([int]40)
            $writer.Write([int]$size)
            $writer.Write([int]($size*2))
            $writer.Write([int16]1)
            $writer.Write([int16]32)
            $writer.Write([int]0)
            $writer.Write([int]($size*$size*4))
            $writer.Write([byte[]]::new(16))
            for ($row = 0; $row -lt $size; $row++) {
                for ($column = 0; $column -lt $size; $column++) {
                    $pixel = $Bitmap.GetPixel($column, ($size-$row-1))
                    $writer.Write($pixel.ToArgb())
                    if ($pixel.A -eq 0) {
                        $i = $row * $stride + ($column -shr 3)
                        $mask[$i] = $mask[$i] -bor (128 -shr ($column % 8))
                    }
                }
            }
            $writer.Write($mask)
        }
        return ,$stream.ToArray()
    } finally { $writer.Dispose(); $stream.Dispose() }
}

$destinationPath = [IO.Path]::GetFullPath($Destination)
[IO.Directory]::CreateDirectory($destinationPath) | Out-Null
$icon = Join-Path $destinationPath 'UMAP Studio.ico'
$exe = Join-Path $destinationPath 'UMAP Studio.exe'
$compiler = Join-Path $env:WINDIR 'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
[xml]$doc = Get-Content -LiteralPath (Join-Path $PSScriptRoot '..\ui\icon.svg') -Raw -Encoding UTF8
$sizes = @(16,20,24,32,40,48,64,96,128,256)
$frames = [Collections.Generic.List[byte[]]]::new()
foreach ($size in $sizes) {
    $bitmap = New-StudioBitmap $doc.DocumentElement $size
    try { $frames.Add((Get-IconFrame $bitmap)) } finally { $bitmap.Dispose() }
}
$file = [IO.BinaryWriter]::new([IO.File]::Create($icon))
try {
    $file.Write([int16]0)
    $file.Write([int16]1)
    $file.Write([int16]$sizes.Count)
    $offset = 6 + 16*$sizes.Count
    for ($i = 0; $i -lt $sizes.Count; $i++) {
        $dim = [byte]($sizes[$i] % 256)
        $file.Write($dim)
        $file.Write($dim)
        $file.Write([int16]0)
        $file.Write([int16]1)
        $file.Write([int16]32)
        $file.Write([int]$frames[$i].Length)
        $file.Write([int]$offset)
        $offset += $frames[$i].Length
    }
    foreach ($frame in $frames) { $file.Write($frame) }
} finally { $file.Dispose() }

$web = Join-Path $destinationPath 'app\windows'
$sources = @((Join-Path $PSScriptRoot 'Launcher.cs'), (Join-Path $PSScriptRoot 'StudioWindow.cs'))
if ($WindowCheck) {
    $exe = Join-Path $destinationPath 'WindowCheck.exe'
    $sources += @('/define:WINDOW_CHECK', (Join-Path $PSScriptRoot 'WindowCheck.cs'))
}
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'UMAP Studio.exe.config') -Destination "$exe.config" -Force
& $compiler /nologo /target:winexe /platform:x64 /optimize+ /codepage:65001 /reference:System.Windows.Forms.dll /reference:System.Drawing.dll "/reference:$web\Microsoft.Web.WebView2.Core.dll" "/reference:$web\Microsoft.Web.WebView2.WinForms.dll" "/win32icon:$icon" "/out:$exe" @sources
if ($LASTEXITCODE -ne 0) { throw 'Building UMAP Studio.exe failed.' }
Get-Item -LiteralPath $icon,$exe | Select-Object FullName,Length
