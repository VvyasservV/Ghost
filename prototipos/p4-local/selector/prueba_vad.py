"""Comprueba la puerta de voz con señal sintética y cortes originales."""
import subprocess
import sys
import struct
import wave
from pathlib import Path

import numpy as np
from extraer import manifiesto, SILERO, P4_LOCAL


def muestras(raiz):
    rng = np.random.default_rng(732)
    for i in range(25):
        t = np.arange(16000 + 512*i)/16000
        amplitud = 120 + 100*i
        ruido = rng.normal(size=t.shape)
        for tipo, x in [('silencio', t*0), ('tono', np.sin(2*np.pi*(160+i*36)*t)),
                        ('ruido', ruido), ('grave', np.cumsum(ruido)),
                        ('impulsos', ruido*(t % 0.3 < .005))]:
            yield tipo, (amplitud*x/max(1,np.abs(x).max())).astype('<i2').tobytes()
    for _, k, _ in manifiesto():
        with wave.open(str(raiz/'clips'/(k+'.wav'))) as w:
            b = w.readframes(w.getnframes())
        yield "original", b
        yield "atenuado", (np.frombuffer(b,dtype='<i2')//8).astype('<i2').tobytes()


if __name__ == "__main__":
    resultados = {}
    cmd = [P4_LOCAL/'../../target/p4-local/ver_vad', SILERO]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        for tipo, b in muestras(Path(sys.argv[1])):
            p.stdin.write(struct.pack("<i", len(b)//2)+b)
            p.stdin.flush()
            a, b = map(int, p.stdout.readline().split())
            resultados.setdefault(tipo, np.zeros(3, dtype=int))[:] += [1, a, b]
        p.stdin.close()
        if p.wait():
            raise RuntimeError("Falló la medición del detector")
    print("grupo, muestras, activaciones originales y con rescate")
    for tipo, r in resultados.items():
        print(tipo, *r)
