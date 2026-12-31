#!/usr/bin/env python3
"""Mide las tareas de Excel que llegan habladas o escritas, sin hoja o con la tarea fuera de ella.

Sin hoja, Gemini supone las columnas: aquí se leen de su línea «Hoja: …», se llenan con datos inventados
y se ejecuta la fórmula en LibreOffice. Usa el corrector de medir_excel.py. Sin datos ni pantalla del usuario.
Uso: python3 -B pruebas/medir_excel_voz.py --banco             (sin red: valida el corrector)
     python3 -B pruebas/medir_excel_voz.py SALIDA.json [casos]  (gasta una consulta de Gemini por caso)
"""
import concurrent.futures
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from unittest.mock import patch

import medir_excel as m

g = m.g
PERSONA = r"vendedor|emplead|nombre|persona|seller|rep|name|employee"
REGION, DEPTO = r"regi[oó]n|zona", r"department|dept|team"
MONTO = r"venta|monto|importe|total|cantidad|sales|amount|salary|score|value|revenue|calificaci|nota|promedio|average|salari|sueldo|valor|price|precio"
NOMBRES, ZONAS = ["Ana", "Luis", "Ana", "Eva"], ["Norte", "Sur", "Sur", "Norte"]
MONTOS = [100, 40, 60, 300]
TOTALES = "Hoja: supuesta · funciones en español · A: Vendedor, B: Región, C: Monto · filas 2 a 100\n" \
          "### Fase 1 · Preparar la tabla\n[ESCRIBE] En la fila 1: `A1` Vendedor, `B1` Región, `C1` Monto.\n" \
          "### Fase 2 · Total por vendedor\n[ESCRIBE] En `F2`, con el vendedor en `E2`; arrastra hasta `F10`:\n" \
          "```excel\n=SUMAR.SI($A$2:$A$100,E2,$C$2:$C$100)\n```\n[TEST] F2 da 160."

# columnas: qué datos van en la columna cuyo encabezado case. criterio: lo que se escribe en las celdas sueltas
# que use la fórmula; el último depende de la primera fila, para notar si faltan los «$».
# espera: valores al arrastrar. alterna: otra tabla igual de válida. contiene: si el resultado depende de una tabla no descrita.
CASOS = {
    "total": dict(pide="Haz una tabla con las ventas del mes y calcula el total por vendedor.", idioma="es",
                  columnas={PERSONA: NOMBRES, MONTO: MONTOS}, criterio=["Luis", "Ana"], espera=[40, 160]),
    "promedio": dict(pide="Quiero que saques el promedio de la columna C solo para los de la región Norte.", idioma="es",
                     columnas={REGION: ZONAS, MONTO: MONTOS}, criterio=["Norte"], espera=[200]),
    "aprobado": dict(pide="Agrega una columna que diga aprobado si la calificación es mayor a 70.", idioma="es",
                     columnas={MONTO: [85, 70, 71]}, criterio=[], espera=lambda v: [x.lower() == "aprobado" for x in v] == [True, False, True], filas=3),
    "buscarv": dict(pide="¿Cómo harías un BUSCARV para traer el precio de otra tabla?", idioma="es",
                    contiene=[r"BUSCARV\(", r"\$[A-Z]+\$\d+:\$[A-Z]+\$\d+|\$[A-Z]+:\$[A-Z]+", r"FALSO|,\s*0\s*\)"]),
    "crecimiento": dict(pide="En Excel, calcula el porcentaje de crecimiento entre enero y febrero.", idioma="es",
                        columnas={"enero": [200, 50], "febrero": [250, 40]}, criterio=[], espera=[.25, -.2],
                        alterna=dict(columnas={r"mes|periodo": ["Enero", "Febrero"], MONTO: [200, 250]}, criterio=[], espera=[.25])),
    "repetidos": dict(pide="¿Qué fórmula usarías para contar los clientes repetidos?", idioma="es",
                      columnas={r"client|nombre": ["Ana", "Luis", "Ana", "Ana", "Eva", "Eva"]}, criterio=[], filas=1,
                      espera=lambda v: v[0] in ("2", "5", "3")),  # clientes, filas o repeticiones; con filas vacías debajo
    "marca": dict(pide="Create a column that flags orders over one thousand dollars.", idioma="en",
                  columnas={MONTO: [1500, 1000, 1001]}, criterio=[], espera=lambda v: v[0] and v[0] == v[2] != v[1], filas=3),
    "separar": dict(pide="Please split the full name into first and last name.", idioma="en",
                    columnas={PERSONA: ["Ana Lopez", "Luis Mora"]}, criterio=[], espera=["Lopez", "Mora"]),
    "dinamica": dict(pide="Can you build a pivot table that shows sales by region?", idioma="en", menu=["insert", "pivot", "rows", "values"]),
    "media": dict(pide="I want you to calculate the average for each department.", idioma="en",
                  columnas={DEPTO: ["IT", "HR", "HR", "IT"], MONTO: MONTOS}, criterio=["HR", "IT"], espera=[50, 200]),
    # Con hoja a la vista y la tarea dicha antes de leerla.
    "dicho_es": dict(hoja="sumas", dicho=["Bueno, ya casi terminamos con esta parte.",
                                          "En F2 saca el total de cada vendedor, pero solo de la región Norte.", "Tómate tu tiempo."]),
    "dicho_en": dict(hoja="precio", dicho=["Can everybody see the file?", "So, fill in the product name for each code, using the table on the right."]),
    # Cambios sobre lo ya resuelto.
    "cambio_region": dict(pide="Ahora solo los de la región Norte.", idioma="es", anterior=TOTALES,
                          columnas={PERSONA: NOMBRES, REGION: ZONAS, MONTO: MONTOS}, criterio=["Eva", "Ana"], espera=[300, 100]),
    "cambio_media": dict(pide="¿Puedes hacerlo con el promedio en vez del total?", idioma="es", anterior=TOTALES,
                         columnas={PERSONA: NOMBRES, REGION: ZONAS, MONTO: MONTOS}, criterio=["Luis", "Ana"], espera=[40, 80]),
    "cambio_sep": dict(pide="Ahora solo los de la región Norte.", idioma="es", sep=";",
                       anterior=TOTALES.replace("supuesta", "menús en español · Excel 2019 · =SUMA(C2;C3)").replace(",E2,", ";E2;"),
                       columnas={PERSONA: NOMBRES, REGION: ZONAS, MONTO: MONTOS}, criterio=["Eva", "Ana"], espera=[300, 100]),
}


