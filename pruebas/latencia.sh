#!/usr/bin/env bash
# Primera palabra en pantalla con Gemini real: abre una ventana de medición unos dos minutos.
# Sin fuentes ni historial. Uso: pruebas/latencia.sh [rondas] [carpeta de DRAL]
# Con la carpeta de DRAL (EN.txt, ES.txt y clips/) compara texto y audio, en frío y con la reserva.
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
g++ -std=c++17 -Wall -Wextra -Iui/qt pruebas/latencia.cpp "$out/contexto_moc.cpp" "$out/asistente_moc.cpp" \
    "$out/formato_moc.cpp" $("${pc[@]}" --cflags --libs Qt6Quick Qt6Qml Qt6Gui Qt6Core) -o "$out/prueba-latencia"
"$out/prueba-latencia" "$PWD/ui/qt" "${1:-2}" ${2:+"$2"}
