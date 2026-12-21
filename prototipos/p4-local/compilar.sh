#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")"
raiz=$(realpath ../..)
w=$(realpath "${GHOST_P4:-$HOME/ghost-p4}/src/whisper.cpp")
lib="$w/build-vulkan/bin"
out="$raiz/target/p4-local"
mkdir -p "$out"
tmp=$(mktemp "$out/motor.XXXXXX")
trap 'rm -f "$tmp"' EXIT
g++ -Wall -Wextra -std=c++17 -O2 motor.cpp -I"$w/include" -I"$w/ggml/include" -L"$lib" -Wl,-rpath,"$lib" -lwhisper -o "$tmp"
mv "$tmp" "$out/motor"
