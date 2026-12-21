#!/usr/bin/env bash
# Opcionalmente recibe un PDF sintético con la palabra Python en la página 2.
set -euo pipefail
cd "$(dirname "$0")/.."
ui/qt/compilar.sh
sdk="$PWD/target/qt-sdk/usr"
pc=(pkg-config)
if [[ -d "$sdk/lib64" ]]; then
    export PKG_CONFIG_PATH="$sdk/lib64/pkgconfig" LD_LIBRARY_PATH="$sdk/lib64"
    pc+=(--define-variable=prefix="$sdk")
fi
g++ -std=c++17 -Wall -Wextra -Iui/qt pruebas/contexto.cpp target/qt/contexto_moc.cpp target/qt/asistente_moc.cpp \
    $("${pc[@]}" --cflags --libs Qt6Core) -o target/qt/prueba-contexto
target/qt/prueba-contexto "$@"
