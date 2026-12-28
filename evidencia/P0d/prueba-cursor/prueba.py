#!/usr/bin/env python3
"""Comprueba que el cursor compartido no cambia de sitio ni de forma mientras está sobre Ghost.

Uso: prueba.py [ruta de Hyprland]    (sin ruta usa el instalado)

Arranca Hyprland dentro de un weston sin pantalla, con su propio XDG_RUNTIME_DIR: no toca la
sesión en curso ni su configuración. Necesita weston, grim, gcc, wayland-scanner y Pillow.
"""
import json, os, shutil, signal, socket, struct, subprocess, sys, tempfile, time
from pathlib import Path
from PIL import Image, ImageChops

AQUI = Path(__file__).resolve().parent
HYPR = sys.argv[1] if len(sys.argv) > 1 else "Hyprland"
PROTOCOLOS = "/usr/share/wayland-protocols"
CAPA = (600, 300, 1000, 700)
T = Path(tempfile.mkdtemp(prefix="gc", dir="/tmp"))
ENV = dict(PATH="/usr/bin:/bin", LANG="C.UTF-8", HOME=f"{T}/home", XDG_RUNTIME_DIR=str(T), XDG_CONFIG_HOME=f"{T}/home/.config",
           LIBSEAT_BACKEND="seatd", SEATD_SOCK=f"{T}/no", HYPRLAND_NO_SD_VARS="1", HYPRLAND_NO_SD_NOTIFY="1", HYPRLAND_NO_RT="1",
           GHOST_NOSCREENSHARE_RERENDER="1")
if "GHOST_CURSOR_QUIETO" in os.environ:
    ENV["GHOST_CURSOR_QUIETO"] = os.environ["GHOST_CURSOR_QUIETO"]
procesos, fallos = [], 0


def arrancar(orden, registro, **extra):
    p = subprocess.Popen(orden, env={**ENV, **extra}, stdout=open(T / registro, "w"), stderr=subprocess.STDOUT, start_new_session=True)
    procesos.append(p)
    return p


def esperar(que, f, s=15):
    fin = time.monotonic() + s
    while time.monotonic() < fin:
        if (r := f()):
            return r
        time.sleep(.05)
    raise SystemExit(f"ERROR no llega: {que} (registros en {T})")


def compilar():
    g = T / "gen"; g.mkdir()
    for n, x in [("xdg-shell", f"{PROTOCOLOS}/stable/xdg-shell/xdg-shell.xml"), ("layer", AQUI / "wlr-layer-shell-unstable-v1.xml"),
                 ("forma", f"{PROTOCOLOS}/staging/cursor-shape/cursor-shape-v1.xml"), ("tableta", f"{PROTOCOLOS}/stable/tablet/tablet-v2.xml")]:
        subprocess.run(["wayland-scanner", "client-header", x, g / f"{n}.h"], check=True)
        subprocess.run(["wayland-scanner", "private-code", x, g / f"{n}.c"], check=True)
    subprocess.run(["gcc", "-O1", f"-I{g}", "-o", T / "cliente", AQUI / "cliente.c", *g.glob("*.c"), "-lwayland-client"], check=True)
    subprocess.run(["gcc", "-O1", "-shared", "-fPIC", "-o", T / "puente.so", AQUI / "puente.c", "-ldl"], check=True)


def hy(orden):
    s = socket.socket(socket.AF_UNIX); s.connect(f"{T}/hypr/{firma}/.socket.sock"); s.sendall(orden.encode()); r = b""
    while (b := s.recv(65536)):
        r += b
    return r.decode()


class Puntero:
    """Ratón virtual (zwlr_virtual_pointer_v1) hablado a mano por el socket de Wayland."""
    def __init__(s):
        s.s = socket.socket(socket.AF_UNIX); s.s.connect(f"{T}/{wl}")
        s.m(1, 1, struct.pack("<I", 2)); s.m(1, 0, struct.pack("<I", 3)); b = b""; n = None; fin = False
        while not fin:
            b += s.s.recv(65536)
            while len(b) >= 8:
                o, w = struct.unpack("<II", b[:8]); l = w >> 16
                if len(b) < l:
                    break
                c = b[8:l]; b = b[l:]
                if o == 2 and w & 0xffff == 0:
                    k, z = struct.unpack("<II", c[:8])
                    if c[8:8 + z - 1] == b"zwlr_virtual_pointer_manager_v1":
                        n = k
                elif o == 3:
                    fin = True
        i = b"zwlr_virtual_pointer_manager_v1\0"; i += b"\0" * (-len(i) % 4)
        s.m(2, 0, struct.pack("<II", n, 32) + i + struct.pack("<II", 1, 4)); s.m(4, 0, struct.pack("<II", 0, 5))

    def m(s, o, op, c):
        s.s.sendall(struct.pack("<II", o, (8 + len(c)) << 16 | op) + c)

    def a(s, x, y):
        for d in (1, 0):
            s.m(5, 1, struct.pack("<IIIII", int(time.monotonic() * 1000) & 0xffffffff, x - d, y, monitor["width"], monitor["height"])); s.m(5, 4, b"")
        time.sleep(.35)


