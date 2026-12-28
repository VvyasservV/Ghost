"""Comprueba la anticipación sin PipeWire, GPU ni red. El ruido de fondo es distinto en cada bloque."""
import asyncio
import random
import struct
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import vivo

azar = random.Random(7)


def ruido():
    """Ruido leve, como el de una llamada: nunca es silencio digital ni se repite."""
    return struct.pack("<512h", *(azar.randint(-40, 40) or 1 for _ in range(512)))


def silencio():
    return bytes(vivo.BLOQUE)


def pausa(fondo, n=vivo.ANTICIPO, voz=10):
    t = vivo.Turnos()
    for _ in range(voz):
        t.agregar(b"v"*vivo.BLOQUE, 1)
    for _ in range(n):
        t.agregar(fondo(), 0)
    return t


def cerrar(t, fondo):
    while t.audio:
        datos = t.agregar(fondo(), 0)
    return datos


async def caso(cambio, fondo):
    proceso = SimpleNamespace(stdin=Mock(drain=AsyncMock()),
                              stdout=Mock(readline=AsyncMock(side_effect=[b"uno", b"dos"])))
    idiomas = vivo.Idiomas()
    async with asyncio.TaskGroup() as grupo:
        local = vivo.MotorLocal(proceso, grupo, idiomas)
        for t in (pausa(fondo, 13), pausa(fondo, 15), pausa(fondo, voz=5)):
            local.anticipar(t)
            assert local.pendiente is None
        t = pausa(fondo)
        local.anticipar(t)
        assert local.pendiente
        local.anticipar(t)
        await asyncio.sleep(0)
        entrada = proceso.stdin.write.call_args.args[0][5:]
        voz, cola = entrada[:len(t.audio)*vivo.BLOQUE], entrada[len(t.audio)*vivo.BLOQUE:]
        assert voz == b"".join(t.audio) and len(cola) == (t.espera() - vivo.ANTICIPO)*vivo.BLOQUE
        # La cola suena como la pausa: ruido con ruido, ceros con ceros, y nada de la voz.
        muestras = struct.unpack(f"<{len(cola)//2}h", cola)
        assert max(map(abs, muestras)) <= 40 and any(muestras) == (fondo is ruido)
        assert all(any(cola[i:i+vivo.BLOQUE]) for i in range(0, len(cola), vivo.BLOQUE)) == (fondo is ruido)
        assert muestras[0] == struct.unpack("<h", voz[-2:])[0]
        if cambio == "voz":
            t.agregar(b"a"*vivo.BLOQUE, 1)
        if cambio == "débil":
            t.agregar(b"r"*vivo.BLOQUE, .4)
        datos = cerrar(t, fondo)
        local.cerrar(datos)
        if cambio == "idioma":
            idiomas.ultimo["sistema"] = ("en", 99)
        if cambio == "micro":
            assert await local.transcribir("micro", datos, 100) == b"dos"
        r = await local.transcribir("sistema", datos, 100)
        assert r == (b"uno" if cambio in ("igual", "micro") else b"dos"), (cambio, fondo.__name__)
        assert proceso.stdin.write.call_count == (1 if cambio == "igual" else 2)
        assert local.pendiente is None and local.confirmado is None


async def dos_pausas(termino):
    """Con una pausa a media frase, el resultado de la primera nunca vale para el turno entero."""
    respuesta = asyncio.Event()
    recibidos = []
    async def leer():
        n = len(recibidos)
        if n == 1:
            await respuesta.wait()
        return b"%d" % n
    proceso = SimpleNamespace(stdin=Mock(write=recibidos.append, drain=AsyncMock()), stdout=Mock(readline=leer))
    async with asyncio.TaskGroup() as grupo:
        local = vivo.MotorLocal(proceso, grupo, vivo.Idiomas())
        t = pausa(ruido)
        local.anticipar(t)
        await asyncio.sleep(0)
        if termino:  # la primera transcripción acabó antes de la segunda pausa
            respuesta.set()
            for _ in range(5):
                await asyncio.sleep(0)
        for _ in range(12):
            t.agregar(b"w"*vivo.BLOQUE, 1)
        for _ in range(vivo.ANTICIPO):
            t.agregar(ruido(), 0)
        local.anticipar(t)
        datos = cerrar(t, ruido)
        local.cerrar(datos)
        respuesta.set()
        assert await local.transcribir("sistema", datos, 100) == b"2"
        assert len(recibidos) == 2 and recibidos[1].count(b"w"*vivo.BLOQUE) == 12


