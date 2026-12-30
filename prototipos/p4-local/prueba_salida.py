"""Sistema sigue a la salida de audio predeterminada. Sin red ni dispositivos.

Sin argumentos usa procesos simulados. Con --pipewire arranca un PipeWire aparte, sin hardware y
en una carpeta temporal, con dos salidas virtuales. El audio de la sesión no se toca."""
import asyncio
import base64
import io
import os
from pathlib import Path
import signal
import struct
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch
import wave

import vivo

A, B = "a.monitor", "b.monitor"


def bloque(n):
    return bytes([n]) * vivo.BLOQUE


class Detector:
    """El primer byte decide: 0 es silencio y lo demás es voz."""
    def __call__(self, b):
        return .9 if b[0] else 0.

    def cerrar(self):
        pass


class Proceso:
    def __init__(self, cmd):
        self.cmd, self.stdout, self.returncode = cmd, asyncio.StreamReader(), None

    def kill(self):
        self.returncode = -9
        if not self.stdout.at_eof():
            self.stdout.feed_eof()

    async def wait(self):
        return self.returncode

    async def communicate(self):
        return b"", b""


class Falsa(vivo.Sesion):
    def __init__(self):
        super().__init__()
        self.destino, self.capturas, self.avisos, self.permisos = A, [], None, 0
        self.pausa = False

    async def permiso(self):
        self.permisos += 1
        if self.pausa:
            raise vivo.Fin("pausa")

    async def resolver_fuentes(self, canales):
        assert canales == ["sistema"], "seguir la salida no vuelve a elegir el micrófono"
        if self.destino is None:
            raise vivo.Fin("fuente")
        return {"sistema": self.destino}

    async def iniciar(self, *cmd, entrada=False):
        p = Proceso(cmd)
        self.hijos.append(p)
        if "subscribe" in cmd:
            assert "LC_ALL=C" in cmd, "pactl traduce los avisos al idioma del sistema"
            self.avisos = p
        else:
            self.capturas.append(p)
        return p

    def cambiar(self, destino):
        self.destino = destino
        self.avisos.stdout.feed_data(b'{"index":-1,"event":"change","on":"server"}\n')


async def hasta(condicion, plazo=2):
    limite = time.monotonic() + plazo
    while not condicion():
        assert time.monotonic() < limite, "se agotó la espera"
        await asyncio.sleep(.005)


class Banco:
    """Una captura de Sistema en marcha, con lo que Ghost emite."""
    async def __aenter__(self):
        self.s, self.emitido = Falsa(), []
        self.parches = [patch.object(vivo, "Detector", Detector),
                        patch.object(vivo, "PLAZO_SALIDA", .3),
                        patch.object(vivo, "emitir", lambda tipo, **m: self.emitido.append((tipo, m)))]
        for p in self.parches:
            p.start()
        self.s.configurar_audio(True)
        self.listo = asyncio.Event()
        self.tarea = asyncio.create_task(self.s.escuchar_sistema(A, self.listo))
        await hasta(lambda: self.s.capturas and self.s.avisos)
        return self

    async def __aexit__(self, *_):
        self.tarea.cancel()
        await asyncio.gather(self.tarea, return_exceptions=True)
        for p in self.parches:
            p.stop()

    def tipos(self):
        return [t for t, _ in self.emitido]

    def sonar(self, *bloques):
        self.s.capturas[-1].stdout.feed_data(b"".join(bloques))

    async def fallo(self):
        try:
            await asyncio.wait_for(self.tarea, 2)
        except vivo.Fin as e:
            return str(e)
        raise AssertionError("la captura tenía que terminar")


