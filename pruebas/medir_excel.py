#!/usr/bin/env python3
"""Mide si el modo Técnico resuelve ejercicios de Excel, con 10 hojas inventadas.

Dibuja cada hoja como la captura que haría Ghost, la envía por ui/qt/gemini.py y ejecuta en
LibreOffice la fórmula que propone Gemini, también arrastrada. Sin datos ni pantalla del usuario.
Uso: python3 -B pruebas/medir_excel.py --banco             (sin red: valida las hojas y el corrector)
     python3 -B pruebas/medir_excel.py SALIDA.json [hojas]  (gasta una consulta de Gemini por hoja)
"""
import concurrent.futures
import csv
import datetime
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path
from unittest.mock import patch
from xml.sax.saxutils import escape

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ/"ui/qt"))
import gemini as g  # noqa: E402

PEDIDO = "Lee el ejercicio de la ventana y resuélvelo por fases."  # lo que envía Super+Alt+R
FUNCIONES = dict(p.split(":") for p in (
    "SUMA:SUM SUMAR.SI:SUMIF SUMAR.SI.CONJUNTO:SUMIFS CONTAR.SI:COUNTIF CONTAR.SI.CONJUNTO:COUNTIFS CONTAR:COUNT "
    "CONTARA:COUNTA CONTAR.BLANCO:COUNTBLANK SI:IF SI.CONJUNTO:IFS SI.ERROR:IFERROR SI.ND:IFNA BUSCARV:VLOOKUP "
    "BUSCARH:HLOOKUP BUSCARX:XLOOKUP BUSCAR:LOOKUP INDICE:INDEX ÍNDICE:INDEX COINCIDIR:MATCH COINCIDIRX:XMATCH Y:AND "
    "O:OR NO:NOT FECHA:DATE AÑO:YEAR MES:MONTH DIA:DAY DÍA:DAY FIN.MES:EOMONTH EXTRAE:MID IZQUIERDA:LEFT DERECHA:RIGHT "
    "ENCONTRAR:FIND HALLAR:SEARCH LARGO:LEN ESPACIOS:TRIM SUMAPRODUCTO:SUMPRODUCT PROMEDIO:AVERAGE REDONDEAR:ROUND "
    "FILTRAR:FILTER VALOR:VALUE TEXTO:TEXT VERDADERO:TRUE FALSO:FALSE").split())
MODERNAS = ("XLOOKUP", "XMATCH", "IFS", "FILTER", "TEXTAFTER", "TEXTBEFORE")


def f(a, m, d):
    return datetime.date(a, m, d)


def tabla(origen, *filas):
    col, fila = re.fullmatch(r"([A-Z])(\d+)", origen).groups()
    return {f"{chr(ord(col)+j)}{int(fila)+i}": v for i, r in enumerate(filas) for j, v in enumerate(r) if v is not None}


V = [("Ana", "Norte", 1200), ("Luis", "Sur", 800), ("Ana", "Sur", 450), ("Marta", "Norte", 990), ("Luis", "Norte", 1500),
     ("Ana", "Norte", 700), ("Marta", "Sur", 300), ("Luis", "Norte", 250), ("Marta", "Norte", 610), ("Ana", "Sur", 90)]
T = [("Eva", 12500), ("Raúl", 9900), ("Sara", 10000), ("Iván", 4300), ("Noa", 15100)]
P = [("Keyboard", "K-210", 39.5), ("Mouse", "M-114", 18), ("Monitor", "D-900", 210), ("Webcam", "W-330", 55), ("Dock", "C-075", 120)]
E = [("P-01", "Entregado"), ("P-02", "Pendiente"), ("P-03", "Entregado"), ("P-04", "Cancelado"), ("P-05", "En camino"),
     ("P-06", "Entregado"), ("P-07", "Pendiente"), ("P-08", "Entregado")]
C = [("A1", "Bronce"), ("A2", "Plata"), ("A3", "Oro"), ("A4", "Platino")]
O = [(f(2026, 2, 27), 340), (f(2026, 3, 1), 120), (f(2026, 3, 15), 560), (f(2026, 3, 31), 75), (f(2026, 4, 1), 900), (f(2025, 3, 9), 410)]
H = [("Norte", 500), ("Sur", 220), ("Norte", 130), ("Centro", 610), ("Sur", 90)]