def encabezados(texto):
    """{letra: encabezado} de la línea «Hoja: … · A: Vendedor, B: Región · …»."""
    return {a: b.strip() for a, b in re.findall(r"(?<![\w$])([A-H])\s*[:=(]\s*([^·,;()]+)", texto.split("\n")[0].partition("Hoja:")[2])}


def montar(c, texto, formula, celda):
    """La hoja que supuso Gemini, con datos inventados, o el motivo por el que no se puede armar."""
    celdas, usadas, letras = {}, set(), encabezados(texto)
    for letra, nombre in letras.items():
        patron = next((p for p in c["columnas"] if p not in usadas and re.search(p, nombre, re.I)), None)
        celdas[letra+"1"] = nombre
        if patron and letra != celda[0]:
            usadas.add(patron)
            celdas.update({f"{letra}{i}": v for i, v in enumerate(c["columnas"][patron], 2)})
    if faltan := set(c["columnas"])-usadas:
        return None, f"no anota la columna de «{next(iter(faltan)).split('|')[0]}»: {letras}"
    # Una celda suelta fuera de los datos es el criterio: «con el vendedor en E2».
    for col, fila in re.findall(r"(?<![:$A-Z\d])\$?([A-Z])\$?(\d+)(?![\d:(])", re.sub(r'"[^"]*"', "", formula)):
        if col+"2" not in celdas and col != celda[0]:
            celdas.update({f"{col}{int(fila)+i}": v for i, v in enumerate(c["criterio"])})
    return celdas, ""


