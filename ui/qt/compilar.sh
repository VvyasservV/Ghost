#!/usr/bin/env bash
# Compila al cambiar los fuentes. El SDK local de Fedora es opcional.
set -euo pipefail
cd "$(dirname "$0")/../.."
out="$PWD/target/qt"
sdk="$PWD/target/qt-sdk/usr"
mkdir -p "$out"
exec 9>"$out/.compilar.lock"
flock 9
pc=(pkg-config)
if [[ -d "$sdk" ]]; then
    export PKG_CONFIG_PATH="$sdk/lib64/pkgconfig"
    export LD_LIBRARY_PATH="$sdk/lib64${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    pc+=(--define-variable=prefix="$sdk")
    printf '[Paths]\nPrefix=../qt-sdk/usr/lib64/qt6\nPlugins=plugins\nQmlImports=qml\n' > "$out/qt.conf"
elif [[ -f "$out/qt.conf" ]]; then
    echo 'Falta el SDK local. Recupera target/qt-sdk o limpia target/qt para compilar con el sistema.' >&2
    exit 1
fi
if ! "${pc[@]}" --exists Qt6Quick Qt6Network; then
    echo 'Ghost necesita el SDK de Qt Quick y Qt Network. Consulta ui/qt/README.md.' >&2
    exit 1
fi
lib=$("${pc[@]}" --variable=libdir Qt6Core)
if [[ ! -f "$lib/qt6/plugins/wayland-shell-integration/liblayer-shell.so" || ! -f "$lib/qt6/qml/org/kde/layershell/qmldir" ]]; then
    echo "Falta layer-shell-qt para este Qt. Consulta ui/qt/README.md." >&2
    exit 1
fi
if [[ ! -x "$out/ghost-ui" || ui/qt/Lectura.h -nt "$out/ghost-ui" || ui/qt/Asistente.h -nt "$out/ghost-ui" || ui/qt/Plantillas.h -nt "$out/ghost-ui" || ui/qt/Contexto.h -nt "$out/ghost-ui" || ui/qt/Formato.h -nt "$out/ghost-ui" || ui/qt/main.cpp -nt "$out/ghost-ui" || "$0" -nt "$out/ghost-ui" ||
      "$sdk/lib64/libQt6Core.so" -nt "$out/ghost-ui" ]]; then
    "$("${pc[@]}" --variable=libexecdir Qt6Core)/moc" ui/qt/main.cpp -o "$out/main.moc"
    "$("${pc[@]}" --variable=libexecdir Qt6Core)/moc" ui/qt/Contexto.h -o "$out/contexto_moc.cpp"
    "$("${pc[@]}" --variable=libexecdir Qt6Core)/moc" ui/qt/Asistente.h -o "$out/asistente_moc.cpp"
    "$("${pc[@]}" --variable=libexecdir Qt6Core)/moc" ui/qt/Lectura.h -o "$out/lectura_moc.cpp"
    "$("${pc[@]}" --variable=libexecdir Qt6Core)/moc" ui/qt/Formato.h -o "$out/formato_moc.cpp"
    flags=$("${pc[@]}" --cflags --libs Qt6Quick Qt6Network)
    g++ -std=c++17 -O2 -Wall -Wextra -I"$out" ui/qt/main.cpp "$out/asistente_moc.cpp" "$out/lectura_moc.cpp" "$out/contexto_moc.cpp" "$out/formato_moc.cpp" -o "$out/ghost-ui.new" $flags
    mv "$out/ghost-ui.new" "$out/ghost-ui"
fi
for qml in Ghost.qml GhostVentana.qml PanelGhost.qml Conversacion.qml Contexto.qml Voz.qml AvisoGemini.qml Respuesta.qml Local.js; do
    cp "ui/qt/$qml" "$out/$qml.new"
    mv "$out/$qml.new" "$out/$qml"
done
