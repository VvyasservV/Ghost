#!/usr/bin/env python3
"""Guarda una celda de prueba de receptor a partir del informe de recoger.py.

Quita del informe los datos de proceso (resolución y proceso de la app) y añade la
descripción de la celda. Uso:

  python3 -I guardar.py INFORME SALIDA ID APP MODO RESULTADO NOTA \
      --hyprland VERSION --xdph VERSION --sesion TEXTO --evidencia TEXTO --fecha AAAA-MM-DD
"""
import argparse
import json

p = argparse.ArgumentParser()
for nombre in ("informe", "salida", "id", "app", "modo", "resultado", "nota"):
    p.add_argument(nombre)
for nombre in ("--hyprland", "--xdph", "--sesion", "--evidencia", "--fecha"):
    p.add_argument(nombre, required=True)
a = p.parse_args()

with open(a.informe) as f:
    d = json.load(f)
for c in d.get("consumidores", []):
    for k in ("proceso_app", "resolucion"):
        c.pop(k, None)
d["celda"] = {
    "id": a.id, "app": a.app, "modo": a.modo, "hyprland": a.hyprland, "xdph": a.xdph,
    "sesion": a.sesion, "resultado_receptor": a.resultado, "condicion_4_local": "si",
    "evidencia": a.evidencia, "nota": a.nota, "fecha": a.fecha,
}
with open(a.salida, "w") as f:
    json.dump(d, f, ensure_ascii=False, indent=2)
