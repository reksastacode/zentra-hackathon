#requires -Version 5.1
<#
    ZENTRA Stage 1 - regenerate schematic, 1:1 perfboard layout, PNG previews and PDFs.

    Usage:
        .\build_all.ps1
#>
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here

$chrome = "C:\Program Files\Google\Chrome\Application\chrome.exe"
if (-not (Test-Path $chrome)) {
    $chrome = "C:\Program Files (x86)\Google\Chrome\Application\chrome.exe"
}
if (-not (Test-Path $chrome)) {
    throw "Google Chrome not found. Install Chrome or edit `$chrome in build_all.ps1."
}

function Get-FileUri([string]$name) {
    return "file:///" + ((Join-Path $here $name) -replace '\\', '/')
}

function Invoke-Chrome([string[]]$arguments) {
    & $chrome @arguments | Out-Null
    # Headless Chrome can return before the file is fully flushed.
    Start-Sleep -Milliseconds 1200
}

Write-Host "[1/4] Generating SVG + HTML ..."
python generate_stage1_docs.py
python generate_layout_v2.py

Write-Host "[2/4] Rendering PNG previews ..."
Invoke-Chrome @(
    "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
    "--user-data-dir=$env:TEMP\zentra-build-sch",
    "--window-size=1123,794", "--force-device-scale-factor=2",
    "--screenshot=$here\zentra-stage1-schematic.png",
    (Get-FileUri "zentra-stage1-schematic.html")
)
Invoke-Chrome @(
    "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
    "--user-data-dir=$env:TEMP\zentra-build-lay",
    "--window-size=794,1123", "--force-device-scale-factor=2",
    "--screenshot=$here\zentra-stage1-perfboard-1to1.png",
    (Get-FileUri "zentra-stage1-perfboard-1to1.html")
)

Write-Host "[3/4] Printing PDFs ..."
Invoke-Chrome @(
    "--headless=new", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer",
    "--user-data-dir=$env:TEMP\zentra-build-pdf-sch",
    "--print-to-pdf=$here\zentra-stage1-schematic.pdf",
    (Get-FileUri "zentra-stage1-schematic.html")
)
Invoke-Chrome @(
    "--headless=new", "--disable-gpu", "--no-first-run", "--no-pdf-header-footer",
    "--user-data-dir=$env:TEMP\zentra-build-pdf-lay",
    "--print-to-pdf=$here\zentra-stage1-perfboard-1to1.pdf",
    (Get-FileUri "zentra-stage1-perfboard-1to1.html")
)

Write-Host "[4/4] Composing combined preview ..."
python make_preview.py

Write-Host ""
Write-Host "Done. Files:"
Get-ChildItem $here -File |
    Where-Object { $_.Name -like "zentra-stage1-*" } |
    Sort-Object Name |
    Select-Object Name, @{N = "KB"; E = { [math]::Round($_.Length / 1KB, 1) } } |
    Format-Table -AutoSize
