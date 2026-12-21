"""Evalúa el motor local con los cortes públicos fijados en common-voice-17.txt."""
import argparse
import csv
from pathlib import Path
import subprocess
import tarfile

from medir_dialogos import medir, palabras

BASE = Path(__file__).resolve().parent


def cargar(raiz, lengua, nombres):
    with (raiz / (lengua + ".tsv")).open(encoding="utf8") as f:
        filas = csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
        refs = {x["path"]: x for x in filas if x["path"] in nombres}
    if len(refs) != 24 or len({x["client_id"] for x in refs.values()}) != 24:
        raise ValueError("Se esperaban 24 hablantes distintos por idioma")
    salida = {}
    with tarfile.open(raiz / (lengua + ".big"), mode="r|") as tar:
        for miembro in tar:
            k = Path(miembro.name).name
            if k not in refs or not miembro.isfile():
                continue
            x = refs[k]
            if (int(x["up_votes"]) < 3 or int(x["down_votes"]) or "," in x["accents"]
                    or len(palabras(x["sentence"])) < 6 or any(c.isdigit() for c in x["sentence"])):
                raise ValueError("El registro no cumple los criterios de selección")
            pcm = subprocess.check_output(
                ["ffmpeg", "-loglevel", "error", "-i", "pipe:0", "-f", "s16le",
                 "-ar", "16000", "-ac", "1", "pipe:1"],
                input=tar.extractfile(miembro).read())
            if not 32000 <= len(pcm) <= 320000:
                raise ValueError("Duración fuera de rango")
            salida[k] = ("real", lengua, x["sentence"], pcm, 0, 0)
            if len(salida) == len(refs):
                return salida
    raise ValueError("Faltan audios")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("raiz", type=Path)
    cli.add_argument("--reserva", action="store_true")
    cli.add_argument("--completa", action="store_true")
    args = cli.parse_args()
    nombres = (BASE / "common-voice-17.txt").read_text().splitlines()
    datos = {}
    for lengua in ("es", "en"):
        datos.update(cargar(args.raiz, lengua, set(nombres)))
    seleccion = nombres[24:] if args.reserva else nombres[:24]
    motor = BASE / "../../target/p4-local/motor"
    medir(motor, [datos[k] for k in seleccion], modo="preciso" if args.completa else "auto")