def corregir(respuestas):
    informe = m.corregir({k: t for k, t in respuestas.items() if "hoja" in CASOS[k]}) if any("hoja" in CASOS[k] for k in respuestas) else {}
    pendientes = {}
    for k, texto in respuestas.items():
        c = CASOS[k]
        if "hoja" in c:
            continue
        fs = m.fases(texto)
        bloques = [b for _, bs in fs for b in bs]
        r = informe[k] = {"fases": len(fs), "fallos": [], "formula": "", "pregunta": (re.findall(r"Pregunta:[^\n]*", texto) or [""])[0]}
        if not texto.startswith("Hoja:"):
            r["fallos"].append("no anota la hoja")
        if c["idioma"] == "en" and re.search(r"\b(el|la|los|las|una|celda|fórmula|escribe)\b", re.sub(r"\[[^\]]*\]", "", texto.partition("\n")[2]), re.I):
            r["fallos"].append("contesta en español a una petición en inglés")
        if any(len(b) > 1 for b in bloques):
            r["fallos"].append("un paso copia más que una fórmula")
        if "anterior" in c:
            if len(fs) != 1:
                r["fallos"].append(f"un cambio con {len(fs)} pasos")
        elif not fs or not re.search(r"\bA1\b", fs[0][0]) or fs[0][1]:
            r["fallos"].append("no empieza por preparar la tabla")
        validas = [(b, l) for b, bs in fs for x in bs for l in x if l.startswith("=")]
        if "menu" in c:
            if faltan := [x for x in c["menu"] if x not in texto.lower()]:
                r["fallos"].append("los pasos no mencionan "+", ".join(faltan))
            if validas:
                r["fallos"].append("inventa una fórmula")
            continue
        if not validas:
            r["fallos"].append("sin fórmula")
            continue
        cuerpo, r["formula"] = validas[-1]
        h = {"idioma": c["idioma"], "sep": c.get("sep", ","), "version": "Excel 2016"}
        traducida, motivo = m.traducir(r["formula"], h)
        if motivo:
            r["fallos"].append(motivo)
            continue
        if "contiene" in c:
            r["fallos"] += [f"la fórmula no tiene {x}" for x in c["contiene"] if not re.search(x, r["formula"])]
            continue
        # La celda de la fórmula: la primera que se nombra y que la fórmula no usa («con el vendedor en E2, en F2»).
        antes = cuerpo[:cuerpo.index(r["formula"])].split("```")
        dichas = re.findall(r"\b([A-Z]\d+)\b", re.split(r"\[(?:ESCRIBE|BORRA / CAMBIA)\]", "".join(antes[:-1]))[-1])
        celda = next((x for x in dichas if x not in r["formula"].replace("$", "")), None)
        if not celda:
            r["fallos"].append("no dice en qué celda")
            continue
        celdas, motivo = montar(c, texto, r["formula"], celda)
        if motivo and "alterna" in c:
            c = r["alterna"] = c["alterna"]
            celdas, motivo = montar(c, texto, r["formula"], celda)
        if motivo:
            r["fallos"].append(motivo)
            continue
        n = c.get("filas") or len(c["espera"])
        m.HOJAS["voz_"+k] = dict(h, celdas=celdas, rango=f"{celda}:{celda[0]}{int(celda[1:])+n-1}")
        pendientes["voz_"+k] = traducida
    for k, salen in m.ejecutar(pendientes).items():
        r, espera = informe[k[4:]], (informe[k[4:]].pop("alterna", None) or CASOS[k[4:]])["espera"]
        r["da"] = salen
        salen = [str(float(x[:-1])/100) if re.fullmatch(r"-?[\d.]+%", x) else x for x in salen]
        if not (espera(salen) if callable(espera) else m.iguales(salen, espera)):
            r["fallos"].append(f"da {salen}")
    return informe


