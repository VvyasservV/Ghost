#!/usr/bin/env bash
# Prueba Ghost.qml (modo capa) sin pantalla: teclado bajo demanda, posiciones y arrastre.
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
"$("${pc[@]}" --variable=libexecdir Qt6Core)/moc" pruebas/capa.cpp -o "$out/capa.moc"
g++ -std=c++17 -Wall -Wextra -Iui/qt -I"$out" pruebas/capa.cpp "$out/formato_moc.cpp" \
    $("${pc[@]}" --cflags --libs Qt6Quick Qt6Qml Qt6Gui Qt6Core) -o "$out/prueba-capa"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
echo '{"screens":[{"name":"prueba","x":0,"y":0,"width":1920,"height":1200,"logicalDpi":96,"logicalBaseDpi":96,"dpr":1}]}' > "$tmp/pantalla.json"
env -u WAYLAND_DISPLAY QT_QPA_PLATFORM="offscreen:configfile=$tmp/pantalla.json" XDG_CONFIG_HOME="$tmp" "$out/prueba-capa" "$PWD/ui/qt" "$@"
