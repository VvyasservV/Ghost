"""Una API por ejecución, con selección explícita de la muestra. No registra audio ni texto."""
import argparse
import base64
import http.client
import io
import json
import os
import re
import secrets
import statistics
import subprocess
import time
import sys
from pathlib import Path
import wave
from medir_dialogos import reales, sinteticos, palabras, distancia

SERVICIOS = {
    "deepgram": ("api.deepgram.com", "/v1/listen?model=nova-3&language=multi&mip_opt_out=true"),
    "groq": ("api.groq.com","/openai/v1/audio/transcriptions"),
    "groq-turbo": ("api.groq.com","/openai/v1/audio/transcriptions"),
    "cloudflare": ("api.cloudflare.com","/client/v4/accounts/{cuenta}/ai/run/@cf/openai/whisper-large-v3-turbo"),
    "openai": ("api.openai.com","/v1/audio/transcriptions"),
    "deepseek": ("api.deepseek.com","/v1/tools/asr"),
}
MODELOS={"groq":"whisper-large-v3","groq-turbo":"whisper-large-v3-turbo","openai":"gpt-transcribe"}

def secreto(proveedor):
    variable = "CLOUDFLARE_ACCOUNT_ID" if proveedor == "cloudflare-id" else proveedor.upper() + "_API_KEY"
    valor = os.environ.get(variable)
    if not valor:
        r=subprocess.run(["/usr/bin/secret-tool","lookup","servicio","ghost","proveedor",proveedor],
                         capture_output=True,timeout=8,stdin=subprocess.DEVNULL)
        valor=r.stdout.decode().strip() if r.returncode==0 else ""
    if not valor or not re.fullmatch(r"[!-~]+",valor):
        raise SystemExit("Falta credencial para "+proveedor)
    return valor

def wav(pcm):
    buf=io.BytesIO()
    with wave.open(buf,"wb") as w:
        w.setparams((1,2,16000,0,"NONE",""))
        w.writeframes(pcm)
    return buf.getvalue()

def peticion(servicio,pcm,cuenta=""):
    host,path=SERVICIOS[servicio]
    audio=wav(pcm)
    if servicio=="deepgram":
        return host,path,"audio/wav",audio
    if servicio=="cloudflare":
        if not re.fullmatch("[0-9a-fA-F]{32}",cuenta):
            raise SystemExit("ID de cuenta Cloudflare inválido")
        return host,path.format(cuenta=cuenta),"application/json",json.dumps({"audio":base64.b64encode(audio).decode()}).encode()
    limite=secrets.token_hex(16)
    cuerpo=b""
    if servicio in MODELOS:
        cuerpo+=f'--{limite}\r\nContent-Disposition: form-data; name="model"\r\n\r\n{MODELOS[servicio]}\r\n'.encode()
    cuerpo+=f'--{limite}\r\nContent-Disposition: form-data; name="file"; filename="audio.wav"\r\nContent-Type: audio/wav\r\n\r\n'.encode()
    return host,path,"multipart/form-data; boundary="+limite,cuerpo+audio+f"\r\n--{limite}--\r\n".encode()

class ErrorHTTP(Exception):
    pass


def consultar(servicio,clave,cuenta,pcm):
    host,path,tipo,body=peticion(servicio,pcm,cuenta)
    uri=http.client.HTTPSConnection(host,timeout=25)
    try:
        uri.request("POST",path,body,{"Authorization":("Token " if servicio=="deepgram" else "Bearer ")+clave,"Content-Type":tipo})
        r=uri.getresponse()
        if r.status!=200:
            raise ErrorHTTP(f"Detenido por HTTP {r.status}")
        data=json.loads(r.read(1000000))
    finally:
        uri.close()
    if servicio=="deepgram":
        return data["results"]["channels"][0]["alternatives"][0]["transcript"]
    return (data["result"] if servicio=="cloudflare" else data)["text"]

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("proveedor",choices=list(SERVICIOS)+["gemini","gemini35"])
    cli.add_argument("--enviar-36-autorizados",action="store_true")
    args=cli.parse_args()
    nombre=args.proveedor
    if nombre in ("gemini","gemini35"):
        sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"ui/qt"))
        import gemini
        if nombre=="gemini35": gemini.MODELO="gemini-3.5-flash-lite"
        gemini.clave()
    else:
        clave=secreto(nombre.split("-")[0])
    cuenta=secreto("cloudflare-id") if nombre=="cloudflare" else ""
    datos=list(reales() if args.enviar_36_autorizados else sinteticos())
    if args.enviar_36_autorizados and len(datos)!=36:
        raise SystemExit("Referencia inesperada")
    filas=[]
    fallos=0
    for i,(_,lang,ref,audio,_,_) in enumerate(datos):
        inicio=time.monotonic()
        try:
            if nombre in ("gemini","gemini35"):
                salida=gemini.transcribir(audio)["texto"]
            else:
                salida=consultar(nombre,clave,cuenta,audio)
            if not isinstance(salida,str):
                raise ValueError("Respuesta sin texto")
        except ErrorHTTP as e:
            print(str(e), flush=True)
            break
        except Exception as e:
            fallos+=1
            print("Fallo",i,type(e).__name__,flush=True)
            if nombre in ("gemini","gemini35") and isinstance(e,gemini.Fallo):
                print(str(e),flush=True)
                if any(x in str(e).lower() for x in ("cuota","límite","limitando","clave","autorización")):break
            if fallos>=4:break
        else:
            a=palabras(ref)
            desc=distancia(a,palabras(salida))
            filas.append((lang,len(a),desc,time.monotonic()-inicio))
            print("Medida",i,lang,len(a),desc,round(filas[-1][-1],2),flush=True)
        if i+1<len(datos):
            intervalo=6.2 if nombre.startswith("groq") else 5 if nombre in ("gemini","gemini35") else 0
            time.sleep(max(0,intervalo-time.monotonic()+inicio))
    print("Cobertura",len(filas),"/",len(datos),flush=True)
    if len(filas) != len(datos):
        raise SystemExit("Cobertura parcial. Se omite el WER para evitar comparaciones sesgadas.")
    for idioma in ("es","en","mixto","total"):
        rs=[r for r in filas if r[0]==idioma or idioma=="total"]
        if rs:
            n=sum(r[1] for r in rs)
            e=sum(r[2] for r in rs)
            print(nombre,idioma,len(rs),"palabras",n,"errores",e,"WER",round(100*e/n,2),"ms",round(1000*statistics.mean(r[3] for r in rs)))
if __name__=="__main__":
    main()
