#!/usr/bin/env bash
# Prueba la marca de entrada de PanelGhost.qml sin pantalla. Con una ruta .png guarda una captura; con otra, los ajustes.
set -euo pipefail
cd "$(dirname "$0")/.."
ui/qt/compilar.sh
sdk="$PWD/target/qt-sdk/usr"
pc=(pkg-config)
if [[ -d "$sdk/lib64" ]]; then
    export PKG_CONFIG_PATH="$sdk/lib64/pkgconfig" LD_LIBRARY_PATH="$sdk/lib64"
    export QT_PLUGIN_PATH="$sdk/lib64/qt6/plugins" QML_IMPORT_PATH="$sdk/lib64/qt6/qml"
    pc+=(--define-variable=prefix="$sdk")
fi
g++ -std=c++17 -Wall -Wextra pruebas/marca.cpp $("${pc[@]}" --cflags --libs Qt6Quick Qt6Qml Qt6Gui Qt6Core) -o target/qt/prueba-marca
env -u WAYLAND_DISPLAY QT_QPA_PLATFORM=offscreen XDG_CONFIG_HOME="$(mktemp -d)" target/qt/prueba-marca "$PWD/ui/qt" "$@"
