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
print("Consultas, espera de 1.5 s y privacidad OK")
