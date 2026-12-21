"""Comprueba que cada detector empieza en el mismo estado. Sin micrófono."""
import sys
import wave
from vivo import BLOQUE, Detector, Turnos

def cortes(pcm):
    d = Detector()
    t = Turnos()
    resultado = []
    try:
        for i in range(0, len(pcm)-BLOQUE+1, BLOQUE):
            b = pcm[i:i+BLOQUE]
            x = t.agregar(b, d(b))
            if x:
                resultado.append((i,len(x)))
    finally:
        d.cerrar()
    return resultado

if __name__ == "__main__":
    with wave.open(sys.argv[1]) as w:
        assert (w.getnchannels(),w.getsampwidth(),w.getframerate()) == (1,2,16000)
        pcm = w.readframes(160000)+bytes(64000)
    referencia = cortes(pcm)
    assert referencia
    for _ in range(9):
        assert cortes(pcm) == referencia
    assert not cortes(bytes(64000))
    print("Diez cortes idénticos y silencio sin turnos")
