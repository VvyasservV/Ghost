"""Audio local por turnos. El cierre de stdin pertenece a la UI y detiene la sesión."""
from array import array
import asyncio
import base64
import io
import wave
from collections import deque
import ctypes as ct
import json
import os
from pathlib import Path
import re
import time
import resource
import struct
import sys

P4 = Path(os.getenv("GHOST_P4", Path.home() / "ghost-p4"))
WHISPER = P4 / "src/whisper.cpp"
SILERO = WHISPER / "models/for-tests-silero-v6.2.0-ggml.bin"
MOTOR = Path(__file__).resolve().parents[2] / "target/p4-local/motor"
FUENTES = ("sistema", "micro")
BLOQUE = 1024  # 512 muestras a 16 kHz, 32 ms

# Un inicio débil puede preceder a la confirmación. El umbral de activación
# no cambia y cada canal conserva exclusivamente sus propios bloques.
PREVIO = 12          # 384 ms
PREVIO_MAXIMO = 40   # 1280 ms

PLAZO_SALIDA = 5     # s para encontrar otra salida de audio antes de avisar

def elegir_fuentes(canales, salida, entrada, fuentes):
    """Fijar los nombres al iniciar. Un monitor nunca puede ser Micrófono."""
    tabla = {f["name"]: f.get("properties", {}) for f in fuentes}
    elegidas = {}
    if "sistema" in canales:
        monitor = salida + ".monitor"
        if not salida or tabla.get(monitor, {}).get("device.class") != "monitor":
            raise Fin("fuente")
        elegidas["sistema"] = monitor
    if "micro" in canales:
        props = tabla.get(entrada, {})
        if (not entrada or entrada.endswith(".monitor") or
                props.get("device.class") == "monitor" or
                props.get("media.class") not in ("Audio/Source", "Audio/Source/Virtual")):
            raise Fin("fuente")
        elegidas["micro"] = entrada
    if len(set(elegidas.values())) != len(canales):
        raise Fin("fuente")
    return elegidas


def emitir(tipo, **datos):
    print(json.dumps(dict(tipo=tipo, **datos)), flush=True)

class Fin(Exception):
    pass

class Contexto(ct.Structure):
    _fields_ = [('hilos', ct.c_int), ('gpu', ct.c_bool), ('dispositivo', ct.c_int)]

class Detector:
    """Un estado recurrente independiente por fuente en whisper.cpp c331e9c."""
    def __init__(self):
        lib = ct.CDLL(str(WHISPER / "build-vulkan/bin/libwhisper.so"))
        def api(nombre, retorno, *args):
            fn = getattr(lib, 'whisper_vad_' + nombre)
            fn.argtypes, fn.restype = args, retorno
            return fn
        ptr = ct.POINTER(ct.c_float)
        self.detectar = api("detect_speech_no_reset", ct.c_bool, ct.c_void_p, ptr, ct.c_int)
        self.prob = api("probs", ptr, ct.c_void_p)
        self.free = api("free", None, ct.c_void_p)
        init = api("init_from_file_with_params", ct.c_void_p, ct.c_char_p, Contexto)
        reiniciar = api("reset_state", None, ct.c_void_p)
        self.ctx = init(os.fsencode(SILERO), Contexto(1, False, 0))
        if not self.ctx:
            raise Fin("motor")

        # La API continua reutiliza el estado LSTM. Empezar en cero por canal.
        reiniciar(self.ctx)

    def __call__(self, pcm):
        muestras = (ct.c_float * 512)(*(v / 32768 for v in struct.unpack("<512h", pcm)))
        if not self.detectar(self.ctx, muestras, 512):
            raise Fin("motor")
        return self.prob(self.ctx)[0]

    def cerrar(self):
        self.free(self.ctx)

# Solo sonidos aislados. No borrar palabras de una frase ni respuestas cortas.
RELLENO = re.compile(r"m{2,}|h+m{2,}|e+h+|a+h+|u+h+|u+m+|e+m{2,}", re.I)

def solo_relleno(texto):
    palabras = re.findall(r"[\w]+", texto)
    return bool(palabras) and all(RELLENO.fullmatch(p) for p in palabras)

# Reglas locales por palabras. Pueden omitir consultas o confundir una frase con una.
INICIO = (r"^\W*(?:(?:bueno|ok|okay|entonces|a ver|oye|y|pues|perfecto|muy bien|"
          r"so|now|and|well|great|perfect|alright|all right)\W+)*")
PREGUNTA = re.compile(r"[¿?]|" + INICIO + r"(?:(?:(?:por|para|con|en|de|a) )?(?:qué|cuál(?:es)?|quién(?:es)?)|"
    r"cómo|dónde|cuándo|cuánt[oa]s?|cuéntame|expl[ií]ca(?:me|nos)?|descr[ií]be(?:me|nos)?|"
    r"what|why|how|when|where|which|who|(?:can|could|would) you|tell me|explain|describe)\b", re.I)
PETICION = re.compile(r"\b(?:implement[ae]|escrib[ea]|program[ae]|diseñ[ae]|resuelv[ea]|optimi[cz]e|optimiza|"
    r"calcul[ae]|compar[ae]|dime|digas|expliques|muéstr[ae](?:me|nos)|haz(?:me)?|hagas|"
    r"implement|write|design|solve|optimize|compute|compare|show me|walk me through)\b", re.I)
TECNICO = re.compile(r"\b(?:algoritmos?|funci[oó]n(?:es)?|c[oó]digo|programa|clases?|objetos?|arreglos?|listas?|"
    r"pilas?|colas?|[aá]rbol(?:es)?|grafos?|diccionarios?|matri(?:z|ces)|cadenas?|complejidad|recursi(?:ón|v[oa])|"
    r"bases? de datos|consultas?|tablas?|servidor(?:es)?|redes|hilos?|memoria|sistemas?|modelos?|"
    r"algorithms?|functions?|code|class(?:es)?|objects?|arrays?|lists?|stacks?|queues?|trees?|graphs?|"
    r"strings?|complexity|recursi(?:on|ve)|databases?|quer(?:y|ies)|tables?|servers?|threads?|memory|"
    r"systems?|models?|api|sql|python|java|javascript|rust|docker|kubernetes|git|aws|linux)\b", re.I)

# Sin tilde, limitar «como» a esta pregunta. «Como te decía» sigue siendo narración.
PROGRESO = re.compile(INICIO + r"como\s+te\s+est[aá]\s+yendo\b(?!\s+(?:bien|mal|mejor|peor)\b)", re.I)

