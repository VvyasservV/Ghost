//! ghostd: Ghost Core con Capture Observer, identificación de apps (D16c), Capture Policy
//! (valoración) y el estado de visibilidad manual. Sin IA, sin historial y sin auto-ocultado.
//!
//! IPC: socket Unix `$XDG_RUNTIME_DIR/ghost/ghostd.sock`, una orden JSON por línea, versión 1.

mod fuentes;
mod identificacion;
mod maquina;
mod observer;
mod policy;
mod reloj;

use fuentes::Ev;
use observer::{Observacion, Observer, NO_OBSERVA, OBSERVA};
use policy::{Matriz, Valoracion};
use serde_json::{json, Value};
use std::collections::HashMap;
use std::io::{BufRead, BufReader, Read, Write};
use std::os::unix::fs::{DirBuilderExt, PermissionsExt};
use std::os::unix::net::{UnixListener, UnixStream};
use std::sync::mpsc::{channel, RecvTimeoutError, Sender};
use std::time::Duration;

/// Estado de visibilidad. Vive en ghostd (ADR-0001), así que sobrevive a un fallo de ghost-ui.
struct Visibilidad {
    ultimo_id: u64,
    deseada: &'static str,
    origen: &'static str,
    confirmada: String,
    ultimo_id_confirmado: u64,
}

struct Cliente {
    tx: Sender<String>,
    rol: Option<String>,
}

struct Core {
    observer: Observer,
    matriz: Matriz,
    valoracion: Option<Valoracion>,
    vis: Visibilidad,
    privacidad: &'static str,
    clientes: HashMap<u64, Cliente>,
    identidades: identificacion::Identidades,
    nodos_portal: std::collections::BTreeSet<u32>,
    pedir_identidad: Sender<identificacion::ClientePw>,
}

fn clave_aleatoria() -> [u8; 32] {
    let mut k = [0u8; 32];
    std::fs::File::open("/dev/urandom").and_then(|mut f| f.read_exact(&mut k)).expect("/dev/urandom");
    k
}

fn log(msg: &str) {
    eprintln!("ghostd: {msg}");
}

impl Core {
    fn estado(&self) -> Value {
        json!({
            "version": 1,
            "tipo": "estado",
            "visibilidad": {
                "deseada": self.vis.deseada,
                "confirmada": self.vis.confirmada,
                "ultimo_id": self.vis.ultimo_id,
                "ultimo_id_confirmado": self.vis.ultimo_id_confirmado,
                "origen": self.vis.origen,
                "ui_conectada": self.clientes.values().any(|c| c.rol.as_deref() == Some("ui")),
            },
            "privacidad": self.privacidad,
            "observacion": self.observer.ultima(),
            "valoracion": self.valoracion,
            "capacidades": { "observa": OBSERVA, "no_observa": NO_OBSERVA },
        })
    }

    fn enviar(&mut self, id: u64, v: &Value) {
        if let Some(c) = self.clientes.get(&id) {
            let _ = c.tx.send(v.to_string());
        }
    }

    fn difundir(&mut self, rol: Option<&str>, v: &Value) {
        let txt = v.to_string();
        for c in self.clientes.values() {
            if c.rol.is_some() && (rol.is_none() || c.rol.as_deref() == rol) {
                let _ = c.tx.send(txt.clone());
            }
        }
    }

    fn orden_ui(&self) -> Value {
        json!({"version": 1, "tipo": "orden", "id": self.vis.ultimo_id, "visibilidad": self.vis.deseada})
    }

    fn observaciones(&mut self, obs: Vec<Observacion>) {
        if obs.is_empty() {
            return;
        }
        for o in &obs {
            let v = policy::valorar(o, &self.matriz);
            let nombre = |x: Value| x.as_str().unwrap_or("?").to_string();
            log(&format!("{} tipos={:?} nivel={} asociacion={} ({})", nombre(json!(o.estado)), o.tipos, nombre(json!(v.nivel)),
                o.asociacion.map(|a| nombre(json!(a))).unwrap_or_else(|| "-".into()), o.causa));
            self.valoracion = Some(v);
        }
        let e = self.estado();
        self.difundir(None, &e);
    }

