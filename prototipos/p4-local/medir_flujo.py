"""Reproducir en memoria los cortes reales, incluidos VAD, pausas y pista de idioma."""
import argparse
from pathlib import Path
import statistics
import struct
import subprocess
import time
from medir_dialogos import distancia, palabras, reales
from vivo import BLOQUE, Detector, Idiomas, MOTOR, P4, SILERO, Turnos

class Breve(Turnos):
    def espera(self):
        return 28 if self.voz < 40 else 24

class Prolongada(Turnos):
    def espera(self):
        return 46 if self.voz < 40 else 40

def segmentar(pcm, clase=Turnos):
    d = Detector()
    t = clase()
    flujo = pcm + bytes(64000)
    try:
        for i in range(0, len(flujo)-BLOQUE+1, BLOQUE):
            b = flujo[i:i+BLOQUE]
            audio = t.agregar(b, d(b))
            if audio:
                yield (i+BLOQUE)/32000, audio
    finally:
        d.cerrar()

def transcribir(p, turnos):
    idiomas = Idiomas()
    texto = []
    tiempos = []
    for instante, pcm in turnos:
        inicio = time.monotonic()
        p.stdin.write(idiomas.pista(0,instante)+struct.pack("<I",len(pcm))+pcm)
        p.stdin.flush()
        respuesta = p.stdout.readline().decode().rstrip("\n")
        tiempos.append(round((time.monotonic()-inicio)*1000))
        if not respuesta:
            raise RuntimeError("El motor se detuvo")
        if respuesta == "sin_voz":
            continue
        fiable, idioma, _, frase = respuesta.split("\t",3)
        if idiomas.aceptar(0, instante, idioma, fiable == "1", frase):
            texto.extend(palabras(frase))
    return texto, tiempos

def evaluar(motor, modelo, filas, clase=Turnos):
    resultados = []
    with subprocess.Popen([motor, "auto", modelo, SILERO, "--bilingue"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        if p.stdout.readline()!=b"listo\n":
            raise RuntimeError("No inició el motor")
        for _, lang, ref, pcm, _, _ in filas:
            # No hay pista entre cortes independientes. Se evalúa el texto unido
            # para no penalizar que Ghost produzca varios turnos por referencia.
            salida, tiempos = transcribir(p, segmentar(pcm,clase))
            referencia = palabras(ref)
            resultados.append((lang,len(referencia),distancia(referencia,salida),tiempos))
            if len(resultados)%6==0:
                print("Procesados",len(resultados),flush=True)
    for lang in ("es","en","mixto","total"):
        grupo=[x for x in resultados if lang=="total" or x[0]==lang]
        if not grupo:
            continue
        n=sum(x[1] for x in grupo)
        errores=sum(x[2] for x in grupo)
        duraciones=[ms for x in grupo for ms in x[3]]
        print(lang,"palabras",n,"errores",errores,"WER",round(100*errores/n,2),
              "turnos",len(duraciones),"ms/turno",round(statistics.mean(duraciones)) if duraciones else None,
              flush=True)
    return resultados

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--motor", default=MOTOR)
    parser.add_argument("--modelo", default=P4/"modelos/ggml-large-v3-turbo-q5_0.bin")
    parser.add_argument("--referencia",type=Path)
    modos = {"actual":Turnos, "breve":Breve, "prolongada":Prolongada}
    parser.add_argument("--pausa",choices=modos,default="actual")
    args = parser.parse_args()
    evaluar(args.motor,args.modelo,reales(args.referencia),modos[args.pausa])