# Invitaciones a hablar, comunes en entrevistas. Cuentan al principio de cualquier frase del turno.
INVITACION = re.compile(INICIO + r"(?:h[aá]bl[ae](?:me|nos)|cu[eé]nt[ae](?:me|nos)|plat[ií](?:ca|que)(?:me|nos)|(?:me |nos )?podr[ií]as|"
    r"(?:me|nos) gustar[ií]a (?:saber|conocer|escuchar|que (?:me|nos))|(?:quisiera|quiero) (?:saber|conocer)|"
    r"dame (?:un|otro|alg[uú]n) ejemplo|"
    r"tell (?:me|us)|give (?:me|us)|(?:please )?walk (?:me|us) through|talk about|"
    r"let'?s talk about (?:your|you|a time)|i(?:'d| would) (?:like|love) (?:to (?:know|hear)|you to))\b", re.I)

# Frases completas de cortesía o de prueba de sonido. Llevan «?», pero no esperan una respuesta preparada.
_ES = (r"(?:(?:(?:s[ií]|todos|todas) )?(?:me|nos) (?:escuchan?|escuchas|oyen?|oyes|ven?|ves|copian?)|"
       r"(?:me|nos) (?:escucharon|escuchaste|oyeron|o[ií]ste)|"
       r"(?:(?:todos|todas) (?:pueden|pudieron)|(?:pueden|pudieron) (?:todos|todas)) "
       r"(?:ver (?:mi|la) pantalla|(?:o[ií]r|escuchar|ver)(?:me|nos))|"
       r"se (?:escucha|oye|ve|alcanza a (?:ver|o[ií]r|escuchar))(?: (?:mi|la) (?:pantalla|voz))?|"
       r"(?:ya )?(?:pueden|puedes|alcanzan a|alcanzas a) (?:ver|o[ií]r|escuchar)(?:me|nos)?(?: (?:mi|la) (?:pantalla|voz))?|"
       r"est[aá](?:n|s)? (?:ah[ií]|listos?|lista)|(?:todo|vamos) bien|qu[eé] tal|c[oó]mo (?:est[aá](?:n|s)?|(?:te|les|le) va)|"
       r"de acuerdo|vale|sale|va|verdad|cierto|correcto|listos?|lista|perd[oó]n|mande|qu[eé]|s[ií]|no|s[ií] o no|"
       r"(?:me |nos )?(?:puedes|podr[ií]as|pueden|podr[ií]an) (?:por favor )?(?:repetir(?:lo|me)?(?: (?:la pregunta|eso))?|"
       r"compartir (?:tu |la )?pantalla|hablar m[aá]s (?:fuerte|alto|despacio|lento)|"
       r"(?:prender|encender|apagar|activar) (?:tu |el |la )?(?:c[aá]mara|micr[oó]fono|micro)|"
       r"esperar(?:me)?(?: un (?:momento|segundo|minuto))?|dar(?:me)? un (?:momento|segundo|minuto)))"
       r"(?: (?:bien|todos|todas|ah[ií]|ahora|ya|hoy|por favor))*")
_EN = (r"(?:(?:can|could|do) you (?:hear|see) (?:that|this)|"
       r"(?:can|could|do|does|did) (?:you(?: all)?|everyone|everybody|anyone|anybody) "
       r"(?:still )?(?:hear|see) (?:me|us|my screen|the screen|my audio)|"
       r"have you (?:all )?got (?:my audio|my screen)|"
       r"(?:it|this|that|everything) (?:works?|is working|looks good|sounds good|makes sense)|(?:does (?:that|this|it) )?make sense|"
       r"is (?:that|this|everything) (?:ok|okay|fine|all right|alright)|how are you(?: doing)?|how'?s it going|"
       r"are you (?:there|ready|with (?:me|us))|ready|all good|right|okay|ok|yeah|yes|no|sorry|pardon|huh|really|you know|what|"
       r"(?:can you )?(?:just )?give (?:me|us) (?:a|one|just a) (?:quick )?(?:second|sec|minute|moment)|"
       r"(?:can|could|would) you (?:please )?(?:share your screen|speak up|repeat(?: (?:that|the question|yourself))?|mute|unmute|"
       r"turn (?:on|off) your (?:camera|mic|microphone)|give (?:me|us) (?:a|one) (?:second|sec|minute|moment)))"
       r"(?: (?:ok|okay|fine|well|clearly|now|today|to you|please|all right|alright|right|yeah))*")
CORTESIA = re.compile(rf"(?:{_ES}|{_EN})", re.I)
_INICIO_LIMPIO = re.compile(r"(?:(?:bueno|entonces|a ver|oye|hola|y|so|and|well|hi|hello) )+")

def frases(texto):
    return [f for f in re.findall(r"[^.?!…]+[.?!…]*", texto) if re.search(r"\w", f)]

def es_cortesia(frase):
    limpia = " ".join(re.findall(r"[\w']+", frase.lower().replace("’", "'")))
    return bool(CORTESIA.fullmatch(limpia) or CORTESIA.fullmatch(_INICIO_LIMPIO.sub("", limpia, count=1)))

# Eliminar solo el pasaje referido. Otra pregunta puede seguir en el mismo turno.
# Sin comillas, la cita termina al cerrar la primera frase.
_CITA = re.compile(
    r"\b(?:(?:(?:i|he|she|we|they) (?:was|were) like|"
    r"asked(?: me| us| him| her)?|said|says|preguntó|preguntaron|dije|dijo|dijeron|"
    r"la pregunta (?:era|fue)|the question was)\b\s*"
    r'(?:[:,]?\s*(?:«[^»]*»|“[^”]*”|"[^"]*")|'
    r"(?:[:,¿]|(?:what|why|when|how|where|who|can you|do you)\b)[^.?!]*[.?!]*)|"
    r"(?:was|were) like asking\b[^.?!]*[.?!]*)", re.I)
_MULETILLA = re.compile(
    r"(?:^|[,;:]\s*|\s+¿)¿?(?:sabes(?: c[oó]mo)?|you know(?: what i mean| like)?)\s*\?$", re.I)
_COLETILLA = re.compile(r"\s*,?\s*¿?no\s*\?$", re.I)
_COMENTARIO = re.compile(r"\b(?:siento (?:como )?que|es como cuando|creo que|me parece que)\b", re.I)


