"""El filtro afecta a la decisión, nunca al contenido de la consulta."""
from vivo import Consultas, es_consulta

for texto in (
    "¿Sabes?", "¿Sabes cómo?", "El equipo cambió, ¿sabes cómo?",
    "We tested it, you know?", "We did it, you know what I mean?",
    "I was like, what is this?", "He asked me, what do we need?",
    "Ella me dijo, ¿quién hizo el cambio?", "Me preguntó «¿Cuándo? ¿Por qué?»",
    'She said "What is this?" and left.', "Siento que es común, ¿no? O sea, pasa.",
):
    assert not es_consulta(texto), texto

for texto in (
    "¿Sabes cómo funciona X?", "Trabajaste con X, ¿no?", "¿Qué te dijo?",
    "Who asked you?", "¿Sabes? ¿Qué opinas?", "You know? What's the risk?",
    "I was like, what is this? How would you test it?",
    "Me dijo «¿funciona?», pero ¿cómo lo probarías?",
    "¿Cuál elegiste? Ella dijo, ¿qué pasó?",
    "¿Qué contestaste cuando preguntó «¿cómo?»?",
):
    assert es_consulta(texto), texto

turno = "He said, what is this? What would you do?"
c = Consultas()
c.agregar(turno)
assert c.tomar(0, 1.499) is None
assert c.tomar(0, 1.5) == turno
assert es_consulta("She said it shipped, what did you test?")
assert es_consulta("Dijo que estaba listo, ¿cuánto tardó?")
assert not es_consulta('She asked me "Who? When?"')