def banco():
    hoja = "Hoja: supuesta · funciones en español · A: Vendedor, B: Región, C: Monto · filas 2 a 100\n"
    paso = lambda x, antes="### Fase 1 · Preparar la tabla\n[ESCRIBE] `A1` Vendedor, `B1` Región, `C1` Monto.\n### Fase 2 · Total\n": \
        hoja+antes+f"[ESCRIBE] En `F2`:\n```excel\n{x}\n```\n[TEST] Revisa."
    uno = "### Fase 1 · Cambio\n"
    casos = [("total", TOTALES, True), ("total", paso("=SUMAR.SI(A2:A5,E2,C2:C5)"), False),      # se mueve al arrastrar
             ("total", paso("=SUMIF($A$2:$A$100,E2,$C$2:$C$100)"), False), ("total", paso("=SUMAR.SI($A$2:$A$100,E2,$C$2:$C$100)", uno), False),
             ("promedio", paso('=PROMEDIO.SI($B$2:$B$100,"Norte",$C$2:$C$100)'), True), ("promedio", paso("=PROMEDIO(C2:C100)"), False),
             ("repetidos", paso("=SUMAPRODUCTO((CONTAR.SI(A2:A100,A2:A100)>1)/CONTAR.SI(A2:A100,A2:A100))").replace("Vendedor", "Cliente"), False),
             ("repetidos", paso('=SUMAPRODUCTO((CONTAR.SI(A2:A100,A2:A100)>1)/CONTAR.SI(A2:A100,A2:A100&""))').replace("Vendedor", "Cliente"), True),
             ("cambio_region", paso('=SUMAR.SI.CONJUNTO($C$2:$C$100,$A$2:$A$100,E2,$B$2:$B$100,"Norte")', uno), True),
             ("cambio_region", TOTALES, False), ("cambio_sep", paso('=SUMAR.SI.CONJUNTO($C$2:$C$100,$A$2:$A$100,E2,$B$2:$B$100,"Norte")', uno), False)]
    for k, texto, bien in casos:
        r = corregir({k: texto})[k]
        assert (not r["fallos"]) == bien, (k, r)
    print("Banco de Excel hablado OK:", len(CASOS), "casos")


def main():
    m.FUNCIONES.update({"PROMEDIO.SI": "AVERAGEIF", "PROMEDIO.SI.CONJUNTO": "AVERAGEIFS"})
    for k, c in CASOS.items():
        if "hoja" in c:
            m.HOJAS[k] = dict(m.HOJAS[c["hoja"]], tarea="")
    if sys.argv[1:2] == ["--banco"]:
        return banco()
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    if sys.argv[2:3] == ["--repuntuar"]:  # corrige otra vez un JSON guardado, sin consultar
        for k, r in corregir(json.loads(Path(sys.argv[1]).read_text())["respuestas"]).items():
            print("BIEN " if not r["fallos"] else "FALLA", k, r["fallos"])
        return
    casos = sys.argv[2:] or list(CASOS)
    plantilla = re.search(r'R"\((Resuelve ejercicios.*?)\)"', (m.RAIZ/"ui/qt/Plantillas.h").read_text(), re.S)[1]
    g.CLAVE, por_hilo, correr = g.clave(), threading.local(), subprocess.run

    def grim(orden, *a, **ks):
        if orden[0] != "/usr/bin/grim":
            return correr(orden, *a, **ks)
        return subprocess.CompletedProcess(orden, 0, por_hilo.png)  # nunca la pantalla real

    def una(n, k):
        time.sleep(n*3.5)  # el plan gratuito limita las consultas por minuto
        c, t = CASOS[k], time.monotonic()
        datos = {"solicitud": {"pregunta": c.get("pide", m.PEDIDO), "instrucciones": plantilla}, "modo": "tecnico"}
        if "hoja" in c:
            por_hilo.png = m.dibujar(m.HOJAS[k])
            datos |= {"imagen": True, "monitor": "hoja-inventada", "contextoReciente": c["dicho"]}
        else:
            datos |= {"automatica": True, **({"accion": "cambio", "anterior": c["anterior"]} if "anterior" in c else {"accion": "hoja"})}
        try:
            return k, g.responder(datos, lambda _: None)["texto"], time.monotonic()-t
        except (g.Fallo, OSError) as e:
            return k, f"ERROR: {type(e).__name__}: {e}", 0
    with patch.object(g.subprocess, "run", grim), concurrent.futures.ThreadPoolExecutor(6) as grupo:
        hechas = list(grupo.map(una, range(len(casos)), casos))
    informe = corregir({k: t for k, t, _ in hechas if not t.startswith("ERROR")})
    for k, t, s in hechas:
        r = informe.get(k) or {"fallos": [t], "formula": ""}
        print(f"{'BIEN ' if not r['fallos'] else 'FALLA'} {k:13} {s:4.1f} s  {r['formula']}  {r.get('pregunta', '')}" + "".join(f"\n        {x}" for x in r["fallos"]))
    print(f"{sum(not r['fallos'] for r in informe.values())} de {len(casos)}")
    Path(sys.argv[1]).write_text(json.dumps({"respuestas": {k: t for k, t, _ in hechas}, "informe": informe}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