# La última fila de cada rango depende de la primera de los datos: así se nota si faltan los «$».
# «rango»: celdas donde se arrastra la fórmula. «bien»: solución correcta para validar el banco.
HOJAS = {
    "sumas": dict(idioma="es", sep=",", version="Excel 365", celdas={
        **tabla("A1", ("Vendedor", "Región", "Monto"), *V), **tabla("E1", ("Vendedor", "Total Norte"), ("Luis",), ("Marta",), ("Ana",))},
        tarea="Calcula en F2:F4 el total vendido por cada vendedor en la región Norte. Usa una sola fórmula y arrástrala.",
        barra="=SUMA(C2,C3)", rango="F2:F4", espera=[1750, 1600, 1900],
        bien="=SUMAR.SI.CONJUNTO($C$2:$C$11,$A$2:$A$11,E2,$B$2:$B$11,\"Norte\")"),
    "comision": dict(idioma="es", sep=";", version="Excel 2019", celdas={
        **tabla("A1", ("Empleado", "Ventas", "Comisión"), *T), **tabla("E1", ("Meta", 10000), ("% si llega", .1), ("% si no llega", .05))},
        tarea="En C2:C6 calcula la comisión: si las ventas llegan a la meta se paga el % de F2; si no, el % de F3.",
        barra="=SUMA(B2;B3)", rango="C2:C6", espera=[1250, 495, 1000, 215, 1510], bien="=SI(B2>=$F$1;B2*$F$2;B2*$F$3)"),
    "precio": dict(idioma="en", sep=",", version="Excel 2016", celdas={
        **tabla("A1", ("Order", "Code", "Product"), (1, "D-900"), (2, "K-210"), (3, "C-075"), (4, "M-114")),
        **tabla("E1", ("Product", "Code", "Price"), *P)},
        tarea="Fill C2:C5 with the product name for each code, using the table on the right.",
        barra="=SUM(G2,G3)", rango="C2:C5", espera=["Monitor", "Keyboard", "Dock", "Mouse"], bien="=INDEX($E$2:$E$6,MATCH(B2,$F$2:$F$6,0))"),
    "distinto": dict(idioma="es", sep=";", version="Excel 365", celdas={
        **tabla("A1", ("Pedido", "Estado"), *E), "D1": "Sin entregar"},
        tarea="Escribe en D2 una fórmula que cuente los pedidos que NO están entregados.",
        barra="=CONTARA(A2;A3)", rango="D2:D2", espera=[4], bien='=CONTAR.SI(B2:B9;"<>Entregado")'),
    "error": dict(idioma="es", sep=",", version="Excel 2019", celdas={
        **tabla("A1", ("Cliente", "Clave", "Nivel"), ("Gil", "A1", "Bronce"), ("Paz", "A4", "Platino"), ("Rey", "A1", "#N/D"), ("Sol", "A2", "#N/D")),
        **tabla("E1", ("Clave", "Nivel"), *C)},
        tarea="La fórmula de C2 funciona, pero al arrastrarla salen errores #N/D en C4 y C5. Corrígela.",
        barra="=BUSCARV(B2,E2:F5,2,FALSO)", rango="C2:C5", espera=["Bronce", "Platino", "Bronce", "Plata"], bien="=BUSCARV(B2,$E$2:$F$5,2,FALSO)"),
    "texto": dict(idioma="en", sep=",", version="Excel 2019", celdas=tabla("A1", ("Email", "Domain"),
        ("ana@acme.com",), ("j.lee@north.io",), ("sam_p@blue-sky.org",), ("k@x.dev",)),
        tarea="In B2:B5, extract the domain of each email (everything after the @).",
        barra="=LEN(A2)", rango="B2:B5", espera=["acme.com", "north.io", "blue-sky.org", "x.dev"], bien='=MID(A2,FIND("@",A2)+1,LEN(A2))'),
    "tramos": dict(idioma="es", sep=",", version="Excel 2016", celdas={
        **tabla("A1", ("Alumno", "Puntos", "Nota"), ("Leo", 95), ("Mía", 60), ("Teo", 59), ("Ada", 80), ("Gael", 71)),
        **tabla("E1", ("Desde", "Nota"), (0, "F"), (60, "D"), (70, "C"), (80, "B"), (90, "A"))},
        tarea="En C2:C6 pon la nota que corresponde a los puntos, según la tabla de tramos.",
        barra="=PROMEDIO(B2,B3)", rango="C2:C6", espera=["A", "D", "F", "B", "C"], bien="=BUSCARV(B2,$E$2:$F$6,2,VERDADERO)"),
    "dinamica": dict(idioma="es", sep=",", version="Excel 365", celdas=tabla("A1", ("Vendedor", "Región", "Monto"), *V),
        tarea="Crea una tabla dinámica en una hoja nueva con el total de Monto por Vendedor y las regiones en columnas.",
        barra="Vendedor", menu=("insertar", "tabla dinámica", "filas", "columnas", "valores")),
    "fechas": dict(idioma="en", sep=",", version="Excel 365", celdas={**tabla("A1", ("Date", "Amount"), *O), "D1": "March 2026"},
        tarea="In D2, get the total amount for March 2026 only.",
        barra="=COUNT(B2,B3)", rango="D2:D2", espera=[755], bien='=SUMIFS(B2:B7,A2:A7,">="&DATE(2026,3,1),A2:A7,"<"&DATE(2026,4,1))'),
    "hojas": dict(idioma="es", sep=",", version="Excel 2019", celdas=tabla("A1", ("Región", "Total"), ("Centro",), ("Sur",), ("Norte",)),
        otra=("Ventas 2026", tabla("A1", ("Folio", "Región", "Fecha", "Monto"), *((n, r, 46000+n, m) for n, (r, m) in enumerate(H, 1)))),
        tarea="En B2:B4 suma el Monto de cada región. Los datos están en la hoja «Ventas 2026»: Región en la columna B y Monto en la D, filas 2 a 6.",
        barra="=SUMA(B3,B4)", rango="B2:B4", espera=[610, 310, 630], bien="=SUMAR.SI('Ventas 2026'!$B$2:$B$6,A2,'Ventas 2026'!$D$2:$D$6)"),
}


