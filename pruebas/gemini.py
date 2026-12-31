"""Pruebas sin Internet, sin llavero y sin capturar audio ni imagen de la sesión."""
import asyncio
import base64
import importlib.util
import io
import json
import os
from pathlib import Path
from unittest.mock import patch, Mock, AsyncMock
import wave

raiz = Path(__file__).resolve().parents[1]

def cargar(nombre, ruta):
    spec=importlib.util.spec_from_file_location(nombre,raiz/ruta)
    modulo=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo

g=cargar("cliente","ui/qt/gemini.py")
v=cargar("voz","prototipos/p4-local/vivo.py")
def respuesta(texto):
    return Mock(status=200,read=Mock(return_value=json.dumps({"candidates":[{"finishReason":"STOP",
        "content":{"parts":[{"thought":True,"text":"omitir"},{"text":texto}]}}]}).encode()))

def validar():
    con=Mock()
    with patch.object(g.http.client,"HTTPSConnection",return_value=con) as https, \
         patch.object(g,"clave",return_value="clave-ficticia"),patch.object(g.subprocess,"run") as ejecutar:
        con.getresponse.return_value=respuesta("Seis")
        datos={"solicitud":{"pregunta":"Suma los pares","instrucciones":"Explica la solución"}}
        assert g.responder(datos)=={"texto":"Seis"}
        ejecutar.assert_not_called()
        datos["solicitud"]["referencias"]=[{"fuente":"CV.pdf","pagina":0,"texto":"x"*50000},
                                           {"fuente":"Notas","pagina":0,"texto":"y"*50000}]
        g.responder(datos)
        partes=json.loads(con.request.call_args.args[2])["contents"][0]["parts"]
        docs=json.loads(partes[0]["text"])["documentos_del_usuario"]
        assert [d["fuente"] for d in docs]==["CV.pdf","Notas"] and sum(len(d["texto"]) for d in docs)==60000
        final=json.loads(partes[1]["text"])
        assert final["pregunta"]=="Suma los pares" and final["plantilla_del_usuario"]=="Explica la solución"
        del datos["solicitud"]["referencias"]
        metodo,ruta,contenido,cabeceras=con.request.call_args.args
        assert metodo=="POST" and "clave-ficticia" not in ruta+contenido.decode()
        assert cabeceras["x-goog-api-key"]=="clave-ficticia"
        assert https.call_args.args[0]=="generativelanguage.googleapis.com"
        datos.update(imagen=True,monitor="eDP-1")
        ejecutar.return_value=Mock(returncode=0,stdout=b"\x89PNGsimulado")
        assert g.responder(datos)["texto"]=="Seis"
        assert ejecutar.call_args.args[0]==["/usr/bin/grim","-o","eDP-1","-"]
        partes=json.loads(con.request.call_args.args[2])["contents"][0]["parts"]
        assert partes[1]["inlineData"]["mimeType"]=="image/png"
        # «Fix error» recorta la última ventana usada del monitor, sin contar a Ghost.
        monitores=json.dumps([{"name":"eDP-1","id":0,"activeWorkspace":{"id":3},"specialWorkspace":{"id":0}}]).encode()
        clientes=json.dumps([
            {"class":"ghost-ui","mapped":True,"hidden":False,"monitor":0,"workspace":{"id":3},"focusHistoryID":0,"at":[10,10],"size":[800,300]},
            {"class":"code","mapped":True,"hidden":False,"monitor":0,"workspace":{"id":3},"focusHistoryID":1,"at":[0,40],"size":[1200,900]},
            {"class":"brave","mapped":True,"hidden":False,"monitor":0,"workspace":{"id":5},"focusHistoryID":2,"at":[0,0],"size":[1920,1200]}]).encode()
        activa=json.dumps({"class":"ghost-ui","at":[10,10],"size":[800,300]}).encode()
        def hypr(orden, **_):
            if orden[0]=="/usr/bin/hyprctl":
                return Mock(returncode=0,stdout={"monitors":monitores,"clients":clientes,"activewindow":activa}[orden[2]])
            return Mock(returncode=0,stdout=b"\x89PNGsimulado")
        ejecutar.side_effect=hypr
        g.responder({"solicitud":{"pregunta":"Arregla","instrucciones":""},"imagen":True,"monitor":"ventana:eDP-1"})
        assert ejecutar.call_args.args[0]==["/usr/bin/grim","-g","0,40 1200x900","-"], ejecutar.call_args.args[0]
        # Con dos monitores manda la ventana que usas, no la del monitor donde está Ghost.
        monitores=json.dumps([{"name":"eDP-1","id":0,"activeWorkspace":{"id":3},"specialWorkspace":{"id":0}},
                              {"name":"HDMI-A-1","id":1,"activeWorkspace":{"id":7},"specialWorkspace":{"id":0}}]).encode()
        ejercicio={"class":"leetcode","mapped":True,"hidden":False,"monitor":1,"workspace":{"id":7},"focusHistoryID":1,"at":[1920,0],"size":[1600,900]}
        otras=json.loads(clientes)
        otras[1]["focusHistoryID"]=4
        clientes=json.dumps(otras+[ejercicio]).encode()
        assert g.recorte_ventana()=="1920,0 1600x900", "con Ghost activo, la última usada en cualquier monitor"
        activa=json.dumps(ejercicio).encode()
        clientes=b"[]"
        assert g.recorte_ventana()=="1920,0 1600x900", "la activa"
        activa=b"{}"
        assert g.recorte_ventana() is None
        # Sin una ventana verificable, «Fix error» no captura el monitor entero: falla.
        clientes=json.dumps([{"class":"ghost-ui","mapped":True,"hidden":False,"monitor":0,"workspace":{"id":3},
                                           "focusHistoryID":0,"at":[10,10],"size":[800,300]}]).encode()
        ejecutar.reset_mock()
        try:
            g.responder({"solicitud":{"pregunta":"Arregla","instrucciones":""},"imagen":True,"monitor":"ventana:eDP-1"})
            raise AssertionError("capturó sin ventana")
        except g.Fallo as e:
            assert "No encontré la ventana" in str(e)
        assert not any(c.args[0][0]=="/usr/bin/grim" for c in ejecutar.call_args_list)
        ejecutar.side_effect=None
        # Streaming: cada trozo avisa del texto acumulado; la ruta pide alt=sse.
        trozos=[b'data: {"candidates":[{"content":{"parts":[{"thought":true,"text":"omitir"}]}}]}\n', b"\n",
                b'data: {"candidates":[{"content":{"parts":[{"text":"Uso una "}]}}]}\n', b"\n",
                b'data: {"candidates":[{"content":{"parts":[{"text":"cola."}]},"finishReason":"STOP"}]}\n', b""]
        con.getresponse.return_value=Mock(status=200,readline=Mock(side_effect=trozos))
        vistos=[]
        assert g.responder({"solicitud":{"pregunta":"¿Qué usarías?","instrucciones":""}},vistos.append)=={"texto":"Uso una cola."}
        assert vistos==["Uso una ","Uso una cola."], vistos
        assert ":streamGenerateContent?alt=sse" in con.request.call_args.args[1]
        # Memoria de hilo: los turnos previos van como datos, recortados y con su instrucción.
        con.getresponse.return_value=respuesta("Seis")
        largo=[{"pregunta":f"p{i}","respuesta":"r"*2000} for i in range(7)]+["basura"]
        g.responder({"solicitud":{"pregunta":"¿Y esa parte?","instrucciones":""},"historial":largo})
        cuerpo=json.loads(con.request.call_args.args[2])
        previos=[json.loads(x["text"])["conversacion_previa"] for x in cuerpo["contents"][0]["parts"]
                 if "conversacion_previa" in x.get("text","")][0]
        assert [t["pregunta"] for t in previos]==["p3","p4","p5","p6"] and all(len(t["respuesta"])==1500 for t in previos)
        assert "conversacion_previa" in cuerpo["systemInstruction"]["parts"][0]["text"]
        g.responder({"solicitud":{"pregunta":"Hola","instrucciones":""}})
        assert "conversacion_previa" not in json.dumps(json.loads(con.request.call_args.args[2]),ensure_ascii=False)
        # Contexto reciente: lo que dijo el sistema antes de la pregunta, como dato y recortado por lo viejo.
        g.responder({"solicitud":{"pregunta":"¿Cómo buscarías?","instrucciones":""},"automatica":True,
                     "contextoReciente":["viejo"+"x"*2990,"Arreglo ordenado."," ",7,"No cabe en memoria."]})
        cuerpo=json.loads(con.request.call_args.args[2])
        partes=[json.loads(x["text"]) for x in cuerpo["contents"][0]["parts"]]
        assert partes[0]=={"contexto_reciente":["Arreglo ordenado.","No cabe en memoria."]} and partes[-1]["pregunta"]=="¿Cómo buscarías?"
        assert "contexto_reciente" in cuerpo["systemInstruction"]["parts"][0]["text"]
        for vacio in (None,[],"texto",[""]):
            g.responder({"solicitud":{"pregunta":"Hola","instrucciones":""},"contextoReciente":vacio})
            assert b"contexto_reciente" not in con.request.call_args.args[2]
        # Pregunta lateral: llega mientras se programa un ejercicio Técnico y lo lleva como dato.
        g.responder({"solicitud":{"pregunta":"What are you doing right now?","instrucciones":""},"modo":"lateral",
                     "ejercicio":"Enunciado: invierte una lista\nVoy en la fase 2 de 3 · Recorrer"})
        cuerpo=json.loads(con.request.call_args.args[2])
        partes=[json.loads(x["text"]) for x in cuerpo["contents"][0]["parts"]]
        sistema=cuerpo["systemInstruction"]["parts"][0]["text"]
        assert partes[0]["ejercicio_en_curso"].startswith("Enunciado: invierte") and partes[-1]["pregunta"].startswith("What are")
        assert "ejercicio_en_curso" in sistema and "primera persona" in sistema and "### Fase N" not in sistema
        assert cuerpo["generationConfig"]["maxOutputTokens"]==4096
        # Con fuentes, los documentos de una lateral tienen el tope de Auto.
        g.responder({"solicitud":{"pregunta":"Tell me about your last project","instrucciones":"",
                     "referencias":[{"fuente":"CV","texto":"x"*50000}]},"modo":"lateral","ejercicio":"Enunciado"})
        partes=[json.loads(x["text"]) for x in json.loads(con.request.call_args.args[2])["contents"][0]["parts"]]
        assert sum(len(d["texto"]) for d in partes[0]["documentos_del_usuario"])==16000 and "ejercicio_en_curso" in partes[1]
        for sin in ({"modo":"lateral"},{"modo":"lateral","ejercicio":""},{"ejercicio":"Enunciado"}):
            g.responder({"solicitud":{"pregunta":"Hola","instrucciones":""},**sin})
            assert b"ejercicio_en_curso" not in con.request.call_args.args[2]
        # Modo Técnico: instrucción por fases; las acciones llevan la solución anterior.
        tec={"solicitud":{"pregunta":"Invierte una lista ligada","instrucciones":""},"modo":"tecnico",
             "accion":"fix","anterior":"### Fase 1 · Base\n[ESCRIBE]","imagen":True,"monitor":"eDP-1"}
        assert g.responder(tec)["texto"]=="Seis"
        cuerpo=json.loads(con.request.call_args.args[2])
        sistema=json.dumps(cuerpo.get("systemInstruction") or cuerpo.get("system_instruction"),ensure_ascii=False)
        assert "### Fase N" in sistema and "[BORRA / CAMBIA]" in sistema and "Corrección" in sistema
        partes=cuerpo["contents"][0]["parts"]
        assert json.loads(partes[0]["text"])["solucion_anterior"].startswith("### Fase 1")
        assert partes[-1]["inlineData"]["mimeType"]=="image/png"
        # Con captura razona un poco antes de escribir; sin ella, responde como siempre.
        assert cuerpo["generationConfig"]=={"temperature":0,"maxOutputTokens":8192,"thinkingConfig":{"thinkingBudget":1024}}
        # Las reglas de hoja de cálculo van con Técnico y con sus acciones, no con lo demás.
        assert all(x in sistema.lower() for x in ("hoja de cálculo","```excel","separador","<>"))
        g.responder({"solicitud":{"pregunta":"Hola","instrucciones":""}})
        assert "hoja de cálculo" not in json.loads(con.request.call_args.args[2])["systemInstruction"]["parts"][0]["text"]
        # Con captura, lo que se acaba de decir es la tarea; en Auto, solo el planteamiento de la pregunta.
        lectura=dict(tec,accion="",contextoReciente=["Quiero el total por vendedor."])
        g.responder(lectura)
        cuerpo=json.loads(con.request.call_args.args[2])
        sistema=cuerpo["systemInstruction"]["parts"][0]["text"]
        assert json.loads(cuerpo["contents"][0]["parts"][0]["text"])=={"contexto_reciente":["Quiero el total por vendedor."]}
        assert g.DICHO in sistema and g.RECIENTE not in sistema
        g.responder(dict(lectura,imagen=False))
        assert g.RECIENTE in json.loads(con.request.call_args.args[2])["systemInstruction"]["parts"][0]["text"]
        # Un cambio en la hoja («ahora por mes») parte de la solución anterior y razona como con captura.
        g.responder(dict(tec,accion="cambio",anterior="Hoja: supuesta\n### Fase 1 · Total",imagen=False))
        cuerpo=json.loads(con.request.call_args.args[2])
        assert json.loads(cuerpo["contents"][0]["parts"][0]["text"])["solucion_anterior"].startswith("Hoja: supuesta")
        assert g.ACCIONES["cambio"] in cuerpo["systemInstruction"]["parts"][0]["text"] and "thinkingConfig" in cuerpo["generationConfig"]
        # Una tarea de Excel sin hoja: Gemini lo sabe y razona, sin hablarle de una solución que nunca hubo.
        g.responder(dict(tec,accion="hoja",anterior="",imagen=False))
        cuerpo=json.loads(con.request.call_args.args[2])
        sistema=cuerpo["systemInstruction"]["parts"][0]["text"]
        assert g.ACCIONES["hoja"] in sistema and "No tienes solucion_anterior" not in sistema and "thinkingConfig" in cuerpo["generationConfig"]
        # El idioma lo decide Ghost: con las reglas en español, Gemini contestaba en español a peticiones en inglés.
        for frase, idioma in (("I want you to calculate the average for each department.","inglés"),
                              ("Please split the full name into first and last name.","inglés"),
                              ("Create a column that flags orders over one thousand dollars.","inglés"),
                              ("Haz una tabla dinámica con las ventas por región","español"),
                              ("Agrega una columna que diga approved si el score es mayor a 70","español"),
                              ("¿Cómo harías un VLOOKUP para traer el precio?","español")):
            for accion in ("hoja","cambio"):
                g.responder(dict(tec,accion=accion,anterior="Hoja: supuesta" if accion=="cambio" else "",imagen=False,
                                 solicitud=dict(tec["solicitud"],pregunta=frase)))
                sistema=json.loads(con.request.call_args.args[2])["systemInstruction"]["parts"][0]["text"]
                assert sistema.count(f"La petición está en {idioma}")==1, (frase, accion)
        # Sin la solución anterior (se hizo con fuentes y ahora están apagadas), la acción parte de la pregunta.
        g.responder(dict(tec,anterior=""))
        cuerpo=json.loads(con.request.call_args.args[2])
        assert "solucion_anterior" not in json.dumps(cuerpo["contents"]) and \
            "No tienes solucion_anterior" in cuerpo["systemInstruction"]["parts"][0]["text"]
        sin_accion=dict(tec,accion="otra",imagen=False)
        g.responder(sin_accion)
        cuerpo=json.loads(con.request.call_args.args[2])
        assert "solucion_anterior" not in json.dumps(cuerpo["contents"],ensure_ascii=False)
        assert "Corrección" not in json.dumps(cuerpo.get("systemInstruction") or cuerpo.get("system_instruction"),ensure_ascii=False)
        con.getresponse.return_value=respuesta(json.dumps({"texto":"Hello","idioma":"en"}))
        assert g.transcribir(bytes(32000))["idioma"]=="en"
        datos=json.loads(con.request.call_args.args[2])
        audio=base64.b64decode(datos["contents"][0]["parts"][0]["inlineData"]["data"])
        with wave.open(io.BytesIO(audio)) as w:
            assert w.getframerate()==16000 and w.getnframes()==16000 and w.getnchannels()==1
        con.getresponse.side_effect=[Mock(status=503),respuesta(json.dumps({"texto":"Sí","idioma":"es"}))]
        assert g.transcribir(bytes(32000))["texto"]=="Sí"
        con.getresponse.side_effect=None
        antes=con.request.call_count
        con.getresponse.return_value=Mock(status=429)
        try:
            g.transcribir(bytes(32000))
            raise AssertionError("Se ignoró la cuota")
        except g.Fallo as e:
            assert "Cuota" in str(e) and con.request.call_count==antes+1

        con.getresponse.side_effect=[TimeoutError(),respuesta("Recuperada")]
        assert g.generar("clave-ficticia","prueba",[])=="Recuperada"
        con.getresponse.side_effect=[Mock(status=503),respuesta("Texto")]
        assert g.generar("clave-ficticia","prueba",[])=="Texto"
        for detalle, esperado in [({"retryDelay":"5s"},"6 s"),({"violations":[{"quotaId":"RequestsPerDay"}]},"diario")]:
            r=Mock(status=429,read=Mock(return_value=json.dumps({"error":{"details":[detalle]}}).encode()))
            assert esperado in g.aviso_cuota(r)

