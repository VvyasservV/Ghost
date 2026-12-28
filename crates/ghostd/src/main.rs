//! ghostd, segundo corte: Ghost Core con Capture Observer, identificación de apps (D16c),
//! Capture Policy (valoración y decisión de visibilidad de D15) y supervisión de ghost-ui.
//! Sin IA ni historial.
//!
//! IPC: socket Unix `$XDG_RUNTIME_DIR/ghost/ghostd.sock`, una orden JSON por línea, versión 1.
//!
//! Uso: ghostd [--auto-ocultar] [--al-primer-indicio] [--ante-la-duda] [--cualquier-transmision]
//!             [--sin-portal] [--restaurar-al-terminar] [--epsilon-us N] [--ui ORDEN ARGS...]
//!
//! El auto-ocultado está desactivado por defecto (D3). `--epsilon-us` es experimental: el
//! umbral de suspensión está pendiente de medir (arquitectura 2.5) y, sin él, E1 y E2 nunca
//! restauran. `--ui` debe ir al final: lo que le sigue es la orden que lanza ghost-ui.

mod decision;
mod fuentes;
mod identificacion;
mod maquina;
mod observer;
mod policy;
mod reloj;
mod sesion;
mod supervisor;
mod vigia;

use decision::{Ajustes, Decision, Entrada, Manual, Momento, Real, Reanudacion, Salida, Vis};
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
use supervisor::Supervisor;

struct Cliente {
    tx: Sender<String>,
    rol: Option<String>,
}

/// Detección de la reanudación por comparación de relojes (arquitectura 2.5).
struct Relojes {
    epsilon_us: Option<i64>,
    anterior: Option<(i64, i64)>,
    ultima_reanudacion: Option<i64>,
}

impl Relojes {
    /// Se llama cada vez que el Core va a llamar a la Policy. Sin umbral medido el resultado
    /// es `Desconocida`: no se puede descartar una suspensión.
    fn muestra(&mut self) -> Reanudacion {
        let (b, m) = reloj::muestra_us();
        let Some(eps) = self.epsilon_us else {
            self.anterior = Some((b, m));
            return Reanudacion::Desconocida;
        };
        if let Some((b0, m0)) = self.anterior {
            let delta = (b - b0) - (m - m0);
            if delta > eps {
                self.ultima_reanudacion = Some(b / 1000);
                log(&format!("posible suspensión (Δ = {delta} µs)"));
            }
        }
        self.anterior = Some((b, m));
        Reanudacion::Conocida(self.ultima_reanudacion.unwrap_or(i64::MIN))
    }
}

struct Core {
    observer: Observer,
    matriz: Matriz,
    valoracion: Option<Valoracion>,
    decision: Decision,
    motivo_desde: Option<f64>,
    relojes: Relojes,
    privacidad: &'static str,
    clientes: HashMap<u64, Cliente>,
    ui: Supervisor,
    identidades: identificacion::Identidades,
    nodos_portal: std::collections::BTreeSet<u32>,
    pedir_identidad: Sender<identificacion::ClientePw>,
    /// Auto-pantalla del modo Rápido: la ventana que fijó la interfaz, o nada si está apagado.
    vigia: vigia::Vigilada,
}

fn clave_aleatoria() -> [u8; 32] {
    let mut k = [0u8; 32];
    std::fs::File::open("/dev/urandom").and_then(|mut f| f.read_exact(&mut k)).expect("/dev/urandom");
    k
}

fn log(msg: &str) {
    eprintln!("ghostd: {msg}");
}

fn nombre(x: Value) -> String {
    x.as_str().unwrap_or("?").to_string()
}

