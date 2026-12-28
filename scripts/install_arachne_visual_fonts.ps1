param([Parameter(Mandatory=$true)][string]$FontDir)
$ErrorActionPreference = 'Stop'
# Verify from the checked-out pin table, not from metadata supplied by the artifact.
$result = python (Join-Path $PSScriptRoot 'arachne_visual_fonts.py') verify "$FontDir"
if ($LASTEXITCODE -ne 0) { throw 'Pinned CJK font verification failed' }
$fonts = ($result -join "`n") | ConvertFrom-Json
foreach ($f in $fonts) {
    Copy-Item (Join-Path $FontDir $f.file) (Join-Path "$env:WINDIR/Fonts" $f.file)
    New-ItemProperty -Path 'HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts' -Name "$($f.label) (OpenType)" -Value $f.file -PropertyType String -Force | Out-Null
}
# libvips/Pango and the Windows registry use the same verified files.
$fontConfig = Join-Path $FontDir 'fonts.conf'
$safe = [System.Security.SecurityElement]::Escape($FontDir.Replace('\','/'))
$cache = "$safe/cache"
[IO.File]::WriteAllText($fontConfig,"<?xml version=`"1.0`"?><fontconfig><dir>$safe</dir><cachedir>$cache</cachedir></fontconfig>",[Text.UTF8Encoding]::new($false))
"FONTCONFIG_FILE=$fontConfig" >> $env:GITHUB_ENV
"MOTION_STUDIO_FONT=$(Join-Path $FontDir 'NotoSansCJKsc-Regular.otf')" >> $env:GITHUB_ENV
"MOTION_STUDIO_FONT_BOLD=$(Join-Path $FontDir 'NotoSansCJKsc-Bold.otf')" >> $env:GITHUB_ENV