    fn cambiar_visibilidad(&mut self, deseada: &'static str) {
        self.vis.ultimo_id += 1;
        self.vis.deseada = deseada;
        self.vis.origen = "manual";
        let o = self.orden_ui();
        self.difundir(Some("ui"), &o);
    }

    fn orden(&mut self, id: u64, linea: &str) {
        let Ok(m) = serde_json::from_str::<Value>(linea) else {
            return self.enviar(id, &json!({"version": 1, "error": "json inválido"}));
        };
        if m.get("version").and_then(Value::as_u64) != Some(1) {
            return self.enviar(id, &json!({"version": 1, "error": "versión no soportada"}));
        }
        match m.get("orden").and_then(Value::as_str).unwrap_or("") {
            "estado" => {}
            "ocultar" => self.cambiar_visibilidad("oculta"),
            "mostrar" => self.cambiar_visibilidad("visible"),
            "pausar_privacidad" => self.privacidad = "pausada",
            "reanudar_privacidad" => self.privacidad = "activa",
            "suscribir" => {
                let rol = m.get("rol").and_then(Value::as_str).unwrap_or("monitor").to_string();
                let es_ui = rol == "ui";
                if let Some(c) = self.clientes.get_mut(&id) {
                    c.rol = Some(rol);
                }
                if es_ui {
                    // La UI reconstruye su estado desde el Core: la visibilidad del último id.
                    let o = self.orden_ui();
                    self.enviar(id, &o);
                }
            }
            "orden_completada" => {
                let ultimo = m.get("ultimo_id_aplicado").and_then(Value::as_u64).unwrap_or(0);
                if ultimo >= self.vis.ultimo_id_confirmado {
                    self.vis.ultimo_id_confirmado = ultimo;
                    self.vis.confirmada = m.get("visibilidad_real").and_then(Value::as_str).unwrap_or("desconocida").to_string();
                }
                // Una respuesta más antigua se ignora sin cambiar nada.
            }
            otra => return self.enviar(id, &json!({"version": 1, "error": format!("orden desconocida: {otra}")})),
        }
        let e = self.estado();
        self.enviar(id, &e);
        if m.get("orden").and_then(Value::as_str) != Some("estado") {
            self.difundir(Some("ui"), &e);
            self.difundir(Some("monitor"), &e);
        }
    }
}

fn ruta_ipc() -> std::path::PathBuf {
    let rt = std::env::var("XDG_RUNTIME_DIR").expect("XDG_RUNTIME_DIR");
    std::path::Path::new(&rt).join("ghost").join("ghostd.sock")
}

fn servidor(tx: Sender<Ev>) -> std::io::Result<()> {
    let ruta = ruta_ipc();
    let dir = ruta.parent().unwrap();
    std::fs::DirBuilder::new().recursive(true).mode(0o700).create(dir)?;
    std::fs::set_permissions(dir, std::fs::Permissions::from_mode(0o700))?;
    if ruta.exists() {
        if UnixStream::connect(&ruta).is_ok() {
            return Err(std::io::Error::new(std::io::ErrorKind::AddrInUse, "ya hay un ghostd en marcha"));
        }
        std::fs::remove_file(&ruta)?; // socket huérfano de un ghostd anterior
    }
    let l = UnixListener::bind(&ruta)?;
    std::thread::spawn(move || {
        for (id, con) in (1u64..).zip(l.incoming()) {
            let Ok(con) = con else { continue };
            let (ctx, crx) = channel::<String>();
            if tx.send(Ev::ClienteNuevo(id, ctx)).is_err() {
                return;
            }
            let mut escritura = con.try_clone().expect("socket");
            std::thread::spawn(move || {
                for m in crx {
                    if writeln!(escritura, "{m}").is_err() {
                        break;
                    }
                }
            });
            let tx2 = tx.clone();
            std::thread::spawn(move || {
                for linea in BufReader::new(con).lines() {
                    let Ok(l) = linea else { break };
                    if tx2.send(Ev::Cliente(id, l)).is_err() {
                        return;
                    }
                }
                let _ = tx2.send(Ev::ClienteFuera(id));
            });
        }
    });
    Ok(())
}