async def sigue_y_no_mezcla():
    async with Banco() as b:
        s, epoca = b.s, b.s.epoca
        s.cola.put_nowait(("micro", b"mio", time.monotonic(), None))
        b.sonar(*[bloque(1)] * 10, *[bloque(0)] * 46, *[bloque(1)] * 20)   # un turno en cola y otro a medias
        await hasta(lambda: s.cola.sistema_pendiente() and s.hablando)
        s.cambiar(B)
        await hasta(lambda: len(s.capturas) == 2)
        assert s.capturas[1].cmd[-1] == "--device=" + B and s.capturas[0].returncode is not None
        assert "salida" not in b.tipos(), "no se avisa hasta que llega audio de la nueva"
        assert [t[0] for t in s.cola.turnos] == ["micro"], "lo pendiente de la salida anterior se descarta"
        assert not s.hablando and s.permisos, "sin permiso no se abre otra fuente"
        b.sonar(*[bloque(0)] * 20, *[bloque(2)] * 10, *[bloque(0)] * 46)
        await hasta(s.cola.sistema_pendiente)
        assert b.tipos().count("salida") == 1
        s.cola.get_nowait()
        _, pcm, _, rango = s.cola.get_nowait()
        assert bloque(2) in pcm and bloque(1) not in pcm, "un turno no mezcla las dos salidas"
        # C++ solo acepta clips de la misma época: cambiarla aquí dejaría a Auto sin audio.
        assert s.epoca == epoca == rango[0]
        s.anotar("sistema", "es", "¿Qué hace un hilo?", rango)
        s.ultima_voz = 0
        await s.despachar()
        tipo, m = b.emitido[-1]
        with wave.open(io.BytesIO(base64.b64decode(m["wav"]))) as w:
            clip = w.readframes(w.getnframes())
        assert tipo == "consulta" and bloque(2) in clip and bloque(1) not in clip


def consultas(b):
    return [m for t, m in b.emitido if t == "consulta"]


async def pregunta_ya_reconocida():
    """Sale tras la misma pausa que las demás, sola, sin audio y sin nada de la salida nueva."""
    async with Banco() as b:
        s = b.s
        s.consultas.ESPERA = .2
        b.sonar(bloque(1))
        await hasta(b.listo.is_set)
        s.anotar("sistema", "es", "El proyecto usa Python.")
        s.anotar("sistema", "es", "¿Qué es un hilo?", (s.epoca, 0, vivo.BLOQUE))
        s.ultima_voz = time.monotonic()
        s.cambiar(B)
        await hasta(lambda: len(s.capturas) == 2)
        await s.despachar()
        assert not consultas(b), "no se adelanta a la pausa"
        s.anotar("sistema", "es", "Bueno, seguimos con otro tema.")
        s.hablando, s.ultima_voz = True, time.monotonic() - 1
        await s.despachar()
        assert not consultas(b), "tampoco mientras hablan por la salida nueva"
        s.hablando, s.ultima_voz = False, time.monotonic()
        await s.despachar()
        assert not consultas(b), "la voz de la salida nueva reinicia la pausa"
        s.cola.put_nowait(("sistema", b"", time.monotonic(), None))
        s.ultima_voz = time.monotonic() - 1
        await s.despachar()
        assert not consultas(b), "ni con un turno sin transcribir"
        s.cola.descartar_sistema()
        await s.despachar()
        await s.despachar()
        assert consultas(b) == [{"texto": "¿Qué es un hilo?", "contexto": ["El proyecto usa Python."]}], consultas(b)


async def cambios_seguidos():
    """Una pregunta por salida: salen por separado y en orden, cada una con lo anterior a ella."""
    async with Banco() as b:
        s = b.s
        s.consultas.ESPERA = .05
        b.sonar(bloque(1))
        await hasta(b.listo.is_set)
        for n, (texto, destino) in enumerate([("¿Qué es una pila?", B), ("¿Qué es una cola?", "c.monitor")], 2):
            s.anotar("sistema", "es", texto)
            s.ultima_voz = time.monotonic()
            s.cambiar(destino)
            await hasta(lambda: len(s.capturas) == n)
            b.sonar(bloque(1))
            await hasta(lambda: b.tipos().count("salida") == n - 1)
        s.anotar("sistema", "es", "¿Qué es un grafo?")
        s.hablando, s.ultima_voz = False, time.monotonic() - 1
        for _ in range(4):
            await s.despachar()
        assert [m["texto"] for m in consultas(b)] == ["¿Qué es una pila?", "¿Qué es una cola?", "¿Qué es un grafo?"]
        assert [m.get("contexto", []) for m in consultas(b)] == [
            [], ["¿Qué es una pila?"], ["¿Qué es una pila?", "¿Qué es una cola?"]]
        assert all(p.returncode is not None for p in s.capturas[:-1]), "solo queda abierta la última"
    async with Banco() as b:
        # Otro cambio mientras todavía se resuelve el primero: gana el último.
        s, resolver = b.s, b.s.resolver_fuentes
        b.sonar(bloque(1))
        await hasta(b.listo.is_set)

        async def lento(canales):
            r = await resolver(canales)
            await asyncio.sleep(.05)
            return r
        s.resolver_fuentes = lento
        s.cambiar(B)
        await asyncio.sleep(.02)
        s.cambiar("c.monitor")
        await hasta(lambda: s.capturas[-1].cmd[-1] == "--device=c.monitor")
        await asyncio.sleep(.1)
        assert sum(p.returncode is None for p in s.capturas) == 1
    async with Banco() as b:
        # Ida y vuelta antes de resolver: la captura no se toca.
        b.sonar(bloque(1))
        await hasta(b.listo.is_set)
        b.s.cambiar(B)
        b.s.cambiar(A)
        await asyncio.sleep(.1)
        assert len(b.s.capturas) == 1 and b.s.capturas[0].returncode is None


