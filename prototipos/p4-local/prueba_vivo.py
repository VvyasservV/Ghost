"""Prueba reproducible sin dispositivos. Usa el mismo WAV de voz en ambos canales."""
import asyncio
import os
import subprocess
import sys
import wave
import json
from pathlib import Path
from prueba import sesion
import vivo

class Simulada(vivo.Sesion):
    def __init__(self, audio):
        super().__init__()
        self.pcm = audio
        self.fuentes = []

    async def resolver_fuentes(self, canales):
        return {"sistema": "salida.monitor", "micro": "entrada"}

    async def iniciar(self, *cmd, entrada=False):
        if cmd[0] == vivo.MOTOR:
            return await super().iniciar(*cmd,entrada=entrada)
        if "subscribe" in cmd:  # la salida simulada no cambia
            return await super().iniciar("/usr/bin/sleep", "infinity")
        assert cmd[0] == "/usr/bin/parec"
        self.fuentes.append(cmd[-1])
        p = await super().iniciar(sys.executable, "-c",
            "import sys,time; b=sys.stdin.buffer.read()\nfor i in range(0,len(b),1024):\n sys.stdout.buffer.write(b[i:i+1024]);sys.stdout.flush();time.sleep(.032)\nwhile True:\n sys.stdout.buffer.write(bytes(1024));sys.stdout.flush();time.sleep(.032)",
            entrada=True)
        p.stdin.write(self.pcm)
        await p.stdin.drain()
        p.stdin.close()
        return p

async def test(pcm,env):
    os.environ.update(env)
    eventos=asyncio.Queue()
    def recibir(tipo,**datos):
        print(tipo,datos.get("canal"),flush=True)
        if tipo not in ("retraso","consulta"): eventos.put_nowait((tipo,datos))
    vivo.emitir=recibir
    async def orden(o):
        p=await asyncio.create_subprocess_exec("target/debug/ghostctl",o,stdout=subprocess.DEVNULL)
        assert await p.wait()==0
    async def evento(tipo):
        x,datos=await asyncio.wait_for(eventos.get(),40)
        assert x==tipo, x
        return datos
    def lanzar(s):
        return asyncio.create_task(s.ejecutar(["sistema","micro"],asyncio.Future()))
    await orden("pausar-privacidad")
    s=Simulada(pcm)
    try:
        await lanzar(s)
        assert False
    except vivo.Fin as e:
        assert str(e)=="pausa" and not s.hijos
    await orden("reanudar-privacidad")
    s=Simulada(pcm)
    t=lanzar(s)
    await evento("escuchando")
    assert len(set(s.fuentes))==2
    resultados=[]
    while len({x["canal"] for x in resultados})<2:
        resultados.append(await evento("turno"))
    assert {x['canal'] for x in resultados}=={'micro','sistema'}
    assert all(x['texto'] for x in resultados)
    await orden("pausar-privacidad")
    await orden("reanudar-privacidad")
    try:
        await t
        assert False
    except vivo.Fin as e:
        assert str(e)=="pausa"
    assert all(p.returncode is not None for p in s.hijos)
    print("Dos fuentes, un solo motor, pausa, reanudación y cierre OK")

if __name__=="__main__":
    with wave.open(sys.argv[1]) as f:
        assert f.getframerate()==16000 and f.getnchannels()==1 and f.getsampwidth()==2
        f.setpos(round(float(sys.argv[2])*16000))
        audio=f.readframes(round(float(sys.argv[3])*16000))
    with sesion() as (_,env,_):
        asyncio.run(test(audio+bytes(32000*2),env))
