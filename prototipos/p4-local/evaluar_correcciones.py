"""Ensayo de sustituciones frecuentes con validación por bloques y sin persistencia."""
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from medir_dialogos import palabras, distancia, P4
import json

def aprender(filas, minimo):
    pares = defaultdict(Counter)
    for idioma, hipotesis, objetivo in filas:
        vistos = set()
        for _, i, j, k, l in SequenceMatcher(None, hipotesis, objetivo, autojunk=False).get_opcodes():
            if j-i != l-k:
                continue
            for origen, destino in zip(hipotesis[i:j], objetivo[k:l]):
                vistos.add((origen, destino))
        for origen, destino in vistos:
            pares[idioma, origen][destino] += 1
    reglas = {}
    for clave, candidatos in pares.items():
        ganador, n = candidatos.most_common(1)[0]
        if ganador != clave[1] and n >= minimo and n/sum(candidatos.values()) >= .9:
            reglas[clave] = ganador
    return reglas

def evaluar(filas, minimo):
    n = len(filas)
    base = corregido = cambios = 0
    for bloque in range(6):
        a,b = bloque*n//6, (bloque+1)*n//6
        reglas = aprender(filas[:a] + filas[b:], minimo)
        for idioma, hipotesis, referencia in filas[a:b]:
            salida = [reglas.get((idioma,p),p) for p in hipotesis]
            cambios += sum(p!=q for p,q in zip(hipotesis,salida))
            base += distancia(referencia, hipotesis)
            corregido += distancia(referencia, salida)
    return base, corregido, cambios

if __name__ == "__main__":
    carpeta = P4/"corpus/mixta"
    referencias = json.loads((carpeta/"referencia-ciega-01.json").read_text())
    hipotesis = [json.loads(x) for x in (carpeta/"ciega-completo.jsonl").read_text().splitlines()]
    por_inicio = {h["start"]:h for h in hipotesis}
    assert len(hipotesis)==len(referencias)==len(por_inicio)
    filas = []
    for r in sorted(referencias, key=lambda x:x["start"]):
        h=por_inicio[r["start"]]
        filas.append((h["lang"], palabras(h["text"]), palabras(r["text"])))
    for minimo in (1,2,3):
        print("Mínimo", minimo, "errores originales, finales y sustituciones", evaluar(filas,minimo))
