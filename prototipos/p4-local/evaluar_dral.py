"""Control local de Ghost sobre grabaciones originales DRAL, sin acceso a red."""
import argparse
import csv
from pathlib import Path
import wave

from medir_dialogos import medir, palabras

BASE = Path(__file__).resolve().parent


def referencias(raiz):
    resultado = {}
    for idioma in ("ES", "EN"):
        malas = (raiz / (idioma + ".bad")).read_text().splitlines()
        excluir = {s.split(".")[0] for s in malas}
        for linea in (raiz / (idioma + ".txt")).read_text().splitlines():
            if linea.count("|") != 2:
                continue
            archivo, _, texto = linea.strip().split("|")
            clave = archivo.removesuffix(".wav")
            if clave not in excluir and texto:
                resultado[clave] = texto
    return resultado


def muestra(raiz):
    refs = referencias(raiz)
    with (raiz / "fragments-short.csv").open(newline="") as f:
        originales = {x["id"] for x in csv.DictReader(f)
                      if x["original_or_reenacted"] == "OG"}
    vistos = set()
    for linea in (BASE / "dral-47.txt").read_text().splitlines():
        grupo, *claves = linea.split()
        for clave in claves:
            if clave in vistos or clave not in originales or clave not in refs:
                raise ValueError(f"Revisar origen o referencia de {clave}")
            vistos.add(clave)
            with wave.open(str(raiz / "clips" / (clave + ".wav"))) as w:
                if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (16000, 1, 2):
                    raise ValueError(f"Formato inesperado en {clave}")
                pcm = w.readframes(w.getnframes())
            yield "real", grupo, refs[clave], pcm, 0, 0


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("raiz", type=Path)
    cli.add_argument("--modo", choices=("auto", "preciso"), default="auto")
    cli.add_argument("--verificar", action="store_true")
    args = cli.parse_args()
    datos = list(muestra(args.raiz))
    for idioma, esperado in (("es", (16, 177)), ("en", (16, 167)), ("mixto", (15, 198))):
        textos = [palabras(r[2]) for r in datos if r[1] == idioma]
        if (len(textos), sum(map(len, textos))) != esperado:
            raise ValueError(f"Cambió la muestra de {idioma}")
    print("47 cortes originales y 542 palabras de referencia")
    if not args.verificar:
        medir(BASE / "../../target/p4-local/motor", datos, modo=args.modo)
