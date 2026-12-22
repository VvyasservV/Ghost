"""Comprueba la anticipación sin PipeWire, GPU ni red."""
import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import vivo


def pausa(n=14, ruido=False):
    t = vivo.Turnos()
    for _ in range(10):
        t.agregar(b"v"*vivo.BLOQUE, 1)
    for _ in range(n):
        t.agregar(bytes(vivo.BLOQUE), 0)
    if ruido:
        t.audio[-1] = b"x"*vivo.BLOQUE
    return t


def cerrar(t):
    while t.audio:
        datos = t.agregar(bytes(vivo.BLOQUE), 0)
    return datos


async def caso(cambio):
    proceso = SimpleNamespace(stdin=Mock(drain=AsyncMock()),
                              stdout=Mock(readline=AsyncMock(side_effect=[b"uno", b"dos"])))
    idiomas = vivo.Idiomas()
    async with asyncio.TaskGroup() as grupo:
        local = vivo.MotorLocal(proceso, grupo, idiomas)
        for t in (pausa(13), pausa(ruido=True)):
            local.anticipar(t)
            assert local.pendiente is None
        t = pausa()
        local.anticipar(t)
        assert local.pendiente
        local.anticipar(t)
        if cambio == "voz":
            t.agregar(b"a"*vivo.BLOQUE, 1)
        if cambio == "ruido":
            t.agregar(b"r"*vivo.BLOQUE, .1)
        datos = cerrar(t)
        if cambio == "idioma":
            idiomas.ultimo["sistema"] = ("en", 99)
        if cambio == "micro":
            assert await local.transcribir("micro", datos, 100) == b"dos"
        r = await local.transcribir("sistema", datos, 100)
        assert r == (b"uno" if cambio in ("igual", "micro") else b"dos")
        assert proceso.stdin.write.call_count == (1 if cambio == "igual" else 2)
        assert local.pendiente is None


async def captura():
    # Antes de cerrar el turno solo se permite inferencia local.
    s = vivo.Sesion()
    s.local = Mock()
    s.anticipar = True
    class Detector:
        def __call__(self, b): return float(b[0] > 0)
        def cerrar(self): pass
    async def leer(canal):
        p = AsyncMock()
        p.stdout.readexactly.side_effect = ([b"a"*vivo.BLOQUE]*10 + [bytes(vivo.BLOQUE)]*14 +
                                            [asyncio.IncompleteReadError(b"", 1)])
        try:
            await s.capturar(canal, p, asyncio.Event())
        except vivo.Fin as e:
            assert str(e) == "fuente"
    with patch.object(vivo, "Detector", Detector), patch.object(vivo, "emitir") as emitir:
        await leer("sistema")
        s.configurar_audio(True)
        await leer("micro")
        s.local.anticipar.assert_not_called()
        await leer("sistema")
        assert s.local.anticipar.called
        emitir.assert_not_called()
        assert not s.consultas.texto and not s.cola.sistema_pendiente()


async def pausa_privacidad():
    leyendo = asyncio.Event()
    async def esperar():
        leyendo.set()
        await asyncio.Future()
    proceso = SimpleNamespace(stdin=Mock(drain=AsyncMock()), stdout=Mock(readline=esperar))
    async def sesion():
        async with asyncio.TaskGroup() as grupo:
            local = vivo.MotorLocal(proceso, grupo, vivo.Idiomas())
            local.anticipar(pausa())
            pendientes.append(local.pendiente[2])
            await asyncio.Future()
    pendientes = []
    tarea = asyncio.create_task(sesion())
    await asyncio.wait_for(leyendo.wait(), 1)
    tarea.cancel()
    await asyncio.gather(tarea, return_exceptions=True)
    assert pendientes[0].cancelled()


async def main():
    for cambio in ("igual", "voz", "ruido", "idioma", "micro"):
        await caso(cambio)
    await captura()
    await pausa_privacidad()
    print("Anticipación, descarte, idiomas y aislamiento de canales OK")


if __name__ == "__main__":
    asyncio.run(main())
