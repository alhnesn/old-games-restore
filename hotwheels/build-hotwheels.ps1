# Builds a ready-to-play Team Hot Wheels: Night Racer folder from the original disc.
#   -Source        the disc: a drive letter (E:\), a folder with the disc's files, or the .iso file
#   -Out           where to put the restored game (created; must not exist yet)
#   -ProjectorRays path to projectorrays.exe (https://github.com/ProjectorRays/ProjectorRays/releases,
#                  tested with 0.2.0); default: projectorrays.exe on PATH
# Needs Python 3 (no extra packages). An .iso source also needs 7-Zip (C:\Program Files\7-Zip\7z.exe).
# The disc's files are not changed; everything is written to -Out.
param([Parameter(Mandatory)] [string]$Source, [Parameter(Mandatory)] [string]$Out,
      [string]$ProjectorRays = 'projectorrays.exe')
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
if (Test-Path $Out) { throw "$Out already exists" }
function Invoke-Py([string[]]$a) { python @a; if ($LASTEXITCODE -ne 0) { throw "python $($a[0]) failed" } }

New-Item -ItemType Directory $Out | Out-Null
if ($Source -like '*.iso') {
    & 'C:\Program Files\7-Zip\7z.exe' x -y "-o$Out" $Source | Out-Null
    if ($LASTEXITCODE -gt 1) { throw "7-Zip failed on $Source" }
} else {
    robocopy $Source $Out /E /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw 'copy failed' }
}
foreach ($f in 'NightRacer.exe', 'files\MAIN.dcr') {
    if (-not (Test-Path (Join-Path $Out $f))) { throw "$f not found in $Source" }
}
# files from a CD are read-only; the disc's autorun file is not needed
Get-ChildItem $Out -Recurse -Force | ForEach-Object { $_.Attributes = 'Normal' }
Get-ChildItem $Out -Force -Filter 'autorun.inf' | Remove-Item -Force

# NightRacer.exe: crash fix in the embedded 3D engine; writes NightRacer.exe.manifest (DPI awareness)
Invoke-Py @((Join-Path $here 'patch_nightracer.py'), (Join-Path $Out 'NightRacer.exe'), (Join-Path $Out 'NightRacer.exe'))

# MAIN.dcr: ProjectorRays turns the protected movie into an editable one, then hw_patch.py changes the Lingo
$tmp = Join-Path $env:TEMP "hw_build_$PID"
New-Item -ItemType Directory $tmp | Out-Null
try {
    Copy-Item (Join-Path $Out 'files\MAIN.dcr') (Join-Path $tmp 'movie.dcr')
    Push-Location $tmp; & $ProjectorRays decompile movie.dcr | Out-Null; Pop-Location
    if (-not (Test-Path (Join-Path $tmp 'movie.dir'))) { throw "ProjectorRays failed (is $ProjectorRays installed?)" }
    Invoke-Py @((Join-Path $here 'hw_patch.py'), (Join-Path $tmp 'movie.dir'), (Join-Path $Out 'files\MAIN.dcr'))
} finally { Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue }
"built $Out"
