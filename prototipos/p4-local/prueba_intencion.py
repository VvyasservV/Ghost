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

for texto in (
    "Nomás dime cuánto tardaste", "Para cerrar, nomás dime cuánto falta",
    "Me puedes decir cómo funciona el servicio", "A lo mejor tú me puedes decir qué pasó",
    "Yes, please tell me about that incident.", "Yes, please tell me.",
    "Please tell us how you did it", "Por favor dime qué pasó",
    "¿Me escuchas? Me puedes decir cuánto costó", "Yes, please walk me through the release",
):
    assert es_consulta(texto), texto

for texto in (
    "Dime si se escucha bien", "Dime si me oyes", "Me puedes decir si se ve mi pantalla",
    "No, sí, pregúntame, dime lo que tú quieras.", "Dime lo que tú quieras",
    "Yes, please tell me if you can hear me", "She asked, please tell me your name.",
    "No me puedes decir eso.", "Ayer me dijo que por favor le explicara todo.",
):
    assert not es_consulta(texto), texto
assert not es_consulta("¿Me puedes decir si se ve mi pantalla?")
assert es_consulta("Dime si ves un problema en el diseño")
assert es_consulta("Yes, please tell me if you can see a race condition")

for texto in ("Did you ship the API", "Have you worked with Kafka",
              "Well, did you lead the team", "I was like, what is this? Have you seen that bug"):
    assert es_consulta(texto), texto
for texto in ("Did you know that the build passed", "Did you hear me", "Have you got my screen",
              "I asked, did you finish", "They have you on call"):
    assert not es_consulta(texto), texto

# Las comprobaciones del canal se filtran como frases completas.
for texto in (
    "Can everybody see my screen?", "Can everyone hear us now?",
    "Did you hear me?", "Could you all see the screen?", "Have you got my audio now?",
    "¿Todos pueden ver mi pantalla?", "¿Pueden todos escucharme bien?",
    "¿Me oíste?", "¿Nos escucharon?", "¿Todos me escuchan?",
    "What I mean is that…", "Well, what we meant was that we shipped early.",
    "Lo que quiero decir es que queda trabajo.", "Who knew, it just worked",
    "Who would have thought, it worked", "Quién lo diría, ya funciona.",
    "Dime lo que quieras", "Nomás dime lo que tú gustes", "Tell me whatever you want.",
    "Please tell us anything you like.",
):
    assert not es_consulta(texto), texto

for texto in (
    "Did you hear me mention the timeout?", "Who knew about the incident",
    "Can everybody see my screen? What is wrong with this query?",
    "¿Me oíste explicar el algoritmo?", "¿Todos me escuchan? ¿Qué cambiarían?",
    "What I mean is that… How do you handle errors?",
    "Dime lo que quieras mejorar", "Tell me what you want to change",
    "Who knew, it worked. Why did it work?",
):
    assert es_consulta(texto), texto

for texto in (
    "Do you know how X works", "Does anyone know why the service failed",
    "Sabes cómo funciona X", "Alguien sabe si hay un índice",
    "Is it possible to…", "Would it be possible to avoid this lock",
    "Es posible cambiar el orden", "Sería posible hacerlo en una pasada",
    "I'm curious how you handled…", "I’m just curious why you chose that",
    "Me da curiosidad cómo resolviste el conflicto", "Tengo curiosidad por saber si funcionó",
    "Oye, una duda, cómo le hicieron para…", "Tengo una pregunta, por qué Rust",
    "Okay, quick question, how does it scale",
    "Ahora hazlo sin…", "Ahora resuélvelo usando una cola", "Inténtalo con dos hilos",
    "Now do it without recursion", "Try again with less memory",
    "Can everybody see my screen? I'm curious how you handled the timeout",
    "Dime lo que quieras. Ahora hazlo sin memoria extra",
):
    assert es_consulta(texto), texto

for texto in (
    "I know how X works", "Ya sabes cómo trabajo", "It is possible to optimize this",
    "Es posible que termine mañana", "Sería posible en otro proyecto",
    "I'm curious about the team", "Tengo curiosidad por el tema",
    "Oye, una duda quedó pendiente", "A quick question came up",
    "I can do it without help", "Ahora lo hago sin ayuda",
    "She said, do you know how X works", "Me dijo, ahora hazlo sin librerías",
):
    assert not es_consulta(texto), texto
for texto in ("Sabes cómo", "Sabes como que no quedó claro", "Sabes que está listo"):
    assert not es_consulta(texto), texto

# Ejercicios de hoja de cálculo: se piden como órdenes, casi nunca con entonación de pregunta.
for texto in (
    "Quiero que saques el promedio de la columna C solo para los de la región Norte.",
    "En Excel, calcula el porcentaje de crecimiento entre enero y febrero.",
    "Ahora ponle formato condicional para que los negativos salgan en rojo.",
    "Agrega una columna que diga aprobado si la calificación es mayor a 70.",
    "Te voy a pedir que cruces las dos hojas y me digas qué clientes faltan.",
    "Create a column that flags orders over one thousand dollars.",
    "I want you to calculate the average for each department.",
    "Now highlight the duplicates in column A.",
    "Please split the full name into first and last name.",
    "Muy bien. Ahora filtra la tabla por región.", "Tienes que sumar las ventas de cada vendedor",
    "Vas a crear una tabla dinámica con los pedidos", "You need to add a row with the totals",
    "Ahora solo los de la región Norte.", "Ahora lo mismo, pero con las ventas de marzo",
    "Now just the ones from the North region", "Now do the same for each month",
):
    assert es_consulta(texto), texto

# Contar lo que se hace en una hoja no es pedirlo.
for texto in (
    "Agregamos una columna con los totales", "En Excel tenemos las ventas de cada mes",
    "Ella dijo, agrega una columna", "Yo quería que la tabla saliera completa",
    "Cuenta la leyenda que había un rey", "Suma y sigue", "Ahora solo falta que llegue Ana",
    "Ahora solo los fines de semana salgo a correr",
    "We created a pivot table last week", "I usually sort the table by date",
    "She said, add a column", "Put your cards on the table", "Now only the weekends are free",
    "Get a table for two", "Let's sum up the meeting",
):
    assert not es_consulta(texto), texto
