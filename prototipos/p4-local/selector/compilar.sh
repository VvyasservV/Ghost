#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
w=$(realpath "${GHOST_P4:-$HOME/ghost-p4}/src/whisper.cpp")
lib="$w/build-vulkan/bin"
out=../../target/p4-local
mkdir -p "$out"
tmp=$(mktemp "$out/pares.XXXXXX")
trap 'rm -f "$tmp"' EXIT
g++ -Wall -Wextra -std=c++17 -O2 -DGHOST_PARES_WHISPER motor.cpp \
  -I"$w/include" -I"$w/ggml/include" -L"$lib" -Wl,-rpath,"$lib" -lwhisper -o "$tmp"
mv "$tmp" "$out/pares"
tmp=$(mktemp "$out/ver_vad.XXXXXX")
g++ -Wall -Wextra -std=c++17 -O2 selector/ver_vad.cpp \
  -I"$w/include" -I"$w/ggml/include" -L"$lib" -Wl,-rpath,"$lib" -lwhisper -o "$tmp"
mv "$tmp" "$out/ver_vad"
