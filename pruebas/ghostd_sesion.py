"""ghostd de verdad, con sesiones de Hyprland y una interfaz falsas en una carpeta temporal.

Comprueba que sigue a Hyprland cuando se reinicia y que una tecla muestra Ghost si estaba oculto.
No toca la sesión gráfica. Necesita target/debug/ghostd y ghostctl compilados.
"""
import json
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
    ctl = lambda *a: subprocess.run([BIN / "ghostctl", *a], env=env, capture_output=True, text=True)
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

        # Una interfaz conectada, para ver qué recibe con las teclas.
        ui = socket.socket(socket.AF_UNIX)
        ui.connect(str(rt / "ghost/ghostd.sock"))
        ui.settimeout(5)
        ui.sendall(b'{"version":1,"orden":"suscribir","rol":"ui"}\n')
        lineas = ui.makefile()

        def hasta(tipo, clave, valor):
            """Los mensajes de orden y acción que llegan hasta el buscado, incluido."""
            vistos = []
            while True:
                m = json.loads(lineas.readline())
                if m["tipo"] in ("orden", "accion"):
                    vistos.append(m.get("visibilidad") or m.get("accion"))
                if m["tipo"] == tipo and m.get(clave) == valor:
                    return vistos

        hasta("orden", "visibilidad", "visible")
        assert ctl("ocultar").returncode == 0
        hasta("orden", "visibilidad", "oculta")
        assert ctl("mas-opaco").returncode == 0
        assert hasta("accion", "accion", "mas_opaco") == ["mas_opaco"], "ajustar la opacidad no muestra Ghost"
        assert ctl("capturar").returncode == 0
        assert hasta("accion", "accion", "capturar") == ["visible", "capturar"], "primero se muestra y luego actúa"
        assert ctl("fix").returncode == 0
        assert hasta("accion", "accion", "fix") == ["fix"], "ya visible, no repite la orden"
        assert ctl("ocultar").returncode == 0
        hasta("orden", "visibilidad", "oculta")
        assert ctl("escribir").returncode == 0, "ghostctl conoce «escribir»"
        assert hasta("accion", "accion", "escribir") == ["visible", "escribir"], "para escribir hay que ver Ghost"
        assert ctl("posicion").returncode == 0, "ghostctl conoce «posicion»"
        assert hasta("accion", "accion", "posicion") == ["posicion"]
    finally:
        ghostd.terminate()
        ghostd.wait(5)
print("ghostd: sesión nueva de Hyprland, interfaz relanzada y teclas con Ghost oculto OK")
