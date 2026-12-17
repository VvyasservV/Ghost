#!/usr/bin/env python3
"""P2b: mide cuánta voz del altavoz llega al flujo "yo", con y sin cancelación de eco.

Genera una frase en español con espeak-ng, la reproduce por el sink por defecto
y graba la fuente indicada (micrófono directo o salida del cancelador de eco).
Compara la energía durante la reproducción con la del silencio previo:
lo que sube por encima del ruido de fondo es eco.

Prototipo desechable: no es código de Ghost.
Uso: python3 p2b_eco_voz.py <carpeta_salida> <fuente> [volumen_reproduccion]
Con volumen 0 no reproduce nada y graba el mismo tiempo (referencia de P2c).
"""
import json
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np

FRASE = ("Buenos días a todos. Hoy vamos a revisar el presupuesto del trimestre "
         "y después quiero saber qué opinas sobre la propuesta del cliente.")
RATE = 16000
SILENCIO_INICIAL = 1.5


def db(x: np.ndarray) -> float:
    return round(20 * np.log10(np.sqrt(np.mean(x ** 2)) + 1e-12), 1)


def leer(ruta: Path) -> np.ndarray:
    with wave.open(str(ruta), "rb") as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float64) / 32768


def main() -> None:
    salida, fuente = Path(sys.argv[1]), sys.argv[2]
    volumen = sys.argv[3] if len(sys.argv) > 3 else "0.5"
    salida.mkdir(parents=True, exist_ok=True)
    voz = salida / "voz.wav"
    subprocess.run(["espeak-ng", "-v", "es-419", "-s", "150", "-w", str(voz), FRASE], check=True)
    with wave.open(str(voz)) as w:
        dur_voz = w.getnframes() / w.getframerate()

    sink = subprocess.check_output(["pactl", "get-default-sink"], text=True).strip()
    rec = lambda dest, extra: subprocess.Popen(
        ["pw-record", "--rate", str(RATE), "--channels", "1", "--format", "s16", *extra, str(dest)],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    p_yo = rec(salida / "yo.wav", ["--target", fuente])
    p_ellos = rec(salida / "ellos.wav", ["--target", sink, "-P", "stream.capture.sink=true"])
    time.sleep(SILENCIO_INICIAL)
    if float(volumen) > 0:
        subprocess.run(["pw-play", "--volume", volumen, str(voz)], check=True)
    else:  # P2c: toma de referencia, graba el mismo tiempo sin reproducir nada
        time.sleep(dur_voz)
    time.sleep(0.5)
    for p in (p_yo, p_ellos):
        p.terminate()
        p.wait(timeout=5)

    yo, ellos = leer(salida / "yo.wav"), leer(salida / "ellos.wav")
    a = int(0.2 * RATE)
    b = int((SILENCIO_INICIAL - 0.2) * RATE)
    c = int((SILENCIO_INICIAL + 0.3) * RATE)
    d = int((SILENCIO_INICIAL + dur_voz - 0.2) * RATE)
    print(json.dumps({
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "fuente": fuente,
        "volumen_reproduccion": volumen,
        "duracion_voz_s": round(dur_voz, 2),
        "ellos_durante_voz_dbfs": db(ellos[c:d]),
        "yo_silencio_dbfs": db(yo[a:b]),
        "yo_durante_voz_dbfs": db(yo[c:d]),
        "eco_sobre_ruido_db": round(db(yo[c:d]) - db(yo[a:b]), 1),
    }, ensure_ascii=False))


if __name__ == "__main__":
    main()
