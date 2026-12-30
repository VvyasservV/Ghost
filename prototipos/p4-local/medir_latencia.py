"""Reproduce DRAL a velocidad real. Sin dispositivos, credenciales ni red."""
import argparse
import asyncio
import random
import struct
import time
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import vivo

CLAVES = "EN_078_24 ES_050_24 EN_062_2 ES_028_5 ES_002_40 EN_081_33 ES_004_11 ES_001_42".split()


class Banco(vivo.Sesion):
    async def permiso(self):
        pass  # Sin socket. El único proceso real del banco es el motor local.

    async def resolver_fuentes(self, canales):
        return {"sistema": "simulada.monitor"}

    async def iniciar(self, *cmd, entrada=False):
        if cmd[0] == vivo.MOTOR:
            return await super().iniciar(*cmd, entrada=entrada)
        if "subscribe" in cmd:  # la salida simulada no cambia
            return SimpleNamespace(stdout=asyncio.StreamReader(), returncode=0)
        assert cmd[0] == "/usr/bin/parec"
        self.entrada = asyncio.StreamReader()
        self.lista.set()
        return SimpleNamespace(stdout=self.entrada, returncode=0)


def fondo(n, ruido):
    """n bytes de pausa: ceros, o ruido blanco repetible de ±ruido por muestra."""
    azar = random.Random(n)
    return struct.pack(f"<{n//2}h", *(azar.randint(-ruido, ruido) for _ in range(n//2))) if ruido else bytes(n)


async def medir(raiz, claves, anticipar, ruido=0):
    marcas = []
    class Medido(vivo.MotorLocal):
        async def ejecutar(self, pista, datos):
            inicio = time.monotonic()
            linea = await super().ejecutar(pista, datos)
            marcas.append((inicio, time.monotonic()))
            return linea

    s = Banco()
    s.anticipar = anticipar
    s.lista = asyncio.Event()
    s.configurar_audio(True)
    eventos = asyncio.Queue()
    def recibir(tipo, **datos):
        if tipo in ("consulta", "turno"):
            eventos.put_nowait((tipo, time.monotonic(), datos.get("texto"), bool(datos.get("wav"))))
    resultados = {}
    with patch.object(vivo, "emitir", recibir), patch.object(vivo, "MotorLocal", Medido):
        tarea = asyncio.create_task(s.trabajar(["sistema"]))
        try:
            await asyncio.wait_for(s.lista.wait(), 45)
            for k in claves:
                with wave.open(str(raiz/(k+".wav"))) as f:
                    assert (f.getframerate(), f.getnchannels(), f.getsampwidth()) == (16000, 1, 2)
                    pcm = f.readframes(f.getnframes())
                marcas.clear()
                datos = fondo(vivo.BLOQUE*32, ruido) + pcm + fondo(32000*10, ruido)
                inicio = time.monotonic()
                texto, consulta, t_turno, t_auto, clip = [], None, None, None, False
                for i in range(0, len(datos)-vivo.BLOQUE+1, vivo.BLOQUE):
                    await asyncio.sleep(max(0, inicio + i/32000 - time.monotonic()))
                    if tarea.done():
                        tarea.result()
                    s.entrada.feed_data(datos[i:i+vivo.BLOQUE])
                    while not eventos.empty():
                        tipo, t, frase, wav = eventos.get_nowait()
                        if tipo == "turno":
                            texto.append(frase)
                            t_turno = t
                        else:
                            consulta, t_auto, clip = frase, t, wav
                    if i >= len(pcm)+vivo.BLOQUE*32 and not s.hablando and (
                            t_auto or (t_turno and not s.consultas.texto and
                                       time.monotonic()-s.ultima_voz > 1.6)):
                        break
                if not t_turno:
                    raise RuntimeError("Falta transcripción de " + k)
                resultados[k] = (texto, consulta, clip)
                ms = lambda t: round((t-s.ultima_voz)*1000) if t else "-"
                print(k, ms(t_turno), ms(t_auto), int(clip), len(marcas),
                      ms(marcas[-1][0]), round((marcas[-1][1]-marcas[-1][0])*1000), *texto, flush=True)
        finally:
            tarea.cancel()
            await asyncio.gather(tarea, return_exceptions=True)
            for p in s.hijos:
                if p.returncode is None:
                    p.kill()
                await p.communicate()
    return resultados


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("clips", type=Path)
    cli.add_argument("--ruido", type=int, default=0, help="amplitud del ruido en las pausas añadidas (0 = silencio digital)")
    args = cli.parse_args()
    if faltan := [k for k in CLAVES if not (args.clips/(k+".wav")).is_file()]:
        cli.error("faltan clips en esa carpeta: " + " ".join(faltan))
    print("corte texto_ms consulta_ms audio pasadas inicio_motor_ms duracion_motor_ms texto")
    print("Referencia")
    antes = asyncio.run(medir(args.clips, CLAVES, False, args.ruido))
    print("Con anticipación")
    despues = asyncio.run(medir(args.clips, CLAVES, True, args.ruido))
    if distintos := [k for k in CLAVES if antes[k] != despues[k]]:
        # Otra referencia igual a la primera dice si la diferencia viene de la anticipación
        # o si el motor ya variaba por su cuenta.
        print("Hay diferencias. Repito la referencia para comparar")
        otra = asyncio.run(medir(args.clips, CLAVES, False, args.ruido))
        print("corte pasada texto consulta audio")
        for k in distintos:
            for nombre, r in (("referencia", antes), ("anticipada", despues), ("repetición", otra)):
                print(k, nombre, *r[k], flush=True)
        raise SystemExit("Diferencias en texto, activación o adjunto")
    print("Coinciden los textos, consultas y presencia de audio")
