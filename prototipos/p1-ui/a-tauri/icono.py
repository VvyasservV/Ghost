"""Icono RGBA mínimo para el ejecutable de prueba P1."""
import struct
import zlib
from pathlib import Path

def bloque(tipo, datos):
    return struct.pack(">I",len(datos))+tipo+datos+struct.pack(">I",zlib.crc32(tipo+datos))

def pixel(x,y):
    cuerpo = (x-15.5)**2 + (y-14)**2 <= 144 or (4 <= x <= 27 and 14 <= y <= 28-abs((x-4)%8-4))
    ojo = 12 <= y <= 16 and x in (10,11,12,19,20,21)
    return bytes((209,188,255,255 if cuerpo and not ojo else 0))

datos = b"".join(b"\0"+b"".join(pixel(x,y) for x in range(32)) for y in range(32))
ruta = Path(__file__).parent / "icons" / "icon.png"
ruta.parent.mkdir(exist_ok=True)
ruta.write_bytes(b"\x89PNG\r\n\x1a\n"+bloque(b"IHDR",struct.pack(">IIBBBBB",32,32,8,6,0,0,0))+bloque(b"IDAT",zlib.compress(datos))+bloque(b"IEND",b""))
