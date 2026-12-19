#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
out="${1:-build}"
mkdir -p "$out"
cp Ghost.qml ../../../../ui/qt/PanelGhost.qml "$out/"
"$(pkg-config --variable=libexecdir Qt6Core)/moc" main.cpp -o "$out/main.moc"
g++ -std=c++17 -O2 -Wall -Wextra -I"$out" main.cpp -o "$out/ghost-ui-qt" $(pkg-config --cflags --libs Qt6Quick Qt6Network)
