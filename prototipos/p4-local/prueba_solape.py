"""Auto y micrófono simultáneos. Sin red, dispositivos ni modelo."""
import asyncio
import base64
import io
import time
import wave
from unittest.mock import AsyncMock, patch

import vivo


async def solape(orden):
    s = vivo.Sesion()
    s.configurar_audio(True)
    s.permiso = AsyncMock()
    s.consultas.ESPERA = .025
    s.recientes.agregar("El proyecto usa Python.", time.monotonic(), False)
    sistema = b"s" * vivo.BLOQUE * 10
    micro = b"m" * vivo.BLOQUE * 10
    s.audio.agregar(sistema)
    llamada, ocupado, liberar = asyncio.Event(), asyncio.Event(), asyncio.Event()
    salidas = []
    lecturas = []

    def emitir(tipo, **m):
        salidas.append((tipo, m))
        if tipo == "consulta":
            assert time.monotonic()-s.ultima_voz >= s.consultas.ESPERA
            llamada.set()

    class Local(vivo.MotorLocal):
        async def ejecutar(self, pista, datos):
            lecturas.append(datos)
            assert datos == micro
            ocupado.set()
            await liberar.wait()
            return b"1\ten\t0\tI have a question.\n"

    async with asyncio.TaskGroup() as grupo:
        s.local = Local(None, grupo, vivo.Idiomas())
        listo = asyncio.get_running_loop().create_future()
        pregunta = "¿Cómo harías el deploy?"
        linea = f"1\tes\t0\t{pregunta}\n".encode()
        rango = (s.epoca, 0, len(sistema))
        fin = s.ultima_voz = time.monotonic()
        turno = ("sistema", sistema, fin, rango)

        def confirmar():
            s.local.cerrar(sistema)
            s.cola.put_nowait(turno)

        if orden == "publicado":
            with patch.object(vivo, "emitir", emitir):
                s.anotar("sistema", "es", pregunta, rango)
        else:
            pista = b"e" if orden == "cambio" else b"-"
            s.local.pendiente = (pista, sistema, len(sistema), listo)
            if orden != "tarde":
                confirmar()
            listo.set_result(linea)

        with patch.object(vivo, "emitir", emitir):
            tarea = grupo.create_task(s.transcribir_micro(micro, fin))
            await asyncio.wait_for(ocupado.wait(), 1)
            if orden == "tarde":
                confirmar()
            if orden == "continua":
                s.hablando = True
            if orden == "pendiente":
                s.cola.put_nowait(("sistema", b"mas", fin, None))
            if orden in ("continua", "pendiente", "cambio"):
                await asyncio.sleep(.04)
                assert not llamada.is_set()
                if orden == "cambio":
                    assert s.cola.get_nowait() == turno
            else:
                await asyncio.wait_for(llamada.wait(), 1)
                assert not tarea.done()
            liberar.set()
            await s.publicar_local("micro", fin, None, await tarea)
            await s.despachar()
        assert lecturas == [micro]
        assert salidas[-1][1]["canal"] == "micro"
        if llamada.is_set():
            assert [tipo for tipo, _ in salidas] == ["turno", "consulta", "turno"]
            m = salidas[1][1]
            assert m["texto"] == pregunta and m["contexto"] == ["El proyecto usa Python."]
            with wave.open(io.BytesIO(base64.b64decode(m["wav"]))) as w:
                assert w.readframes(w.getnframes()) == sistema


async def privacidad():
    """La pausa cancela también la lectura del micro que estaba en paralelo."""
    s = vivo.Sesion()
    s.consultas.agregar("How would you deploy this?")
    s.ultima_voz = time.monotonic() - 2
    leyendo = asyncio.Event()
    cancelado = asyncio.Event()

    class Local(vivo.MotorLocal):
        async def ejecutar(self, pista, datos):
            leyendo.set()
            try:
                await asyncio.Future()
            finally:
                cancelado.set()

    async def denegar():
        await asyncio.wait_for(leyendo.wait(), 1)
        raise vivo.Fin("pausa")

    s.permiso = denegar
    with patch.object(vivo, "emitir") as emitir:
        try:
            async with asyncio.TaskGroup() as grupo:
                s.local = Local(None, grupo, vivo.Idiomas())
                await s.transcribir_micro(b"micro", time.monotonic())
        except* vivo.Fin as errores:
            assert str(errores.exceptions[0]) == "pausa"
        assert cancelado.is_set()
        emitir.assert_not_called()


async def main():
    await privacidad()
    for orden in ("publicado", "confirmado", "tarde", "continua", "pendiente", "cambio"):
        await solape(orden)
    print("Solape, aislamiento de audio, continuidad, idioma y entrega única OK")


if __name__ == "__main__":
    asyncio.run(main())
