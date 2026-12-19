#!/usr/bin/env python3
"""A36 (ADR-0004, D16c): recolector de solo lectura para identificar la app que consume
una transmisión por el portal de Hyprland.

Solo lee: pw-dump, /proc, rpm -qf, flatpak info, hyprctl clients. No escribe nada salvo
el informe en stdout. La salida de pw-dump nunca se guarda en disco (contiene el nombre
del equipo y del usuario). El informe no incluye PID, títulos ni nombres de nodo.

Uso: python3 -I recoger.py
"""
import json
import os
import subprocess
import sys

FICHAS = {  # confirmadas en A36 el 2026-12-17 (ADR-0004, D16c)
    "org.mozilla.firefox": {"tipo": "rpm", "paquete": "firefox"},
    "us.zoom.Zoom": {"tipo": "flatpak"},
    "com.discordapp.Discord": {"tipo": "flatpak"},
    # Brave: el portal no le asigna app_id (A36, prueba 2); sin ficha
}
MAX_PADRES = 8


def run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=10,
                              env={**os.environ, "LC_ALL": "C"}).stdout
    except Exception:
        return ""


def leer_proceso(pid):
    """Lee los datos de un proceso por un descriptor de /proc/PID, atado al instante de arranque."""
    try:
        fd = os.open(f"/proc/{pid}", os.O_RDONLY | os.O_DIRECTORY)
    except OSError:
        return {"estado": "terminado"}
    try:
        def stat_inicio():
            with open(os.open("stat", os.O_RDONLY, dir_fd=fd)) as f:
                datos = f.read()
            return datos[datos.rindex(")") + 2:].split()[19]  # campo 22

        t0 = stat_inicio()
        r = {"estado": "vivo"}
        try:
            r["exe"] = os.readlink("exe", dir_fd=fd)
            st = os.stat("exe", dir_fd=fd)
            r["exe_id"] = (st.st_dev, st.st_ino)
        except OSError:
            r["exe"] = None
        with open(os.open("status", os.O_RDONLY, dir_fd=fd)) as f:
            for linea in f:
                if linea.startswith("NSpid:"):
                    r["nspid_interno"] = int(linea.split()[-1])
                elif linea.startswith("PPid:"):
                    r["ppid"] = int(linea.split()[1])
                elif linea.startswith("Uid:"):
                    r["uid"] = int(linea.split()[1])
        try:
            with open(os.open("root/.flatpak-info", os.O_RDONLY, dir_fd=fd)) as f:
                info, seccion = {}, None
                for linea in f:
                    linea = linea.strip()
                    if linea.startswith("["):
                        seccion = linea
                    elif "=" in linea and seccion in ("[Application]", "[Instance]"):
                        k, v = linea.split("=", 1)
                        if k in ("name", "app-commit", "instance-id"):
                            info[k] = v
                r["flatpak"] = info
        except OSError:
            r["flatpak"] = None
        if stat_inicio() != t0:
            return {"estado": "reciclado"}
        return r
    except OSError:
        return {"estado": "terminado"}
    finally:
        os.close(fd)


def misma_app(base, otro):
    if otro.get("estado") != "vivo" or otro.get("uid") != base.get("uid"):
        return False
    if base.get("flatpak"):
        return bool(otro.get("flatpak")) and \
            otro["flatpak"].get("instance-id") == base["flatpak"].get("instance-id")
    return otro.get("exe_id") is not None and otro.get("exe_id") == base.get("exe_id")


def backend(pid, base, ventanas):
    cadena, eslabones, datos = [pid], [], base
    for _ in range(MAX_PADRES):
        padre = datos.get("ppid")
        if not padre or padre <= 1:
            eslabones.append("corte: sin padre")
            break
        dp = leer_proceso(padre)
        if not misma_app(base, dp):
            eslabones.append("corte: " + ("sandbox distinto" if base.get("flatpak") else "binario distinto"))
            break
        cadena.append(padre)
        eslabones.append("mismo sandbox" if base.get("flatpak") else "mismo binario")
        datos = dp
    else:
        eslabones.append("corte: límite de niveles")
    propias = [v for v in ventanas if v.get("pid") in cadena]
    valores = {v.get("xwayland") for v in propias}
    if not propias:
        res = "no_disponible"
    elif len(valores) > 1:
        res = "contradictorio"
    else:
        res = "xwayland" if valores.pop() else "wayland"
    return {"resultado": res, "niveles": len(cadena) - 1, "eslabones": eslabones,
            "clases": sorted({str(v.get("class")) for v in propias})}


def version(proc, app_id):
    if proc.get("flatpak"):
        instalado = run(["flatpak", "info", "--show-commit", app_id]).strip()
        if not instalado or instalado != proc["flatpak"].get("app-commit"):
            return {"valor": "no_disponible", "motivo": "commit distinto o ilegible"}
        for linea in run(["flatpak", "info", app_id]).splitlines():
            if linea.strip().startswith("Version:"):
                return {"valor": linea.split(":", 1)[1].strip(), "origen": "inferido"}
        return {"valor": "no_disponible", "motivo": "sin campo Version"}
    exe = proc.get("exe") or ""
    if not exe or exe.endswith(" (deleted)"):
        return {"valor": "no_disponible", "motivo": "ejecutable borrado o ilegible"}
    q = run(["rpm", "-qf", "--qf", "%{NAME} %{VERSION}", exe]).strip()
    if not q or "no pertenece" in q or "not owned" in q:
        return {"valor": "no_disponible", "motivo": "fuera de RPM"}
    return {"valor": q, "origen": "inferido"}


