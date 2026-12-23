"""Selector de dos hipótesis de Whisper. Solo usa métricas, sin audio ni texto."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

BASE = Path(__file__).resolve().parent
CAMPOS = ("logp", "minimo", "fraccion_dudosa", "longitud", "desacuerdo",
          "confianza_idioma", "espanol")


def ajustar(filas):
    # Regresión ridge sobre el ahorro de errores, con prima por conservar el
    # préstamo. Si el par es idéntico no hay decisión que aprender.
    utiles = [f for f in filas if f[7][4] > 0]
    if not utiles:
        raise ValueError("No hay hipótesis distintas para entrenar")
    x = np.asarray([f[7] for f in utiles], dtype=float)
    y = np.array([f[3]-f[4] + 2*(f[6]-f[5]) for f in utiles], dtype=float)
    if x.shape[1] != len(CAMPOS) or not np.isfinite(x).all():
        raise ValueError("Señales inválidas")
    # Limitar la influencia de una única alucinación larga.
    y = y.clip(-4, 4)
    media = x.mean(axis=0)
    escala = np.maximum(x.std(axis=0), 0.05)
    x = (x-media) / escala
    w = np.linalg.solve(x.T @ x + 10*np.eye(x.shape[1]), x.T @ (y-y.mean()))
    pesos = w/escala
    return dict(umbral=0.5, campos=list(CAMPOS), pesos=pesos.tolist(),
                sesgo=float(y.mean()-media @ pesos), pares=len(utiles))


def elegir(modelo, senales):
    if not senales[4] or senales[3] <= -1:
        return 0
    valor = modelo["sesgo"] + sum(w*v for w,v in zip(modelo["pesos"], senales, strict=True))
    return int(valor > modelo["umbral"])


def fuentes(raiz):
    with (raiz/"fragments-short.csv").open(newline="") as f:
        return {r["id"]:(r["participant_id_unique"],r["conv_id"]) for r in csv.DictReader(f)
                if r["original_or_reenacted"] == "OG"}


def sin_solapamiento(filas, clave, origen):
    voz, sesion = origen[clave]
    return [f for f in filas if origen[f[1]][0] != voz and origen[f[1]][1] != sesion]


def evaluar(filas, origen):
    train = [r for r in filas if not r[0].startswith("validacion_")]
    val = [r for r in filas if r[0].startswith("validacion_")]
    if len({f[1] for f in filas}) != len(filas):
        raise ValueError("Corte repetido")
    if not train or not val or any(len(sin_solapamiento(train, r[1], origen)) != len(train)
                                    for r in val):
        raise ValueError("Particiones vacías o con voz o conversación compartida")
    modelo = ajustar(train)
    resultados = {}
    for f in filas:
        grupo, clave, n, ea, eb, ha, hb, x, _ = f
        if grupo.startswith("entrenar_"):
            continue
        # En las colecciones históricas no se usa el modelo que las vio.
        m = modelo if grupo.startswith("validacion_") else ajustar(
            sin_solapamiento(train, clave, origen))
        usar = elegir(m, x)
        r = resultados.setdefault(grupo, np.zeros(9,dtype=int))
        r += [1, n, ea, eb, (ea,eb)[usar], ha, (ha,hb)[usar], min(ea,eb), usar]
    return modelo, {k:v.tolist() for k,v in resultados.items()}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("raiz", type=Path)
    cli.add_argument("metricas", type=Path)
    cli.add_argument("modelo", type=Path)
    args = cli.parse_args()
    filas = [json.loads(r) for r in args.metricas.read_text().splitlines()]
    if len(filas) != 169:
        cli.error("Se requieren los 169 turnos, sin resultados parciales")
    modelo, tabla = evaluar(filas, fuentes(args.raiz))
    with args.modelo.open("x") as destino:
        json.dump(modelo, destino, allow_nan=False, indent=2)
    print("Pares distintos de entrenamiento:", modelo["pares"])
    print("grupo, turnos, palabras, errores A, B, selector, aciertos A, selector, mínimo retrospectivo, cambios")
    for grupo, valores in tabla.items():
        print(grupo, *valores)