def sse(texto, fin=None):
    c={"content":{"parts":[{"text":texto}]}}
    return b"data: "+json.dumps({"candidates":[dict(c,finishReason=fin) if fin else c]}).encode()+b"\n"

def cortes():
    """Lo que ya se vio no se pierde ni se reintenta; sin nada en la vista, sí se reintenta."""
    con=Mock()
    pregunta={"solicitud":{"pregunta":"¿Qué es REST?","instrucciones":""}}
    tecnica=dict(pregunta,modo="tecnico")
    def pedir(datos,*respuestas):
        vistos=[]
        con.reset_mock()
        con.getresponse.side_effect=[Mock(status=200,readline=Mock(side_effect=r)) for r in respuestas]
        return g.responder(json.loads(json.dumps(datos)),vistos.append),vistos,con.request.call_count
    def cuerpo():
        return json.loads(con.request.call_args.args[2])
    with patch.object(g.http.client,"HTTPSConnection",return_value=con), patch.object(g,"clave",return_value="k"), \
         patch.object(g.time,"sleep"):
        for final,motivo in [([sse(" con HTTP","MAX_TOKENS"),b""],"limite"), ([b""],"corte"), ([TimeoutError()],"corte"),
                             ([ConnectionResetError()],"corte"), ([g.http.client.IncompleteRead(b"")],"corte"),
                             ([g.ssl.SSLError()],"corte"), ([b'data: {"candid'],"corte")]:
            r,vistos,veces=pedir(pregunta,[sse("Es un estilo")]+final)
            assert r=={"texto":vistos[-1],"incompleta":motivo} and "" not in vistos and veces==1, (r,vistos,veces)
        # Sin nada en la vista, un cuelgue o un cierre se repite una vez.
        for inicio in ([TimeoutError()],[b""],[ConnectionResetError()]):
            r,vistos,veces=pedir(pregunta,inicio,[sse("Un estilo","STOP"),b""])
            assert r=={"texto":"Un estilo"} and vistos==["Un estilo"] and veces==2, (r,vistos,veces)
        # Auto con audio: lo que ya se vio manda; un AUDIO_INSUFICIENTE a medias nunca se vio.
        b=io.BytesIO()
        with wave.open(b,"wb") as w:
            w.setparams((1,2,16000,0,"NONE","")); w.writeframes(b"\1\0"*16000)
        auto=dict(pregunta,automatica=True,audioAuto=base64.b64encode(b.getvalue()).decode())
        r,_,veces=pedir(auto,[sse("Es un"),TimeoutError()])
        assert r=={"texto":"Es un","via":"audio","incompleta":"corte"} and veces==1
        r,vistos,veces=pedir(auto,[sse("AUDIO_INS"),b""],[sse("Un estilo","STOP"),b""])
        assert r=={"texto":"Un estilo","via":"texto"} and vistos==["Un estilo"] and veces==2
        # Técnico tiene más sitio: una solución por fases no cabe siempre en 4096.
        pedir(tecnica,[sse("x","STOP"),b""])
        assert cuerpo()["generationConfig"]=={"temperature":0.35,"maxOutputTokens":8192}
        pedir(pregunta,[sse("x","STOP"),b""])
        assert cuerpo()["generationConfig"]["maxOutputTokens"]==4096
        r,vistos,_=pedir(tecnica,[sse("Hoja: =SUMA(A1,A2)\n### Fase 1 · A\n[ESCRIBE]\n```excel\n=SI(A1;1"),sse(";2)\n```","STOP"),b""])
        assert "=SI(A1,1,2)" in r["texto"] and vistos[0].endswith("=SI(A1,1") and "=SI(A1,1,2)" in vistos[-1], (r,vistos)
        # Un cambio que llega por voz también sale con el separador de la hoja.
        r,_,_=pedir(dict(auto,modo="tecnico",accion="cambio",anterior="Hoja: =SUMA(A1,A2)"),
                    [sse("Hoja: =SUMA(A1,A2)\n### Fase 1 · A\n[ESCRIBE]\n```excel\n=SI(A1;1;2)\n```","STOP"),b""])
        assert "=SI(A1,1,2)" in r["texto"] and r["via"]=="audio", r
        # Continuar: viaja lo ya visto, sin la palabra a medias, y vuelve todo unido.
        r,vistos,_=pedir(dict(pregunta,continuar="REST usa recur"),[sse("recursos y"),sse(" verbos.","STOP"),b""])
        assert r=={"texto":"REST usa recursos y verbos."} and vistos==["REST usa recursos y","REST usa recursos y verbos."], (r,vistos)
        assert json.loads(cuerpo()["contents"][0]["parts"][0]["text"])=={"respuesta_cortada":"REST usa "}
        assert "respuesta_cortada" in cuerpo()["systemInstruction"]["parts"][0]["text"]
        # Dentro de un bloque de código se retoma la línea entera, con su sangría.
        codigo="### Fase 1 · A\n[ESCRIBE]\n```python\ndef f(x):\n    y = x\n    ret"
        for seguida in ("    return y\n```\n[TEST] f(1) → 1","```python\n    return y\n```\n[TEST] f(1) → 1",
                        "def f(x):\n    y = x\n    return y\n```\n[TEST] f(1) → 1"):
            r,_,_=pedir(dict(tecnica,continuar=codigo),[sse(seguida,"STOP"),b""])
            assert r["texto"]=="### Fase 1 · A\n[ESCRIBE]\n```python\ndef f(x):\n    y = x\n    return y\n```\n[TEST] f(1) → 1", r
        # Si se vuelve a cortar, queda todo lo unido.
        r,_,_=pedir(dict(pregunta,continuar="REST usa recur"),[sse("recursos"),b""])
        assert r=={"texto":"REST usa recursos","incompleta":"corte"}