async def al_azar():
    """En cientos de turnos con pausas, indicios débiles y un motor lento, la transcripción que se
    publica siempre salió de un audio con toda la voz del turno."""
    anticipados = turnos = 0
    for _ in range(400):
        demora = azar.choice((0, 3, 30, 80))
        entrada = []
        async def leer():
            pcm = entrada[-1]
            for _ in range(demora):
                await asyncio.sleep(0)
            return pcm
        proceso = SimpleNamespace(stdin=Mock(write=lambda d: entrada.append(d[5:]), drain=AsyncMock()),
                                  stdout=Mock(readline=leer))
        async with asyncio.TaskGroup() as grupo:
            local = vivo.MotorLocal(proceso, grupo, vivo.Idiomas())
            t, sonoros, n = vivo.Turnos(), [], 0
            while n < 3000:
                p = azar.choices((1, .4, 0), azar.choice(((9, 1, 1), (0, 1, 30), (0, 0, 1), (0, 0, 1))))[0]
                for _ in range(azar.randint(1, 20)):
                    n += 1
                    b = azar.randbytes(8) * 128
                    if not t.audio:
                        sonoros = []
                    datos = t.agregar(b, p)
                    if p >= .35:
                        sonoros.append(b)
                    local.anticipar(t) if t.audio else None
                    await asyncio.sleep(0)
                    if datos:
                        n = 3000
                        break
                if n >= 3000:
                    break
            if not datos:
                continue
            local.cerrar(datos)
            antes = len(entrada)
            r = await local.transcribir("sistema", datos, 100)
            turnos += 1
            anticipados += len(entrada) == antes
            assert len(r) == len(datos)
            for b in sonoros[1:]:  # el primero puede ser un indicio previo al turno
                assert b not in datos or b in r, "se publicó un texto sin parte de la voz"
    assert turnos > 300 and anticipados > 100, (turnos, anticipados)


async def captura():
    # Antes de cerrar el turno solo se permite inferencia local.
    s = vivo.Sesion()
    s.local = Mock()
    s.anticipar = True
    class Detector:
        def __call__(self, b): return float(b[0] == 97)
        def cerrar(self): pass
    async def leer(canal, cierre=False):
        p = AsyncMock()
        p.stdout.readexactly.side_effect = ([b"a"*vivo.BLOQUE]*10 + [b"\x01"*vivo.BLOQUE]*(46 if cierre else 14) +
                                            [asyncio.IncompleteReadError(b"", 1)])
        try:
            await s.capturar(canal, p, asyncio.Event())
        except vivo.Fin as e:
            assert str(e) == "fuente"
    with patch.object(vivo, "Detector", Detector), patch.object(vivo, "emitir") as emitir:
        await leer("sistema")
        s.configurar_audio(True)
        await leer("micro", cierre=True)
        s.local.anticipar.assert_not_called()
        s.local.cerrar.assert_not_called()
        s.cola.get_nowait()
        await leer("sistema")
        assert s.local.anticipar.called
        emitir.assert_not_called()
        assert not s.consultas.texto and not s.cola.sistema_pendiente()
        await leer("sistema", cierre=True)
        turno = s.cola.get_nowait()[1]
        assert s.local.cerrar.call_args.args[0] is turno


async def pausa_privacidad():
    leyendo = asyncio.Event()
    async def esperar():
        leyendo.set()
        await asyncio.Future()
    proceso = SimpleNamespace(stdin=Mock(drain=AsyncMock()), stdout=Mock(readline=esperar))
    async def sesion():
        async with asyncio.TaskGroup() as grupo:
            local = vivo.MotorLocal(proceso, grupo, vivo.Idiomas())
            local.anticipar(pausa(ruido))
            pendientes.append(local.pendiente[-1])
            await asyncio.Future()
    pendientes = []
    tarea = asyncio.create_task(sesion())
    await asyncio.wait_for(leyendo.wait(), 1)
    tarea.cancel()
    await asyncio.gather(tarea, return_exceptions=True)
    assert pendientes[0].cancelled()


async def digital(cambio):
    """El intento de 256 ms nunca sustituye audio distinto al de 448 ms."""
    entradas = []
    liberar = asyncio.Event()

    async def leer():
        await liberar.wait()
        return entradas[-1]

    proceso = SimpleNamespace(stdin=Mock(write=lambda d: entradas.append(d[5:]), drain=AsyncMock()),
                              stdout=Mock(readline=leer))
    async with asyncio.TaskGroup() as grupo:
        local = vivo.MotorLocal(proceso, grupo, vivo.Idiomas())
        local.anticipar(pausa(ruido, vivo.SILENCIO_DIGITAL))
        assert local.pendiente is None
        t = pausa(silencio, vivo.SILENCIO_DIGITAL)
        local.anticipar(t)
        await asyncio.sleep(0)
        assert len(entradas) == 1
        if cambio == "voz":
            t.agregar(b"v" * vivo.BLOQUE, 1)
        if cambio == "débil":
            t.agregar(ruido(), .4)
        while t.silencio < vivo.ANTICIPO:
            t.agregar(ruido() if cambio == "ruido" else silencio(), 0)
        esperado = b"".join(t.audio) + vivo.continuar(t.audio, t.espera()-t.silencio)
        if cambio != "micro ocupado":
            local.anticipar(t)
        else:
            # El motor ocupado no pudo comprobar los bloques del 9 al 14.
            t.audio[-1] = ruido()
        datos = cerrar(t, silencio)
        local.cerrar(datos)
        liberar.set()
        salida = await local.transcribir("sistema", datos, 100)
        assert salida == (datos if cambio == "micro ocupado" else esperado)
        assert len(entradas) == (1 if cambio == "igual" else 2)
        assert not local.digital and local.pendiente is None


async def main():
    for cambio in ("igual", "ruido", "voz", "débil", "micro ocupado"):
        await digital(cambio)
    for fondo in (silencio, ruido):
        for cambio in ("igual", "voz", "débil", "idioma", "micro"):
            await caso(cambio, fondo)
    for termino in (True, False):
        await dos_pausas(termino)
    await al_azar()
    await captura()
    await pausa_privacidad()
    print("Anticipación con silencio y con ruido, descarte, idiomas y aislamiento de canales OK")


if __name__ == "__main__":
    asyncio.run(main())