impl Core {
    fn estado(&self) -> Value {
        let d = &self.decision;
        json!({
            "version": 1,
            "tipo": "estado",
            "visibilidad": {
                "deseada": d.deseada,
                "confirmada": d.confirmada,
                "ultimo_id": d.ultimo_id,
                "ultimo_id_confirmado": d.ultimo_id_confirmado,
                "origen": d.origen,
                "motivo": d.motivo,
                "motivo_desde": self.motivo_desde,
                "fallo_visibilidad": d.fallo_visibilidad,
                "orden_pendiente": d.pendiente,
                "ui_conectada": self.clientes.values().any(|c| c.rol.as_deref() == Some("ui")),
                "ui_supervisada": self.ui.activo(),
            },
            "actividad": d.actividad,
            "reactivar_disponible": d.reactivar_disponible(),
            "ajustes": d.ajustes,
            "reanudacion": {
                "epsilon_us": self.relojes.epsilon_us,
                "ultima_mono_ms": self.relojes.ultima_reanudacion,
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

    /// La orden vigente: la visibilidad deseada del último `id`.
    fn orden_vigente(&self) -> Value {
        json!({"version": 1, "tipo": "orden", "id": self.decision.ultimo_id, "visibilidad": self.decision.deseada})
    }

    fn decidir(&mut self, e: Entrada, t: i64) -> Salida {
        let r = self.relojes.muestra();
        let motivo = self.decision.motivo;
        let s = self.decision.decidir(e, t, r);
        if self.decision.motivo != motivo {
            self.motivo_desde = Some(reloj::pared_s());
        }
        for ev in &s.eventos {
            log(&format!("visibilidad: {ev}"));
        }
        for o in &s.ordenes {
            let m = json!({"version": 1, "tipo": "orden", "id": o.id, "visibilidad": o.visibilidad});
            self.difundir(Some("ui"), &m);
        }
        if s.recuperar_ui {
            if self.ui.activo() {
                log("ocultar falló dos veces: se termina y se relanza ghost-ui");
                self.ui.recuperar();
            } else {
                log("ocultar falló dos veces y ghost-ui no está supervisada (falta --ui)");
            }
        }
        s
    }

    fn vigilar(&mut self, ventana: Option<String>) {
        if let Ok(mut v) = self.vigia.lock() {
            *v = ventana;
        }
    }

    fn vigilando(&self) -> bool {
        self.vigia.lock().is_ok_and(|v| v.is_some())
    }

    fn observaciones(&mut self, obs: Vec<Observacion>) {
        if obs.is_empty() {
            return;
        }
        for o in &obs {
            let v = policy::valorar(o, &self.matriz);
            let cons: Vec<String> = o
                .consumidores
                .iter()
                .map(|c| format!("{}:{}", c.app_id_portal.as_deref().unwrap_or("-"), c.identificacion))
                .collect();
            log(&format!("{} tipos={:?} nivel={} asociacion={} consumidores={:?} ({})", nombre(json!(o.estado)), o.tipos, nombre(json!(v.nivel)),
                o.asociacion.map(|a| nombre(json!(a))).unwrap_or_else(|| "-".into()), cons, o.causa));
            self.decidir(Entrada::Observacion(o, &v), o.t_mono_ms);
            self.valoracion = Some(v);
        }
        let e = self.estado();
        self.difundir(None, &e);
    }

    fn orden(&mut self, id: u64, linea: &str, t: i64) {
        let Ok(m) = serde_json::from_str::<Value>(linea) else {
            return self.enviar(id, &json!({"version": 1, "error": "json inválido"}));
        };
        if m.get("version").and_then(Value::as_u64) != Some(1) {
            return self.enviar(id, &json!({"version": 1, "error": "versión no soportada"}));
        }
        let orden = m.get("orden").and_then(Value::as_str).unwrap_or("").to_string();
        let real = || Real::de_texto(m.get("visibilidad_real").and_then(Value::as_str).unwrap_or(""));
        match orden.as_str() {
            "estado" => {}
            // Marca de fin de cola para clientes que vigilan pausas por el mismo socket.
            "verificar_privacidad" => {
                return self.enviar(id, &json!({
                    "version": 1, "tipo": "privacidad_verificada", "privacidad": self.privacidad
                }));
            }
            "ocultar" => {
                self.decidir(Entrada::Manual(Manual::Ocultar), t);
            }
            "mostrar" => {
                self.decidir(Entrada::Manual(Manual::Mostrar), t);
            }
            "reactivar" => {
                if let Some(r) = self.decidir(Entrada::Manual(Manual::Reactivar), t).rechazo {
                    return self.enviar(id, &json!({"version": 1, "error": r}));
                }
            }
            // Atajos de teclado para la interfaz: ghostd solo valida y reenvía.
            "accion" => {
                let a = m.get("accion").and_then(Value::as_str).unwrap_or("");
                if !ACCIONES_UI.contains(&a) {
                    return self.enviar(id, &json!({"version": 1, "error": format!("acción desconocida: {a}")}));
                }
                if !self.clientes.values().any(|c| c.rol.as_deref() == Some("ui")) {
                    return self.enviar(id, &json!({"version": 1, "error": "la interfaz no está conectada"}));
                }
                // Con Ghost oculto, la tecla haría algo que no se ve: primero se muestra.
                if self.decision.deseada == Vis::Oculta && !ACCIONES_SIN_MOSTRAR.contains(&a) {
                    self.decidir(Entrada::Manual(Manual::Mostrar), t);
                    let e = self.estado();
                    self.difundir(None, &e);
                }
                self.difundir(Some("ui"), &json!({"version": 1, "tipo": "accion", "accion": a}));
                return self.enviar(id, &json!({"version": 1, "tipo": "accion_enviada", "accion": a}));
            }
            // Auto-pantalla: solo la interfaz puede encender el vigía.
            "vigia" => {
                if self.clientes.get(&id).and_then(|c| c.rol.as_deref()) != Some("ui") {
                    return self.enviar(id, &json!({"version": 1, "error": "solo la interfaz controla el vigía"}));
                }
                let activo = m.get("activo").and_then(Value::as_bool).unwrap_or(false);
                let ventana = m.get("ventana").and_then(Value::as_str).filter(|v| vigia::direccion_valida(v)).map(String::from);
                if activo && ventana.is_none() {
                    self.vigilar(None);
                    return self.enviar(id, &json!({"version": 1, "error": "el vigía necesita la dirección de una ventana"}));
                }
                self.vigilar(ventana.filter(|_| activo));
                log(&format!("vigía de pantalla {}", if activo { "encendido" } else { "apagado" }));
                return self.enviar(id, &json!({"version": 1, "tipo": "vigia", "activo": activo}));
            }
            "pausar_privacidad" => self.privacidad = "pausada",
            "reanudar_privacidad" => self.privacidad = "activa",
            "suscribir" => {
                let rol = m.get("rol").and_then(Value::as_str).unwrap_or("monitor").to_string();
                let es_ui = rol == "ui";
                if let Some(c) = self.clientes.get_mut(&id) {
                    c.rol = Some(rol);
                }
                if es_ui {
                    // La UI reconstruye su estado desde el Core: la orden vigente.
                    self.ui.conectada();
                    let o = self.orden_vigente();
                    self.enviar(id, &o);
                }
            }
            "orden_completada" => {
                let ultimo = m.get("ultimo_id_aplicado").and_then(Value::as_u64).unwrap_or(0);
                self.decidir(Entrada::Completada { ultimo_id_aplicado: ultimo, real: real() }, t);
            }
            "orden_fallida" => {
                let oid = m.get("id").and_then(Value::as_u64).unwrap_or(0);
                self.decidir(Entrada::Fallida { id: oid, real: real() }, t);
            }
            otra => return self.enviar(id, &json!({"version": 1, "error": format!("orden desconocida: {otra}")})),
        }
        let e = self.estado();
        self.enviar(id, &e);
        if orden != "estado" {
            self.difundir(Some("ui"), &e);
            self.difundir(Some("monitor"), &e);
        }
    }
}

/// Acciones que la interfaz atiende desde atajos globales (ghostctl).
pub const ACCIONES_UI: [&str; 17] = [
    "fase_siguiente", "fase_anterior", "mas_opaco", "menos_opaco", "atravesar", "fix", "portapapeles",
    "copiar", "solucion", "fases", "capturar", "escribir", "posicion",
    "rapido_anexar", "rapido_resolver", "rapido_reanalizar", "rapido_limpiar",
];

/// Ajustes que no enseñan nada nuevo: con Ghost oculto, no lo muestran.
const ACCIONES_SIN_MOSTRAR: [&str; 4] = ["mas_opaco", "menos_opaco", "atravesar", "rapido_limpiar"];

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
            let Ok(mut escritura) = con.try_clone() else {
                let _ = tx.send(Ev::ClienteFuera(id));
                continue;
            };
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

fn argumentos() -> (Ajustes, Option<i64>, Vec<String>) {
    let mut aj = Ajustes::default();
    let mut eps = None;
    let mut ui = vec![];
    let mut args = std::env::args().skip(1);
    while let Some(a) = args.next() {
        match a.as_str() {
            "--auto-ocultar" => aj.activado = true,
            "--al-primer-indicio" => aj.momento = Momento::AlPrimerIndicio,
            "--ante-la-duda" => aj.ante_la_duda = true,
            "--cualquier-transmision" => aj.cualquier_transmision = true,
            "--sin-portal" => aj.sin_portal = true,
            "--restaurar-al-terminar" => aj.restaurar_al_terminar = true,
            "--epsilon-us" => eps = args.next().and_then(|x| x.parse().ok()),
            "--ui" => {
                ui = args.by_ref().collect();
            }
            otro => {
                eprintln!("argumento desconocido: {otro}");
                std::process::exit(2);
            }
        }
    }
    (aj, eps, ui)
}

fn main() {
    let (ajustes, epsilon_us, ui_cmd) = argumentos();
    let (tx, rx) = channel::<Ev>();
    if let Err(e) = servidor(tx.clone()) {
        log(&format!("no se pudo abrir el socket IPC: {e}"));
        std::process::exit(1);
    }
    let mut core = Core {
        observer: Observer::new(clave_aleatoria()),
        matriz: Matriz::incluida(),
        valoracion: None,
        decision: Decision::new(ajustes),
        motivo_desde: None,
        relojes: Relojes { epsilon_us, anterior: None, ultima_reanudacion: None },
        privacidad: "activa",
        clientes: HashMap::new(),
        ui: Supervisor::new(ui_cmd, tx.clone()),
        identidades: identificacion::Identidades::default(),
        nodos_portal: Default::default(),
        pedir_identidad: {
            let (ptx, prx) = channel();
            let t = tx.clone();
            std::thread::spawn(move || fuentes::hilo_identificacion(prx, t));
            ptx
        },
        vigia: {
            let vigilada = vigia::Vigilada::default();
            let (v, t) = (vigilada.clone(), tx.clone());
            std::thread::spawn(move || vigia::hilo(v, t));
            vigilada
        },
    };
    log(&format!("ajustes: {}", serde_json::to_string(&core.decision.ajustes).unwrap()));
    log(&format!("escuchando en {}", ruta_ipc().display()));
    {
        let t = tx.clone();
        std::thread::spawn(move || fuentes::hilo_hyprland(t));
        let t = tx.clone();
        std::thread::spawn(move || fuentes::hilo_pipewire(t));
    }
    core.ui.lanzar();
    let (consulta, solicitudes) = channel();
    std::thread::spawn(move || fuentes::hilo_consulta(solicitudes, tx));
    let mut conexion = 0u64;
    loop {
        let proximo = [core.observer.proxima_revision(), core.decision.proximo()].into_iter().flatten().min();
        let espera = proximo.map(|t| Duration::from_millis((t - reloj::ahora_ms()).max(0) as u64)).unwrap_or(Duration::from_secs(3600));
        let ev = match rx.recv_timeout(espera) {
            Ok(ev) => ev,
            Err(RecvTimeoutError::Timeout) => {
                let t = reloj::ahora_ms();
                let o = core.observer.tick(t);
                core.observaciones(o);
                if core.decision.proximo().is_some_and(|v| v <= t) {
                    core.decidir(Entrada::Vencimiento, t);
                    let e = core.estado();
                    core.difundir(None, &e);
                }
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
            Ev::ConfigRecargada => {
                if core.observer.entorno.parche_captura == "desconocido" {
                    let _ = consulta.send(conexion);
                }
            }
            Ev::EntornoLeido(origen, entorno) => {
                if origen == conexion {
                    log(&format!("entorno: {}", serde_json::to_string(&entorno).unwrap()));
                    let o = core.observer.actualizar_entorno(t, entorno);
                    core.observaciones(o.into_iter().collect());
                }
            }
            Ev::ConsultaParche(origen, estado) => {
                if origen == conexion {
                    let o = core.observer.actualizar_parche(t, estado);
                    core.observaciones(o.into_iter().collect());
                }
            }
            Ev::HyprSalud(s) => {
                conexion += 1;
                if s == observer::Salud::Ok {
                    let _ = consulta.send(conexion);
                    core.ui.sesion_cambiada();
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
            Ev::Cliente(id, l) => core.orden(id, &l, t),
            Ev::VigiaCambio => {
                if core.vigilando() {
                    core.difundir(Some("ui"), &json!({"version": 1, "tipo": "accion", "accion": "rapido_auto"}));
                }
            }
            Ev::VigiaFoco(en) => {
                if core.vigilando() {
                    let a = if en { "rapido_sigue" } else { "rapido_pausa" };
                    core.difundir(Some("ui"), &json!({"version": 1, "tipo": "accion", "accion": a}));
                }
            }
            Ev::ClienteFuera(id) => {
                let era_ui = core.clientes.remove(&id).and_then(|c| c.rol).as_deref() == Some("ui");
                if era_ui && !core.clientes.values().any(|c| c.rol.as_deref() == Some("ui")) {
                    core.vigilar(None);
                    core.decidir(Entrada::UiPerdida, t);
                    let e = core.estado();
                    core.difundir(None, &e);
                }
            }
            Ev::UiTerminada(gen) => core.ui.terminada(gen),
            Ev::UiRelanzar(gen) => core.ui.relanzar(gen),
        }
    }
}