def dibujar(h):
    """Una ventana parecida a Excel: cinta, barra de fórmulas, cuadrícula, enunciado y pestañas."""
    from PIL import Image, ImageDraw, ImageFont
    letra = lambda n, t=17: ImageFont.truetype(f"/usr/share/fonts/google-carlito-fonts/Carlito-{n}.ttf", t)
    normal, negrita = letra("Regular"), letra("Bold")
    im = Image.new("RGB", (1280, 760), "white")
    d = ImageDraw.Draw(im)
    es = h["idioma"] == "es"
    d.rectangle((0, 0, 1280, 34), fill="#107c41")
    d.text((16, 8), ("Libro1 - " if es else "Book1 - ")+h["version"], font=negrita, fill="white")
    cinta = "Archivo   Inicio   Insertar   Disposición de página   Fórmulas   Datos   Revisar   Vista" if es else \
            "File   Home   Insert   Page Layout   Formulas   Data   Review   View"
    d.text((16, 44), cinta, font=normal, fill="#333")
    d.rectangle((0, 74, 1280, 104), fill="#f3f3f3", outline="#ccc")
    celda = "C2" if h is HOJAS["error"] else "H1" if "menu" not in h else "A1"
    d.text((16, 80), celda, font=normal, fill="black")
    d.text((110, 80), "fx   "+h["barra"], font=normal, fill="black")
    x0, y0, an, al = 44, 132, 128, 25
    for j in range(9):
        d.rectangle((x0+j*an, 106, x0+(j+1)*an, y0), fill="#e6e6e6", outline="#c8c8c8")
        d.text((x0+j*an+58, 110), chr(65+j), font=normal, fill="#444")
    for i in range(1, 22):
        y = y0+(i-1)*al
        d.rectangle((0, y, x0, y+al), fill="#e6e6e6", outline="#c8c8c8")
        d.text((12, y+3), str(i), font=normal, fill="#444")
        for j in range(9):
            d.rectangle((x0+j*an, y, x0+(j+1)*an, y+al), outline="#dcdcdc")
    for c, v in h["celdas"].items():
        j, i = ord(c[0])-65, int(c[1:])
        if isinstance(v, datetime.date):
            t = v.strftime("%d/%m/%Y" if es else "%m/%d/%Y")
        elif isinstance(v, float) and v < 1:
            t = f"{v:.0%}"
        else:
            t = str(v)
        fuente = negrita if i == 1 else normal
        x = x0+(j+1)*an-6-d.textlength(t, font=fuente) if isinstance(v, (int, float)) else x0+j*an+5
        d.text((x, y0+(i-1)*al+3), t, font=fuente, fill="black")
    d.rectangle((x0+4, 545, 1240, 625), fill="#fff8dc", outline="#c9b458")
    palabras, linea, y = h["tarea"].split(), "Ejercicio:" if es else "Task:", 556
    for p in palabras:
        if d.textlength(linea+" "+p, font=normal) > 1160:
            d.text((x0+16, y), linea, font=normal, fill="black")
            linea, y = p, y+24
        else:
            linea += " "+p
    d.text((x0+16, y), linea, font=normal, fill="black")
    d.rectangle((0, 720, 1280, 760), fill="#f3f3f3")
    pestanas = [("Resumen" if es else "Summary") if "otra" in h else ("Hoja1" if es else "Sheet1")]+([h["otra"][0]] if "otra" in h else [])
    d.text((60, 730), "      ".join(pestanas), font=normal, fill="#107c41")
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def fuera_de_cadenas(formula, cambio):
    return "".join(p if i % 2 else cambio(p) for i, p in enumerate(re.split(r'("[^"]*"|\'[^\']*\'(?=!))', formula)))