async def pregunta_sin_otra_salida():
    """Se apagan los auriculares a media frase y no hay otra salida: la pregunta sale antes del aviso."""
    async with Banco() as b:
        s = b.s
        s.consultas.ESPERA = .05
        b.sonar(bloque(1))
        await hasta(lambda: s.hablando)
        s.anotar("sistema", "es", "¿Qué es un hilo?")
        s.destino = None
        s.capturas[0].stdout.feed_eof()
        await asyncio.sleep(.15)
        await s.despachar()
        assert [m["texto"] for m in consultas(b)] == ["¿Qué es un hilo?"]
        assert await b.fallo() == "salida"


async def pausa_con_microfono():
    """Whisper ocupado con el micrófono no retrasa la pregunta pendiente más allá de la pausa."""
    s, emitido, libre = Falsa(), [], asyncio.Event()
    s.consultas.ESPERA = .05

    class Local(vivo.MotorLocal):
        async def ejecutar(self, pista, datos):
            await libre.wait()
            return b"sin_voz\n"
    with patch.object(vivo, "emitir", lambda tipo, **m: emitido.append(m.get("texto"))):
        async with asyncio.TaskGroup() as grupo:
            s.local = Local(None, grupo, vivo.Idiomas())
            s.consultas.agregar("¿Qué es un hilo?")
            s.ultima_voz = inicio = time.monotonic()
            s.cortar_sistema()
            tarea = grupo.create_task(s.transcribir_micro(b"mio", inicio))
            await hasta(lambda: emitido, 1)
            assert time.monotonic() - inicio >= .05 and not tarea.done()
            libre.set()
    assert emitido == ["¿Qué es un hilo?"]


async def cambio_al_arrancar():
    """La salida cambió antes de que pactl empezara a vigilar: no llega ningún aviso."""
    async with Banco() as b:
        b.sonar(bloque(0))
        b.s.destino = B
        await hasta(lambda: len(b.s.capturas) == 2, 3)


async def texto_atrasado_en_la_nube():
    s, salidas = Falsa(), []
    s.nube = True

    async def gemini(pcm):
        if pcm is None:
            return {}
        s.cortar_sistema()      # la salida cambia mientras Gemini transcribe
        salidas.append("transcrito")
        return {"texto": "¿Qué es una pila?", "idioma": "es"}

    async def escuchar(monitor, listo):
        listo.set()
        await asyncio.Event().wait()
    s.gemini, s.escuchar_sistema = gemini, escuchar
    with patch.object(vivo, "emitir", lambda tipo, **m: salidas.append(tipo)):
        tarea = asyncio.create_task(s.trabajar(["sistema"]))
        s.cola.put_nowait(("sistema", b"viejo", time.monotonic(), None))
        await hasta(lambda: "transcrito" in salidas)
        await asyncio.sleep(.05)
        tarea.cancel()
        await asyncio.gather(tarea, return_exceptions=True)
    assert "turno" not in salidas


async def texto_atrasado():
    async with Banco() as b:
        s = b.s
        s.local = vivo.MotorLocal(None, None, vivo.Idiomas())
        b.sonar(bloque(1))
        await hasta(b.listo.is_set)
        antes = time.monotonic()
        s.cambiar(B)
        await hasta(lambda: len(s.capturas) == 2)
        linea = "1\tes\t0\t¿Cómo funciona un árbol?\n".encode()
        await s.publicar_local("sistema", antes, None, linea)
        assert "turno" not in b.tipos(), "lo que Whisper tenía a medias era de la salida anterior"
        await s.publicar_local("micro", antes, None, linea)
        await s.publicar_local("sistema", time.monotonic(), None, linea)
        assert [m["canal"] for t, m in b.emitido if t == "turno"] == ["micro", "sistema"]


