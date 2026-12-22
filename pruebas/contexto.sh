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
# Asistente busca gemini.py respecto a su ejecutable: aquí encuentra el falso.
p=target/prueba-asistente
mkdir -p "$p/target/qt" "$p/ui/qt"
cp pruebas/gemini_falso.py "$p/ui/qt/gemini.py"
g++ -std=c++17 -Wall -Wextra -Iui/qt pruebas/asistente.cpp target/qt/contexto_moc.cpp target/qt/asistente_moc.cpp \
    $("${pc[@]}" --cflags --libs Qt6Core) -o "$p/target/qt/prueba-asistente"
"$p/target/qt/prueba-asistente"
# ghost-ui se queda sin volcados de memoria antes de abrir nada. Sin sesión gráfica, Qt lo aborta:
# un abort() propio anota el límite que había en ese momento.
printf '%s\n' '#include <stdio.h>' '#include <stdlib.h>' '#include <sys/resource.h>' '#include <unistd.h>' \
    'void abort(void) { struct rlimit r; getrlimit(RLIMIT_CORE, &r); printf("volcado=%lu,%lu\\n", (unsigned long)r.rlim_cur, (unsigned long)r.rlim_max); fflush(stdout); _exit(0); }' |
    gcc -shared -fPIC -x c - -o "$p/abort.so"
salida=$(ulimit -Sc "$(ulimit -Hc)"; XDG_RUNTIME_DIR="$(mktemp -d)" WAYLAND_DISPLAY=ninguna LD_PRELOAD="$PWD/$p/abort.so" timeout 10 target/qt/ghost-ui 2>/dev/null || true)
[[ "$salida" == *"volcado=0,0"* ]] || { echo "ghost-ui puede dejar un volcado de memoria: ${salida:-sin respuesta}" >&2; exit 1; }
echo "Sin volcados de memoria OK"