def captura(modo, nombre):
    f = T / f"{nombre}.png"
    donde = ["-o", monitor["name"]] if modo == "monitor" else ["-g", "0,0 1900x1190"] if modo == "región" else ["-T", ventana]
    subprocess.run(["grim", "-c", *donde, f], env={**ENV, "WAYLAND_DISPLAY": wl}, check=True)
    return Image.open(f).convert("RGB")


def distintos(a, b):
    caja = ImageChops.difference(a, b).getbbox()
    return caja and f"cambia en {caja}"


def ver(bien, texto, detalle=""):
    global fallos
    fallos += not bien
    print(("ok    " if bien else "FALLA ") + texto + (f": {detalle}" if detalle and not bien else ""), flush=True)


try:
    (T / "home/.config").mkdir(parents=True)
    compilar()
    (T / "h.lua").write_text('''hl.config({ misc = { disable_hyprland_logo = true, disable_splash_rendering = true, disable_autoreload = true }, animations = { enabled = false }, xwayland = { enabled = false } })
hl.monitor({ output = "", mode = "1920x1200@60", position = "auto", scale = 1 })
hl.layer_rule({ name = "g", match = { namespace = "^ghost-ui$" }, no_screen_share = true })
''')
    arrancar(["weston", "--backend=headless", "--renderer=gl", "--width=1920", "--height=1200", "--socket=wl-fuera", "--idle-time=0"], "weston.log")
    esperar("weston", (T / "wl-fuera").exists)
    arrancar([HYPR, "-c", str(T / "h.lua")], "hypr.log", WAYLAND_DISPLAY="wl-fuera", LD_PRELOAD=f"{T}/puente.so")
    firma = esperar("Hyprland", lambda: next((p.parent.name for p in T.glob("hypr/*/.socket.sock")), None))
    time.sleep(1)
    if not json.loads(hy("j/monitors")):
        hy("output create headless PRUEBA"); time.sleep(.5)
    monitor = json.loads(hy("j/monitors"))[0]
    wl = next(p.name for p in T.glob("wayland-*") if not p.name.endswith(".lock"))
    print("Hyprland:", hy("version").splitlines()[0][:60], "|", hy("ghostcaptura"))
    raton = Puntero()
    for tipo in ("forma", "superficie"):
        raton.a(200, 200)
        c = arrancar([T / "cliente", tipo], "cliente.log", WAYLAND_DISPLAY=wl)
        esperar("ventana de prueba", lambda: json.loads(hy("j/activewindow") or "{}").get("class") == "app-prueba")
        esperar("capa", lambda: "ghost-ui" in hy("j/layers"))
        ventana = str(json.loads(hy("j/activewindow")).get("stableId", ""))
        time.sleep(.5)
        for modo in ("monitor", "región", "ventana"):
            t = f"{tipo}, {modo}"
            raton.a(200, 200); a = captura(modo, "a")
            raton.a(800, 400); b = captura(modo, "b")
            ver(not distintos(a, b), f"{t}: entro en Ghost y paso por un enlace", distintos(a, b))
            raton.a(800, 600); b = captura(modo, "c")
            ver(not distintos(a, b), f"{t}: sigo dentro y paso por un texto", distintos(a, b))
            raton.a(1300, 400); d = captura(modo, "d")
            ver(bool(distintos(a, d)), f"{t}: al salir, el cursor compartido se actualiza")
            recorte = lambda i, x, y: i.crop((x - 40, y - 40, x + 40, y + 40))
            ver(bool(distintos(recorte(a, 200, 200), recorte(d, 1300, 400))), f"{t}: fuera de Ghost se ve la forma nueva")
            raton.a(800, 600); b = captura(modo, "e")
            ver(not distintos(d, b), f"{t}: vuelvo a entrar desde el enlace", distintos(d, b))
            raton.a(200, 30); o = captura(modo, "f"); raton.a(800, 400); b = captura(modo, "g")
            ver(not distintos(o, b), f"{t}: entro con el cursor oculto y sigue oculto", distintos(o, b))
        c.terminate(); c.wait(5); time.sleep(.5)
    raton.a(200, 200); captura("monitor", "h")
    ver(procesos[1].poll() is None, "Hyprland sigue vivo")
finally:
    for p in reversed(procesos):
        if p.poll() is None:
            os.killpg(p.pid, signal.SIGTERM)
            try:
                p.wait(5)
            except subprocess.TimeoutExpired:
                os.killpg(p.pid, signal.SIGKILL)
    if fallos == 0 and sys.exc_info()[0] is None:
        shutil.rmtree(T, ignore_errors=True)
print("Todo pasa" if not fallos else f"{fallos} fallos (capturas en {T})")
sys.exit(bool(fallos))