def separador():
    """Las fórmulas salen con el separador de la barra que Gemini copió en su primera línea."""
    def hoja(barra, formula, valla="excel"):
        return f"Hoja: menús en español · Excel 2019 · {barra} · A: Región\n### Fase 1 · A, b; c\n[ESCRIBE] En `F2`, arrastra; listo\n```{valla}\n{formula}\n```\n[TEST] F2, 5; ok"
    for barra, sale, queda in (
            ("=SUMA(C2,C3)", '=SUMAR.SI(\'Mi; hoja\'!$B$2:$B$6;A2;C2:C6)&"a;b, c"', '=SUMAR.SI(\'Mi; hoja\'!$B$2:$B$6,A2,C2:C6)&"a;b, c"'),
            ("=SUMA(C2;C3)", '=SI(B2>=1000,B2*0.05,"n,o")', '=SI(B2>=1000;B2*0,05;"n,o")'),
            ("=SUMA(C2,C3)", "=SI(B2>5;0,5;1)", "=SI(B2>5,0.5,1)"),
            ("=SUMA(C2;C3)", "=SI(B2>5;0,5;1)", "=SI(B2>5;0,5;1)"),
            ("=SUMA(C2,C3)", "=SI(B2>5,0.5,1)", "=SI(B2>5,0.5,1)"),
            ("=SUMA(C2:C9)", "=SI(B2>5;1;0)", "=SI(B2>5;1;0)"),            # la barra no dice cuál es
            ("Región", "=SI(B2>5;1;0)", "=SI(B2>5;1;0)"),
            ("=SUMA(C2,C3)", "=BUSCARV(A2;{1;2};2;0)", "=BUSCARV(A2;{1;2};2;0)")):  # matriz: no se toca
        assert g.separador_visible(hoja(barra,sale))==hoja(barra,queda), (barra,sale,g.separador_visible(hoja(barra,sale)))
    # En un diff cambia la línea nueva; la vieja se deja como estaba. A medio llegar, también vale.
    d=hoja("=BUSCARV(B2,E2:F5,2,FALSO)","- =BUSCARV(B2;E2)\n+ =BUSCARV(B2;$E$2)","diff")
    assert "- =BUSCARV(B2;E2)\n+ =BUSCARV(B2,$E$2)" in g.separador_visible(d)
    assert g.separador_visible(hoja("=SUMA(C2,C3)","=SI(B2;1").split("\n```\n[TEST]")[0]).endswith("=SI(B2,1")
    # Sin la línea de la hoja no es Excel: el código no se toca.
    python="### Fase 1 · A\n[ESCRIBE]\n```python\n=f(a;b,c)\n```"
    assert g.separador_visible(python)==python
    # Sin hoja a la vista no hay barra que copiar: manda la coma, como pide la regla.
    supuesta="Hoja: supuesta · funciones en español · A: Cliente · filas 2 a 100\n```excel\n=SI(A2;\"a;b\";1,5)\n```\nDi a; luego b"
    assert g.separador_visible(supuesta)==supuesta.replace('=SI(A2;"a;b";1,5)','=SI(A2,"a;b",1.5)'), g.separador_visible(supuesta)
    assert g.separador_visible("Hoja: supuesta\n```excel\n=SI(A2,1,2)\n```")=="Hoja: supuesta\n```excel\n=SI(A2,1,2)\n```"

