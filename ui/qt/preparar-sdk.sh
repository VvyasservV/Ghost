#!/usr/bin/env bash
# Fedora x86_64. Solo extrae RPM locales de confianza, no instala ni usa sudo.
set -euo pipefail
rpms=$(realpath "${1:?Indica la carpeta de RPM de Qt y layer-shell-qt}")
cd "$(dirname "$0")/../.."
mkdir -p target
dest="$PWD/target/qt-sdk"
if [[ -e "$dest" ]]; then
    echo "Ya existe $dest. No se ha sustituido." >&2
    exit 1
fi
tmp=$(mktemp -d "$PWD/target/sdk.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
for paquete in qt6-qtbase qt6-qtbase-gui qt6-qtbase-devel qt6-qtdeclarative qt6-qtdeclarative-devel qt6-qtsvg layer-shell-qt; do
    archivos=("$rpms/$paquete-"[0-9]*.x86_64.rpm)
    [[ ${#archivos[@]} == 1 && -f ${archivos[0]} ]] || { echo "Se necesita un RPM de $paquete" >&2; exit 1; }
    rpmkeys --checksig "${archivos[0]}"
    (cd "$tmp"; rpm2cpio "${archivos[0]}" | cpio -idm --quiet --no-absolute-filenames './usr/lib64/*' './usr/include/*')
done
mv -T "$tmp" "$dest"
trap - EXIT
