#!/usr/bin/env bash
# Prueba de Voz.qml sin pantalla ni red (Gemini, la voz y el panel simulados).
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
out=target/qt
"$("${pc[@]}" --variable=libexecdir Qt6Core)/moc" pruebas/feed.cpp -o "$out/feed.moc"
g++ -std=c++17 -Wall -Wextra -Iui/qt -I"$out" pruebas/feed.cpp "$out/formato_moc.cpp" \
    $("${pc[@]}" --cflags --libs Qt6Quick Qt6Qml Qt6Gui Qt6Core) -o "$out/prueba-feed"
# Sin Wayland, «Copiar» no toca el portapapeles real.
env -u WAYLAND_DISPLAY ${FEED_CAPTURAS:+QT_QPA_PLATFORM=offscreen} XDG_CONFIG_HOME="$(mktemp -d)" "$out/prueba-feed" "$PWD/ui/qt"
