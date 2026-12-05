<#
.SYNOPSIS
  Builds the Hollowmere upload files in .\Submission\ (DGD727 Week 10, Lab Task 07).

.DESCRIPTION
  Name_Surname_Hollowmere.zip (for UZEM): ai_design.md, PROGRESS.md, debug.md, the game-ai skill folder,
  every image in Docs\Screenshots and the Visual Logger recording(s) in Docs\VisualLogger.

  With -Project it also builds Name_Surname_Hollowmere_Project.zip (for the Google Drive link): the Unreal
  project without Binaries, DerivedDataCache, Intermediate and Saved. The .git folder is left out unless you
  pass -IncludeGit, because every commit stores the author's e-mail address.

  Before zipping, it warns about FILL places left, missing screenshots or Visual Logger file, and text that
  looks like private data (e-mail addresses, keys). Close Unreal Editor before building the project zip.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File .\Tools\package_submission.ps1 -Name Name_Surname -Project
#>
param(
    [Parameter(Mandatory = $true)][string]$Name,
    [switch]$Project,
    [switch]$IncludeGit
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Out = Join-Path $Root 'Submission'
$Docs = @('ai_design.md', 'PROGRESS.md', 'debug.md')
$SkillDir = Join-Path $Root '.claude\skills\game-ai'
$Warnings = New-Object System.Collections.Generic.List[string]

function Add-HmWarning([string]$Message) {
    $Warnings.Add($Message)
    Write-Host "  ! $Message" -ForegroundColor Yellow
}

if ($Name -notmatch '^[^\s_\\/]+(_[^\s_\\/]+)+$') {
    throw 'Give your name as Name_Surname, with no spaces. Example: -Name Ali_Yilmaz'
}
if ($Name -match '[^\x00-\x7F]') {
    Add-HmWarning 'The name has letters outside A-Z. Upload systems and zip tools can break them; plain letters are safer.'
}

Write-Host 'Checking the files...'
foreach ($doc in $Docs) {
    $path = Join-Path $Root $doc
    if (-not (Test-Path -LiteralPath $path)) { throw "$doc is missing in $Root" }
    foreach ($hit in @(Select-String -LiteralPath $path -Pattern '<!-- FILL' -SimpleMatch)) {
        Add-HmWarning ('{0} line {1} still has a FILL place' -f $doc, $hit.LineNumber)
    }
}
if (-not (Test-Path -LiteralPath (Join-Path $SkillDir 'SKILL.md'))) { throw "The game-ai skill is missing: $SkillDir" }

$ImageTypes = @('.png', '.jpg', '.jpeg', '.bmp', '.gif', '.webp')
$ShotDir = Join-Path $Root 'Docs\Screenshots'
$Shots = @()
if (Test-Path -LiteralPath $ShotDir) {
    $Shots = @(Get-ChildItem -LiteralPath $ShotDir -File | Where-Object { $ImageTypes -contains $_.Extension.ToLower() })
}
if ($Shots.Count -lt 4) {
    Add-HmWarning ('Docs\Screenshots has {0} images. Needed at least: perception cone, EQS points with scores, Behavior Tree running, git log.' -f $Shots.Count)
}
$VlogDir = Join-Path $Root 'Docs\VisualLogger'
$Vlogs = @()
if (Test-Path -LiteralPath $VlogDir) {
    $Vlogs = @(Get-ChildItem -LiteralPath $VlogDir -File | Where-Object { $_.Name -ne '.gitkeep' })
}
# the proof is a Visual Logger capture: a screenshot named *visual_logger* in Docs\Screenshots or a saved .bvlog
$VlogShots = @($Shots | Where-Object { $_.Name -like '*visual_logger*' })
if ($Vlogs.Count -eq 0 -and $VlogShots.Count -eq 0) {
    Add-HmWarning 'No Visual Logger capture: put a screenshot named 10_visual_logger*.png in Docs\Screenshots or a saved .bvlog in Docs\VisualLogger.'
}

# Text that must never be in the upload: e-mail addresses and anything that looks like a key or a password.
$PrivatePatterns = @(
    '[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}',
    '(?i)(api[_-]?key|secret|password|passwd|access[_-]?token|auth[_-]?token|bearer)\s*[:=]\s*["'']?[A-Za-z0-9_\-\.]{12,}',
    'sk-[A-Za-z0-9_\-]{20,}',
    'gh[pousr]_[A-Za-z0-9]{20,}',
    'AKIA[0-9A-Z]{16}',
    'AIza[0-9A-Za-z_\-]{30,}',
    'xox[abprs]-[A-Za-z0-9-]{10,}'
)
$TextFiles = @($Docs | ForEach-Object { Join-Path $Root $_ }) + @(Get-ChildItem -LiteralPath $SkillDir -Recurse -File | ForEach-Object { $_.FullName })
foreach ($file in $TextFiles) {
    foreach ($pattern in $PrivatePatterns) {
        foreach ($hit in @(Select-String -LiteralPath $file -Pattern $pattern -CaseSensitive)) {
            Add-HmWarning ('{0} line {1} looks like private data (an e-mail address, a key or a password): remove it' -f (Split-Path -Leaf $file), $hit.LineNumber)
        }
    }
}

New-Item -ItemType Directory -Force -Path $Out | Out-Null
Add-Type -AssemblyName System.IO.Compression.FileSystem
# tar.exe (part of Windows 10/11) writes zip paths with "/" separators; Compress-Archive in Windows PowerShell 5.1
# writes "\" and the folders then break when the zip is opened on macOS or Linux.
$Tar = Join-Path $env:SystemRoot 'System32\tar.exe'

# 1. The UZEM zip, built from a temporary folder so the zip has a flat, readable layout.
$Stage = Join-Path ([System.IO.Path]::GetTempPath()) ('hollowmere_' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $Stage | Out-Null
$Zip = Join-Path $Out ('{0}_Hollowmere.zip' -f $Name)
try {
    foreach ($doc in $Docs) { Copy-Item -LiteralPath (Join-Path $Root $doc) -Destination $Stage }
    Copy-Item -LiteralPath $SkillDir -Destination (Join-Path $Stage 'game-ai') -Recurse
    if ($Shots.Count -gt 0) {
        $dir = New-Item -ItemType Directory -Path (Join-Path $Stage 'Screenshots')
        foreach ($f in $Shots) { Copy-Item -LiteralPath $f.FullName -Destination $dir.FullName }
    }
    if ($Vlogs.Count -gt 0) {
        $dir = New-Item -ItemType Directory -Path (Join-Path $Stage 'VisualLogger')
        foreach ($f in $Vlogs) { Copy-Item -LiteralPath $f.FullName -Destination $dir.FullName }
    }
    if (Test-Path -LiteralPath $Zip) { Remove-Item -LiteralPath $Zip -Force }
    $names = @(Get-ChildItem -LiteralPath $Stage -Force | ForEach-Object { $_.Name })
    & $Tar -a -c -f $Zip -C $Stage @names
    if ($LASTEXITCODE -ne 0) { throw "tar.exe failed with exit code $LASTEXITCODE" }
}
finally {
    Remove-Item -LiteralPath $Stage -Recurse -Force -ErrorAction SilentlyContinue
}
$archive = [System.IO.Compression.ZipFile]::OpenRead($Zip)
try { $entries = @($archive.Entries | ForEach-Object { $_.FullName } | Where-Object { -not $_.EndsWith('/') }) } finally { $archive.Dispose() }
Write-Host ''
Write-Host ('Built Submission\{0} ({1:N1} MB, {2} files):' -f (Split-Path -Leaf $Zip), ((Get-Item -LiteralPath $Zip).Length / 1MB), $entries.Count) -ForegroundColor Green
$entries | ForEach-Object { Write-Host "    $_" }

# 2. The project zip for Google Drive (optional).
if ($Project) {
    if (Get-Process -Name 'UnrealEditor' -ErrorAction SilentlyContinue) {
        Add-HmWarning 'Unreal Editor is running: close it (and save) first, or the project zip can miss your last changes.'
    }
    $ProjectZip = Join-Path $Out ('{0}_Hollowmere_Project.zip' -f $Name)
    if (Test-Path -LiteralPath $ProjectZip) { Remove-Item -LiteralPath $ProjectZip -Force }
    $items = @('Hollowmere.uproject', 'Config', 'Content', 'Art', 'Tools', '.claude/skills', 'Docs',
               'ai_design.md', 'PROGRESS.md', 'debug.md', '.gitignore', '.gitattributes')
    if ($IncludeGit) { $items += '.git' }
    $items = @($items | Where-Object { Test-Path -LiteralPath (Join-Path $Root $_) })
    & $Tar -a -c -f $ProjectZip --exclude=__pycache__ --exclude=*.pyc --exclude=.gitkeep -C $Root @items
    if ($LASTEXITCODE -ne 0) { throw "tar.exe failed with exit code $LASTEXITCODE" }
    Write-Host ('Built Submission\{0} ({1:N1} MB): {2}' -f (Split-Path -Leaf $ProjectZip), ((Get-Item -LiteralPath $ProjectZip).Length / 1MB), ($items -join ', ')) -ForegroundColor Green
}

Write-Host ''
Write-Host 'Upload on UZEM before Wednesday 9 December 2026, 23:59:'
Write-Host ('  1. Submission\{0}' -f (Split-Path -Leaf $Zip))
Write-Host '  2. A Google Drive link to the project zip in the text box (Share > General access > Anyone with the link > Viewer)'
Write-Host '  3. The video, max 5 minutes (file or link)'
Write-Host '  4. The git log screenshot'
Write-Host ''
if ($Warnings.Count -gt 0) {
    Write-Host ('{0} warning(s) above. Fix them and run this script again.' -f $Warnings.Count) -ForegroundColor Yellow
}
else {
    Write-Host 'No warnings.' -ForegroundColor Green
}
