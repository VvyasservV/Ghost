"""Cobertura del inicio de un archivo, sin inferencia, dispositivos ni red."""
import argparse
import base64
import io
from pathlib import Path
import wave

from vivo import AudioAuto, BLOQUE, Detector, Turnos

SILENCIO = 32 * BLOQUE


def detectar(ruta):
    with wave.open(str(ruta)) as archivo:
        if (archivo.getframerate(), archivo.getnchannels(), archivo.getsampwidth()) != (16000, 1, 2):
            raise ValueError(f"Formato incorrecto en {ruta}")
        pcm = bytes(SILENCIO) + archivo.readframes(archivo.getnframes()) + bytes(52 * BLOQUE)
    detector = Detector()
    turnos = Turnos()
    anillo = AudioAuto()
    try:
        for i in range(0, len(pcm) - BLOQUE + 1, BLOQUE):
            bloque = pcm[i:i+BLOQUE]
            p = detector(bloque)
            if not turnos.audio and p >= .5:
                inicio = i
            turno = turnos.agregar(bloque, p)
            anillo.agregar(bloque)
            if turno:
                desde = inicio - turnos.previos * BLOQUE
                ultima = anillo.fin - turnos.cola_silenciosa * BLOQUE
                datos = base64.b64decode(anillo.wav(desde, ultima), validate=True)
                with wave.open(io.BytesIO(datos)) as clip:
                    audio = clip.readframes(clip.getnframes())
                if audio != turno or audio != pcm[desde:anillo.fin]:
                    raise AssertionError(f"Desalineación en {ruta}")
                return (inicio - SILENCIO) // 32, desde <= SILENCIO
    finally:
        detector.cerrar()
        anillo.borrar()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directorios", nargs="+", type=Path)
    for raiz in cli.parse_args().directorios:
        valores = [detectar(f) for f in sorted(raiz.glob("*.wav"))]
        if not valores:
            cli.error(f"Sin cortes WAV en {raiz}")
        turnos = [v for v in valores if v is not None]
        print(raiz.name, len(valores), "archivos,", len(turnos), "turnos con WAV verificado")
        for ms in (192, 300, 384):
            print(ms, "ms", sum(t <= ms for t, _ in turnos))
        print("Adaptativo", sum(completo for _, completo in turnos))