async def desconexion():
    async with Banco() as b:
        s = b.s
        b.sonar(bloque(1))
        await hasta(b.listo.is_set)
        s.destino = None
        s.capturas[0].stdout.feed_eof()     # se apagan los auriculares
        await asyncio.sleep(.1)
        assert len(s.capturas) == 1 and not b.tarea.done()
        s.destino = B                       # y el sistema tarda en elegir otra salida
        await hasta(lambda: len(s.capturas) == 2)
        b.sonar(bloque(0))
        await hasta(lambda: "salida" in b.tipos())
    async with Banco() as b:
        b.sonar(bloque(1))
        await hasta(b.listo.is_set)
        b.s.destino = None
        b.s.capturas[0].stdout.feed_eof()
        assert await b.fallo() == "salida", "si no hay otra salida, se dice"
    async with Banco() as b:
        b.sonar(bloque(1))
        await hasta(b.listo.is_set)
        async def muda(*cmd, entrada=False):
            p = await Falsa.iniciar(b.s, *cmd)
            p.stdout.feed_eof()
            return p
        b.s.iniciar = muda
        b.s.capturas[0].stdout.feed_eof()
        assert await b.fallo() == "salida" and len(b.s.capturas) < 10, "no se reintenta sin fin"
    async with Banco() as b:
        b.s.capturas[0].stdout.feed_eof()
        assert await b.fallo() == "fuente", "si nunca llegó audio, el fallo es de la fuente"


async def sin_cambio():
    async with Banco() as b:
        b.sonar(bloque(1))
        await hasta(b.listo.is_set)
        b.s.avisos.stdout.feed_data(b'{"index":3,"event":"change","on":"sink"}\n')
        b.s.cambiar(A)
        await asyncio.sleep(.1)
        assert len(b.s.capturas) == 1 and b.s.hablando, "sin salida nueva, la captura no se interrumpe"
    async with Banco() as b:
        b.sonar(bloque(1))
        await hasta(b.listo.is_set)
        b.s.pausa = True
        b.s.cambiar(B)
        assert await b.fallo() == "pausa" and len(b.s.capturas) == 1, "en pausa no se abre la nueva"


async def permisos_a_la_vez():
    """El consumidor y el cambio de salida piden permiso a la vez: cada uno espera su respuesta."""
    s, enviados = vivo.Sesion(), []

    class Socket:
        def write(self, datos):
            enviados.append(datos)

        async def drain(self):
            pass
    s.socket = Socket()
    tareas = [asyncio.create_task(s.permiso()) for _ in range(2)]
    await asyncio.sleep(.01)
    s.barrera.set()
    await asyncio.sleep(.01)
    assert sum(t.done() for t in tareas) == 1 and len(enviados) == 2
    s.barrera.set()
    await asyncio.gather(*tareas)


async def cola_vaciada():
    """Vaciar la cola justo cuando el consumidor despierta no lo rompe."""
    c = vivo.ColaTurnos()
    espera = asyncio.create_task(c.get())
    await asyncio.sleep(0)
    c.put_nowait(("sistema", 1))
    c.descartar_sistema()
    await asyncio.sleep(.01)
    assert not espera.done()
    c.put_nowait(("sistema", 2))
    assert (await asyncio.wait_for(espera, 1))[1] == 2


