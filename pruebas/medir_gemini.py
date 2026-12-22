#!/usr/bin/env python3
"""Mide por etapas cuánto tarda Gemini en dar la primera palabra.

Usa solo preguntas públicas: sin documentos, historial ni audio del usuario.
Etapas: lectura de la clave, DNS, TCP, TLS, cabeceras de respuesta, primer texto y fin.
Uso: python3 -I -B pruebas/medir_gemini.py [repeticiones]
     python3 -I -B pruebas/medir_gemini.py --adaptador CARPETA_DRAL [repeticiones]
El modo --adaptador lanza ui/qt/gemini.py como lo hace Ghost (proceso nuevo por consulta)
y mide hasta su primer parcial, por la ruta de texto y por la de audio, con clips de DRAL.
El plan gratuito limita las solicitudes por minuto: entre una y otra se esperan 7 s.
"""
import http.client
import json
import os
import socket
import ssl
import base64
import statistics
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui", "qt"))
import gemini  # noqa: E402

PREGUNTAS = [
    "What is the difference between a process and a thread?",
    "¿Qué ventajas tiene usar índices en una base de datos?",
    "How would you explain REST to a non-technical colleague?",
]
SISTEMA = "Responde en el idioma de la pregunta, en 3 a 5 frases habladas, sin listas."


