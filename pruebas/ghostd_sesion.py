"""ghostd de verdad, con sesiones de Hyprland y una interfaz falsas en una carpeta temporal.

Comprueba que sigue a Hyprland cuando se reinicia.
No toca la sesión gráfica. Necesita target/debug/ghostd compilado.
"""
import os
import socket
import subprocess
import tempfile
import time
from pathlib import Path

BIN = Path(__file__).resolve().parents[1] / "target/debug"


def esperar(que, condicion, segundos=12):
    limite = time.monotonic() + segundos
    while time.monotonic() < limite:
        if valor := condicion():
            return valor
        time.sleep(0.05)
    raise AssertionError("no ocurrió: " + que)


def sesion(rt, firma, wayland):
    carpeta = rt / "hypr" / firma
    carpeta.mkdir(parents=True)
    (carpeta / "hyprland.lock").write_text(f"1\n{wayland}\n")
    s = socket.socket(socket.AF_UNIX)
    s.bind(str(carpeta / ".socket2.sock"))
    s.listen(16)
    return s


with tempfile.TemporaryDirectory(prefix="ghost-") as tmp:
    rt = Path(tmp)
    lanzadas = rt / "lanzadas"
    interfaz = rt / "ui.sh"
    interfaz.write_text(f'#!/bin/sh\necho "$HYPRLAND_INSTANCE_SIGNATURE $WAYLAND_DISPLAY" >> {lanzadas}\nexec sleep 60\n')
    interfaz.chmod(0o700)
    leer = lambda: lanzadas.read_text().split("\n")[:-1] if lanzadas.exists() else []
    env = {**os.environ, "XDG_RUNTIME_DIR": tmp, "HYPRLAND_INSTANCE_SIGNATURE": "vieja", "WAYLAND_DISPLAY": "wayland-1"}
    vieja = sesion(rt, "vieja", "wayland-1")
    ghostd = subprocess.Popen([BIN / "ghostd", "--ui", str(interfaz)], env=env, stderr=subprocess.DEVNULL)
    try:
        esperar("la interfaz arranca en la sesión del entorno", lambda: leer() == ["vieja wayland-1"])
        time.sleep(0.5)
        assert leer() == ["vieja wayland-1"], "la primera conexión no relanza la interfaz"

        # Hyprland se reinicia: la sesión vieja deja de responder y aparece otra.
        conexiones = []
        vieja.settimeout(0.2)
        try:
            while True:
                conexiones.append(vieja.accept()[0])
        except TimeoutError:
            pass
        vieja.close()
        nueva = sesion(rt, "nueva", "wayland-2")
        for c in conexiones:
            c.close()
        esperar("la interfaz se relanza en la sesión nueva", lambda: leer()[-1:] == ["nueva wayland-2"])
        time.sleep(1)
        assert leer() == ["vieja wayland-1", "nueva wayland-2"], leer()
    finally:
        ghostd.terminate()
        ghostd.wait(5)
print("ghostd: sesión nueva de Hyprland e interfaz relanzada OK")