async def con_pipewire():
    """Dos salidas virtuales con un tono distinto. La captura real tiene que pasar de una a otra."""
    with tempfile.TemporaryDirectory(prefix="ghost-audio-") as d:
        env = {k: v for k, v in os.environ.items() if not k.startswith(("PULSE_", "PIPEWIRE_"))}
        env.update(XDG_RUNTIME_DIR=d, XDG_CONFIG_HOME=d + "/config", XDG_STATE_HOME=d + "/state",
                   PULSE_SERVER=f"unix:{d}/pulse/native", LANG="es_MX.UTF-8",
                   DBUS_SESSION_BUS_ADDRESS="disabled:")   # sin bus no se activa nada de la sesión
        servicios = []

        def lanzar(*cmd):
            servicios.append(subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True))

        def pactl(*args):
            return subprocess.run(["/usr/bin/pactl", *args], env=env, capture_output=True, text=True, timeout=3)

        s, emitido, niveles = vivo.Sesion(), [], []

        class Medidor(Detector):
            def __call__(self, pcm):
                muestras = memoryview(pcm).cast("h")
                niveles.append(max(map(abs, muestras)))
                return 0.

        async def libre():
            pass
        s.permiso = libre
        try:
            # El perfil «policy» de WirePlumber no abre tarjetas de sonido ni Bluetooth.
            lanzar("pipewire")
            await hasta((Path(d) / "pipewire-0").exists, 5)
            lanzar("wireplumber", "-p", "policy")
            lanzar("pipewire-pulse")
            await hasta(lambda: pactl("info").returncode == 0, 10)
            for n in "ab":
                assert pactl("load-module", "module-null-sink", "sink_name=" + n).returncode == 0
            await hasta(lambda: pactl("set-default-sink", "a").returncode == 0, 5)
            await hasta(lambda: pactl("get-default-sink").stdout.strip() == "a", 5)
            # Fijos: al cambiar la predeterminada, WirePlumber mudaría los dos tonos a la nueva.
            for n, v in (("a", 8000), ("b", 2000)):
                tono = struct.pack("<80h", *[v] * 40, *[-v] * 40) * 200 * 60
                p = subprocess.Popen(["/usr/bin/pacat", "--raw", "--format=s16le", "--rate=16000", "--channels=1", "--client-name=tono-" + n,
                                      "--property=node.dont-move=true",
                                      "--property=node.dont-reconnect=true", "--device=" + n], env=env, stdin=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, start_new_session=True)
                servicios.append(p)
                asyncio.get_running_loop().run_in_executor(None, volcar, p, tono)
            with patch.dict(os.environ, env, clear=True), patch.object(vivo, "Detector", Medidor), \
                    patch.object(vivo, "emitir", lambda tipo, **m: emitido.append(tipo)):
                monitor = (await s.resolver_fuentes(["sistema"]))["sistema"]
                assert monitor == "a.monitor"
                tarea = asyncio.create_task(s.escuchar_sistema(monitor, asyncio.Event()))
                try:
                    async def oir(bajo, alto):
                        def bien():
                            if tarea.done():
                                tarea.result()
                            return len(niveles) > 10 and all(bajo < n < alto for n in niveles[-10:])
                        t = time.monotonic()
                        try:
                            await hasta(bien, 6)
                        except AssertionError:
                            raise AssertionError(f"no se oye la salida esperada: {niveles[-10:]}")
                        return (time.monotonic() - t) * 1000
                    await oir(6000, 12000)
                    await asyncio.sleep(1.5)
                    pactl("set-default-sink", "b")
                    print("Cambio de salida: %.0f ms hasta oír la nueva" % await oir(500, 4000))
                    assert emitido == ["salida"], emitido
                    for n in "abab":
                        pactl("set-default-sink", n)
                    pactl("set-default-sink", "a")
                    await oir(6000, 12000)
                    pactl("set-default-sink", "b")
                    pactl("set-default-sink", "a")
                    pactl("set-default-sink", "b")
                    print("Cambios seguidos: %.0f ms hasta oír la última" % await oir(500, 4000))
                    await asyncio.sleep(.5)
                    capturas = pactl("list", "short", "source-outputs").stdout.splitlines()
                    assert len(capturas) == 1, capturas
                    emitido[:] = ["salida"]
                    # Quitar la salida en uso, como al apagar unos auriculares.
                    modulo = [l.split("\t")[0] for l in pactl("list", "short", "modules").stdout.splitlines()
                              if "sink_name=b" in l][0]
                    pactl("unload-module", modulo)
                    print("Salida desconectada: %.0f ms hasta oír la que queda" % await oir(6000, 12000))
                    assert emitido == ["salida"] * 2, emitido
                finally:
                    tarea.cancel()
                    await asyncio.gather(tarea, return_exceptions=True)
                    vivos = [p for p in s.hijos if p.returncode is None]
                    for p in vivos:
                        p.kill()
                    await asyncio.gather(*(p.communicate() for p in vivos), return_exceptions=True)
        finally:
            for p in reversed(servicios):
                try:
                    os.killpg(p.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            for p in servicios:
                try:
                    p.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    p.kill()
    print("Cambio y desconexión de salida con PipeWire real OK")


def volcar(p, datos):
    try:
        p.stdin.write(datos)
        p.stdin.close()
    except OSError:
        pass


async def prueba():
    for caso in (sigue_y_no_mezcla, pregunta_ya_reconocida, texto_atrasado, texto_atrasado_en_la_nube,
                 cambios_seguidos, pregunta_sin_otra_salida, pausa_con_microfono, cambio_al_arrancar, desconexion, sin_cambio,
                 permisos_a_la_vez, cola_vaciada):
        await caso()
    print("Cambio de salida, descarte, pregunta pendiente, desconexión, permisos y avisos OK")


if __name__ == "__main__":
    asyncio.run(con_pipewire() if "--pipewire" in sys.argv else prueba())
