#!/usr/bin/env bash
# No propagar las bibliotecas privadas a ghostd, PipeWire ni hyprctl.
set -euo pipefail
cd "$(dirname "$0")/../.."
lib="$PWD/target/qt-sdk/usr/lib64"
if [[ -d "$lib" ]]; then
    export LD_LIBRARY_PATH="$lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    export QT_PLUGIN_PATH="$lib/qt6/plugins"
    export QML_IMPORT_PATH="$lib/qt6/qml"
    unset QML2_IMPORT_PATH QT_QPA_PLATFORM_PLUGIN_PATH
fi
exec "$PWD/target/qt/ghost-ui" "$@"