fn main() {
    let (tx, rx) = channel::<Ev>();
    if let Err(e) = servidor(tx.clone()) {
        log(&format!("no se pudo abrir el socket IPC: {e}"));
        std::process::exit(1);
    }
    let mut core = Core {
        observer: Observer::new(clave_aleatoria()),
        matriz: Matriz::incluida(),
        valoracion: None,
        vis: Visibilidad { ultimo_id: 0, deseada: "visible", origen: "inicial", confirmada: "desconocida".into(), ultimo_id_confirmado: 0 },
        privacidad: "activa",
        clientes: HashMap::new(),
        identidades: identificacion::Identidades::default(),
        nodos_portal: Default::default(),
        pedir_identidad: {
            let (ptx, prx) = channel();
            let t = tx.clone();
            std::thread::spawn(move || fuentes::hilo_identificacion(prx, t));
            ptx
        },
    };
    core.observer.entorno = fuentes::leer_entorno();
    log(&format!("entorno: {}", serde_json::to_string(&core.observer.entorno).unwrap()));
    log(&format!("escuchando en {}", ruta_ipc().display()));
    {
        let t = tx.clone();
        std::thread::spawn(move || fuentes::hilo_hyprland(t));
        let t = tx.clone();
        std::thread::spawn(move || fuentes::hilo_pipewire(t));
    }
    drop(tx);
    loop {
        let espera = core.observer.proxima_revision().map(|t| Duration::from_millis((t - reloj::ahora_ms()).max(0) as u64)).unwrap_or(Duration::from_secs(3600));
        let ev = match rx.recv_timeout(espera) {
            Ok(ev) => ev,
            Err(RecvTimeoutError::Timeout) => {
                let o = core.observer.tick(reloj::ahora_ms());
                core.observaciones(o);
                continue;
            }
            Err(RecvTimeoutError::Disconnected) => break,
        };
        let t = reloj::ahora_ms();
        match ev {
            Ev::Hypr(l) => {
                let o = core.observer.evento_hyprland(t, &l);
                core.observaciones(o);
            }
            Ev::HyprSalud(s) => {
                if s == observer::Salud::Ok {
                    core.observer.entorno = fuentes::leer_entorno();
                }
                let o = core.observer.salud_hyprland(t, s);
                core.observaciones(o.into_iter().collect());
            }
            Ev::Pw(nodos, clientes) => {
                let (cons, pedir) = core.identidades.actualizar(clientes);
                for c in pedir {
                    let _ = core.pedir_identidad.send(c);
                }
                core.nodos_portal = nodos;
                let o = core.observer.nodos_portal(t, &core.nodos_portal.clone(), cons);
                core.observaciones(o);
            }
            Ev::Identidad(c, id) => {
                if let Some(cons) = core.identidades.resultado(c, id) {
                    let o = core.observer.nodos_portal(t, &core.nodos_portal.clone(), cons);
                    core.observaciones(o);
                }
            }
            Ev::PwSalud(s) => {
                let o = core.observer.salud_pipewire(t, s);
                core.observaciones(o.into_iter().collect());
            }
            Ev::ClienteNuevo(id, ctx) => {
                core.clientes.insert(id, Cliente { tx: ctx, rol: None });
            }
            Ev::Cliente(id, l) => core.orden(id, &l),
            Ev::ClienteFuera(id) => {
                let era_ui = core.clientes.remove(&id).and_then(|c| c.rol).as_deref() == Some("ui");
                if era_ui && !core.clientes.values().any(|c| c.rol.as_deref() == Some("ui")) {
                    core.vis.confirmada = "desconocida".into();
                    let e = core.estado();
                    core.difundir(None, &e);
                }
            }
        }
    }
}