def dos_lineas():
    # La línea 1 decide qué opción se marca: ni el número de la opción ni el signo se pueden perder.
    for dado, visto in [("3) 45\n40 + 5","3) 45\n40 + 5"), ("2. 1,024\n2^10","2. 1,024\n2^10"),
                        ("- 16.7%\n(5-6)/6","- 16.7%\n(5-6)/6"), ("-16.7%\nbaja","-16.7%\nbaja"),
                        ("**3) -45**\n- 5 - 40 = -45","3) -45\n- 5 - 40 = -45"), ("1) 2) y 3)\nregla","1) 2) y 3)\nregla"),
                        # Las viñetas de verdad sí se quitan.
                        ("* 3) 45\n• 40 + 5","3) 45\n40 + 5"), ("- B) 7\n- Suma los pares","B) 7\nSuma los pares"),
                        ("1. B) 7\n- (3+4)","B) 7\n(3+4)"), ("\n\nB) 7\n\nregla\nsobra","B) 7\nregla")]:
        assert g.dos_lineas(dado)==visto, (dado, g.dos_lineas(dado))

def rapido():
    con=Mock()
    png=base64.b64encode(b"\x89PNG\r\n\x1a\n"+b"x"*100).decode()
    with patch.object(g.http.client,"HTTPSConnection",return_value=con), \
         patch.object(g,"clave",return_value="clave-ficticia"),patch.object(g.subprocess,"run") as ejecutar:
        con.getresponse.return_value=respuesta("**B) 15.6%**\n- (624-540)/540 = 15.6 %\nTexto de más")
        r=g.responder({"modo":"rapido","imagenes":[png,png],"solicitud":{"pregunta":"x"}})
        assert r=={"texto":"B) 15.6%\n(624-540)/540 = 15.6 %","via":"rapido"}, r
        ejecutar.assert_not_called()  # las capturas llegan de la interfaz; aquí no se captura nada
        metodo,ruta,contenido,_=con.request.call_args.args
        cuerpo=json.loads(contenido)
        assert g.MODELO_RAPIDO in ruta and cuerpo["generationConfig"]["thinkingConfig"]["thinkingBudget"]==1024
        partes=cuerpo["contents"][0]["parts"]
        assert [p["inlineData"]["mimeType"] for p in partes[1:]]==["image/png"]*2
        assert "dos líneas" in cuerpo["systemInstruction"]["parts"][0]["text"]
        # Re-analizar: si el primer modelo fuerte no tiene cuota, pasa al siguiente.
        con.getresponse.side_effect=[Mock(status=429,read=Mock(return_value=b"{}")),respuesta("C) 7\nregla")]
        r=g.responder({"modo":"rapido","imagenes":[png],"fuerte":True})
        assert r=={"texto":"C) 7\nregla","via":"fuerte"}
        rutas=[c.args[1] for c in con.request.call_args_list[-2:]]
        assert g.MODELOS_FUERTES[0] in rutas[0] and g.MODELOS_FUERTES[1] in rutas[1]
        # Si ningún modelo fuerte responde (cuota o 503), el respaldo es Flash-Lite con mucho más razonamiento.
        con.getresponse.side_effect=[Mock(status=429,read=Mock(return_value=b"{}")),Mock(status=503),
                                     Mock(status=503),respuesta("D) 42\nregla")]
        r=g.responder({"modo":"rapido","imagenes":[png],"fuerte":True})
        assert r=={"texto":"D) 42\nregla","via":"respaldo"}, r
        ultima=con.request.call_args_list[-1].args
        assert g.MODELO_RAPIDO in ultima[1]
        assert json.loads(ultima[2])["generationConfig"]["thinkingConfig"]["thinkingBudget"]==g.PENSAR_RESPALDO==8192
        # Y si el respaldo también falla, el error sí llega a la vista.
        con.getresponse.side_effect=[Mock(status=503)]*4
        try:
            g.responder({"modo":"rapido","imagenes":[png],"fuerte":True})
            raise AssertionError("se ocultó el fallo del respaldo")
        except g.Temporal:
            pass
        con.getresponse.side_effect=None
        for malas in ([], [png]*5, ["no es base64"], [base64.b64encode(b"GIF89a").decode()]):
            try:
                g.responder({"modo":"rapido","imagenes":malas})
                raise AssertionError("se aceptaron capturas inválidas")
            except g.Fallo:
                pass

