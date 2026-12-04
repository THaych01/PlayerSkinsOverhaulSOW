#!/bin/sh
# Builds PlayerSkinsOverhaul.dll on Linux/WSL with clang + lld-link + mingw-w64 headers.
# usage: ./build_dll.sh [mingw-include-dir]   (default /usr/x86_64-w64-mingw32/include)
set -e
cd "$(dirname "$0")"
MINGW_INC="${1:-/usr/x86_64-w64-mingw32/include}"
CLANG_INC="$(clang -print-resource-dir)/include"
mkdir -p build
llvm-dlltool -m i386:x86-64 -d kernel32.def -l build/kernel32.lib
clang --target=x86_64-w64-windows-gnu -O2 -ffreestanding -fno-builtin -fno-stack-protector -nostdinc \
  -isystem "$CLANG_INC" -isystem "$MINGW_INC" -c pso_main.c -o build/pso_main.o
lld-link /dll /nodefaultlib /entry:DllMain /subsystem:windows /noimplib /out:build/PlayerSkinsOverhaul.dll \
  build/pso_main.o build/kernel32.lib /opt:ref /opt:icf /filealign:512 /base:0x180000000
ls -l build/PlayerSkinsOverhaul.dll
