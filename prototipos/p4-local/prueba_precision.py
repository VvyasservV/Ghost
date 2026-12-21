"""Comprobaciones de referencia sin abrir micrófonos ni cargar pesos."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import wave
import medir_dialogos as m
from evaluar_correcciones import aprender, evaluar

def test_referencia():
    previo = m.P4
    try:
        with TemporaryDirectory() as carpeta:
            m.P4=Path(carpeta)
            d=m.P4/"corpus/mixta"
            d.mkdir(parents=True)
            with wave.open(str(d/"mixta.wav"),"wb") as w:
                w.setparams((1,2,16000,0,"NONE",""))
                w.writeframes(bytes(64000))
            f=d/"test.json"
            fila=dict(start=.2,end=1.25,lang="en",text="Hello there.")
            f.write_text(json.dumps([fila]))
            assert len(next(m.reales(f))[3]) == 33600
            for cambio in ({"start":-1},{"end":5},{"lang":""},{"text":""}):
                f.write_text(json.dumps([fila|cambio]))
                try:
                    list(m.reales(f))
                except ValueError:
                    continue
                raise AssertionError("Se aceptó una referencia incorrecta")
    finally:
        m.P4=previo

if __name__=="__main__":
    test_referencia()
    assert m.palabras("¡Hola, QUÉ tal!") == ["hola","qué","tal"]
    assert m.distancia(["b","a"],["a","c"]) == 2
    par=("es",["ola"],["hola"])
    assert not aprender([par],2)
    assert aprender([par,par],2) == {("es","ola"):"hola"}
    assert evaluar([par]*6,2) == (6,0,6)
    print("Pruebas de referencias, palabras y correcciones OK")
