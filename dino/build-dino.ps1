# Builds a ready-to-play Dino folder from an installed copy of the original game.
#   -Source  the folder the original installer created (contains DinoKids.exe, DinoKids.pck, Start.exe)
#   -Out     where to put the restored game (created; must not exist yet)
# Needs Python 3 with:  pip install keystone-engine pefile
# The original files are not changed; everything is written to -Out.
param([Parameter(Mandatory)] [string]$Source, [Parameter(Mandatory)] [string]$Out)
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
if (Test-Path $Out) { throw "$Out already exists" }
foreach ($f in 'DinoKids.exe', 'DinoKids.pck', 'Start.exe') {
    if (-not (Test-Path (Join-Path $Source $f))) { throw "$f not found in $Source" }
}
function Invoke-Py([string[]]$a) { python @a; if ($LASTEXITCODE -ne 0) { throw "python $($a[0]) failed" } }

New-Item -ItemType Directory $Out | Out-Null
# game files, without the uninstaller and without any saved game
robocopy $Source $Out /E /NFL /NDL /NJH /NJS /NP /XF unins000.dat unins000.exe autosave*.txt | Out-Null
if ($LASTEXITCODE -ge 8) { throw 'copy failed' }
# Microsoft runtime files the game needs that Windows 10/11 no longer includes
foreach ($dll in 'msvcr71.dll', 'd3dx9_31.dll') {
    $sys = Join-Path $env:windir "SysWOW64\$dll"
    if (Test-Path $sys) { Copy-Item $sys $Out } else { Write-Warning "$dll not found in SysWOW64; copy it next to DinoKids.exe" }
}
Invoke-Py @((Join-Path $here 'dino_patch.py'), (Join-Path $Out 'DinoKids.pck'), (Join-Path $Out 'DinoKids.pck'))
Invoke-Py @((Join-Path $here 'start_patch.py'), (Join-Path $Out 'Start.exe'), (Join-Path $Out 'Start.exe'))
"built $Out"
