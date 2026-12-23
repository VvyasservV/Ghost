"""Extrae señales de Whisper sin guardar el audio ni el texto de las hipótesis."""
import argparse
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import time
import wave

BASE = Path(__file__).resolve().parent
P4_LOCAL = BASE.parent
sys.path.insert(0, str(P4_LOCAL))
from evaluar_dral import referencias
from evaluar_prestamos import contiene
from medir_dialogos import palabras, distancia, P4, SILERO, Idiomas
from entrenar import fuentes


def manifiesto():
    rutas = [BASE/"particiones.txt", P4_LOCAL/"dral-47.txt"]
    filas = []
    for ruta in rutas:
        for linea in ruta.read_text().splitlines():
            grupo, *ids = linea.split()
            filas.extend((grupo, k, []) for k in ids)
    for linea in (P4_LOCAL/"dral-prestamos.tsv").read_text().splitlines():
        grupo, k, termino = linea.split("\t")
        filas.append((grupo, k, palabras(termino)))
    return filas


def pares(p, pcm):
    # Solo PCM. No se comunican texto, lengua, grupo ni anglicismos al motor.
    p.stdin.write(b"-" + struct.pack("<I", len(pcm)) + pcm)
    p.stdin.flush()
    linea = p.stdout.readline().decode().rstrip("\n")
    if linea == "sin_voz":
        return [], [], [0.0]*7
    if len(linea.split("\t")) != 12:
        raise RuntimeError("Salida incompleta o binario sin GHOST_PARES_WHISPER")
    lengua, confianza, *r = linea.split("\t")

    def reconocer(i):
        texto = r[i+4]
        return palabras(texto) if Idiomas().aceptar(0, 0, lengua, False, texto) else []

    a, b = reconocer(0), reconocer(5)
    senales = [float(r[j+5])-float(r[j]) for j in range(3)]
    senales.extend([(len(b)-len(a))/max(1, len(a)),
                    distancia(a, b)/max(1, len(a), len(b)),
                    float(confianza), int(lengua == "es")])
    return a, b, senales


def extraer(raiz, salida):
    refs = referencias(raiz)
    originales = fuentes(raiz)
    filas = manifiesto()
    if len(filas) != 169 or len({f[1] for f in filas}) != 169:
        raise ValueError("Manifiesto incompleto o con duplicados")
    cmd = [P4_LOCAL/"../../target/p4-local/pares", "auto",
           P4/"modelos/ggml-large-v3-turbo-q5_0.bin", SILERO, "--bilingue"]
    env = os.environ.copy()
    env.pop("GHOST_REINTENTO_BILINGUE", None)
    with salida.open("x") as out, subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=env) as p:
        try:
            if p.stdout.readline() != b"listo\n":
                raise RuntimeError("Falló el inicio de Whisper")
            for grupo, k, termino in filas:
                ref = palabras(refs[k])
                if k not in originales or not ref or (termino and not contiene(ref, termino)):
                    raise ValueError(f"Revisar origen y transcripción de {k}")
                with wave.open(str(raiz/"clips"/(k+".wav"))) as w:
                    if (w.getnchannels(), w.getsampwidth(), w.getframerate()) != (1, 2, 16000):
                        raise ValueError(f"Formato inesperado en {k}")
                    pcm = w.readframes(w.getnframes())
                    if not 8000 <= len(pcm) <= 480000 or len(pcm) != 2*w.getnframes():
                        raise ValueError(f"Duración incorrecta en {k}")
                inicio = time.monotonic()
                a, b, x = pares(p, pcm)
                fila = [grupo, k, len(ref), distancia(ref, a), distancia(ref, b),
                        int(contiene(a, termino)), int(contiene(b, termino)), x,
                        round(time.monotonic()-inicio, 3)]
                print(json.dumps(fila, allow_nan=False), file=out, flush=True)
        finally:
            p.stdin.close()
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
                raise
        if p.returncode:
            raise RuntimeError("Whisper no terminó correctamente")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("raiz", type=Path)
    cli.add_argument("salida", type=Path)
    args = cli.parse_args()
    extraer(args.raiz, args.salida)