# Reconocer la petición al inicio de una frase, no en mitad de una narración.
_PEDIR = re.compile(
    INICIO + r"(?:(?:para (?:empezar|cerrar|terminar)|antes de seguir|"
    r"a lo mejor|t[uú]|por favor|nom[aá]s|solo|yes|please)\W+)*"
    r"(?:dime|(?:me|nos) puedes (?:decir|contar|explicar)|"
    r"cu[eé]ntame|tell (?:me|us)|walk (?:me|us) through)\b", re.I)
_SIN_RESPUESTA = re.compile(
    r"lo que (?:t[uú] )?(?:quieras|gustes)|(?:whatever|anything) you (?:want|like)|"
    r"(?:si )?(?:(?:me |nos )(?:oyes|escuchas|ves)|se (?:oye|escucha|ve)(?: (?:mi |la )?pantalla)?)"
    r"(?: bien| ahora)*|(?:if|whether) you can (?:hear|see) (?:me|us|my screen)(?: now| okay)*", re.I)

# Sin signos, exigir otra palabra y descartar fórmulas de sonido y de relleno.
_AUXILIAR = re.compile(
    INICIO + r"(?:did|have) you\s+(?!know that\b|(?:all )?(?:got|seen) (?:my|the) (?:screen|audio)\b|"
    r"(?:hear|see) (?:me|us)\b)\w+", re.I)


# Evitar que «what» o «who» conviertan una explicación en pregunta.
_DECLARACION = re.compile(
    INICIO + r"(?:what (?:i|we) (?:mean|meant) (?:is|was)(?: that)?\b|"
    r"lo que (?:quiero|queremos|quise) decir es\b|"
    r"(?:who (?:knew|would have thought)|qui[eé]n (?:lo dir[ií]a|lo hubiera dicho))(?:\s*[,;:]|$))", re.I)


# Preguntas indirectas y cambios de consigna que suelen llegar sin signos.
_SEGUIMIENTO = re.compile(
    INICIO + r"(?:"
    r"(?:do you know|does anyone know|do you happen to know) (?:how|why|what|where|when|if|whether)\b|"
    r"(?:sabes|saben|alguien sabe) (?:c[oó]mo|por qu[eé]|qué|dónde|cuándo|si)\s+(?!que\b)\w|"
    r"(?:is it|would it be) possible to\b|"
    r"(?:es posible|ser[ií]a posible|se puede) \w+(?:ar|er|ir)(?:lo|la|los|las|se)?\b|"
    r"(?:i['’]m|i am|we['’]re|we are) (?:just )?curious (?:about )?(?:how|why|what|where|when|if|whether)\b|"
    r"(?:me da|tengo|tenemos) curiosidad (?:por )?(?:saber )?(?:c[oó]mo|por qu[eé]|qu[eé]|si)\b|"
    r"(?:tengo )?una (?:duda|pregunta)\W+(?:c[oó]mo|por qu[eé]|qu[eé]|cu[aá]l|cu[aá]ndo|d[oó]nde)\b|"
    r"(?:a )?quick question\W+(?:how|why|what|when|where|which)\b|"
    r"(?:ahora )?(?:hazlo|hazla|resu[eé]lvelo|int[eé]ntalo|rep[ií]telo) (?:sin|con|usando)\b|"
    r"(?:do (?:it|that)|solve it|try (?:it|again)|repeat it) (?:without|with|using)\b"
    r")", re.I)


# Ejercicios de hoja de cálculo: una orden al inicio de la frase y algo propio de la hoja cerca.
# «Agregamos una columna» o «usamos Excel» son narración y no cuentan.
_HOJA_LUGAR = (
    r"(?:(?:ahora|luego|despu[eé]s|tambi[eé]n|por favor|lo que necesito es|then|next|also|please|go ahead and|"
    r"(?:en|in) (?:excel|google sheets|(?:la|esta|otra|the|this|another) (?:hoja|tabla|sheet|table)|"
    r"(?:la |the )?(?:columna|celda|fila|column|cell|row) \w+))\W+)*")
_HOJA_ORDEN = (
    # «agrega», «ponle»
    r"(?:(?:agreg(?:a|ue)|añad[ea]|pon(?:ga)?|crea|inserta|calcul[ae]|saca|suma|cuenta|cruza|resalta|marca|colorea|"
    r"ordena|filtra|separa|divide|combina|junta|elimina|borra|quita|reemplaza|busca|trae|arma|genera|haz|usa|rellena|"
    r"completa|aplica|fija|bloquea|convierte|redondea|concatena|extrae|agrupa|multiplica|resta)"
    r"(?:me|le|les|lo|la|los|las|nos)?|"
    # «quiero que saques», «me gustaría que calcularas»
    r"(?:(?:quiero|necesito|me gustar[ií]a|quisiera|te (?:voy a pedir|pido)) )?que (?:me |nos |le |les )?"
    r"(?:agregu|añad|pong|cre|insert|calcul|saqu|sum|cuent|cruc|resalt|marqu|orden|filtr|separ|divid|combin|junt|elimin|"
    r"borr|quit|reemplac|busqu|traig|arm|gener|hag|us|rellen|complet|apliqu|fij|bloque|conviert|redonde|extraig|agrup|"
    r"multipliqu|rest)(?:[ea]s|aras|ieras)|"
    # «tienes que sumar», «vas a crear»
    r"(?:tienes que|vas a|necesitas) (?:agregar|añadir|poner|crear|insertar|calcular|sacar|sumar|contar|cruzar|resaltar|"
    r"marcar|ordenar|filtrar|separar|dividir|combinar|juntar|eliminar|borrar|quitar|reemplazar|buscar|traer|armar|"
    r"generar|hacer|usar|rellenar|completar|aplicar|fijar|convertir|redondear|extraer|agrupar|multiplicar|restar)"
    r"(?:le|les|lo|la)?|"
    # «add», «I want you to calculate», «let's filter»
    r"(?:(?:i (?:want|need)|i['’]d like|i would like) you to |let['’]?s |you(?:['’]ll| will)? (?:need|have) to )?"
    r"(?:add|create|insert|build|make|calculate|compute|sum|count|find|pull|look up|highlight|flag|colou?r|mark|sort|"
    r"filter|split|separate|merge|combine|remove|delete|replace|fill|drag|apply|use|format|convert|round|extract|group|"
    r"lock|freeze|multiply|subtract|divide))\b")
