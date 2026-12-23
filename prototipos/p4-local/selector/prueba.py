"""Pruebas sin GPU ni red."""
from io import BytesIO
import struct
from types import SimpleNamespace

from entrenar import ajustar, elegir, evaluar, sin_solapamiento
from extraer import manifiesto, pares


def prueba():
    m = manifiesto()
    assert len(m) == len({k for _,k,_ in m}) == 169
    assert sum(bool(t) for _,_,t in m) == 35
    p = SimpleNamespace(stdin=BytesIO(), stdout=BytesIO(
        b"es\t0.7\t-0.6\t0.2\t0.3\t3\tEs un lado\t-0.1\t0.9\t0\t3\tEs un lab\n"))
    pcm = bytes(32000)
    a,b,x = pares(p, pcm)
    assert p.stdin.getvalue() == b"-"+struct.pack("<I",len(pcm))+pcm
    assert a[-1]=="lado" and b[-1]=="lab" and x[4] == 1/3
    origen = {"a":("1","A"),"b":("1","B"),"c":("2","A"),"d":("3","D")}
    def fila(k, grupo="entrenar_ES"):
        return [grupo,k,3,1,0,0,1,x,1]
    entrenamiento = [fila(k) for k in "abc"]
    assert not sin_solapamiento(entrenamiento, "a", origen)
    valida = fila("d","validacion_ES")
    modelo,tabla = evaluar(entrenamiento+[valida],origen)
    assert tabla["validacion_ES"][4]==0
    assert elegir(modelo,x)==1 and elegir(modelo,[0.]*7)==0
    margen = dict(modelo, pesos=[0.]*7, sesgo=0.5)
    assert elegir(margen, x)==0 and elegir(dict(margen, sesgo=0.51), x)==1
    valida[3:7]=[0,3,1,0]
    assert evaluar(entrenamiento+[valida],origen)[0] == modelo
    for caso in ([fila("a"),fila("b","validacion_ES")],
                 [fila("a"),fila("c","validacion_ES")],
                 [fila("a"),fila("a"),valida]):
        try:
            evaluar(caso,origen)
        except ValueError:
            continue
        raise AssertionError("Se aceptó una partición contaminada")
    print("Protocolo, señales, aislamiento de voces y conversaciones, y etiquetas de control OK")


if __name__ == "__main__":
    prueba()
