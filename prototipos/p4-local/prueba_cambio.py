"""Prueba la detección de un cambio de idioma con y sin pista coincidente."""
from pathlib import Path
import argparse
import struct
import subprocess as sp
from vivo import MOTOR, P4, SILERO

def frase(voz, texto):
    audio = sp.check_output(["espeak-ng", "-v", voz, "-s", "145" if voz=="es" else "140", "--stdout", texto])
    pcm = sp.check_output(["ffmpeg", "-loglevel", "error", "-i", "pipe:0",
                           "-ar", "16000", "-ac", "1", "-f", "s16le", "-"], input=audio)
    return pcm + bytes(16000)

def probar(motor):
    frases = {
        "es": frase("es", "Cuéntame cómo resolverías el problema de los números pares en una lista"),
        "en": frase("en-us", "Can you explain the difference between an array and a linked list?")
    }
    modelo = P4/"modelos/ggml-large-v3-turbo-q5_0.bin"
    with sp.Popen([motor,"auto",modelo,SILERO,"--bilingue"],stdin=sp.PIPE,stdout=sp.PIPE) as p:
        assert p.stdout.readline() == b"listo\n"
        for pista, esperado in [(b"s","es"),(b"s","en"),(b"e","es"),(b"e","en")]:
            pcm = frases[esperado]
            p.stdin.write(pista + struct.pack("<I",len(pcm)) + pcm)
            p.stdin.flush()
            _, idioma, _, texto = p.stdout.readline().decode().split("\t",3)
            assert idioma == esperado and texto.strip(), (pista, esperado, idioma)
    print("Cambio de idioma en ambos sentidos OK")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--motor", type=Path, default=MOTOR)
    probar(parser.parse_args().motor)
