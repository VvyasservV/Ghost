"""Calibra el reintento, sin modificar Whisper ni guardar texto de la reunión."""
import json
import re
from medir_dialogos import P4, distancia, palabras

def pares(d):
    def leer(n):
        return [json.loads(l) for l in (d/n).read_text().splitlines()]
    rapidos = leer("ciega-01.jsonl")
    lentos = {x["start"]:x for x in leer("ciega-completo.jsonl")}
    referencias = json.loads((d/"referencia-ciega-01.json").read_text())
    probs = re.findall(r"auto-detected language: (\S+) \(p = ([.0-9]+)",(d/"ciega-01.log").read_text())[2:]
    if len(probs) != len(rapidos):
        raise ValueError("Registro de confianza desalineado")
    datos = {}
    for (idioma,prob),x in zip(probs,rapidos):
        if x["lang"] != idioma:
            raise ValueError("Idioma desalineado")
        if x["modo"] == 0:
            datos[x["start"]] = (float(prob),x)
    for r in sorted(referencias,key=lambda r:r["start"]):
        prob,x = datos[r["start"]]
        y = lentos[r["start"]]
        ref = palabras(r["text"])
        def medir(h):
            return (distancia(ref,palabras(h["text"])), int(r["lang"] not in ("mixto", h["lang"])))
        yield prob if x["lang"] in ("es","en") else -1,medir(x),medir(y),len(ref)

def evaluar(datos,umbrales):
    errores = idioma = veces = n = 0
    for (p,a,b,tam),u in zip(datos,umbrales,strict=True):
        e,i = b if p < u else a
        errores += e
        idioma += i
        veces += p < u
        n += tam
    return errores,idioma,veces,round(100*errores/n,2)

def entrenar(datos):
    # En caso de empate en errores e idioma, elegir el menor coste.
    return min((i/100 for i in range(50,96,5)),
               key=lambda u:evaluar(datos,[u]*len(datos))[:3])

if __name__=="__main__":
    filas=list(pares(P4/"corpus/mixta"))
    if len(filas)<12: raise ValueError("Muestra insuficiente")
    n=len(filas)
    elegidos=[]
    for i in range(6):
        a,b=i*n//6,(i+1)*n//6
        elegidos.extend([entrenar(filas[:a]+filas[b:])]*(b-a))
    print("Umbrales por bloque", [elegidos[i*n//6] for i in range(6)])
    print("Errores de palabras, de idioma, reintentos y WER")
    print("Actual",evaluar(filas,[.80]*n))
    print("Validación por bloques",evaluar(filas,elegidos))
    u=entrenar(filas)
    print("Ajuste en toda la muestra",u,evaluar(filas,[u]*n))