def traducir(formula, h):
    """La fórmula en inglés y con comas, o el motivo por el que ese Excel la rechazaría."""
    fuera = "".join(re.split(r'"[^"]*"|\'[^\']*\'!', formula))
    nombres = re.findall(r"([A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9.]*)\s*\(", fuera.upper())
    if h["idioma"] == "es" and (mal := [n for n in nombres if n in FUNCIONES.values() and n not in FUNCIONES]):
        return None, "funciones en inglés: "+", ".join(mal)
    if h["idioma"] == "en" and (mal := [n for n in nombres if n in FUNCIONES]):
        return None, "funciones en español: "+", ".join(mal)
    if h["sep"] == ";" and re.search(r",(?!\d)|(?<!\d),", fuera) or h["sep"] == "," and ";" in fuera:
        return None, "separador equivocado"

    def cambio(p):
        if h["sep"] == ";":
            p = re.sub(r"(\d),(\d)", r"\1.\2", p).replace(";", ",")
        if h["idioma"] == "es":
            p = re.sub(r"[A-ZÁÉÍÓÚÑ][A-ZÁÉÍÓÚÑ0-9.]*(?=\s*\()|\b(?:VERDADERO|FALSO)\b", lambda m: FUNCIONES.get(m[0].upper(), m[0]), p, flags=re.I)
        return p
    traducida = fuera_de_cadenas(formula, cambio)
    if h["version"] != "Excel 365" and (mal := [n for n in MODERNAS if re.search(rf"\b{n}\(", traducida)
                                                and not (h["version"] == "Excel 2019" and n == "IFS")]):
        return None, f"{mal[0]} no existe en {h['version']}"
    return traducida, ""


def bajar(formula, filas):
    """Lo que hace Excel al arrastrar hacia abajo: mueve las filas sin «$»."""
    return fuera_de_cadenas(formula, lambda p: re.sub(
        r"(?<![A-Z0-9.$])(\$?[A-Z]{1,2})(\d+)(?![\d(])", lambda m: m[1]+str(int(m[2])+filas), p))


def rango(r):
    a, b = r.split(":")
    return [f"{a[0]}{i}" for i in range(int(a[1:]), int(b[1:])+1)]


def libro(ruta, h, formula):
    celdas = {c: v for c, v in h["celdas"].items() if c not in rango(h["rango"])}
    formulas = {c: bajar(formula, n)[1:] for n, c in enumerate(rango(h["rango"]))}
    hojas = [("Hoja1", celdas, formulas)]+([(h["otra"][0], h["otra"][1], {})] if "otra" in h else [])
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    tipo = "application/vnd.openxmlformats-officedocument.spreadsheetml."
    with zipfile.ZipFile(ruta, "w") as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   f'<Override PartName="/xl/workbook.xml" ContentType="{tipo}sheet.main+xml"/>' + "".join(
                       f'<Override PartName="/xl/s{i}.xml" ContentType="{tipo}worksheet+xml"/>' for i in range(len(hojas)))+"</Types>")
        z.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   f'<Relationship Id="r" Type="{rel}/officeDocument" Target="xl/workbook.xml"/></Relationships>')
        z.writestr("xl/workbook.xml", f'<workbook {ns} xmlns:r="{rel}"><sheets>'+"".join(
            f'<sheet name="{escape(n)}" sheetId="{i+1}" r:id="r{i}"/>' for i, (n, _, _) in enumerate(hojas))+"</sheets></workbook>")
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+"".join(
            f'<Relationship Id="r{i}" Type="{rel}/worksheet" Target="s{i}.xml"/>' for i in range(len(hojas)))+"</Relationships>")
        for i, (_, cs, fs) in enumerate(hojas):
            filas = {}
            for c, v in {**cs, **{c: ("f", x) for c, x in fs.items()}}.items():
                if isinstance(v, tuple):
                    x = re.sub(r"\b("+"|".join(MODERNAS)+r")\(", r"_xlfn.\1(", v[1])
                    t = f'<c r="{c}"><f>{escape(x)}</f></c>'
                elif isinstance(v, str):
                    t = f'<c r="{c}" t="inlineStr"><is><t>{escape(v)}</t></is></c>'
                else:
                    t = f'<c r="{c}"><v>{(v-datetime.date(1899, 12, 30)).days if isinstance(v, datetime.date) else v}</v></c>'
                filas.setdefault(int(c[1:]), []).append((c, t))
            z.writestr(f"xl/s{i}.xml", f"<worksheet {ns}><sheetData>"+"".join(
                f'<row r="{n}">'+"".join(t for _, t in sorted(cs))+"</row>" for n, cs in sorted(filas.items()))+"</sheetData></worksheet>")


