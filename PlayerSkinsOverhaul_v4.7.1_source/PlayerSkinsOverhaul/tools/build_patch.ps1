# Regenerates dll\pso_patch_data.h (the in-memory database patch) from YOUR OWN copy of the game's database.
# Step order for v4.7.1: patch_celebrimbor -> fx_prologue -> fx_nazgul -> nz_oldwraith2 -> make_patch -> gen_h.
# Get the base database first:  python arch06.py <game>\HotChunk.arch06 -x base -f "*game.gamedb"
#   (arch06.py needs the game's oo2core_5_win64.dll; set OODLE_DLL to its path if it isn't found)
# usage: .\build_patch.ps1 -BaseDb base\database\game\game.gamedb
param([Parameter(Mandatory = $true)][string]$BaseDb, [string]$Work = 'out')
$ErrorActionPreference = 'Stop'
$T = Split-Path -Parent $MyInvocation.MyCommand.Path
New-Item -ItemType Directory -Force $Work | Out-Null
$env:PYTHONPATH = $T
$env:PSO_NZ_COMP_NAME = 'DarkTalionWraithRanger1'; $env:PSO_NZ_ACT4 = '1'
$p0 = "$Work\c0.gamedb"; $p1 = "$Work\c1.gamedb"; $p2 = "$Work\c2.gamedb"; $p3 = "$Work\c3.gamedb"
python "$T\patch_celebrimbor.py" $BaseDb $p0
python "$T\fx_prologue.py" $p0 $p1
python "$T\fx_nazgul.py" $p1 $p2
python "$T\nz_oldwraith2.py" $p2 $p3
python "$T\make_patch.py" $BaseDb $p3 "$Work\pso.psop"
python "$T\gen_h.py" "$Work\pso.psop" "$T\..\dll\pso_patch_data.h"
Get-Item "$Work\pso.psop" | Select-Object Name, Length
