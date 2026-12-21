"""Prueba local de Parakeet. Solo devuelve estadísticas, sin texto ni audio."""
import argparse
from pathlib import Path
from statistics import mean
from time import perf_counter
import numpy as np
import sherpa_onnx as so
from medir_dialogos import reales, mexicano, distancia, palabras, sinteticos
from medir_flujo import segmentar
from vivo import solo_relleno

def medir(motor, nombre, filas, flujo=False):
    datos=[]
    for _,lang,ref,pcm,_,_ in filas:
        pred=[]
        ms=[]
        for _,b in (segmentar(pcm) if flujo else [(0,pcm)]):
            inicio=perf_counter()
            s=motor.create_stream()
            s.accept_waveform(16000,np.frombuffer(b,dtype='<i2').astype(np.float32)/32768)
            motor.decode_stream(s)
            texto=s.result.text
            ms.append((perf_counter()-inicio)*1000)
            if not solo_relleno(texto):
                pred.extend(palabras(texto))
        a=palabras(ref)
        datos.append((lang,len(a),distancia(a,pred),ms))
    for idioma in ('es','en','mixto','total'):
        grupo=[x for x in datos if x[0]==idioma or idioma=='total']
        if not grupo: continue
        n=sum(x[1] for x in grupo)
        e=sum(x[2] for x in grupo)
        tiempos=[v for x in grupo for v in x[-1]]
        print(nombre,idioma,'palabras',n,'errores',e,'WER',round(100*e/n,2),'turnos',len(tiempos),'ms',round(mean(tiempos)) if tiempos else None,'p95',round(np.percentile(tiempos,95)) if tiempos else None,flush=True)

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('modelo',type=Path)
    parser.add_argument('--hilos',type=int,default=4)
    parser.add_argument("--haz",action="store_true",help="Usar modified_beam_search")
    args=parser.parse_args()
    m=args.modelo
    motor=so.OfflineRecognizer.from_transducer(encoder=str(m/'encoder.int8.onnx'),decoder=str(m/'decoder.int8.onnx'),joiner=str(m/'joiner.int8.onnx'),tokens=str(m/'tokens.txt'),num_threads=args.hilos,model_type='nemo_transducer',feature_dim=128,decoding_method="modified_beam_search" if args.haz else "greedy_search")
    medir(motor,'fijo',reales())
    medir(motor,'flujo',reales(),True)
    medir(motor,'ciempiess',mexicano())
    medir(motor,'reserva',mexicano(2))
    medir(motor,'sintetico',sinteticos())
