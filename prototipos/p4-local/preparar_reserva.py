"""Selecciona intervalos sin incluir audio, transcripciones sugeridas ni idioma en la página."""
import json
from pathlib import Path
import random
import re
from vivo import P4

def preparar(carpeta):
    usados=[]
    for f in ["referencia-ciega-01.json","referencia-muestra-01.json"]:
        usados.extend(json.loads((carpeta/f).read_text()))
    disponibles=[json.loads(linea) for linea in (carpeta/"idiomas-331.jsonl").read_text().splitlines()]
    rng=random.Random(617)
    rng.shuffle(disponibles)
    salida=[]
    for lang in ("es","en"):
        n=0
        for r in disponibles:
            a,b=r["start"],r["end"]
            if r["lang"]!=lang or not r["voz"] or not 3<=b-a<=10:
                continue
            if any(a<x["end"] and x["start"]<b for x in usados+salida):
                continue
            salida.append(dict(start=a,end=b,text="",lang="",flag=""))
            n+=1
            if n==20:
                break
        if n<20:
            raise ValueError("No hay suficientes tramos sin solapamiento")
    rng.shuffle(salida)
    s=(carpeta/"ciega.html").read_text()
    if 'src="mixta.wav"' not in s or "default-src 'none'" not in s:
        raise ValueError("Falta la plantilla local")
    s,n=re.subn(r"let rows=.*?,dirty=false,end=null","let rows="+json.dumps(salida)+",dirty=false,end=null",s)
    if n!=1:
        raise ValueError("Plantilla incompatible")
    s=s.replace("36 fragmentos","40 fragmentos").replace("referencia-mixta-ciega.json","referencia-reserva-02.json").replace("Escucha independiente","Ghost · Reserva 02")
    return s,salida

if __name__ == "__main__":
    carpeta=P4/"corpus/mixta"
    html,filas=preparar(carpeta)
    with (carpeta/"reserva-02.html").open("x") as f:
        f.write(html)
    print(len(filas),"fragmentos,",round(sum(x['end']-x['start'] for x in filas)),"segundos")
