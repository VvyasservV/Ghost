"""Pruebas del evaluador sin GPU, sin red y sin grabaciones privadas."""
from io import BytesIO
from types import SimpleNamespace
import struct
from evaluar_prestamos import contiene, reconocer
from medir_dialogos import palabras


def comprobar():
    assert contiene(palabras("usamos la LAPTOP."), ["laptop"])
    assert contiene(palabras("Yo trabajo full-time"), ["full", "time"])
    assert not contiene(["laboratorio"], ["lab"])
    assert not contiene(["full", "or", "part", "time"], ["full", "time"])
    assert not contiene(["program", "masters"], ["masters", "program"])
    assert not contiene(["sí"], [])
    for linea, esperado in [(b"sin_voz\n", []), (b"0\tes\t1\tMmm\n", []),
                            (b"1\tes\t0\tEn el lab\n", ["en", "el", "lab"])]:
        p = SimpleNamespace(stdin=BytesIO(), stdout=BytesIO(linea))
        pcm = bytes(16000)
        assert reconocer(p, pcm) == esperado
        # Sólo recibe el audio y la señal de ausencia de pista de idioma.
        assert p.stdin.getvalue() == b"-" + struct.pack("<I", len(pcm)) + pcm
    try:
        reconocer(SimpleNamespace(stdin=BytesIO(), stdout=BytesIO()), bytes(16000))
    except RuntimeError:
        pass
    else:
        raise AssertionError("Una salida truncada se contó como silencio")


if __name__ == "__main__":
    comprobar()
    print("Préstamos, silencio, protocolo y salida incompleta OK")