def resolver_app(declarado, app_id):
    """RPM: el PID declarado tal cual. Flatpak: único proceso con .flatpak-info name=app_id y NSpid interno = declarado."""
    directo = leer_proceso(declarado)
    if directo.get("estado") == "vivo" and not (FICHAS.get(app_id, {}).get("tipo") == "flatpak"):
        return declarado, directo, "directo"
    candidatos = []
    for e in os.listdir("/proc"):
        if not e.isdigit():
            continue
        d = leer_proceso(int(e))
        if d.get("estado") == "vivo" and d.get("flatpak") and d["flatpak"].get("name") == app_id \
                and d.get("nspid_interno") == declarado:
            candidatos.append((int(e), d))
    if len(candidatos) == 1:
        return candidatos[0][0], candidatos[0][1], "nspid"
    if directo.get("estado") == "vivo":
        return declarado, directo, f"directo (nspid: {len(candidatos)} candidatos)"
    return None, {"estado": f"sin_resolver ({len(candidatos)} candidatos)"}, "ninguno"


def nivel(c, proc, app_id):
    if app_id and not c["origen"]["es_portal"]:
        return "contradictoria (origen)"
    ficha = FICHAS.get(app_id)
    if not ficha:
        return "parcial (sin ficha)"
    if ficha["tipo"] == "flatpak":
        ok = bool(proc.get("flatpak")) and proc["flatpak"].get("name") == app_id
        return "coherente con la ficha provisional" if ok else "contradictoria (sandbox)"
    paquete = (c["version"].get("valor") or "").split(" ")[0]
    if proc.get("flatpak") or paquete != ficha["paquete"]:
        return "contradictoria (binario)"
    return "coherente con la ficha provisional"


def main():
    try:
        objetos = json.loads(run(["pw-dump"]) or "[]")
    except json.JSONDecodeError:
        print(json.dumps({"error": "pw-dump ilegible"}, ensure_ascii=False))
        return 1
    nodos = {o["id"]: o for o in objetos if o.get("type") == "PipeWire:Interface:Node"}
    clientes = {o["id"]: o for o in objetos if o.get("type") == "PipeWire:Interface:Client"}
    enlaces = [o for o in objetos if o.get("type") == "PipeWire:Interface:Link"]
    portales = [i for i, n in nodos.items()
                if (n.get("info") or {}).get("props", {}).get("node.name") == "xdg-desktop-portal-hyprland"]
    try:
        ventanas = json.loads(run(["hyprctl", "clients", "-j"]) or "[]")
    except json.JSONDecodeError:
        ventanas = []
    ventanas = [{"pid": v.get("pid"), "class": v.get("class"), "xwayland": v.get("xwayland")} for v in ventanas]

    informe = {"nodos_portal": len(portales), "consumidores": []}
    for portal in portales:
        destinos = {(e.get("info") or {}).get("input-node-id") for e in enlaces
                    if (e.get("info") or {}).get("output-node-id") == portal}
        for nodo_id in sorted(d for d in destinos if d is not None):
            cid = (nodos.get(nodo_id, {}).get("info") or {}).get("props", {}).get("client.id")
            p = (clientes.get(cid, {}).get("info") or {}).get("props", {})
            app_id = p.get("pipewire.access.portal.app_id")
            sec = p.get("pipewire.sec.pid")
            declarado = p.get("application.process.id")
            c = {"app_id": app_id, "application.name": p.get("application.name"),
                 "binario_declarado": p.get("application.process.binary"),
                 "hay_sec_pid": sec is not None, "hay_pid_declarado": declarado is not None}
            if sec is not None and declarado is not None:
                c["pid_coinciden"] = str(sec) == str(declarado)
            portal = leer_proceso(int(sec)) if sec is not None else {"estado": "sin_pid"}
            c["origen"] = {"estado": portal.get("estado"), "exe": portal.get("exe"),
                           "es_portal": portal.get("exe") == "/usr/libexec/xdg-desktop-portal"}
            if declarado is not None:
                pid_app, proc, via = resolver_app(int(declarado), app_id)
            else:
                pid_app, proc, via = None, {"estado": "sin_pid_declarado"}, "ninguno"
            c["proceso_app"] = proc.get("estado")
            c["resolucion"] = via
            if proc.get("estado") == "vivo":
                sec = pid_app
                c["exe"] = proc.get("exe")
                fi = proc.get("flatpak")
                c["flatpak"] = {"name": fi.get("name"), "commit_leido": bool(fi.get("app-commit")),
                                "instance_id_leido": bool(fi.get("instance-id"))} if fi else None
                c["version"] = version(proc, app_id or "")
                c["backend"] = backend(int(sec), proc, ventanas)
                c["nivel_si_se_confirma_la_ficha"] = nivel(c, proc, app_id)
            informe["consumidores"].append(c)
    print(json.dumps(informe, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
