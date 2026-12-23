"""Sustituto de gemini.py para las pruebas de Asistente: sin red, sin llavero y sin pantalla.
Guarda la solicitud en $GHOST_PRUEBA/enviado.json y contesta las líneas de $GHOST_PRUEBA/guion.
Si existe $GHOST_PRUEBA/espera, tarda esos segundos en contestar (una respuesta en curso)."""
import os
import sys
import time

carpeta = os.environ["GHOST_PRUEBA"]
datos = sys.stdin.buffer.read()
if datos:  # la reserva se cierra sin consulta
    with open(os.path.join(carpeta, "enviado.json"), "wb") as f:
        f.write(datos)
    espera = os.path.join(carpeta, "espera")
    if os.path.exists(espera):
        with open(espera, encoding="utf-8") as f:
            time.sleep(float(f.read()))
    with open(os.path.join(carpeta, "guion"), encoding="utf-8") as f:
        sys.stdout.write(f.read())
