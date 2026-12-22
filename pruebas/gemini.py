"""Pruebas sin Internet, sin llavero y sin capturar audio ni imagen de la sesión."""
import asyncio
import base64
import importlib.util
import io
import json
import os
from pathlib import Path
from unittest.mock import patch, Mock, AsyncMock
import wave

raiz = Path(__file__).resolve().parents[1]

def cargar(nombre, ruta):
    spec=importlib.util.spec_from_file_location(nombre,raiz/ruta)
    modulo=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo

g=cargar("cliente","ui/qt/gemini.py")
v=cargar("voz","prototipos/p4-local/vivo.py")
def respuesta(texto):
    return Mock(status=200,read=Mock(return_value=json.dumps({"candidates":[{"finishReason":"STOP",
        "content":{"parts":[{"thought":True,"text":"omitir"},{"text":texto}]}}]}).encode()))

def validar():
    con=Mock()
    with patch.object(g.http.client,"HTTPSConnection",return_value=con) as https, \
         patch.object(g,"clave",return_value="clave-ficticia"),patch.object(g.subprocess,"run") as ejecutar:
        con.getresponse.return_value=respuesta("Seis")
        datos={"solicitud":{"pregunta":"Suma los pares","instrucciones":"Explica la solución"}}
        assert g.responder(datos)=={"texto":"Seis"}
        ejecutar.assert_not_called()
        datos["solicitud"]["referencias"]=[{"fuente":"CV.pdf","pagina":0,"texto":"x"*50000},
                                           {"fuente":"Notas","pagina":0,"texto":"y"*50000}]
        g.responder(datos)
        partes=json.loads(con.request.call_args.args[2])["contents"][0]["parts"]
        docs=json.loads(partes[0]["text"])["documentos_del_usuario"]
        assert [d["fuente"] for d in docs]==["CV.pdf","Notas"] and sum(len(d["texto"]) for d in docs)==60000
        final=json.loads(partes[1]["text"])
        assert final["pregunta"]=="Suma los pares" and final["plantilla_del_usuario"]=="Explica la solución"
        del datos["solicitud"]["referencias"]
        metodo,ruta,contenido,cabeceras=con.request.call_args.args
        assert metodo=="POST" and "clave-ficticia" not in ruta+contenido.decode()
        assert cabeceras["x-goog-api-key"]=="clave-ficticia"
        assert https.call_args.args[0]=="generativelanguage.googleapis.com"
        datos.update(imagen=True,monitor="eDP-1")
        ejecutar.return_value=Mock(returncode=0,stdout=b"\x89PNGsimulado")
        assert g.responder(datos)["texto"]=="Seis"
        assert ejecutar.call_args.args[0]==["/usr/bin/grim","-o","eDP-1","-"]
        partes=json.loads(con.request.call_args.args[2])["contents"][0]["parts"]
        assert partes[1]["inlineData"]["mimeType"]=="image/png"
        # Modo Técnico: instrucción por fases; las acciones llevan la solución anterior.
        tec={"solicitud":{"pregunta":"Invierte una lista ligada","instrucciones":""},"modo":"tecnico",
             "accion":"fix","anterior":"### Fase 1 · Base\n[ESCRIBE]","imagen":True,"monitor":"eDP-1"}
        assert g.responder(tec)["texto"]=="Seis"
        cuerpo=json.loads(con.request.call_args.args[2])
        sistema=json.dumps(cuerpo.get("systemInstruction") or cuerpo.get("system_instruction"),ensure_ascii=False)
        assert "### Fase N" in sistema and "[BORRA / CAMBIA]" in sistema and "Corrección" in sistema
        partes=cuerpo["contents"][0]["parts"]
        assert json.loads(partes[0]["text"])["solucion_anterior"].startswith("### Fase 1")
        assert partes[-1]["inlineData"]["mimeType"]=="image/png"
        sin_accion=dict(tec,accion="otra",imagen=False)
        g.responder(sin_accion)
        cuerpo=json.loads(con.request.call_args.args[2])
        assert "solucion_anterior" not in json.dumps(cuerpo["contents"],ensure_ascii=False)
        assert "Corrección" not in json.dumps(cuerpo.get("systemInstruction") or cuerpo.get("system_instruction"),ensure_ascii=False)
        con.getresponse.return_value=respuesta(json.dumps({"texto":"Hello","idioma":"en"}))
        assert g.transcribir(bytes(32000))["idioma"]=="en"
        datos=json.loads(con.request.call_args.args[2])
        audio=base64.b64decode(datos["contents"][0]["parts"][0]["inlineData"]["data"])
        with wave.open(io.BytesIO(audio)) as w:
            assert w.getframerate()==16000 and w.getnframes()==16000 and w.getnchannels()==1
        con.getresponse.side_effect=[Mock(status=503),respuesta(json.dumps({"texto":"Sí","idioma":"es"}))]
        assert g.transcribir(bytes(32000))["texto"]=="Sí"
        con.getresponse.side_effect=None
        antes=con.request.call_count
        con.getresponse.return_value=Mock(status=429)
        try:
            g.transcribir(bytes(32000))
            raise AssertionError("Se ignoró la cuota")
        except g.Fallo as e:
            assert "Cuota" in str(e) and con.request.call_count==antes+1

        con.getresponse.side_effect=[TimeoutError(),respuesta("Recuperada")]
        assert g.generar("clave-ficticia","prueba",[])=="Recuperada"
        con.getresponse.side_effect=[Mock(status=503),respuesta("Texto")]
        assert g.generar("clave-ficticia","prueba",[])=="Texto"
        for detalle, esperado in [({"retryDelay":"5s"},"6 s"),({"violations":[{"quotaId":"RequestsPerDay"}]},"diario")]:
            r=Mock(status=429,read=Mock(return_value=json.dumps({"error":{"details":[detalle]}}).encode()))
            assert esperado in g.aviso_cuota(r)

def llavero():
    with patch.dict(os.environ,{"GEMINI_API_KEY":"e"*20,"GOOGLE_API_KEY":"o"*20}), \
         patch.object(g.subprocess,"run") as ejecutar:
        ejecutar.return_value=Mock(returncode=0,stdout=b"l"*20+b"\n")
        assert g.clave()=="l"*20
        ejecutar.return_value=Mock(returncode=1,stdout=b"")
        try:
            g.clave()
            raise AssertionError("Se usó una clave del entorno")
        except g.Fallo as e:
            assert str(e)==g.SIN_CLAVE

async def privacidad():
    sesion=v.Sesion()
    sesion.permiso=AsyncMock(side_effect=v.Fin("pausa"))
    sesion.iniciar=AsyncMock()
    try:
        await sesion.gemini(bytes(32000))
        raise AssertionError("Faltó la pausa")
    except v.Fin:
        sesion.iniciar.assert_not_called()
    assert not sesion.nube

if __name__=="__main__":
    validar()
    llavero()
    asyncio.run(privacidad())
    print("Texto, imagen, Técnico, WAV, cuota, llavero y pausa OK")
