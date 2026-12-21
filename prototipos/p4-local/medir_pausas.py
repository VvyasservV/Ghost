"""Evalúa cortes dentro de un tramo de referencia, sin guardar sus muestras."""
from medir_dialogos import reales, mexicano
from vivo import Detector, BLOQUE, Turnos
from collections import Counter

def medir(filas):
    calculos=Counter()
    for tipo,lang,_,pcm,_,_ in filas:
        d=Detector()
        try:
            flujo=pcm+bytes(64000)
            probs=[d(flujo[i:i+BLOQUE]) for i in range(0,len(flujo)-BLOQUE+1,BLOQUE)]
        finally:
            d.cerrar()
        for espera in [16,20,24,28,32,36,40]:
            t=Turnos()
            t.espera=lambda: espera
            n=sum(t.agregar(b"x",p) is not None for p in probs)
            calculos[tipo,espera,"tramos"]+=1
            calculos[tipo,espera,"sin_turno"]+=int(n==0)
            calculos[tipo,espera,"divididos"]+=int(n>1)
    for tipo,espera in sorted(set(k[:2] for k in calculos)):
        print(tipo,espera*32,{k:v for (grupo,e,k),v in calculos.items() if (grupo,e)==(tipo,espera)})

if __name__=="__main__":
    medir(reales())
    medir(mexicano())
