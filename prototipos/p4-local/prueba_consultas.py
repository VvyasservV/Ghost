"""Disparo de consultas sin audio, red ni reloj real."""
import asyncio
from unittest.mock import AsyncMock, patch
import vivo
from vivo import Consultas, Sesion, es_consulta

for frase in ("¿Qué es un árbol binario?", "Y eso cómo funciona?", "Por qué elegiste un diccionario",
              "What is a hash map", "Can you explain that", "Bueno, explícame la recursión",
              "Implementa una función que invierta una lista.",
              "Quiero que me digas la complejidad de ese algoritmo.",
              "Now write a query that joins both tables."):
    assert es_consulta(frase), frase
for frase in ("Buenos días a todos.", "Ayer cambiamos la base de datos.", "Dime si se escucha bien.",
              "Que tengan buen día.", "Como les decía, ya terminamos.", "The API is ready.", "Gracias.", ""):
    assert not es_consulta(frase), frase

for frase in ("como te está yendo en el lab", "Como te esta yendo",
              "Bueno, como te esta yendo con el deploy", "Hola. Como te está yendo en el equipo"):
    assert es_consulta(frase), frase
for frase in ("como te decía", "Como te decia en el lab", "Como te estaba diciendo",
              "Ya veo como te esta yendo, seguimos",
              "Como te esta yendo bien, seguimos", "Como te gusta el proyecto", "Como te está quedando claro"):
    assert not es_consulta(frase), frase

# Frases reales de entrevista y de prueba de sonido. Si una frase real falla, se agrega aquí.
CONSULTAS = """
Háblame de tu experiencia.
Hábleme de un proyecto del que estés orgulloso.
Buenos días. Háblanos un poco de ti.
Podrías contarme de un reto que hayas tenido
¿Me podrías explicar cómo funciona un índice?
Me gustaría saber por qué dejaste ese proyecto
Muy bien, cuéntanos de tu último trabajo.
Platícame de un conflicto con tu equipo.
Dame un ejemplo de eso.
Quisiera saber cómo organizas tu tiempo.
¿Tienes alguna pregunta para nosotros?
¿Por qué?
¿Cómo están organizados los índices?
Walk me through your resume.
Great. Give me an example of a conflict.
Talk about a challenge you faced.
Let's talk about your last project.
I'd like to know how you handle pressure.
Tell us about yourself.
Can you hear the difference between these two designs?
It works in linear time, right?
What makes sense here, a stack or a queue?
¿Me escuchan bien? Perfecto. ¿Qué es una pila?
Can you hear me? Great. Walk me through your solution.
"""
CORTESIAS = """
¿Me escuchan bien?
¿Sí me oyen?
Hola, ¿me escuchas?
¿Se ve mi pantalla?
¿Ya pueden ver la pantalla?
¿Todo bien?
Hola, ¿cómo estás?
¿Están ahí?
¿De acuerdo?
¿Verdad?
¿Podrías repetir la pregunta, por favor?
¿Puedes compartir tu pantalla?
It works, right?
Can you hear me okay?
Can you see my screen now?
Hi, how are you today?
Does that make sense?
Is that okay?
Give me one second.
Could you please share your screen?
¿Me escuchan? ¿Sí? Perfecto.
Vamos a hablar de la agenda.
We can talk about it later.
Ella podría contarles más.
"""
for frase in CONSULTAS.strip().splitlines():
    assert es_consulta(frase), "no dispara: " + frase
for frase in CORTESIAS.strip().splitlines():
    assert not es_consulta(frase), "dispara: " + frase

# Dispara una sola vez, a los 1.5 s de la última voz.
c = Consultas()
c.agregar("¿Qué es una pila?")
assert c.tomar(ultima_voz=10, ahora=11.49) is None
assert c.tomar(ultima_voz=10, ahora=11.5) == "¿Qué es una pila?"
assert c.tomar(ultima_voz=10, ahora=20) is None

# Si la persona sigue hablando, la espera vuelve a empezar y se junta la frase.
c.agregar("¿Cómo ordenarías la lista")
assert c.tomar(ultima_voz=31, ahora=31.6) is None
c.agregar("sin usar memoria extra?")
assert c.tomar(ultima_voz=33, ahora=34.4) is None
assert c.tomar(ultima_voz=33, ahora=34.5) == "¿Cómo ordenarías la lista sin usar memoria extra?"

# Una pausa tras algo que no es consulta no dispara nada.
c.agregar("Ayer cambiamos la base de datos.")
assert c.tomar(ultima_voz=40, ahora=60) is None

# Una consulta muy larga cabe en el límite de Asistente.h y conserva el final.
c.agregar("¿Qué opinas? " + "a" * 9000)
c.agregar("fin")
largo = c.tomar(ultima_voz=0, ahora=9)
assert len(largo) == 4000 and largo.endswith("fin")

