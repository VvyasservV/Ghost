"""Sin dispositivos ni red. Comprueba la procedencia del PCM y del disparo."""
import asyncio
import base64
import io
from unittest.mock import AsyncMock, patch
import wave
import vivo


def fuentes():
    fuentes = [
        {"name":"out.monitor", "properties":{"device.class":"monitor"}},
        {"name":"in", "properties":{"media.class":"Audio/Source"}},
        {"name":"otro.monitor", "properties":{"device.class":"monitor"}},
    ]
    assert vivo.elegir_fuentes(vivo.FUENTES, "out", "in", fuentes) == {
        "sistema":"out.monitor", "micro":"in"}
    assert vivo.elegir_fuentes(["micro"], "", "in", fuentes) == {"micro":"in"}
    for salida, entrada in [("out","out.monitor"), ("out","otro.monitor"),
                            ("ausente","in"), ("out","ausente")]:
        try:
            vivo.elegir_fuentes(vivo.FUENTES, salida, entrada, fuentes)
        except vivo.Fin as e:
            assert str(e)=="fuente"
        else:
            raise AssertionError("Se aceptó una ruta ambigua")


def bloque(n):
    return bytes([n])*vivo.BLOQUE


async def inyectar(s, canal, marca):
    class Detector:
        def __call__(self,b):
            return {0:0.,1:.4}.get(b[0],.9)
        def cerrar(self):
            pass
    p = AsyncMock()
    p.stdout.readexactly.side_effect = ([bloque(0)]*24+[bloque(1)]+
        [bloque(0)]*25+[bloque(marca)]*10+[bloque(0)]*46+
        [asyncio.IncompleteReadError(b"", vivo.BLOQUE)])
    with patch.object(vivo,"Detector",Detector):
        try:
            await s.capturar(canal,p,asyncio.Event())
        except vivo.Fin as e:
            assert str(e)=="fuente"


async def prueba():
    fuentes()
    t=vivo.Turnos()
    for _ in range(80):
        assert t.agregar(bloque(1),.4) is None and not t.audio
    t.agregar(bloque(2),.8)
    assert t.previos==40
    s=vivo.Sesion()
    s.permiso=AsyncMock()
    s.configurar_audio(True)
    await inyectar(s,"sistema",2)
    _,sistema,_,rango=await s.cola.get()
    assert sistema==bloque(0)*12+bloque(1)+bloque(0)*25+bloque(2)*10+bloque(0)*46
    await inyectar(s,"micro",3)
    s.ultima_voz=0
    with patch.object(vivo,"emitir") as emitir:
        s.anotar("sistema","es","¿Qué hace un thread?",rango)
        await s.despachar()
        assert emitir.call_args.args==("consulta",)
        with wave.open(io.BytesIO(base64.b64decode(emitir.call_args.kwargs["wav"]))) as w:
            assert w.readframes(w.getnframes())==sistema
        _,micro,_,rango=await s.cola.get()
        assert rango is None and bloque(3) in micro and bloque(2) not in micro
        for i in range(4):
            s.cola.put_nowait(("sistema",i))
        s.cola.put_nowait(("micro",5))
        assert [s.cola.get_nowait()[1] for i in range(4)]==list(range(4))
        for origen in ("sistema","micro","sistema","sistema","sistema"):
            s.cola.put_nowait((origen,))
        assert all(s.cola.get_nowait()[0]=="sistema" for _ in range(4))
    print("Rutas, margen adaptativo, audio de Auto y cola independiente OK")


if __name__=="__main__":
    asyncio.run(prueba())
