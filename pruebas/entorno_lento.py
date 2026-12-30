"""Con un socket2 de prueba, el Core debe atender órdenes antes de liberar hyprctl."""
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time

BIN = Path(os.environ.get("CARGO_TARGET_DIR", "target")) / "debug"


def esperar(predicado):
    limite = time.monotonic() + 4
    while time.monotonic() < limite:
        if predicado():
            return
        time.sleep(0.02)
    raise RuntimeError("Se agotó la espera")


with tempfile.TemporaryDirectory(dir="/tmp") as directorio, socket.socket(socket.AF_UNIX) as servidor:
    base = Path(directorio)
    entorno = dict(os.environ, XDG_RUNTIME_DIR=directorio, HYPRLAND_INSTANCE_SIGNATURE="prueba",
                   PATH=f"{directorio}:/usr/bin:/bin")
    ruta = base / "hypr/prueba/.socket2.sock"
    ruta.parent.mkdir(parents=True)
    servidor.bind(str(ruta))
    servidor.listen()
    servidor.settimeout(4)
    for nombre, cuerpo in {
        "rpm": "exit 1",
        "pw-dump": "exit 1",
        "hyprctl": """
case "$2" in
  status) echo '{"backend":"drm"}' ;;
  ghostcaptura)
    if mkdir "$XDG_RUNTIME_DIR/esperando" 2>/dev/null; then
      while [ ! -e "$XDG_RUNTIME_DIR/libre" ]; do sleep 0.02; done
      valor=activo
    else
      valor=inactivo
    fi
    printf '{"version":1,"parche":{"redibujado":"%s"},"sesiones":[]}\\n' "$valor" ;;
  *) echo '[]' ;;
esac""",
    }.items():
        archivo = base / nombre
        archivo.write_text("#!/bin/sh\n" + cuerpo + "\n")
        archivo.chmod(0o700)

    def conexion():
        """ghostd tantea cada vez el socket para saber si la sesión vive; la siguiente es la de eventos."""
        servidor.accept()[0].close()
        return servidor.accept()[0]

    def pedir(orden):
        salida = subprocess.check_output([BIN / "ghostctl", "--json", orden], env=entorno, timeout=1)
        return json.loads(salida)

    def parche():
        return pedir("estado")["observacion"]["entorno"]["parche_captura"]

    proceso = subprocess.Popen([BIN / "ghostd"], env=entorno)
    try:
        primera = conexion()
        esperar((base / "esperando").exists)
        inicio = time.monotonic()
        assert pedir("ocultar")["visibilidad"]["deseada"] == "oculta"
        print("Ocultar aceptada en %.1f ms" % ((time.monotonic() - inicio) * 1000))
        primera.close()
        segunda = conexion()
        with segunda:
            esperar(lambda: pedir("estado")["observacion"]["salud"]["hyprland"] == "ok")
            assert parche() == "desconocido"
            assert pedir("mostrar")["visibilidad"]["deseada"] == "visible"
            (base / "libre").touch()
            esperar(lambda: parche() == "ausente")
            print("Reconexión y lectura nueva correctas")
    finally:
        (base / "libre").touch()
        proceso.terminate()
        proceso.wait(timeout=3)