_HOJA_OBJETO = (
    r"(?<!\ben )(?<!\bin )\b(?:excel|google sheets|hojas?|columnas?|filas?|celdas?|f[oó]rmulas?|tablas?|gr[aá]fic[oa]s?|"
    r"formato condicional|buscar[vx]|promedios?|porcentajes?|duplicad[oa]s|repetid[oa]s|(?:sub)?total(?:es)?|ventas|"
    r"encabezados?|lista desplegable|nombre y (?:el )?apellido|"
    r"por (?:mes|a[ñn]o|trimestre|regi[oó]n|vendedora?|cliente|departamento|producto|categor[ií]a)|"
    r"(?:spread)?sheets?|columns?|rows?|cells?|formulas?|tables?|charts?|conditional formatting|[vx]lookup|average|"
    r"percentages?|duplicates?|(?:sub)?totals?|sales|revenue|headers?|drop-?down|first and last name|"
    r"(?:by|per|for each|each) (?:month|year|quarter|region|customer|client|department|product|category))\b")
# Cambios sobre la misma hoja, casi siempre sin verbo: «ahora solo los de Norte».
_HOJA_CAMBIO = (
    r"(?:ahora|now)\W+(?:(?:s[oó]lo|solamente|nada m[aá]s|[uú]nicamente)(?: (?:para|con))? (?:los|las|el|la) (?:de|del|que)|"
    r"(?:haz )?lo mismo\W+(?:pero|por|para|con|en)|(?:just|only) (?:for the|(?:for )?(?:the ones|those))|"
    r"(?:do )?the same\W+(?:but|for|by|with))\b")
_HOJA = re.compile(INICIO + rf"(?:{_HOJA_LUGAR}{_HOJA_ORDEN}[^.?!]{{0,90}}?{_HOJA_OBJETO}|{_HOJA_CAMBIO})", re.I)


def frases_utiles(texto):
    for frase in frases(_CITA.sub(". ", texto)):
        frase = _MULETILLA.sub("", frase.strip()).strip()
        # Una confirmación sobre la experiencia del oyente ("trabajaste
        # con X, ¿no?") sí pide respuesta. Limitar el filtro a comentarios.
        if _COMENTARIO.search(frase):
            frase = _COLETILLA.sub("", frase)
        if "?" not in frase and "¿" not in frase and _DECLARACION.match(frase):
            continue
        if frase and not es_cortesia(frase):
            yield frase


def es_consulta(texto):
    """Una pregunta, una invitación a hablar o una petición técnica dicha sin entonación de
    pregunta. Las frases de cortesía del turno no cuentan."""
    utiles = []
    for frase in frases_utiles(texto):
        peticion = _PEDIR.match(frase)
        if peticion:
            objeto = frase[peticion.end():].strip(" ¿?.,!…")
            if _SIN_RESPUESTA.fullmatch(objeto):
                continue
            return True
        if _AUXILIAR.match(frase) or _SEGUIMIENTO.match(frase) or _HOJA.match(frase):
            return True
        if PREGUNTA.search(frase) or INVITACION.search(frase) or PROGRESO.search(frase):
            return True
        utiles.append(frase)
    resto = " ".join(utiles)
    return bool(PETICION.search(resto) and TECNICO.search(resto))

