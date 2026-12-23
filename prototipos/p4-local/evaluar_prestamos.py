"""Evalúa localmente préstamos del inglés en español sin dar pistas al motor."""
import argparse
import csv
from pathlib import Path
import struct
import subprocess
import time
import wave

from evaluar_dral import referencias
from medir_dialogos import Idiomas, P4, SILERO, distancia, palabras

BASE = Path(__file__).resolve().parent
MANIFIESTO = BASE / "dral-prestamos.tsv"


def contiene(tokens, objetivo):
    """Coincidencia de palabras contiguas. 'lab' no coincide con 'laboratorio'."""
    n = len(objetivo)
    return bool(n) and any(tokens[i:i+n] == objetivo for i in range(len(tokens)-n+1))


def cargar(raiz):
    refs = referencias(raiz)
    with (raiz / "fragments-short.csv").open(newline="") as archivo:
        originales = {f["id"] for f in csv.DictReader(archivo)
                      if f["original_or_reenacted"] == "OG" and f["lang_code"] == "ES"}
    conversaciones = {}
    vistos = set()
    for fila in MANIFIESTO.read_text().splitlines():
        grupo, clave, prestamo = fila.split("\t")
        conversacion = clave.rsplit("_", 1)[0]
        if conversaciones.setdefault(conversacion, grupo) != grupo:
            raise ValueError("Una conversación aparece en ambos grupos")
        if clave not in originales or clave in vistos or clave not in refs:
            raise ValueError(f"Corte repetido, excluido o sin referencia original: {clave}")
        vistos.add(clave)
        ref, objetivo = palabras(refs[clave]), palabras(prestamo)
        if not contiene(ref, objetivo):
            raise ValueError(f"Revisar referencia de {clave}")
        with wave.open(str(raiz / "clips" / (clave + ".wav"))) as w:
            if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (16000, 1, 2):
                raise ValueError(f"Formato inesperado: {clave}")
            pcm = w.readframes(w.getnframes())
            if len(pcm) != 2*w.getnframes() or not 8000 <= len(pcm) <= 480000:
                raise ValueError(f"Audio truncado o duración incompatible: {clave}")
        yield grupo, ref, objetivo, pcm


def reconocer(proceso, pcm):
    proceso.stdin.write(b"-" + struct.pack("<I", len(pcm)) + pcm)
    proceso.stdin.flush()
    linea = proceso.stdout.readline().decode().rstrip("\n")
    if linea == "sin_voz":
        return []
    if not linea:
        raise RuntimeError("El motor se detuvo antes de completar la prueba")
    fiable, idioma, _, texto = linea.split("\t", 3)
    return palabras(texto) if Idiomas().aceptar(0, 0, idioma, fiable == "1", texto) else []


def medir(motor, datos, modo):
    cmd = [motor, modo, P4 / "modelos/ggml-large-v3-turbo-q5_0.bin", SILERO, "--bilingue"]
    resultados = []
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        try:
            if p.stdout.readline() != b"listo\n":
                raise RuntimeError("El motor no está listo")
            for grupo, ref, objetivo, pcm in datos:
                inicio = time.monotonic()
                tokens = reconocer(p, pcm)
                ms = 1000 * (time.monotonic()-inicio)
                resultados.append((grupo, len(ref), distancia(ref, tokens),
                                   contiene(tokens, objetivo), ms))
        finally:
            p.stdin.close()
            try:
                p.wait(timeout=10)
            except subprocess.TimeoutExpired:
                p.kill()
                raise
    if p.returncode:
        raise RuntimeError(f"El motor terminó con código {p.returncode}")
    for grupo in ("desarrollo", "reserva", "total"):
        filas = [r for r in resultados if grupo == "total" or r[0] == grupo]
        _, n, errores, aciertos, ms = zip(*filas)
        print(f"{grupo}: WER {sum(errores)}/{sum(n)} ({100*sum(errores)/sum(n):.2f} %), "
              f"expresiones {sum(aciertos)}/{len(filas)}, media {sum(ms)/len(ms):.0f} ms")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("raiz", type=Path)
    cli.add_argument("--motor", type=Path, default=BASE / "../../target/p4-local/motor")
    cli.add_argument("--modo", choices=["auto", "preciso"], default="auto")
    cli.add_argument("--verificar", action="store_true")
    args = cli.parse_args()
    datos = list(cargar(args.raiz))
    for grupo, esperado in (("desarrollo", (26, 253)), ("reserva", (9, 119))):
        filas = [f for f in datos if f[0] == grupo]
        if (len(filas), sum(len(f[1]) for f in filas)) != esperado:
            raise ValueError("La muestra no coincide con la publicada")
    print("35 expresiones en 372 palabras verificadas")
    if not args.verificar:
        medir(args.motor.resolve(), datos, args.modo)
