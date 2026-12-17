#!/usr/bin/env python3
"""P0c: detector de estado de compartición de pantalla (prototipo de solo lectura).

Combina dos señales:
  1. Eventos `screencastv2>>A,TIPO,NOMBRE` del socket2 de Hyprland (A = 1 activo, 0 inactivo).
  2. Nodos de PipeWire del portal: `media.class = Video/Source` y `node.name = xdg-desktop-portal-hyprland`.

Solo observa: lee el socket2 y ejecuta `pw-dump` (un cliente de PipeWire que no crea nodos).
No cambia reglas, configuración, dispositivos ni servicios. No captura imagen ni audio.
No guarda títulos de ventana: de una ventana solo conserva un hash corto para emparejar eventos.

Prototipo desechable: no es código de Ghost.

Uso:
  python3 detector.py                         # en vivo, Ctrl+C para salir
  python3 detector.py --jsonl salida.jsonl    # además guarda los cambios en JSONL
  python3 detector.py --repetir EVENTOS.log PIPEWIRE.log   # sobre logs de registrar.sh
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import select
import socket
import subprocess
import sys
import time
from dataclasses import dataclass, asdict

NODO_PORTAL = "xdg-desktop-portal-hyprland"
GRACIA_NODO_S = 2.0  # espera entre el evento 1 y la aparición del nodo antes de decidir "sin portal"
HISTERESIS_PAUSA_S = 1.5  # Hyprland alterna 0/1 en pausas de 0,1-0,4 s; menos de esto no es pausa
INTERVALO_PW_S = 0.25

# Interpretación separada de la detección. Fuente de cada afirmación entre paréntesis.
COMPATIBILIDAD = {
    "window": "Ghost oculto sin recuadro (P0a: 0.56.2, Meet/Firefox)",
    "workspace": "Ghost oculto sin recuadro (P0b: 0.57.2 anidado, Meet/Firefox)",
    "monitor": "Ghost aparecería como recuadro negro (P0a: 0.56.2; código de 0.57.2)",
    "region": "Ghost aparecería como recuadro negro (código de 0.57.2; sin probar)",
}

ESTADOS = (
    "sin_transmision",       # ni sesión de Hyprland ni nodo del portal
    "pendiente",             # evento 1 sin nodo todavía, dentro de la gracia
    "captura_sin_portal",    # evento 1 y, pasada la gracia, ningún nodo: grim u otra captura directa
    "portal_sin_actividad",  # nodo del portal sin sesión activa de Hyprland y sin confirmación previa
    "transmitiendo",         # nodo del portal + sesión activa
    "pausada",               # nodo del portal + sesión ya confirmada, pero Hyprland marcó 0
    "terminada",             # el nodo desapareció tras una sesión confirmada (transitorio)
)


@dataclass
class Cambio:
    t: float
    estado: str
    tipo: str | None
    compatibilidad: str | None
    detalle: str


def clave_sesion(tipo: str, nombre: str) -> str:
    """Clave para emparejar 1 y 0 de la misma sesión. Las ventanas se reducen a un hash."""
    if tipo == "window":
        return "window:" + hashlib.sha256(nombre.encode()).hexdigest()[:8]
    return f"{tipo}:{nombre}"


class Detector:
    """Máquina de estados. Recibe eventos de Hyprland, conjuntos de nodos del portal y ticks de reloj."""

    def __init__(self, gracia: float = GRACIA_NODO_S, histeresis: float = HISTERESIS_PAUSA_S):
        self.gracia = gracia
        self.histeresis = histeresis
        self.estado = "sin_transmision"
        self.tipo: str | None = None          # tipos mostrados en el último cambio
        self.tipo_ultimo: str | None = None   # últimos tipos activos, para pausa y fin
        self.activas: dict[str, str] = {}     # clave -> tipo, sesiones con último evento 1
        self.conteo: dict[str, int] = {}      # clave -> capturas abiertas (un grim del mismo monitor comparte clave)
        self.candidatas: dict[str, float] = {}  # clave -> t: tipo nuevo durante una transmisión, aún sin confirmar
        self.t_cambio_nodos = float("-inf")
        self.ignoradas: set[str] = set()      # sesiones cuyo nodo ya desapareció: su 0 tardío no cuenta
        self.nodos: set[int] = set()
        self.consumidores: dict[int, list[str]] = {}
        self.confirmada = False
        self.t_evento1: float | None = None
        self.t_sin_activas: float | None = None
        self.t_inicio_estado = 0.0

    # --- entradas ---
    def evento(self, t: float, activo: bool, tipo: str, nombre: str) -> list[Cambio]:
        clave = clave_sesion(tipo, nombre)
        if activo:
            self.ignoradas.discard(clave)
            nueva = clave not in self.activas
            # Un tipo nuevo en plena transmisión sin cambio reciente de nodos puede ser una captura
            # puntual (grim) superpuesta: se deja como candidata durante la gracia.
            # (con otra sesión activa: si no, es la propia sesión volviendo tras un parpadeo)
            if nueva and self.activas and self.estado == "transmitiendo" and t - self.t_cambio_nodos >= self.gracia:
                self.candidatas[clave] = t
            self.activas[clave] = tipo
            self.conteo[clave] = self.conteo.get(clave, 0) + 1
            self.t_sin_activas = None
            if self.t_evento1 is None:
                self.t_evento1 = t
        else:
            if clave in self.ignoradas:
                self.ignoradas.discard(clave)
                return []
            if clave not in self.activas:
                return []
            self.conteo[clave] -= 1
            if self.conteo[clave] > 0:
                return []  # se cerró otra captura con la misma clave; la sesión sigue
            del self.conteo[clave]
            self.activas.pop(clave)
            t_cand = self.candidatas.pop(clave, None)
            if t_cand is not None and self.activas:
                return [Cambio(t, self.estado, self.tipo, None,
                               f"nota: captura puntual superpuesta ({tipo}, {int((t - t_cand) * 1000)} ms); no cambia el tipo")]
            if not self.activas:
                self.t_sin_activas = t
        return self._recalcular(t, f"evento {1 if activo else 0} {clave}")

    def nodos_portal(self, t: float, ids: set[int], consumidores: dict[int, list[str]] | None = None) -> list[Cambio]:
        consumidores = consumidores or {}
        if ids == self.nodos and consumidores == self.consumidores:
            return []
        antes = self.nodos
        self.nodos = set(ids)
        self.consumidores = consumidores
        if ids != antes:
            self.t_cambio_nodos = t
            self.candidatas.clear()  # cambió el portal: los tipos nuevos son sesiones reales
        motivo = f"nodos del portal {sorted(antes)} -> {sorted(ids)}"
        if consumidores:
            motivo += " consumidos por " + ", ".join(sorted({a for v in consumidores.values() for a in v}))
        return self._recalcular(t, motivo)

    def proxima_revision(self) -> float | None:
        tiempos = []
        if self.estado == "pendiente" and self.t_evento1 is not None:
            tiempos.append(self.t_evento1 + self.gracia)
        if self.estado == "transmitiendo" and not self.activas and self.t_sin_activas is not None:
            tiempos.append(self.t_sin_activas + self.histeresis)
        if self.candidatas:
            tiempos.append(min(self.candidatas.values()) + self.gracia)
        return min(tiempos) if tiempos else None

    def tick(self, t: float) -> list[Cambio]:
        return self._recalcular(t, "revisión de tiempo") if self.proxima_revision() is not None else []

    # --- lógica ---
    def _tipos(self) -> str | None:
        visibles = {tp for c, tp in self.activas.items() if c not in self.candidatas}
        return ",".join(sorted(visibles)) or None

    def _deducir(self, t: float) -> str:
        if self.nodos:
            if self.activas:
                return "transmitiendo"
            if self.confirmada:
                if self.t_sin_activas is not None and t - self.t_sin_activas < self.histeresis:
                    return "transmitiendo"  # parpadeo de Hyprland: aún no es pausa
                return "pausada"
            return "portal_sin_actividad"
        if self.confirmada:
            return "terminada"
        if self.activas:
            if self.t_evento1 is not None and t - self.t_evento1 < self.gracia:
                return "pendiente"
            return "captura_sin_portal"
        return "sin_transmision"

    def _recalcular(self, t: float, motivo: str) -> list[Cambio]:
        for c, t_cand in list(self.candidatas.items()):
            if t - t_cand >= self.gracia:
                del self.candidatas[c]  # duró más que una captura puntual: es una sesión real
                motivo = f"tipo confirmado tras la gracia: {c}"
        if self.activas and self._tipos():
            self.tipo_ultimo = self._tipos()
        nuevo = self._deducir(t)
        if nuevo == "transmitiendo":
            self.confirmada = True
        cambios: list[Cambio] = []
        tipo = None if nuevo == "sin_transmision" else (self._tipos() or self.tipo_ultimo)
        if nuevo != self.estado or tipo != self.tipo:
            detalle = motivo
            if nuevo == "sin_transmision" and self.estado in ("pendiente", "captura_sin_portal"):
                detalle += f"; captura sin portal de {int((t - self.t_inicio_estado) * 1000)} ms"
            elif nuevo == self.estado:
                detalle = "cambio de tipo: " + motivo
            cambios.append(self._cambio(t, nuevo, tipo, detalle))
        if nuevo == "terminada":
            # el nodo ya no existe: las sesiones que Hyprland aún marca activas están cerrándose
            self.ignoradas |= set(self.activas)
            self.activas.clear()
            self.conteo.clear()
            self.candidatas.clear()
            self.confirmada = False
            self.t_evento1 = self.t_sin_activas = None
            cambios.append(self._cambio(t, self._deducir(t), None, "reposo tras terminar"))
        if not self.activas and not self.nodos:
            self.t_evento1 = None
            self.tipo_ultimo = None
        return cambios

    def _cambio(self, t: float, estado: str, tipo: str | None, detalle: str) -> Cambio:
        self.estado = estado
        self.tipo = tipo
        self.t_inicio_estado = t
        compat = None
        if estado in ("transmitiendo", "pausada") and tipo:
            compat = " | ".join(COMPATIBILIDAD.get(x, f"{x}: sin datos") for x in tipo.split(","))
        return Cambio(t, estado, tipo, compat, detalle)


# --- lectores en vivo ---
def leer_pipewire() -> tuple[set[int], dict[int, list[str]]]:
    datos = json.loads(subprocess.run(["pw-dump"], capture_output=True, text=True, check=True).stdout or "[]")
    nodos, nombres = set(), {}
    for o in datos:
        if o.get("type") != "PipeWire:Interface:Node":
            continue
        p = (o.get("info") or {}).get("props") or {}
        nombres[o["id"]] = p.get("application.name") or p.get("node.name") or "?"
        if p.get("node.name") == NODO_PORTAL and p.get("media.class") == "Video/Source":
            nodos.add(o["id"])
    consumidores: dict[int, list[str]] = {}
    for o in datos:
        if o.get("type") == "PipeWire:Interface:Link":
            i = o.get("info") or {}
            if i.get("output-node-id") in nodos:
                consumidores.setdefault(i["output-node-id"], []).append(nombres.get(i.get("input-node-id"), "?"))
    return nodos, consumidores


def parsear_evento(linea: str) -> tuple[bool, str, str] | None:
    if not linea.startswith("screencastv2>>"):
        return None
    partes = linea[len("screencastv2>>"):].split(",", 2)
    if len(partes) < 2:
        return None
    return partes[0] == "1", partes[1], partes[2] if len(partes) > 2 else ""


def hora(t_pared: float) -> str:
    return time.strftime("%H:%M:%S", time.localtime(t_pared)) + f".{int(t_pared % 1 * 1000):03d}"


def emitir(cambios: list[Cambio], salida, a_pared=lambda t: t) -> None:
    for c in cambios:
        linea = f"{hora(a_pared(c.t))}  {c.estado:<20} {c.tipo or '-':<9}"
        if c.compatibilidad:
            linea += f"  {c.compatibilidad}"
        print(linea + f"  [{c.detalle}]", flush=True)
        if salida:
            salida.write(json.dumps({**asdict(c), "t": round(a_pared(c.t), 3)}, ensure_ascii=False) + "\n")
            salida.flush()


def en_vivo(salida) -> None:
    sig = os.environ["HYPRLAND_INSTANCE_SIGNATURE"]
    ruta = os.path.join(os.environ["XDG_RUNTIME_DIR"], "hypr", sig, ".socket2.sock")
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.connect(ruta)
    s.setblocking(False)
    det, buf = Detector(), b""
    desfase = time.time() - time.monotonic()
    a_pared = lambda t: t + desfase
    nodos, cons = leer_pipewire()
    emitir(det.nodos_portal(time.monotonic(), nodos, cons), salida, a_pared)
    print(f"{hora(time.time())}  observando (estado inicial: {det.estado}). Ctrl+C para salir.", flush=True)
    proximo_pw = time.monotonic()
    while True:
        rev = det.proxima_revision()
        espera = max(0.0, min(proximo_pw, rev if rev is not None else proximo_pw) - time.monotonic())
        listo, _, _ = select.select([s], [], [], espera)
        ahora = time.monotonic()
        if listo:
            datos = s.recv(65536)
            if not datos:
                print("socket2 cerrado", file=sys.stderr)
                return
            buf += datos
            *lineas, buf = buf.split(b"\n")
            for l in lineas:
                ev = parsear_evento(l.decode(errors="replace"))
                if ev:
                    emitir(det.evento(ahora, *ev), salida, a_pared)
        if ahora >= proximo_pw:
            nodos, cons = leer_pipewire()
            emitir(det.nodos_portal(ahora, nodos, cons), salida, a_pared)
            proximo_pw = ahora + INTERVALO_PW_S
        rev = det.proxima_revision()
        if rev is not None and time.monotonic() >= rev:
            emitir(det.tick(time.monotonic()), salida, a_pared)


# --- repetición sobre logs de registrar.sh ---
def segundos(hhmmss: str) -> float:
    h, m, s = hhmmss.split(":")
    return int(h) * 3600 + int(m) * 60 + float(s)


def cargar_logs(eventos: str, pipewire: str) -> list[tuple[float, str, object]]:
    items: list[tuple[float, str, object]] = []
    with open(eventos, encoding="utf-8") as f:
        for l in f:
            t, _, resto = l.rstrip("\n").partition(" ")
            ev = parsear_evento(resto)
            if ev:
                items.append((segundos(t), "ev", ev))
    with open(pipewire, encoding="utf-8") as f:
        t_bloque, ids = None, set()
        for l in f:
            l = l.rstrip("\n")
            if "--- nodos de video:" in l:
                if t_bloque is not None:
                    items.append((t_bloque, "pw", ids))
                t_bloque, ids = segundos(l.split(" ", 1)[0]), set()
            elif l and t_bloque is not None:
                p = l.split(" ", 2)
                if len(p) == 3 and p[1] == "Video/Source" and p[2] == NODO_PORTAL:
                    ids.add(int(p[0]))
        if t_bloque is not None:
            items.append((t_bloque, "pw", ids))
    return sorted(items, key=lambda x: (x[0], x[1] == "ev"))


def repetir(eventos: str, pipewire: str, gracia: float = GRACIA_NODO_S) -> list[Cambio]:
    det, todos = Detector(gracia), []
    for t, clase, dato in cargar_logs(eventos, pipewire):
        rev = det.proxima_revision()
        if rev is not None and rev <= t:
            todos += det.tick(rev)
        todos += det.evento(t, *dato) if clase == "ev" else det.nodos_portal(t, dato)
    rev = det.proxima_revision()
    if rev is not None:
        todos += det.tick(rev)
    return todos


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--jsonl", help="guardar los cambios de estado en este archivo")
    ap.add_argument("--repetir", nargs=2, metavar=("EVENTOS", "PIPEWIRE"), help="logs de registrar.sh")
    a = ap.parse_args()
    salida = open(a.jsonl, "a", encoding="utf-8") if a.jsonl else None
    try:
        if a.repetir:
            hoy = time.mktime(time.localtime()[:3] + (0, 0, 0, 0, 0, -1))
            emitir(repetir(*a.repetir), salida, lambda t: hoy + t)
        else:
            en_vivo(salida)
    except KeyboardInterrupt:
        pass
    finally:
        if salida:
            salida.close()


if __name__ == "__main__":
    main()