class AudioAuto:
    """Posiciones absolutas en bytes de PCM16 mono, sin depender del reloj de Whisper."""
    CAPACIDAD = 15 * 32000

    def __init__(self):
        self.buf = bytearray(self.CAPACIDAD)
        self.fin = 0

    def agregar(self, datos):
        pos = self.fin % self.CAPACIDAD
        n = min(len(datos), self.CAPACIDAD - pos)
        self.buf[pos:pos+n] = datos[:n]
        self.buf[:len(datos)-n] = datos[n:]
        self.fin += len(datos)

    def recorta(self, inicio):
        """El principio de la intervención ya no cabe en el anillo."""
        return inicio < self.fin - self.CAPACIDAD

    def wav(self, inicio, ultima):
        # El inicio ya incluye exactamente el margen que recibió Whisper.
        desde = max(0, inicio, self.fin - self.CAPACIDAD)
        if ultima <= desde or self.fin <= desde:
            return ""
        pos = desde % self.CAPACIDAD
        longitud = self.fin - desde
        n = min(longitud, self.CAPACIDAD - pos)
        with io.BytesIO() as salida:
            with wave.open(salida, "wb") as w:
                w.setparams((1, 2, 16000, longitud // 2, "NONE", ""))
                vista = memoryview(self.buf)
                w.writeframesraw(vista[pos:pos+n])
                if n < longitud:
                    w.writeframesraw(vista[:longitud-n])
            return base64.b64encode(salida.getvalue()).decode("ascii")

    def borrar(self):
        self.buf[:] = bytes(self.CAPACIDAD)
        self.fin = 0


class Consultas:
    """Junta los turnos desde la primera consulta y los entrega tras la pausa."""
    ESPERA = 1.5
    LIMITE = 4000

    def __init__(self):
        self.texto = ""

    def agregar(self, texto):
        if self.texto or es_consulta(texto):
            self.texto = f"{self.texto} {texto}".strip()[-self.LIMITE:]

    def tomar(self, ultima_voz, ahora):
        if not self.texto or ahora - ultima_voz < self.ESPERA:
            return None
        texto, self.texto = self.texto, ""
        return texto

class Recientes:
    """Lo que dijo el sistema antes de la pregunta: el planteamiento suele llegar en turnos aparte.
    Vive en memoria, solo sale junto con una consulta y nunca incluye el micrófono."""
    VENTANA = 60     # s antes del primer turno de la consulta
    LIMITE = 2000    # caracteres; se conservan los turnos más cercanos

    def __init__(self):
        self.turnos = deque(maxlen=60)
        self.consulta = []

    def agregar(self, texto, instante, en_consulta):
        (self.consulta if en_consulta else self.turnos).append((instante, texto))

    def tomar(self, ahora):
        """El contexto de la consulta que sale. Sus propios turnos pasan a ser contexto de la siguiente."""
        desde = (self.consulta[0][0] if self.consulta else ahora) - self.VENTANA
        salida, total = [], 0
        for instante, texto in reversed(self.turnos):
            if instante < desde or total + len(texto) > self.LIMITE:
                break
            if all(es_cortesia(f) for f in frases(texto)):
                continue
            salida.append(texto)
            total += len(texto)
        self.turnos.extend(self.consulta)
        self.consulta = []
        return salida[::-1]

class Idiomas:
    def __init__(self):
        self.ultimo = {}

    def pista(self, canal, instante):
        idioma, antes = self.ultimo.get(canal, ("", -100))
        if 0 <= instante - antes <= 8:
            return {"es": b"s", "en": b"e"}.get(idioma, b"-")
        return b"-"

    def aceptar(self, canal, instante, idioma, fiable, texto):
        if not texto.strip() or solo_relleno(texto):
            return False
        if fiable and idioma in ("es","en") and len(texto.split()) >= 3:
            self.ultimo[canal] = (idioma, instante)
        return True

SILENCIO_DIGITAL = 8  # 256 ms de ceros consecutivos
ANTICIPO = 14        # 448 ms de pausa para empezar a transcribir antes del cierre

class Turnos:
    def __init__(self):
        self.pre = deque(maxlen=PREVIO_MAXIMO)
        self.previos = 0
        self.audio = []
        self.voz = self.silencio = 0
        self.cola_silenciosa = 0

    def espera(self):
        # Una pausa tras unas pocas sílabas suele ser una vacilación.
        return 46 if self.voz < 40 else 40

    def agregar(self, bloque, p):
        if not self.audio:
            if p < .5:
                self.pre.append((bloque, p))
                return
            # Retroceder hasta el primer indicio débil, con margen antes
            # de él. Las señales débiles solas nunca abren un turno.
            indicio = next((i for i, (_, prob) in enumerate(self.pre)
                            if prob >= .35), len(self.pre))
            self.audio = [b for b, _ in self.pre][max(0, indicio-PREVIO):]
            self.previos = len(self.audio)
            self.pre.clear()
        self.audio.append(bloque)
        if p >= .5:
            self.voz += 1
            self.silencio = 0
        elif p < .35:
            self.silencio += 1
        # Cerca del límite busca una pausa antes de cortar dentro de una palabra.
        pausa_larga = len(self.audio) >= 344 and self.silencio >= 10
        if self.silencio >= self.espera() or pausa_larga or len(self.audio) >= 375:
            self.cola_silenciosa = self.silencio
            turno = b"".join(self.audio) if self.voz >= 8 else None
            self.audio = []
            self.voz = self.silencio = 0
            return turno

def continuar(audio, faltan):
    """Alarga la pausa con su propio ruido de fondo, de ida y vuelta para que no haya saltos.
    Con ceros, Whisper tardaba casi el triple en algunos turnos."""
    fondo = array("h", b"".join(audio[-8:]))
    vuelta = fondo[::-1]
    return b"".join((fondo if i % 2 else vuelta).tobytes() for i in range(-(-faltan // 8)))[:faltan * BLOQUE]

class MotorLocal:
    """Un lector por tubería. Solo se publica el resultado del turno confirmado."""
    def __init__(self, proceso, grupo, idiomas):
        self.proceso = proceso
        self.grupo = grupo
        self.idiomas = idiomas
        self.pendiente = None    # (pista, PCM hasta el anticipo, tamaño al cierre, tarea)
        self.confirmado = None   # el turno cerrado que el anticipo sí cubre
        self.digital = False
        self.ocupado = False

    def olvidar(self):
        """Cambió la salida: el anticipo ya no corresponde a ningún turno. Si Whisper sigue con él,
        se conserva hasta drenar su respuesta, porque la tubería solo admite una lectura."""
        self.confirmado = None
        if self.pendiente and self.pendiente[-1].done():
            self.descartar_anticipo()

    async def ejecutar(self, pista, datos):
        p = self.proceso
        p.stdin.write(pista + struct.pack("<I", len(datos)) + datos)
        await asyncio.wait_for(p.stdin.drain(), 5)
        linea = await asyncio.wait_for(p.stdout.readline(), 40)
        if not linea:
            raise Fin("motor")
        return linea

    def anticipar(self, turno):
        if (self.ocupado or self.confirmado is not None or turno.voz < 8
                or turno.silencio not in (SILENCIO_DIGITAL, ANTICIPO)):
            return
        faltan = turno.espera() - turno.silencio
        if len(turno.audio) + faltan >= 344:
            return
        digital = turno.silencio == SILENCIO_DIGITAL
        if digital:
            # Solo adelantamos con silencio digital. Para el ruido seguimos
            # esperando los 14 bloques y continuamos el fondo como antes.
            if self.pendiente or any(any(b) for b in turno.audio[-SILENCIO_DIGITAL:]):
                return
        elif self.pendiente and not self.digital and not self.pendiente[-1].done():
            return
        voz = b"".join(turno.audio)
        pista = self.idiomas.pista("sistema", time.monotonic() + faltan * .032)
        entrada = voz + continuar(turno.audio, faltan)
        anterior = None
        if self.pendiente and self.digital:
            # A los 448 ms comprobar también el ruido y la pista de idioma.
            previa, prefijo, tamano, anterior = self.pendiente
            self.digital = False
            if pista == previa and voz == prefijo and len(entrada) == tamano:
                return
        if digital:
            # El cierre también verifica los seis bloques que aún no llegaron,
            # incluso si el micrófono ocupa el motor al llegar al bloque 14.
            voz = entrada[:len(voz) + (ANTICIPO - SILENCIO_DIGITAL) * BLOQUE]

        async def transcribir():
            if anterior is not None:
                await anterior  # Una única lectura simultánea por tubería.
            return await self.ejecutar(pista, entrada)

        tarea = self.grupo.create_task(transcribir())
        self.pendiente = (pista, voz, len(entrada), tarea)
        self.digital = digital

    def cerrar(self, datos):
        """El turno del sistema terminó. El anticipo vale si después solo hubo pausa: cualquier
        voz, aunque sea débil, alarga el turno, y entonces el tamaño ya no coincide."""
        if self.pendiente and self.confirmado is None:
            _, voz, tamano, _ = self.pendiente
            if len(datos) == tamano and datos.startswith(voz):
                self.confirmado = datos

    def recoger(self, datos, pista):
        """Solo retira una respuesta terminada, sin leer otra vez la tubería."""
        if self.pendiente and self.confirmado is datos:
            previa, _, _, tarea = self.pendiente
            if previa == pista and tarea.done():
                self.descartar_anticipo()
                return tarea.result()
        return None

    def descartar_anticipo(self):
        self.pendiente = self.confirmado = None
        self.digital = False

    async def transcribir(self, canal, datos, instante):
        self.ocupado = True
        try:
            pista = self.idiomas.pista(canal, instante)
            if self.pendiente:
                # Drenar siempre la respuesta antes de escribir otra orden.
                await self.pendiente[-1]
                if canal == "sistema":
                    linea = self.recoger(datos, pista)
                    if linea is not None:
                        return linea
                    self.descartar_anticipo()
            return await self.ejecutar(pista, datos)
        finally:
            self.ocupado = False


class ColaTurnos:
    """FIFO de un solo consumidor. El micro no desplaza turnos del sistema."""
    def __init__(self):
        self.turnos = deque()
        self.disponible = asyncio.Event()

    def sistema_pendiente(self):
        return any(t[0] == "sistema" for t in self.turnos)

    def put_nowait(self, turno):
        if len(self.turnos) == 4:
            emitir("retraso")
            micro = next((i for i, t in enumerate(self.turnos) if t[0] == "micro"), None)
            if micro is None and turno[0] == "micro":
                return
            del self.turnos[0 if micro is None else micro]
        self.turnos.append(turno)
        self.disponible.set()

    def descartar_sistema(self):
        self.turnos = deque(t for t in self.turnos if t[0] != "sistema")
        if not self.turnos:
            self.disponible.clear()

    def get_nowait(self):
        turno = self.turnos.popleft()
        if not self.turnos:
            self.disponible.clear()
        return turno

    async def get(self):
        while not self.turnos:
            await self.disponible.wait()
        return self.get_nowait()


class Sesion:
    def __init__(self):
        self.nube = False
        self.local = None
        self.anticipar = os.getenv("GHOST_ANTICIPAR", "1") == "1"
        self.cola = ColaTurnos()
        self.hijos = []
        self.tareas = []
        self.barrera = asyncio.Event()
        self.verificando = asyncio.Lock()
        # Solo el canal del sistema dispara consultas.
        self.audio = None
        self.epoca = 0
        self.tramo = None
        self.consultas = Consultas()
        self.recientes = Recientes()
        self.ultima_voz = 0
        self.hablando = False
        self.corte = 0       # instante del último cambio de salida
        self.cortadas = deque()  # (pregunta, contexto) ya reconocidas al cambiar de salida

    def configurar_audio(self, activo):
        if self.audio is not None:
            self.audio.borrar()
        self.epoca += 1
        self.tramo = None
        self.audio = AudioAuto() if activo and not self.nube else None

    async def iniciar(self, *cmd, entrada=False):
        p = await asyncio.create_subprocess_exec(
            *cmd, stdin=asyncio.subprocess.PIPE if entrada else asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        self.hijos.append(p)
        return p

    async def vigilar(self, lector):
        while linea := await lector.readline():
            m = json.loads(linea)
            if m.get('version') != 1 or m.get('tipo') not in ('estado', 'privacidad_verificada'):
                raise Fin("version")
            if m.get('privacidad') != 'activa':
                raise Fin("pausa")
            if m['tipo'] == 'privacidad_verificada':
                self.barrera.set()
        raise Fin("conexion")

    async def permiso(self):
        # Una verificación cada vez: la respuesta a una no vale para otra.
        async with self.verificando:
            self.barrera.clear()
            self.socket.write(b'{"version":1,"orden":"verificar_privacidad"}\n')
            await self.socket.drain()
            await asyncio.wait_for(self.barrera.wait(), 3)

    async def resolver_fuentes(self, canales):
        async def consultar(*args):
            p = await self.iniciar("/usr/bin/pactl", *args)
            try:
                salida, _ = await asyncio.wait_for(p.communicate(), 3)
            finally:
                await self.terminar(p)
            if p.returncode:
                raise Fin("fuente")
            return salida.decode().strip()

        try:
            salida = await consultar("get-default-sink") if "sistema" in canales else ""
            entrada = await consultar("get-default-source") if "micro" in canales else ""
            fuentes = json.loads(await consultar("-f", "json", "list", "sources"))
            return elegir_fuentes(canales, salida, entrada, fuentes)
        except (OSError, ValueError, TypeError, KeyError, AttributeError, asyncio.TimeoutError) as e:
            raise Fin("fuente") from e

    async def terminar(self, p):
        if p.returncode is None:
            try:
                p.kill()
            except ProcessLookupError:
                pass
            await p.wait()
        if p in self.hijos:
            self.hijos.remove(p)

    async def abrir(self, canal, fuente):
        return await self.iniciar("/usr/bin/parec", "--raw", "--format=s16le",
            "--rate=16000", "--channels=1", "--latency-msec=64",
            "--stream-name=ghost-" + canal,
            "--property=node.dont-reconnect=true",
            "--property=node.dont-move=true",
            "--device=" + fuente)

    async def vigilar_salida(self, cambio):
        """Avisa de los cambios del servidor de audio, entre ellos el de la salida predeterminada."""
        while True:
            # pactl traduce hasta las claves del JSON: con otro idioma, «server» no aparece.
            p = await self.iniciar("/usr/bin/env", "LC_ALL=C", "/usr/bin/pactl", "-f", "json", "subscribe")
            # pactl no dice cuándo empieza a vigilar: comprobar lo que cambió mientras tanto.
            asyncio.get_running_loop().call_later(1, cambio.set)
            try:
                while linea := await p.stdout.readline():
                    if b'"server"' in linea:
                        cambio.set()
            finally:
                await self.terminar(p)
            await asyncio.sleep(1)

    async def nueva_salida(self, limite):
        """La salida predeterminada puede tardar en aparecer. Si no llega, se avisa."""
        while True:
            await self.permiso()
            try:
                return (await self.resolver_fuentes(["sistema"]))["sistema"]
            except Fin:
                if time.monotonic() >= limite:
                    raise Fin("salida")
            await asyncio.sleep(.1)

    def cortar_sistema(self):
        """Descarta el audio de la salida anterior. La época no cambia: es la del permiso de la UI,
        y con otra se rechazarían los clips de la salida nueva."""
        self.corte = time.monotonic()
        self.hablando = False
        self.cola.descartar_sistema()
        if self.local:
            self.local.olvidar()
        self.tramo = None
        if self.audio:
            self.audio.borrar()
        # La pregunta ya reconocida espera su pausa aparte, solo con texto y con el contexto de ahora:
        # ni ella ni su contexto se unen a lo que llegue por la salida nueva.
        if self.consultas.texto:
            self.cortadas.append((self.consultas.texto, self.recientes.tomar(time.monotonic())))
            self.consultas.texto = ""

    async def escuchar_sistema(self, monitor, listo):
        """Captura la salida predeterminada y pasa a la nueva si cambia o se desconecta."""
        cambio = asyncio.Event()
        vigia = asyncio.create_task(self.vigilar_salida(cambio))
        primera, limite = True, 0
        try:
            while True:
                p = await self.abrir("sistema", monitor)
                oido = asyncio.Event()
                captura = asyncio.create_task(self.capturar("sistema", p, oido))
                llega = asyncio.create_task(oido.wait())
                try:
                    while True:
                        aviso = asyncio.create_task(cambio.wait())
                        try:
                            await asyncio.wait({captura, vigia, aviso, *([llega] if llega else [])},
                                               return_when=asyncio.FIRST_COMPLETED)
                        finally:
                            aviso.cancel()
                        if vigia.done():
                            vigia.result()
                        if llega and llega.done():
                            llega = None
                            listo.set()
                            if not primera:
                                emitir("salida")
                            limite = 0
                        if captura.done():
                            error = captura.exception()
                            if str(error) != "fuente" or not isinstance(error, Fin) or not listo.is_set():
                                raise error
                            limite = limite or time.monotonic() + PLAZO_SALIDA
                            if time.monotonic() >= limite:
                                raise Fin("salida")
                            self.cortar_sistema()  # ya no llega voz: que la pausa pueda cumplirse
                            await asyncio.sleep(.1)
                            siguiente = await self.nueva_salida(limite)
                            break
                        if cambio.is_set():
                            cambio.clear()
                            siguiente = await self.nueva_salida(time.monotonic() + PLAZO_SALIDA)
                            if siguiente != monitor:
                                break
                finally:
                    if llega:
                        llega.cancel()
                    captura.cancel()
                    await asyncio.gather(captura, return_exceptions=True)
                    await self.terminar(p)
                self.cortar_sistema()
                monitor, primera = siguiente, False
        finally:
            vigia.cancel()
            await asyncio.gather(vigia, return_exceptions=True)

    async def capturar(self, canal, proceso, listo):
        detector = Detector()
        turnos = Turnos()
        inicio = None
        try:
            while True:
                try:
                    pcm = await asyncio.wait_for(proceso.stdout.readexactly(BLOQUE), 5)
                except (asyncio.TimeoutError, asyncio.IncompleteReadError):
                    raise Fin("fuente")
                listo.set()
                p = detector(pcm)
                abre = not turnos.audio and p >= .5
                turno = turnos.agregar(pcm, p)
                if canal == "sistema" and self.audio is not None:
                    if abre:
                        inicio = (self.epoca, max(0, self.audio.fin - turnos.previos * BLOQUE))
                    self.audio.agregar(pcm)
                    if self.anticipar and self.local and not self.cola.turnos:
                        self.local.anticipar(turnos)
                if canal == "sistema":
                    self.hablando = bool(turnos.audio)
                    if p >= .5:
                        self.ultima_voz = time.monotonic()
                if turno:
                    if canal == "sistema" and self.local:
                        self.local.cerrar(turno)
                    rango = None
                    if canal == "sistema" and self.audio and inicio and inicio[0] == self.epoca:
                        rango = (*inicio, self.audio.fin - turnos.cola_silenciosa * BLOQUE)
                    self.cola.put_nowait((canal, turno, time.monotonic(), rango))
                if not turnos.audio:
                    inicio = None
        finally:
            detector.cerrar()

    def anotar(self, canal, idioma, texto, rango=None):
        emitir("turno", canal=canal, idioma=idioma, texto=texto)
        if canal == "sistema":
            continuacion = bool(self.consultas.texto)
            self.consultas.agregar(texto)
            self.recientes.agregar(texto, time.monotonic(), bool(self.consultas.texto))
            if self.consultas.texto:
                if not rango or rango[0] != self.epoca:
                    self.tramo = None
                elif not continuacion:
                    self.tramo = rango
                elif self.tramo:
                    self.tramo = (*self.tramo[:2], rango[2])

    def por_salir(self):
        """Hay una pregunta reconocida que solo espera la pausa."""
        return bool(self.consultas.texto or self.cortadas)

    def espera_cola(self):
        # Despertar al vencer la pausa, incluso si no llega otro turno.
        if self.por_salir() and not self.hablando and not self.cola.sistema_pendiente():
            falta = self.consultas.ESPERA - (time.monotonic() - self.ultima_voz)
            return min(.1, max(.001, falta))
        return .1

    async def despachar(self):
        # Con un turno abierto o sin transcribir, la frase puede continuar.
        if self.hablando or self.cola.sistema_pendiente():
            return
        if self.cortadas:
            # La misma pausa que las demás. Una por llamada: la siguiente vuelve a comprobarlo todo.
            if time.monotonic() - self.ultima_voz >= self.consultas.ESPERA:
                texto, previos = self.cortadas.popleft()
                await self.permiso()
                emitir("consulta", texto=texto, **({"contexto": previos} if previos else {}))
            return
        if texto := self.consultas.tomar(self.ultima_voz, time.monotonic()):
            tramo, self.tramo = self.tramo, None
            previos = self.recientes.tomar(time.monotonic())
            extra = {}
            if self.audio and tramo and tramo[0] == self.epoca:
                try:
                    clip = self.audio.wav(tramo[1], tramo[2])
                    if clip:
                        extra = {"wav": clip, "epoca": self.epoca}
                        if self.audio.recorta(tramo[1]):
                            extra["recortado"] = True
                except (ValueError, OSError, wave.Error, struct.error, BufferError):
                    pass
            await self.permiso()
            if extra.get("epoca") != self.epoca:
                extra.clear()
            if previos:
                extra["contexto"] = previos
            emitir("consulta", texto=texto, **extra)

    async def gemini(self, pcm):
        # Cada turno se envía una vez. La pausa de privacidad cancela el hijo.
        await self.permiso()
        ruta = Path(__file__).resolve().parents[2]/"ui/qt/gemini.py"
        p = await self.iniciar(sys.executable,"-I","-B",ruta,
                               "--audio" if pcm is not None else "--clave", entrada=True)
        try:
            salida,_ = await asyncio.wait_for(p.communicate(pcm or b""),25)
            datos = json.loads(salida)
        except (ValueError, asyncio.TimeoutError):
            raise Fin("gemini")
        finally:
            if p.returncode is not None:
                self.hijos.remove(p)
        if "error" in datos:
            raise Fin("clave" if "clave" in datos["error"] else "gemini")
        return datos

    async def trabajar(self, canales):
        await self.permiso()
        if self.nube:
            motor = None
            await self.gemini(None)
        else:
            motor = await self.iniciar(MOTOR, "auto", P4/"modelos/ggml-large-v3-turbo-q5_0.bin",
                                       SILERO, "--bilingue", entrada=True)
            if await asyncio.wait_for(motor.stdout.readline(), 45) != b"listo\n":
                raise Fin("motor")
        await self.permiso()
        fuentes = await self.resolver_fuentes(canales)
        await self.permiso()
        idiomas = Idiomas()
        eventos = []
        async with asyncio.TaskGroup() as grupo:
            if motor is not None:
                self.local = MotorLocal(motor, grupo, idiomas)
            for canal in canales:
                evento = asyncio.Event()
                eventos.append(evento)
                if canal == "sistema":
                    grupo.create_task(self.escuchar_sistema(fuentes[canal], evento))
                else:
                    grupo.create_task(self.capturar(canal, await self.abrir(canal, fuentes[canal]), evento))
            for evento in eventos:
                await evento.wait()
            emitir("escuchando")
            while True:
                await self.despachar()
                try:
                    canal, datos, instante, rango = await asyncio.wait_for(self.cola.get(), self.espera_cola())
                except asyncio.TimeoutError:
                    if motor is not None and motor.returncode is not None:
                        raise Fin("motor")
                    continue
                if self.nube:
                    resultado = await self.gemini(datos)
                    await self.permiso()
                    texto = resultado["texto"]
                    viejo = canal == "sistema" and instante <= self.corte
                    if texto and not viejo and not solo_relleno(texto):
                        self.anotar(canal, resultado["idioma"], texto)
                    continue
                if canal == "micro" and (self.local.pendiente or self.por_salir()):
                    linea = await self.transcribir_micro(datos, instante)
                else:
                    linea = await self.local.transcribir(canal, datos, instante)
                await self.publicar_local(canal, instante, rango, linea)

    async def transcribir_micro(self, datos, instante):
        # Solo la tarea del micro usa el motor. El consumidor de la cola puede
        # publicar un anticipo ya calculado y sigue verificando cada permiso.
        grupo = self.local.grupo
        micro = grupo.create_task(self.local.transcribir("micro", datos, instante))
        if self.local.pendiente:
            await self.local.pendiente[-1]
            if not self.cola.turnos and not micro.done() and not self.por_salir():
                aviso = grupo.create_task(self.cola.disponible.wait())
                try:
                    await asyncio.wait((micro, aviso), return_when=asyncio.FIRST_COMPLETED)
                finally:
                    aviso.cancel()
            if self.cola.turnos and self.cola.turnos[0][0] == "sistema":
                canal, pcm, fin, rango = self.cola.turnos[0]
                pista = self.local.idiomas.pista(canal, fin)
                linea = self.local.recoger(pcm, pista)
                if linea is not None:
                    self.cola.get_nowait()
                    await self.publicar_local(canal, fin, rango, linea)

        # Respetar los 1,5 s incluso cuando el micrófono sigue transcribiendo.
        while (not micro.done() and self.por_salir() and not self.hablando
               and not self.cola.sistema_pendiente()):
            falta = self.consultas.ESPERA - (time.monotonic() - self.ultima_voz)
            if falta > 0:
                await asyncio.wait([micro], timeout=falta)
            else:
                await self.despachar()
        return await micro

    async def publicar_local(self, canal, instante, rango, linea):
        if linea == b"sin_voz\n":
            return
        fiable, idioma, repetido, texto = linea.decode().rstrip("\n").split("\t", 3)
        await self.permiso()
        if canal == "sistema" and instante <= self.corte:
            return  # lo que Whisper tenía a medias al cambiar de salida
        if self.local.idiomas.aceptar(canal, instante, idioma, fiable == "1", texto):
            self.anotar(canal, idioma, texto.strip(), rango)

    async def ejecutar(self, canales, cierre):
        rt = Path(os.environ["XDG_RUNTIME_DIR"])
        lector,self.socket = await asyncio.open_unix_connection(str(rt/"ghost/ghostd.sock"))
        try:
            self.socket.write(b'{"version":1,"orden":"suscribir","rol":"monitor"}\n')
            self.tareas = [asyncio.create_task(self.vigilar(lector)),
                           asyncio.create_task(self.trabajar(canales))]
            terminadas,_ = await asyncio.wait([*self.tareas,cierre],return_when=asyncio.FIRST_COMPLETED)
            for t in terminadas:
                t.result()
        finally:
            self.configurar_audio(False)
            for t in self.tareas:
                t.cancel()
            await asyncio.gather(*self.tareas,return_exceptions=True)
            for p in self.hijos:
                if p.returncode is None:
                    try:
                        p.kill()
                    except ProcessLookupError:
                        pass
            await asyncio.gather(*(p.communicate() for p in self.hijos),return_exceptions=True)
            self.local = None
            self.socket.close()

async def main():
    loop = asyncio.get_running_loop()
    cierre = loop.create_future()
    def control():
        # El proceso Qt es el único escritor. EOF sigue deteniendo la sesión.
        ordenes = os.read(0, 128)
        if ordenes and all(c in b"+-" for c in ordenes):
            for c in ordenes:
                sesion.configurar_audio(c == ord("+") and "sistema" in canales)
            return
        loop.remove_reader(0)
        if not cierre.done():
            cierre.set_result(None)

    canales = list(FUENTES) if sys.argv[1]=="ambos" else [sys.argv[1]]
    if not all(c in FUENTES for c in canales):
        raise Fin("fuente")
    sesion = Sesion()
    sesion.nube = sys.argv[2:] == ["--gemini"]
    loop.add_reader(0, control)
    try:
        await sesion.ejecutar(canales,cierre)
    finally:
        loop.remove_reader(0)

if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CORE,(0,0))
    try:
        asyncio.run(main())
    except Exception as error:
        while isinstance(error, BaseExceptionGroup):
            error = error.exceptions[0]
        emitir("error", motivo=str(error) if isinstance(error,Fin) else "motor")
        sys.exit(1)
