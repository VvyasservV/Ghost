#!/usr/bin/env python3
"""P2a: valida la captura de audio del sistema y del micrófono con pw-record.

Reproduce un tono de prueba corto por el sink por defecto y, al mismo tiempo,
graba dos flujos ya convertidos por PipeWire al formato que piden los
proveedores (PCM s16, 16 kHz, mono):

  - "ellos": monitor del sink por defecto (stream.capture.sink=true)
  - "yo":    fuente por defecto (micrófono)

Luego mide nivel, frecuencia dominante y retardo de cada flujo. El tono que
aparezca en el micrófono es fuga del altavoz (eco), dato que necesitamos para
decidir sobre la cancelación de eco.

Prototipo desechable: no es código de Ghost.
Uso: python3 p2_captura.py <carpeta_salida> [amplitud] [fuente_yo]
"""
import json
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np

RATE_TONO = 48000
RATE_CAPTURA = 16000
FREC_TONO = 1000.0
DUR_TONO = 2.0
DUR_CAPTURA = 4.0
ESPERA_ANTES_TONO = 1.0


def generar_tono(ruta: Path, amplitud: float) -> None:
    t = np.arange(int(RATE_TONO * DUR_TONO)) / RATE_TONO
    senal = amplitud * np.sin(2 * np.pi * FREC_TONO * t)
    rampa = int(0.02 * RATE_TONO)  # 20 ms de rampa para evitar chasquidos
    env = np.ones_like(senal)
    env[:rampa] = np.linspace(0, 1, rampa)
    env[-rampa:] = np.linspace(1, 0, rampa)
    datos = (senal * env * 32767).astype("<i2")
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE_TONO)
        w.writeframes(datos.tobytes())


def grabar(destino: Path, extra: list[str]) -> subprocess.Popen:
    cmd = ["pw-record", "--rate", str(RATE_CAPTURA), "--channels", "1",
           "--format", "s16", *extra, str(destino)]
    return subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


def analizar(ruta: Path) -> dict:
    with wave.open(str(ruta), "rb") as w:
        meta = {"rate": w.getframerate(), "canales": w.getnchannels(),
                "bytes_muestra": w.getsampwidth()}
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float64) / 32768
    meta["duracion_s"] = round(len(x) / meta["rate"], 3)
    if len(x) == 0:
        return meta
    meta["rms_dbfs"] = round(20 * np.log10(np.sqrt(np.mean(x**2)) + 1e-12), 1)
    meta["pico_dbfs"] = round(20 * np.log10(np.max(np.abs(x)) + 1e-12), 1)
    # nivel del tono (banda 950-1050 Hz) frente al resto del espectro
    espectro = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    frec = np.fft.rfftfreq(len(x), 1 / meta["rate"])
    banda = (frec > 950) & (frec < 1050)
    meta["frec_dominante_hz"] = round(float(frec[np.argmax(espectro)]), 1)
    meta["tono_sobre_resto_db"] = round(
        20 * np.log10(espectro[banda].max() / (np.median(espectro[~banda]) + 1e-12)), 1)
    # instante en que aparece el tono (ventanas de 10 ms con energía > 50 % del máximo)
    v = int(0.01 * meta["rate"])
    energia = np.array([np.mean(x[i:i + v] ** 2) for i in range(0, len(x) - v, v)])
    if energia.max() > 0:
        meta["inicio_tono_s"] = round(float(np.argmax(energia > 0.5 * energia.max()) * 0.01), 2)
    return meta


def main() -> None:
    salida = Path(sys.argv[1])
    amplitud = float(sys.argv[2]) if len(sys.argv) > 2 else 0.05
    salida.mkdir(parents=True, exist_ok=True)
    tono = salida / "tono_1khz.wav"
    generar_tono(tono, amplitud)

    sink = subprocess.check_output(["pactl", "get-default-sink"], text=True).strip()
    # Tercer argumento opcional: fuente del flujo "yo" (P2b usa la salida del cancelador de eco).
    fuente = sys.argv[3] if len(sys.argv) > 3 else \
        subprocess.check_output(["pactl", "get-default-source"], text=True).strip()

    t0 = time.monotonic()
    p_ellos = grabar(salida / "ellos_monitor.wav", ["--target", sink, "-P", "stream.capture.sink=true"])
    p_yo = grabar(salida / "yo_microfono.wav", ["--target", fuente])
    time.sleep(ESPERA_ANTES_TONO)
    t_tono = time.monotonic() - t0
    subprocess.run(["pw-play", str(tono)], check=True)
    time.sleep(max(0.0, DUR_CAPTURA - (time.monotonic() - t0)))
    for p in (p_ellos, p_yo):
        p.terminate()
        p.wait(timeout=5)

    informe = {
        "fecha": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "sink": sink,
        "fuente": fuente,
        "amplitud_tono": amplitud,
        "tono_lanzado_en_s": round(t_tono, 2),
        "ellos_monitor": analizar(salida / "ellos_monitor.wav"),
        "yo_microfono": analizar(salida / "yo_microfono.wav"),
    }
    print(json.dumps(informe, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