def una(key, pregunta, conexion=None, config=None):
    t = {"inicio": time.perf_counter()}
    if conexion is None:
        socket.getaddrinfo(gemini.HOST, 443, type=socket.SOCK_STREAM)
        t["dns"] = time.perf_counter()
        c = http.client.HTTPSConnection(gemini.HOST, timeout=20)
        c.connect()
        t["tls"] = time.perf_counter()
    else:
        c = conexion
        t["dns"] = t["tls"] = t["inicio"]
    cuerpo = {"systemInstruction": {"parts": [{"text": SISTEMA}]},
              "contents": [{"role": "user", "parts": [{"text": pregunta}]}],
              "generationConfig": config or {"temperature": 0.35, "maxOutputTokens": 4096}}
    c.request("POST", "/v1beta/models/" + gemini.MODELO + ":streamGenerateContent?alt=sse",
              json.dumps(cuerpo).encode(), {"Content-Type": "application/json", "x-goog-api-key": key})
    r = c.getresponse()
    t["cabeceras"] = time.perf_counter()
    if r.status == 503:
        r.read()
        if conexion is None:
            c.close()
        raise Ocupado()
    if r.status != 200:
        raise SystemExit(f"HTTP {r.status}: {r.read(400)!r}")
    texto, pensamiento = "", 0
    while True:
        linea = r.readline(1000000)
        if not linea:
            break
        linea = linea.strip()
        if not linea.startswith(b"data:"):
            continue
        trozo = json.loads(linea[5:])
        uso = trozo.get("usageMetadata") or {}
        pensamiento = uso.get("thoughtsTokenCount", pensamiento)
        for p in ((trozo.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []:
            if p.get("text") and not p.get("thought"):
                if not texto:
                    t["primer_texto"] = time.perf_counter()
                texto += p["text"]
    t["fin"] = time.perf_counter()
    if conexion is None:
        c.close()
    return t, texto, pensamiento


class Ocupado(Exception):
    pass


OCUPADOS = []


def insistir(*args, **kw):
    """Gemini devuelve 503 cuando hay mucha demanda: se cuenta y se reintenta a los 2 s."""
    for _ in range(6):
        try:
            return una(*args, **kw)
        except Ocupado:
            OCUPADOS.append(1)
            time.sleep(2)
    raise SystemExit("Gemini siguió saturado (503) tras 6 intentos.")


def tls_separado():
    """TCP y TLS por separado, una vez, para saber cuánto pesa cada uno."""
    a = time.perf_counter()
    s = socket.create_connection((gemini.HOST, 443), timeout=10)
    b = time.perf_counter()
    ssl.create_default_context().wrap_socket(s, server_hostname=gemini.HOST).close()
    return (b - a) * 1000, (time.perf_counter() - b) * 1000


def resumen(nombre, filas):
    def med(a, b):
        return statistics.median((f[b] - f[a]) * 1000 for f in filas)
    print(f"{nombre}: dns {med('inicio','dns'):.0f} ms · conexión {med('dns','tls'):.0f} ms · "
          f"cabeceras {med('tls','cabeceras'):.0f} ms · primer texto {med('inicio','primer_texto'):.0f} ms · "
          f"fin {med('inicio','fin'):.0f} ms")


# Clips públicos de DRAL (16 kHz, mono) con su transcripción de referencia.
CLIPS = [("EN_081_33", "Like what if the little thing creates a much bigger thing?"),
         ("ES_001_42", "¿De seguro para aplicar al Masters Program?"),
         ("EN_086_11", "But some- somebody died, right? Like, pero just one of them. No?")]
ADAPTADOR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui", "qt", "gemini.py")


def adaptador(datos):
    """Tiempo hasta el primer parcial y hasta el final, con el proceso real."""
    a = time.perf_counter()
    p = subprocess.Popen(["/usr/bin/python3", "-I", "-B", ADAPTADOR], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    p.stdin.write(json.dumps(datos).encode())
    p.stdin.close()
    primero, final = None, {}
    for linea in p.stdout:
        o = json.loads(linea)
        if "parcial" in o:
            primero = primero or time.perf_counter()
        else:
            final = o
    p.wait()
    fin = time.perf_counter()
    if "error" in final:
        return None, final["error"]
    return ((primero or fin) - a) * 1000, ((fin - a) * 1000, final.get("via"))


def comparar_rutas(carpeta, n):
    filas = {"texto": [], "audio": []}
    for _ in range(n):
        for nombre, frase in CLIPS:
            with open(os.path.join(carpeta, "clips", nombre + ".wav"), "rb") as f:
                clip = base64.b64encode(f.read()).decode()
            for ruta in ("texto", "audio"):
                datos = {"solicitud": {"pregunta": frase, "instrucciones": ""}, "imagen": False,
                         "monitor": "", "automatica": True}
                if ruta == "audio":
                    datos["audioAuto"] = clip
                primero, resto = adaptador(datos)
                if primero is None:
                    print(f"  {nombre} {ruta}: error «{resto}»")
                else:
                    filas[ruta].append(primero)
                    print(f"  {nombre} {ruta}: primer parcial {primero:.0f} ms · fin {resto[0]:.0f} ms · vía {resto[1]}")
                time.sleep(7)
    for ruta, v in filas.items():
        if v:
            print(f"{ruta}: mediana hasta el primer parcial {statistics.median(v):.0f} ms (n={len(v)})")


def precalentar(n):
    """Conexión recién abierta frente a la misma tras un GET de metadatos (no genera nada)."""
    key = gemini.clave()
    filas = {"abierta": [], "con GET": []}
    for _ in range(n):
        for q in PREGUNTAS:
            for modo in filas:
                c = http.client.HTTPSConnection(gemini.HOST, timeout=20)
                c.connect()
                if modo == "con GET":
                    c.request("GET", "/v1beta/models/" + gemini.MODELO, headers={"x-goog-api-key": key})
                    c.getresponse().read()
                time.sleep(1)
                t = insistir(key, q, conexion=c)[0]
                c.close()
                filas[modo].append((t["primer_texto"] - t["inicio"]) * 1000)
                time.sleep(7)
    for modo, v in filas.items():
        print(f"{modo}: mediana hasta el primer texto {statistics.median(v):.0f} ms · {sorted(round(x) for x in v)}")


def contexto(n):
    """Auto sin documentos frente a 16 000 caracteres de un documento sintético (no del usuario)."""
    parrafo = ("Proyecto ficticio de ejemplo: servicio web en Python con FastAPI y PostgreSQL, colas con Redis, "
               "despliegue en contenedores y pruebas automatizadas; el equipo midió tiempos de respuesta y costes. ")
    doc = [{"fuente": "sintetico.pdf", "texto": (parrafo * 200)[:16000]}]
    filas = {"sin documentos": [], "16 000 caracteres": []}
    for _ in range(n):
        for q in PREGUNTAS:
            for modo in filas:
                solicitud = {"pregunta": q, "instrucciones": ""}
                if modo != "sin documentos":
                    solicitud["referencias"] = doc
                primero, resto = adaptador({"solicitud": solicitud, "imagen": False, "monitor": "", "automatica": True})
                if primero is not None:
                    filas[modo].append(primero)
                time.sleep(7)
    for modo, v in filas.items():
        print(f"{modo}: mediana hasta el primer parcial {statistics.median(v):.0f} ms · {sorted(round(x) for x in v)}")


def main():
    if sys.argv[1:2] == ["--contexto"]:
        return contexto(int(sys.argv[2]) if len(sys.argv) > 2 else 2)
    if sys.argv[1:2] == ["--precalentar"]:
        return precalentar(int(sys.argv[2]) if len(sys.argv) > 2 else 2)
    if sys.argv[1:2] == ["--adaptador"]:
        return comparar_rutas(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 1)
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3
    a = time.perf_counter()
    key = gemini.clave()
    print(f"clave (secret-tool): {(time.perf_counter() - a) * 1000:.0f} ms")
    tcp, tls = tls_separado()
    print(f"TCP {tcp:.0f} ms · TLS {tls:.0f} ms")
    frio, pens = [], []
    for _ in range(n):
        for q in PREGUNTAS:
            t, _texto, p = insistir(key, q)
            frio.append(t)
            pens.append(p)
            time.sleep(7)
    resumen("conexión nueva", frio)
    print(f"tokens de pensamiento (mediana): {statistics.median(pens)}")
    c = http.client.HTTPSConnection(gemini.HOST, timeout=20)
    c.connect()
    tibio = []
    for _ in range(n):
        for q in PREGUNTAS:
            tibio.append(insistir(key, q, conexion=c)[0])
            time.sleep(7)
    c.close()
    resumen("conexión reutilizada", tibio)
    print(f"respuestas 503 reintentadas: {len(OCUPADOS)}")


if __name__ == "__main__":
    main()
