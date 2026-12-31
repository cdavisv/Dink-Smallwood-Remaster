# Package the game for Windows: the same cook as Scripts/package.sh, on a Windows machine.
# NOT YET RUN: written on 31 December 2026 from the Linux script, on a machine without Windows. See Docs/WINDOWS_BUILD.md.
#
#   powershell -ExecutionPolicy Bypass -File Scripts\package_windows.ps1 -Stage D:\DinkStage [-Engine D:\UE_5.8] [-Config Development]
param(
    [Parameter(Mandatory = $true)][string]$Stage,
    [string]$Engine = 'C:\Program Files\Epic Games\UE_5.8',
    [ValidateSet('Shipping', 'Development')][string]$Config = 'Shipping'
)
$ErrorActionPreference = 'Stop'
$Project = Split-Path -Parent $PSScriptRoot
$Uproject = Join-Path $Project 'DinkRemaster.uproject'
$Uat = Join-Path $Engine 'Engine\Build\BatchFiles\RunUAT.bat'
$Build = Join-Path $Engine 'Engine\Build\BatchFiles\Build.bat'
if (-not (Test-Path $Uat)) { throw "RunUAT not found at $Uat (give -Engine)" }

# None of these are in Git: they are made on the Linux machine and copied with the project folder.
foreach ($Needed in 'Content\Dink\_Generated\Maps\L_Greybox_World.umap', 'Content\Dink\RuntimeHardnessV1', 'Content\Characters', 'Content\Input') {
    if (-not (Test-Path (Join-Path $Project $Needed))) { throw "$Needed is missing: copy the whole project folder from the Linux machine, a Git checkout is not enough" }
}
# A Git LFS pointer is about 130 bytes of text: the real files must be there.
$Sample = Get-Item (Join-Path $Project 'Content\Dink\Photoreal\Creatures\Ferryman\SK_Ferryman_PR.uasset')
if ($Sample.Length -lt 1000) { throw 'The art files are Git LFS pointers: run "git lfs pull" or copy the project folder' }

& $Build DinkRemasterEditor Win64 Development "-project=$Uproject" -WaitMutex
if ($LASTEXITCODE -ne 0) { throw "The editor did not compile (exit $LASTEXITCODE)" }

# The game loads these by name from its data files, which the cook cannot see (the same list as in package.sh).
$Dirs = 'Dink\Kits', 'Dink\Props', 'Dink\Foliage', 'Dink\Camera', 'Dink\Refinements', 'Dink\Audio', 'Dink\Creatures', 'Dink\NPC', 'Dink\Hero',
    'Dink\Materials', 'Dink\Textures', 'Dink\Photoreal', 'Dink\WorldLife', 'Dink\_Generated\Sprites', 'Dink\_Generated\Shared', 'Characters', 'Input' |
    ForEach-Object { Join-Path $Project "Content\$_" } | Where-Object { Test-Path $_ }

$UatArgs = @('BuildCookRun', "-project=$Uproject", '-noP4', '-utf8output', '-unattended', '-NoSplash', '-platform=Win64', '-targetplatform=Win64',
    '-target=DinkRemaster', "-clientconfig=$Config", '-build', '-cook', '-stage', '-pak', '-iostore', '-compressed', '-prereqs',
    "-stagingdirectory=$Stage", '-MapsToCook=/Game/Dink/_Generated/Maps/L_Greybox_World', "-cookdir=$($Dirs -join '+')", '-ubtargs=-WaitMutex',
    '-nocompileeditor', '-AdditionalCookerOptions=-SkipZenStore')
if ($Config -eq 'Shipping') { $UatArgs += '-nodebuginfo' }
& $Uat @UatArgs
if ($LASTEXITCODE -ne 0) { throw "Packaging failed (exit $LASTEXITCODE)" }
Copy-Item (Join-Path $Project 'THIRD_PARTY_NOTICES.md') (Join-Path $Stage 'Windows')
Write-Host "PACKAGE OK: $Stage\Windows\DinkRemaster.exe"