def comprobar_plazo():
    s = Sesion()
    s.ultima_voz = 10
    with patch.object(vivo.time, "monotonic", return_value=11.47):
        assert s.espera_cola() == .1
        s.consultas.agregar("como te esta yendo en el lab")
        assert abs(s.espera_cola() - .03) < .0001
        assert s.consultas.tomar(10, 11.499) is None
        s.hablando = True
        assert s.espera_cola() == .1
        s.hablando = False
        s.cola.put_nowait(("sistema", b"", 0))
        assert s.espera_cola() == .1
        s.cola.get_nowait()
        assert s.consultas.tomar(10, 11.5) == "como te esta yendo en el lab"
        assert s.espera_cola() == .1


comprobar_plazo()


async def sesion():
    s = Sesion()
    s.permiso = AsyncMock()
    with patch.object(vivo, "emitir") as emitir, patch.object(vivo.time, "monotonic", return_value=100):
        s.consultas.agregar("¿Qué es una pila?")
        s.ultima_voz = 90
        s.hablando = True
        await s.despachar()
        emitir.assert_not_called()
        s.hablando = False
        s.cola.put_nowait(("sistema", b"", 0))
        await s.despachar()
        emitir.assert_not_called()
        s.cola.get_nowait()
        s.permiso.side_effect = vivo.Fin("pausa")
        try:
            await s.despachar()
            raise AssertionError("Se ignoró la pausa de privacidad")
        except vivo.Fin:
            emitir.assert_not_called()
        s.permiso.side_effect = None
        s.consultas.agregar("¿Qué es una cola?")
        await s.despachar()
        emitir.assert_called_once_with("consulta", texto="¿Qué es una cola?")

def contexto():
    """El planteamiento viaja con la pregunta, por orden, con límite de tiempo y de tamaño."""
    s = Sesion()
    s.permiso = AsyncMock()
    reloj = [0]
    def decir(t, canal, *turnos):
        reloj[0] = t
        for x in turnos:
            s.anotar(canal, "es", x)
    def salida(emitir):
        reloj[0] += 5
        asyncio.run(s.despachar())
        r = [c.kwargs for c in emitir.call_args_list if c.args == ("consulta",)]
        emitir.reset_mock()
        return r
    with patch.object(vivo, "emitir") as emitir, patch.object(vivo.time, "monotonic", lambda: reloj[0]):
        decir(10, "sistema", "Esto se dijo mucho antes.")
        decir(100, "sistema", "Tenemos un arreglo ordenado de un millón de elementos.")
        decir(101, "micro", "Esto lo dije yo.")
        decir(105, "sistema", "¿Me escuchan bien?", "Los datos no caben en memoria.")
        assert not salida(emitir), "sin pregunta no sale nada"
        decir(120, "sistema", "¿Cómo buscarías", "un elemento?")
        assert salida(emitir) == [{"texto": "¿Cómo buscarías un elemento?", "contexto": [
            "Tenemos un arreglo ordenado de un millón de elementos.", "Los datos no caben en memoria."]}]
        # La pregunta anterior sirve de contexto a la que sigue; lo de hace más de 60 s, ya no.
        decir(170, "sistema", "¿Y si hay repetidos?")
        assert salida(emitir) == [{"texto": "¿Y si hay repetidos?", "contexto": ["¿Cómo buscarías", "un elemento?"]}]
        decir(400, "sistema", "¿Qué es una pila?")
        assert salida(emitir) == [{"texto": "¿Qué es una pila?"}]
        # Una pregunta larga no expulsa su propio planteamiento: la ventana cuenta desde que empezó.
        decir(500, "sistema", "Hay dos tablas.")
        decir(550, "sistema", "¿Cómo las unirías")
        decir(590, "sistema", "sin perder filas?")
        assert salida(emitir)[0]["contexto"] == ["Hay dos tablas."]
        # Con mucho texto se quedan los turnos más cercanos, enteros.
        decir(700, "sistema", *(f"Dato {i} " + "x" * 600 for i in range(5)))
        decir(701, "sistema", "¿Qué opinas?")
        previos = salida(emitir)[0]["contexto"]
        assert [p[:6] for p in previos] == ["Dato 2", "Dato 3", "Dato 4"]

async def captura():
    """La voz del sistema reinicia la espera. La del micrófono no."""
    for canal, esperado in (("sistema", 50), ("micro", 0)):
        s = Sesion()
        class Falso:
            def __call__(self, pcm): return 1
            def cerrar(self): pass
        proceso = AsyncMock()
        proceso.stdout.readexactly.side_effect = [b"a", asyncio.IncompleteReadError(b"", 1)]
        with patch.object(vivo, "Detector", Falso), patch.object(vivo.time, "monotonic", return_value=50):
            try:
                await s.capturar(canal, proceso, asyncio.Event())
            except vivo.Fin:
                pass
        assert s.ultima_voz == esperado and s.hablando == (canal == "sistema")

asyncio.run(sesion())
asyncio.run(captura())
contexto()
print("Consultas, frases, contexto reciente, espera de 1.5 s y privacidad OK")
