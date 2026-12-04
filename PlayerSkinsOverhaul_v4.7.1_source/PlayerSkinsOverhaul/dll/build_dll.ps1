# Builds PlayerSkinsOverhaul.dll (v4.7.1) from this folder.
# Needs LLVM clang + lld-link + llvm-dlltool (WinLibs LLVM/UCRT build was used for the release, clang 19).
# usage: .\build_dll.ps1 -MingwRoot <WinLibs mingw64 folder> [-Out build\PlayerSkinsOverhaul.dll]
param([Parameter(Mandatory = $true)][string]$MingwRoot, [string]$Out = 'build\PlayerSkinsOverhaul.dll')
$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $MyInvocation.MyCommand.Path)
New-Item -ItemType Directory -Force (Split-Path -Parent $Out) | Out-Null
$clangInc = Get-ChildItem "$MingwRoot\lib\clang" -Directory | Select-Object -Last 1
llvm-dlltool -m i386:x86-64 -d kernel32.def -l build\kernel32.lib
clang --target=x86_64-w64-windows-gnu -O2 -ffreestanding -fno-builtin -fno-stack-protector -nostdinc `
  -isystem "$($clangInc.FullName)\include" -isystem "$MingwRoot\x86_64-w64-mingw32\include" -c pso_main.c -o build\pso_main.o
if ($LASTEXITCODE) { exit 1 }
lld-link /dll /nodefaultlib /entry:DllMain /subsystem:windows /noimplib "/out:$Out" build\pso_main.o build\kernel32.lib `
  /opt:ref /opt:icf /filealign:512 /base:0x180000000
if ($LASTEXITCODE) { exit 1 }
Get-Item $Out | Select-Object Name, Length
