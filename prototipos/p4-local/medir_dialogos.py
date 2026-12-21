"""Compara motores en memoria. Imprime métricas agregadas sin audio ni texto."""
import json, re, subprocess as sp, wave, sys, time, struct, statistics, unicodedata, math
from pathlib import Path
from vivo import P4, SILERO, Idiomas

def palabras(s):
    return re.findall(r"[^\W_]+",unicodedata.normalize("NFC",s.casefold()))

def distancia(a,b):
    v=list(range(len(b)+1))
    for i,x in enumerate(a,1):
        t=[i]
        for j,y in enumerate(b,1):
            t.append(min(t[-1]+1,v[j]+1,v[j-1]+(x!=y)))
        v=t
    return v[-1]

def sinteticos():
    dialogos=[
      ("es-419","¿Qué onda? ¿Me echas la mano con este problema?", "Claro, ahorita lo revisamos y te paso el dato."),
      ("es","Venga, vamos al grano. ¿Cómo va el proyecto?", "Va bien, pero me he quedado en blanco."),
      ("en-us","Can you walk me through your last project?", "Sure, let me give you a quick heads up."),
      ("en-gb","Could you give me a hand with the test?", "No worries, I will sort it out straight away."),
      ("en-gb-scotland","How would you handle a tricky question?", "I would take a step back and think it through."),
      ("en-029","What happens if the list is empty?", "In that case I would return zero."),
      ("es-419","Pues la neta, me late esa idea.", "Sí, vale la pena probarlo de una vez."),
      ("es","¿Puedes explicar la diferencia entre una pila y una cola?", "En una pila sale primero el último elemento."),
      ("en-us","What do you do when the server goes down?", "I check the logs and roll back the last change."),
      ("en-gb","Do you reckon this will work?", "It depends on the size of the input."),
      ("es-419","¿Qué tal si hacemos una prueba de escritorio?", "Me parece bien, nada más dame un segundo."),
      ("es","¿Qué quieres decir con eso?", "Que tenemos que empezar de cero.")
    ]
    for i,(voz,a,b) in enumerate(dialogos):
        for j,texto in enumerate((a,b)):
            wav=sp.check_output(["espeak-ng","-v",voz+("+f3" if j else "+m2"),"-s",str(145+10*(i%4)),"--stdout",texto])
            pcm=sp.check_output(["ffmpeg","-loglevel","error","-i","pipe:0","-ar","16000","-f","s16le","-"],input=wav)
            yield "sintetico",voz[:2],texto,pcm+bytes(16000),j,i*12+j*5

def reales(referencia=None):
    d=P4/"corpus/mixta"
    archivo = referencia or d/"referencia-ciega-01.json"
    filas = sorted(json.loads(archivo.read_text()), key=lambda r:r["start"])
    if not filas or any(x["lang"] not in ("es","en","mixto","silencio") or
                        (x["lang"] != "silencio" and not palabras(x["text"])) for x in filas):
        raise ValueError("Faltan textos o idiomas en la referencia")
    with wave.open(str(d/"mixta.wav")) as w:
        assert (w.getframerate(),w.getnchannels(),w.getsampwidth())==(16000,1,2)
        for r in filas:
            a,b=(round(r[k]*16000) for k in ("start","end"))
            if not 0 <= a < b <= w.getnframes() or not 4000 <= b-a <= 240000:
                raise ValueError("Intervalo fuera del audio o de los límites del motor")
            if r["lang"] == "silencio":
                continue
            w.setpos(a)
            yield "real",r["lang"],r["text"],w.readframes(b-a),0,r["end"]

def mexicano(indice=1):
    import csv
    # Un fragmento por hablante. Solo evaluación, sin ajustar el modelo con el test.
    from collections import Counter
    usados=Counter()
    with (P4/"p4a/seleccion.tsv").open() as f:
        for r in csv.DictReader(f,delimiter="\t"):
            persona=r["speaker_id"]
            if not 2 <= float(r["duration"]) <= 10: continue
            usados[persona]+=1
            if usados[persona]!=indice: continue
            archivo=P4/"p4a/audio/test"/r["gender"]/persona/(r["audio_id"]+".flac")
            pcm=sp.check_output(["ffmpeg","-loglevel","error","-i",str(archivo),"-ac","1","-ar","16000","-f","s16le","-"])
            yield "mexicano","es",r["normalized_text"],pcm,persona,0

def medir(motor,datos,modelo=None, *, modo="auto"):
    p=sp.Popen([motor,modo,modelo or P4/"modelos/ggml-large-v3-turbo-q5_0.bin",SILERO,"--bilingue"],stdin=sp.PIPE,stdout=sp.PIPE)
    assert p.stdout.readline()==b"listo\n"
    filas=[]
    try:
        for grupo in ("sintetico","real","mexicano"):
            idiomas=Idiomas()
            for tipo,lang,ref,pcm,canal,instante in datos:
                if tipo!=grupo: continue
                # La referencia real no separa interlocutores. No mezclar su contexto.
                pista=idiomas.pista(canal,instante) if tipo=="sintetico" else b"-"
                inicio=time.monotonic()
                p.stdin.write(pista+struct.pack("<I",len(pcm))+pcm)
                p.stdin.flush()
                linea=p.stdout.readline().decode().rstrip("\n")
                ms=round((time.monotonic()-inicio)*1000)
                assert linea
                idioma=texto=""
                if linea!="sin_voz":
                    f,idioma,_,texto=linea.split("\t",3)
                    if not idiomas.aceptar(canal,instante,idioma,f=="1",texto): texto=""
                a=palabras(ref)
                filas.append((tipo,lang,len(a),distancia(a,palabras(texto)),int(lang==idioma),ms))
            grupo_filas=[r for r in filas if r[0]==grupo]
            if grupo_filas:
                print(grupo,"errores por fragmento", [r[3] for r in grupo_filas],flush=True)
            for l in ("es","en","mixto","total"):
                bloque=[r for r in filas if r[0]==grupo and (l=="total" or r[1]==l)]
                if not bloque: continue
                t=sorted(r[-1] for r in bloque)
                print(Path(motor).name,grupo,l,len(t),"WER",round(100*sum(r[3] for r in bloque)/sum(r[2] for r in bloque),2),"idioma",sum(r[4] for r in bloque),"/",sum(r[1]!="mixto" for r in bloque),"ms",round(statistics.mean(t)),"p95",t[math.ceil(.95*len(t))-1],flush=True)
    finally:
        p.stdin.close()
        p.wait(timeout=10)

if __name__=="__main__":
    import argparse
    args=argparse.ArgumentParser()
    args.add_argument("motores",nargs="+")
    args.add_argument("--modelo",type=Path,help="Modelo local de whisper.cpp que se va a medir")
    args.add_argument("--real",action="store_true")
    args.add_argument("--referencia",type=Path,help="Referencia corregida para la misma grabación")
    args.add_argument("--mexicano",action="store_true")
    args.add_argument("--indice", type=int, default=1, choices=range(1,11),help="Corte por hablante en CIEMPIESS")
    args.add_argument("--sin-sinteticos",action="store_true")
    opts=args.parse_args()
    datos=[] if opts.sin_sinteticos else list(sinteticos())
    if opts.real or opts.referencia: datos+=list(reales(opts.referencia))
    if opts.mexicano: datos+=list(mexicano(opts.indice))
    if not datos: args.error("Selecciona al menos una muestra")
    for ruta in opts.motores: medir(ruta,datos,opts.modelo)
