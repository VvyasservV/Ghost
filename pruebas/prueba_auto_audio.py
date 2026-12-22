"""Pruebas en RAM con PCM generado y HTTP simulado. No abren micrófono ni red."""
import asyncio
import base64
import io
import json
from pathlib import Path
import sys
from unittest.mock import AsyncMock, Mock, patch
import wave

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "prototipos/p4-local"))
sys.path.insert(0, str(RAIZ / "ui/qt"))
import vivo
import gemini as g


def pcm(clip):
    with wave.open(io.BytesIO(base64.b64decode(clip)), "rb") as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (16000, 1, 2)
        return w.readframes(w.getnframes())


def limites():
    a = vivo.AudioAuto()
    assert not a.wav(0, 0)
    datos = b"".join(i.to_bytes(2,"little") * 512 for i in range(530))
    for i in range(0,len(datos),1024):
        a.agregar(datos[i:i+1024])
    assert len(a.buf) == 480000 and pcm(a.wav(0, a.fin)) == datos[-480000:]
    assert pcm(a.wav(a.fin-2000, a.fin)) == datos[-2000:]
    assert not a.wav(0, 30000)  # no sustituir la pregunta caducada por audio posterior
    a.borrar()
    assert a.fin == 0 and not any(a.buf)


async def captura():
    s = vivo.Sesion()
    s.configurar_audio(True)
    s.permiso = AsyncMock()
    bloque = lambda x: bytes([x]) * 1024
    class Detector:
        def __call__(self, b): return float(b[0] != 0)
        def cerrar(self): pass
    async def inyectar(canal, valor):
        p = AsyncMock()
        p.stdout.readexactly.side_effect = ([bloque(0)]*14 + [bloque(valor)]*10 +
                                            [bloque(0)]*48 + [asyncio.IncompleteReadError(b"", 1)])
        with patch.object(vivo, "Detector", Detector):
            try:
                await s.capturar(canal, p, asyncio.Event())
            except vivo.Fin as e:
                assert str(e)=="fuente"
        return s.cola.get_nowait()[3]
    assert await inyectar("micro", 42) is None and not s.audio.fin
    tramo = await inyectar("sistema", 7)
    s.anotar("sistema", "es", "¿Qué es un", tramo)
    final = await inyectar("sistema", 8)
    s.anotar("sistema", "es", "hash map?", final)
    s.ultima_voz=0
    with patch.object(vivo, "emitir") as evento:
        await s.despachar()
        await s.despachar()
        assert evento.call_count == 1
        r = evento.call_args.kwargs
        assert r["texto"] == "¿Qué es un hash map?"
        assert pcm(r["wav"]) == (bloque(0)*vivo.PREVIO + bloque(7)*10 + bloque(0)*62 +
                                 bloque(8)*10 + bloque(0)*48)
    anterior = s.audio
    s.configurar_audio(False)
    assert s.audio is None and not any(anterior.buf)
    s.configurar_audio(True)
    with patch.object(vivo, "emitir") as evento:
        s.anotar("sistema","en","What is a queue?",tramo)
        await s.despachar()
        assert "wav" not in evento.call_args.kwargs
    s.nube=True
    s.configurar_audio(True)
    assert s.audio is None


def red():
    a=vivo.AudioAuto()
    a.agregar(b"\x01\x00"*240000)
    clip=a.wav(0,a.fin)
    datos={"automatica":True,"audioAuto":clip,"solicitud":{
        "pregunta":"¿Qué es una cola?", "instrucciones":"Sé breve.",
        "referencias":[{"texto":"a"*20000,"fuente":"ejemplo"}]}}
    def respuesta(codigo, texto="ok"):
        body={"candidates":[{"finishReason":"STOP","content":{"parts":[{"text":texto}]}}]}
        return Mock(status=codigo,read=Mock(return_value=json.dumps(body).encode()))
    with patch.object(g,"clave",return_value="ficticia"), patch.object(g.http.client,"HTTPSConnection") as c:
        con=c.return_value
        def cuerpos():
            return [json.loads(call.args[2])["contents"][0]["parts"] for call in con.request.call_args_list]
        con.getresponse.return_value=respuesta(200)
        assert len(json.dumps(datos))>500000 and g.responder(dict(datos))["via"]=="audio"
        partes,=cuerpos()
        assert len(json.loads(partes[0]["text"])["documentos_del_usuario"][0]["texto"])==16000
        assert "referencia_secundaria" in json.loads(partes[1]["text"])
        assert partes[2]["inlineData"]=={"mimeType":"audio/wav","data":clip}
        for valor in ("", "no-es-wav"*50, base64.b64encode(bytes(200)).decode()):
            con.reset_mock()
            assert g.responder(dict(datos,audioAuto=valor))["via"]=="texto"
            assert len(cuerpos())==1 and "inlineData" not in cuerpos()[0][-1]
        con.reset_mock()
        assert "via" not in g.responder(dict(datos,automatica=False))
        assert all("inlineData" not in parte for parte in cuerpos()[0])
        for error in [respuesta(400), respuesta(415), respuesta(503), TimeoutError(),
                      respuesta(200,"AUDIO_INSUFICIENTE")]:
            con.reset_mock()
            con.getresponse.side_effect=[error,respuesta(200)]
            assert g.responder(dict(datos))["via"]=="texto"
            con_audio,sin_audio=cuerpos()
            assert "inlineData" in con_audio[-1] and "pregunta" in json.loads(sin_audio[-1]["text"])
        for codigo in (401,403,429):
            con.reset_mock()
            con.getresponse.side_effect=[respuesta(codigo)]
            try: g.responder(dict(datos))
            except g.Fallo: pass
            else: raise AssertionError(codigo)
            assert len(cuerpos())==1


if __name__=="__main__":
    limites()
    with patch.object(vivo,"emitir"):
        asyncio.run(captura())
    red()
    print("Auto híbrido: anillo, pre-roll, separación, caducidad, audio, límites y retorno a texto OK")
