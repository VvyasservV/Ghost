"""Pruebas locales con una instancia de ghostd y socket independientes."""
from pathlib import Path
import os, subprocess as sp, tempfile, wave, time, json, sys
from contextlib import contextmanager

@contextmanager
def sesion():
    with tempfile.TemporaryDirectory() as rt:
        env = dict(os.environ, XDG_RUNTIME_DIR=rt, HYPRLAND_INSTANCE_SIGNATURE="prueba-aislada",
                   PIPEWIRE_REMOTE="ghost-prueba-sin-pipewire")
        d = sp.Popen(["target/debug/ghostd"], env=env, stderr=sp.DEVNULL)
        try:
            for _ in range(100):
                if (Path(rt)/"ghost/ghostd.sock").exists():
                    break
                time.sleep(.02)
            else:
                raise RuntimeError("No arrancó el núcleo de prueba")
            yield Path(rt), env, d
        finally:
            if d.poll() is None:
                d.terminate()
            d.wait(timeout=3)

def prueba():
    with sesion() as (rt, env, daemon):
        archivo=rt/"silencio.wav"
        with wave.open(str(archivo),"wb") as f:
            f.setparams((1,2,16000,0,"NONE",""))
            f.writeframes(bytes(32000))
        def lanzar(*args):
            return sp.Popen(["prototipos/p4-local/transcribir", *args],
                            env=env, stdout=sp.PIPE,stderr=sp.PIPE)
        def terminar(p,ok):
            out,err=p.communicate(timeout=40)
            if ok:
                assert p.returncode==0,err
                return json.loads(out)
            assert p.returncode and not out and b"Traceback" not in err,err
            return err
        def ctl(orden):
            sp.run(["target/debug/ghostctl",orden],env=env,check=True,stdout=sp.DEVNULL)
        assert terminar(lanzar(archivo),True)["estado"]=="sin_voz"
        for t in ["0.01","16","nan","-1"]:
            terminar(lanzar(archivo,"--duracion",t),False)
        ctl("pausar-privacidad")
        assert b"pausa" in terminar(lanzar(archivo),False)
        ctl("reanudar-privacidad")
        print("Silencio, límites y pausa inicial OK",flush=True)
        if len(sys.argv)==1:
            return
        # WAV local conocido, con un turno de al menos un segundo.
        args=sys.argv[1:]
        for modo in ["auto","rapido","preciso"]:
            v=terminar(lanzar(*args,"--modo",modo),True)
            assert v["estado"]=="final" and v["texto"]
            assert v["revisar_idioma"] == (v["idioma"] not in ("es","en"))
            print(modo,v["idioma"],"segunda pasada",v["segunda_pasada"],flush=True)
        for desconectar in [False,True]:
            p=lanzar(*args)
            for _ in range(150):
                children=Path(f"/proc/{p.pid}/task/{p.pid}/children")
                if children.exists() and children.read_text().strip():
                    break
                time.sleep(.01)
            else:
                raise RuntimeError("No se inició el motor")
            if desconectar:
                daemon.terminate()
            else:
                ctl("pausar-privacidad")
                ctl("reanudar-privacidad")
            err=terminar(p,False)
            assert (b"conex" if desconectar else b"pausa") in err,err
        print("Cancelación durante inferencia y desconexión OK")
if __name__=="__main__":
    prueba()
