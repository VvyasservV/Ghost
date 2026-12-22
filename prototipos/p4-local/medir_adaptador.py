"""Tiempo del proceso hasta el primer parcial. Clave y HTTPS simulados."""
import base64
import io
import json
from pathlib import Path
import statistics
import subprocess
import sys
import time
import wave

SIMULAR = """
import sys
sys.path.insert(0,sys.argv.pop())
import gemini
class Conexion:
    def __init__(self,*args,**kwargs):pass
    def request(self,metodo,ruta,cuerpo,cabeceras):
        assert 'streamGenerateContent' in ruta
        assert 'audio/wav' in cuerpo.decode()
    def getresponse(self):
        r=gemini.io.BytesIO(b'data: {"candidates":[{"content":{"parts":[{"text":"OK"}]},"finishReason":"STOP"}]}\\n\\n')
        r.status=200
        return r
    def close(self):pass
gemini.clave=lambda:'simulada'
gemini.http.client.HTTPSConnection=Conexion
gemini.main()
"""


def medir(qt):
    audio = io.BytesIO()
    with wave.open(audio, "wb") as w:
        w.setparams((1,2,16000,0,"NONE",""))
        w.writeframes(b"\x01\x00"*80000)
    cuerpo = json.dumps({"solicitud":{"pregunta":"¿Qué es una cola?",
        "referencias":[{"fuente":"prueba","texto":"x"*16000}]},
        "automatica":True,"audioAuto":base64.b64encode(audio.getvalue()).decode()}).encode()
    inicio = time.monotonic()
    with subprocess.Popen([sys.executable,"-I","-B","-c",SIMULAR,str(qt)],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        p.stdin.write(cuerpo)
        p.stdin.close()
        primero = p.stdout.readline()
        ms = (time.monotonic()-inicio)*1000
        assert json.loads(primero)["parcial"]=="OK"
        assert json.loads(p.stdout.readline())["via"]=="audio"
        assert p.wait(timeout=3)==0
        return ms


if __name__ == "__main__":
    qt = Path(__file__).resolve().parents[2]/"ui/qt"
    print("Mediana local a primer parcial simulado (ms)",round(statistics.median(
        medir(qt) for _ in range(10))))