def llavero():
    with patch.dict(os.environ,{"GEMINI_API_KEY":"e"*20,"GOOGLE_API_KEY":"o"*20}), \
         patch.object(g.subprocess,"run") as ejecutar:
        ejecutar.return_value=Mock(returncode=0,stdout=b"l"*20+b"\n")
        assert g.clave()=="l"*20
        ejecutar.return_value=Mock(returncode=1,stdout=b"")
        try:
            g.clave()
            raise AssertionError("Se usó una clave del entorno")
        except g.Fallo as e:
            assert str(e)==g.SIN_CLAVE

def reserva():
    # Plazo al primer byte: solo el primer intento lo lleva; el reintento espera el plazo largo.
    with patch.object(g,"solicitar",side_effect=[TimeoutError(),"bien"]) as pedir, patch.object(g.time,"sleep") as dormir:
        assert g.generar("k","s",[],primer=6)=="bien"
        assert [c.kwargs["primer"] for c in pedir.call_args_list]==[6,None]
        dormir.assert_not_called()  # tras un cuelgue se reintenta al momento
    with patch.object(g,"solicitar",side_effect=[g.Temporal("503"),"bien"]), patch.object(g.time,"sleep") as dormir:
        assert g.generar("k","s",[])=="bien" and dormir.called
    with patch.object(g,"solicitar",return_value="bien") as pedir, patch.object(g,"clave",return_value="k"):
        g.responder({"solicitud":{"pregunta":"¿Qué es REST?","instrucciones":""}})
        assert pedir.call_args.kwargs["primer"]==g.PRIMER_BYTE
    # La reserva entrega su conexión abierta a la primera consulta.
    lista,nueva=Mock(),Mock()
    lista.getresponse.return_value=respuesta("Desde la reserva")
    nueva.getresponse.return_value=respuesta("Por conexión nueva")
    datos={"solicitud":{"pregunta":"¿Qué es REST?","instrucciones":""}}
    with patch.object(g.http.client,"HTTPSConnection",return_value=nueva) as https, patch.object(g,"clave",return_value="k"):
        g.CONEXION=(lista,g.time.monotonic())
        assert g.responder(dict(datos))["texto"]=="Desde la reserva" and not https.called and g.CONEXION is None
        # Si el servidor ya la cerró, se repite al momento por otra, sin gastar un intento ni esperar.
        lista.getresponse.side_effect=g.http.client.RemoteDisconnected()
        g.CONEXION=(lista,g.time.monotonic())
        with patch.object(g.time,"sleep") as dormir:
            assert g.responder(dict(datos))["texto"]=="Por conexión nueva"
            dormir.assert_not_called()
        assert https.call_count==1 and lista.close.called
        # Una conexión vieja no se usa.
        vieja=Mock()
        g.CONEXION=(vieja,g.time.monotonic()-g.RESERVA_ESPERA)
        assert g.responder(dict(datos))["texto"]=="Por conexión nueva"
        assert vieja.close.called and not vieja.request.called
    # Sin consulta a tiempo, la reserva sale sin escribir nada ni llamar a Gemini.
    abierta=Mock()
    with patch.object(g,"clave",return_value="k"), patch.object(g.http.client,"HTTPSConnection",return_value=abierta), \
         patch.object(g.select,"select",return_value=([],[],[])):
        try:
            g.reservar()
            raise AssertionError("La reserva debía salir")
        except SystemExit as e:
            assert e.code==0 and abierta.connect.called and not abierta.request.called
    g.CLAVE=g.CONEXION=None

async def privacidad():
    sesion=v.Sesion()
    sesion.permiso=AsyncMock(side_effect=v.Fin("pausa"))
    sesion.iniciar=AsyncMock()
    try:
        await sesion.gemini(bytes(32000))
        raise AssertionError("Faltó la pausa")
    except v.Fin:
        sesion.iniciar.assert_not_called()
    assert not sesion.nube

if __name__=="__main__":
    validar()
    cortes()
    separador()
    dos_lineas()
    rapido()
    llavero()
    reserva()
    asyncio.run(privacidad())
    print("Texto, imagen, recorte de ventana, Rápido, streaming, cortes, historial, Técnico, WAV, cuota, llavero, reserva y pausa OK")