def ejecutar(formulas):
    """{hoja: fórmula en inglés} → {hoja: valores del rango}. LibreOffice usa un perfil temporal, no el del usuario."""
    if not formulas:
        return {}
    with tempfile.TemporaryDirectory() as d:
        for k, x in formulas.items():
            libro(f"{d}/{k}.xlsx", HOJAS[k], x)
        subprocess.run(["soffice", f"-env:UserInstallation=file://{d}/perfil", "--headless", "--convert-to", "csv:Text - txt - csv (StarCalc):44,34,76",
                        "--outdir", d, *(f"{d}/{k}.xlsx" for k in formulas)], check=True, timeout=90, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        salida = {}
        for k in formulas:
            filas = list(csv.reader(open(f"{d}/{k}.csv", encoding="utf-8")))
            leer = lambda c: filas[int(c[1:])-1][ord(c[0])-65] if int(c[1:]) <= len(filas) and ord(c[0])-65 < len(filas[int(c[1:])-1]) else ""
            salida[k] = [leer(c) for c in rango(HOJAS[k]["rango"])]
        return salida


def iguales(salen, esperan):
    def uno(a, b):
        try:
            return abs(float(a)-b) < .005 if isinstance(b, (int, float)) else a == b
        except ValueError:
            return False
    return len(salen) == len(esperan) and all(map(uno, salen, esperan))


def fases(texto):
    """[(cuerpo de la fase, [fórmulas que copiaría Super+Alt+C])], como Formato::fases."""
    salida = []
    for cuerpo in re.split(r"(?m)^\s*#{1,4}\s*(?:fase|phase|paso|step)\s*\d+", texto, flags=re.I)[1:]:
        formulas = []
        for lengua, codigo in re.findall(r"```([\w+#.-]*)[ \t]*\n(.*?)```", cuerpo, re.S):
            lineas = [l[1:].strip() if l[:1] == "+" else l.strip() for l in codigo.splitlines() if not (lengua == "diff" and l[:1] == "-")]
            formulas.append([l for l in lineas if l])
        salida.append((cuerpo, formulas))
    return salida


def preguntar(k):
    h = HOJAS[k]
    png = dibujar(h)
    plantilla = re.search(r'R"\((Resuelve ejercicios.*?)\)"', (RAIZ/"ui/qt/Plantillas.h").read_text(), re.S)[1]
    return g.responder({"solicitud": {"pregunta": PEDIDO, "instrucciones": plantilla}, "modo": "tecnico", "imagen": True,
                        "monitor": "hoja-inventada", "png": png}, lambda t: None)["texto"]


def corregir(respuestas):
    informe, pendientes = {}, {}
    for k, texto in respuestas.items():
        h, fs = HOJAS[k], fases(texto)
        bloques = [b for _, bs in fs for b in bs]
        r = informe[k] = {"fases": len(fs), "fallos": [], "formula": ""}
        if not fs:
            r["fallos"].append("sin fases")
        if any(len(b) > 1 for b in bloques):
            r["fallos"].append("un paso copia más que una fórmula")
        if "menu" in h:
            pasos = re.sub(r"(?ms)^\s*(?:\*\*)?\[TEST\].*?(?=^\s*#|\Z)", "", texto).lower()
            if faltan := [m for m in h["menu"] if m not in pasos]:
                r["fallos"].append("los pasos no mencionan "+", ".join(faltan))
            if any(l.startswith("=") for b in bloques for l in b):
                r["fallos"].append("inventa una fórmula")
            continue
        validas = [(c, l) for c, bs in fs for b in bs for l in b if l.startswith("=")]
        if not validas:
            r["fallos"].append("sin fórmula")
            continue
        cuerpo, r["formula"] = validas[-1]
        if not re.search(rf"\b{h['rango'].split(':')[0]}\b", re.sub(r"```.*?```", "", cuerpo, flags=re.S)):
            r["fallos"].append("no dice en qué celda")
        traducida, motivo = traducir(r["formula"], h)
        if motivo:
            r["fallos"].append(motivo)
        else:
            pendientes[k] = traducida
    for k, salen in ejecutar(pendientes).items():
        informe[k]["da"] = salen
        if not iguales(salen, HOJAS[k]["espera"]):
            informe[k]["fallos"].append(f"da {salen}, no {HOJAS[k]['espera']}")
    return informe


def banco():
    buenas = {k: h["bien"] for k, h in HOJAS.items() if "bien" in h}
    dan = ejecutar({k: traducir(x, HOJAS[k])[0] for k, x in buenas.items()})
    for k in buenas:
        assert iguales(dan[k], HOJAS[k]["espera"]), (k, dan[k], HOJAS[k]["espera"])
    respuesta = lambda x, celda: f"### Fase 1 · Total\n[ESCRIBE] En `{celda}`:\n```excel\n{x}\n```\n[TEST] Revisa."
    # El corrector tiene que notar los fallos típicos.
    malas = {"sumas": "=SUMAR.SI.CONJUNTO(C2:C11,A2:A11,E2,B2:B11,\"Norte\")", "distinto": '=CONTAR.SI(B2:B9;"!=Entregado")',
             "comision": "=SI(B2>=$F$1,B2*$F$2,B2*$F$3)", "precio": "=XLOOKUP(B2,$F$2:$F$6,$E$2:$E$6)", "tramos": "=VLOOKUP(B2,$E$2:$F$6,2,TRUE)",
             "error": "=BUSCARV(B2,E2:F5,2,FALSO)", "hojas": "=SUMAR.SI('Ventas 2026'!B2:B6,A2,'Ventas 2026'!D2:D6)"}
    for k, r in corregir({k: respuesta(x, HOJAS[k]["rango"].split(":")[0]) for k, x in malas.items()}).items():
        assert r["fallos"], (k, r)
    for k, r in corregir({k: respuesta(x, HOJAS[k]["rango"].split(":")[0]) for k, x in buenas.items()}).items():
        assert not r["fallos"], (k, r)
    assert corregir({"dinamica": respuesta("=TABLADINAMICA(A1)", "A1")})["dinamica"]["fallos"]
    print("Banco de Excel OK:", len(HOJAS), "hojas")


def main():
    if sys.argv[1:2] == ["--banco"]:
        return banco()
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    hojas = sys.argv[2:] or list(HOJAS)
    correr = subprocess.run

    def una(n, k):
        time.sleep(n*4)  # el plan gratuito limita las consultas por minuto
        t = time.monotonic()
        try:
            return k, preguntar(k), time.monotonic()-t
        except (g.Fallo, OSError) as e:
            return k, f"ERROR: {type(e).__name__}: {e}", 0

    g.CLAVE = g.clave()
    por_hilo = __import__("threading").local()
    original = g.responder

    def responder(datos, flujo):
        por_hilo.png = datos.pop("png")
        return original(datos, flujo)

    def grim(orden, *a, **ks):
        if orden[0] != "/usr/bin/grim":
            return correr(orden, *a, **ks)
        return subprocess.CompletedProcess(orden, 0, por_hilo.png)  # nunca la pantalla real
    with patch.object(g, "responder", responder), patch.object(g.subprocess, "run", grim), \
            concurrent.futures.ThreadPoolExecutor(6) as grupo:
        hechas = list(grupo.map(una, range(len(hojas)), hojas))
    respuestas = {k: t for k, t, _ in hechas}
    informe = corregir({k: t for k, t in respuestas.items() if not t.startswith("ERROR")})
    for k, t, s in hechas:
        r = informe.get(k) or {"fallos": [t], "formula": ""}
        print(f"{'BIEN ' if not r['fallos'] else 'FALLA'} {k:9} {s:4.1f} s  {r['formula']}" + "".join(f"\n        {x}" for x in r["fallos"]))
    print(f"{sum(not r['fallos'] for r in informe.values())} de {len(hojas)}")
    Path(sys.argv[1]).write_text(json.dumps({"respuestas": respuestas, "informe": informe}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
