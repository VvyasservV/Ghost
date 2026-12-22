//! Fuentes del Observer: socket2 de Hyprland, registro de PipeWire y entorno.
//!
//! PipeWire se sigue con `pw-dump -m` (suscripción: emite un bloque por cada cambio, sin
//! sondeo). Su salida contiene el nombre del equipo y del usuario: se procesa en memoria y
//! nunca se escribe en disco ni en el registro.

use crate::identificacion::{identificar, ClientePw, Fichas, SistemaReal};
use crate::observer::{Consumidor, Entorno, Salud};
use serde_json::Value;
use std::collections::{BTreeSet, HashMap};
use std::io::{BufRead, BufReader};
use std::os::unix::net::UnixStream;
use std::process::{Command, Stdio};
use std::sync::mpsc::Sender;
use std::time::Duration;

pub const NODO_PORTAL: &str = "xdg-desktop-portal-hyprland";

pub enum Ev {
    Hypr(String),
    HyprSalud(Salud),
    ConfigRecargada,
    EntornoLeido(u64, Entorno),
    ConsultaParche(u64, &'static str),
    /// Nodos del portal y clientes enlazados, sin identificar (los PID solo viven en memoria).
    Pw(BTreeSet<u32>, Vec<ClientePw>),
    Identidad(ClientePw, Consumidor),
    PwSalud(Salud),
    ClienteNuevo(u64, Sender<String>),
    Cliente(u64, String),
    ClienteFuera(u64),
    UiTerminada(u64),
    UiRelanzar(u64),
    /// El vigía de Auto-pantalla vio un cambio grande y estable.
    VigiaCambio,
    /// La ventana vigilada ganó o perdió el foco: el vigía sigue o se pausa.
    VigiaFoco(bool),
}

fn espera(intento: u32) -> Duration {
    Duration::from_millis((500u64 << intento.min(4)).min(8000))
}

pub fn ruta_socket2() -> Option<String> {
    let sig = std::env::var("HYPRLAND_INSTANCE_SIGNATURE").ok()?;
    let rt = std::env::var("XDG_RUNTIME_DIR").ok()?;
    Some(format!("{rt}/hypr/{sig}/.socket2.sock"))
}

/// Hilo del socket2: se reconecta con espera creciente; nunca detiene a ghostd.
pub fn hilo_hyprland(tx: Sender<Ev>) {
    let mut intento = 0;
    loop {
        if let Some(ruta) = ruta_socket2() {
            if let Ok(s) = UnixStream::connect(&ruta) {
                intento = 0;
                if tx.send(Ev::HyprSalud(Salud::Ok)).is_err() {
                    return;
                }
                for linea in BufReader::new(s).lines() {
                    let Ok(l) = linea else { break };
                    let evento = if l.starts_with("configreloaded>>") {
                        Ev::ConfigRecargada
                    } else if l.starts_with("screencastv2>>") {
                        Ev::Hypr(l)
                    } else {
                        continue;
                    };
                    if tx.send(evento).is_err() {
                        return;
                    }
                }
            }
        }
        if tx.send(Ev::HyprSalud(Salud::Desconectado)).is_err() {
            return;
        }
        std::thread::sleep(espera(intento));
        intento += 1;
    }
}

/// Hilo de PipeWire: mantiene una copia en memoria del registro y publica los nodos del
/// portal y sus consumidores tras cada bloque. El primer bloque es la sincronización inicial.
pub fn hilo_pipewire(tx: Sender<Ev>) {
    let mut intento = 0;
    loop {
        let hijo = Command::new("pw-dump").arg("-m").stdin(Stdio::null()).stdout(Stdio::piped()).stderr(Stdio::null()).spawn();
        if let Ok(mut hijo) = hijo {
            let salida = hijo.stdout.take().unwrap();
            let mut objetos: HashMap<u64, Value> = HashMap::new();
            let mut primero = true;
            for bloque in serde_json::Deserializer::from_reader(BufReader::new(salida)).into_iter::<Vec<Value>>() {
                let Ok(bloque) = bloque else { break };
                for o in bloque {
                    let Some(id) = o.get("id").and_then(Value::as_u64) else { continue };
                    if o.get("info").map_or(true, Value::is_null) || o.get("type").is_none() {
                        objetos.remove(&id);
                    } else {
                        objetos.insert(id, o);
                    }
                }
                if primero {
                    primero = false;
                    intento = 0;
                    if tx.send(Ev::PwSalud(Salud::Ok)).is_err() {
                        let _ = hijo.kill();
                        return;
                    }
                }
                // La identificación va en otro hilo: aquí solo se publica lo que dice PipeWire,
                // sin retrasar el bloque siguiente (el orden nodo-evento importa, R-D15b).
                let (nodos, clientes) = portal(&objetos);
                if tx.send(Ev::Pw(nodos, clientes)).is_err() {
                    let _ = hijo.kill();
                    return;
                }
            }
            let _ = hijo.kill();
            let _ = hijo.wait();
        }
        if tx.send(Ev::PwSalud(Salud::Desconectado)).is_err() {
            return;
        }
        std::thread::sleep(espera(intento));
        intento += 1;
    }
}

/// Hilo de identificación (D16c): recibe clientes y devuelve su identidad. Las consultas
/// (`rpm`, `flatpak`, `/proc`) pueden tardar; el Core descarta un resultado si el cliente ya
/// no está (`Identidades::resultado`).
pub fn hilo_identificacion(rx: std::sync::mpsc::Receiver<ClientePw>, tx: Sender<Ev>) {
    let fichas = Fichas::incluidas();
    for c in rx {
        let id = identificar(&c, &SistemaReal, &fichas);
        if tx.send(Ev::Identidad(c, id)).is_err() {
            return;
        }
    }
}

fn props(o: &Value) -> Option<&serde_json::Map<String, Value>> {
    o.get("info")?.get("props")?.as_object()
}

fn texto(p: &serde_json::Map<String, Value>, k: &str) -> Option<String> {
    p.get(k).and_then(|v| v.as_str().map(String::from).or_else(|| v.as_i64().map(|n| n.to_string())))
}

/// Nodos del portal y clientes dueños de los nodos enlazados a ellos (D16c: solo cuentan los
/// enlazados al nodo del portal). `media.name` nunca se lee: puede contener títulos.
pub fn portal(objetos: &HashMap<u64, Value>) -> (BTreeSet<u32>, Vec<ClientePw>) {
    let tipo = |o: &Value| o.get("type").and_then(Value::as_str).unwrap_or("").to_string();
    let mut nodos = BTreeSet::new();
    for (id, o) in objetos {
        if tipo(o) != "PipeWire:Interface:Node" {
            continue;
        }
        if let Some(p) = props(o) {
            if texto(p, "node.name").as_deref() == Some(NODO_PORTAL) && texto(p, "media.class").as_deref() == Some("Video/Source") {
                nodos.insert(*id as u32);
            }
        }
    }
    let mut clientes: Vec<ClientePw> = vec![];
    for o in objetos.values() {
        if tipo(o) != "PipeWire:Interface:Link" {
            continue;
        }
        let Some(info) = o.get("info") else { continue };
        let salida = info.get("output-node-id").and_then(Value::as_u64);
        let entrada = info.get("input-node-id").and_then(Value::as_u64);
        let (Some(s), Some(e)) = (salida, entrada) else { continue };
        if !nodos.contains(&(s as u32)) {
            continue;
        }
        let Some(id_cliente) = objetos.get(&e).and_then(props).and_then(|p| p.get("client.id")).and_then(Value::as_u64) else { continue };
        let p = objetos.get(&id_cliente).and_then(props);
        let num = |k: &str| p.and_then(|p| texto(p, k)).and_then(|x| x.parse::<u32>().ok());
        let c = ClientePw {
            id_cliente,
            sec_pid: num("pipewire.sec.pid"),
            pid_declarado: num("application.process.id"),
            app_id: p.and_then(|p| texto(p, "pipewire.access.portal.app_id")),
            nombre: p.and_then(|p| texto(p, "application.name")),
            binario: p.and_then(|p| texto(p, "application.process.binary")),
        };
        if !clientes.contains(&c) {
            clientes.push(c);
        }
    }
    clientes.sort_by_key(|c| c.id_cliente);
    (nodos, clientes)
}

fn salida(cmd: &str, args: &[&str]) -> Option<String> {
    let o = Command::new("timeout").args(["-k", "1s", "2s", cmd]).args(args).env("LC_ALL", "C").stderr(Stdio::null()).output().ok()?;
    o.status.success().then(|| String::from_utf8_lossy(&o.stdout).trim().to_string())
}

/// V3a solo aporta el estado del parche. Las sesiones no vinculan nodos del portal.
fn consultar_parche() -> Option<String> {
    let sig = std::env::var("HYPRLAND_INSTANCE_SIGNATURE").ok()?;
    if sig.is_empty() {
        return None;
    }
    salida("hyprctl", &["-j", "ghostcaptura"])
}

fn estado_parche(respuesta: Option<&str>, original_verificado: bool) -> &'static str {
    // En el compositor original hyprctl puede devolver éxito y texto plano.
    if respuesta == Some("unknown request") && original_verificado {
        return "ausente";
    }
    #[derive(serde::Deserialize)]
    struct Consulta<'a> {
        version: u32,
        #[serde(borrow)]
        parche: Parche<'a>,
        #[serde(rename = "sesiones")]
        _sesiones: Vec<serde::de::IgnoredAny>,
    }
    #[derive(serde::Deserialize)]
    struct Parche<'a> {
        redibujado: &'a str,
    }
    let consulta = respuesta.and_then(|r| serde_json::from_str::<Consulta>(r).ok());
    match consulta.filter(|v| v.version == 1).map(|v| v.parche.redibujado) {
        Some("activo") => "activo",
        Some("inactivo") => "ausente",
        _ => "desconocido",
    }
}

/// La primera solicitud de cada conexión lee todo el entorno. Al agrupar recargas
/// pendientes nunca se pierde esa lectura. Solo este hilo espera a rpm y a hyprctl.
pub fn hilo_consulta(rx: std::sync::mpsc::Receiver<u64>, tx: Sender<Ev>) {
    let mut leida = None;
    while let Ok(mut generacion) = rx.recv() {
        while let Ok(ultima) = rx.try_recv() {
            generacion = ultima;
        }
        let respuesta = if leida == Some(generacion) {
            Ev::ConsultaParche(generacion, estado_parche(consultar_parche().as_deref(), false))
        } else {
            leida = Some(generacion);
            Ev::EntornoLeido(generacion, leer_entorno())
        };
        if tx.send(respuesta).is_err() {
            break;
        }
    }
}

fn leer_entorno() -> Entorno {
    let qf = "%{VERSION}-%{RELEASE}";
    let version_hyprland = salida("rpm", &["-q", "--qf", qf, "hyprland"]);
    let version_xdph = salida("rpm", &["-q", "--qf", "%{VERSION}", "xdg-desktop-portal-hyprland"]);
    let sesion = salida("hyprctl", &["-j", "status"])
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .and_then(|v| v.get("backend").and_then(Value::as_str).map(String::from));
    let sesion = match sesion.as_deref() {
        Some("drm") => "real",
        Some("wayland") => "anidada",
        _ => "desconocida",
    };
    let respuesta = consultar_parche();
    let original = version_hyprland.as_deref().is_some_and(|v| !v.contains("ghostp0d"));
    let verificado = binario_es_el_instalado();
    let parche_captura = estado_parche(respuesta.as_deref(), original && verificado);
    // El RPM instalado puede cambiar mientras sigue viva la instancia anterior.
    let version_hyprland = version_hyprland.filter(|_| verificado);
    Entorno { version_hyprland, version_xdph, parche_captura, sesion }
}

/// R-A: el binario en ejecución es el del paquete (mismo archivo y sin cambios según rpm).
fn binario_es_el_instalado() -> bool {
    use std::os::unix::fs::MetadataExt;
    let Ok(sig) = std::env::var("HYPRLAND_INSTANCE_SIGNATURE") else { return false };
    let pid = salida("hyprctl", &["-j", "instances"])
        .and_then(|s| serde_json::from_str::<Value>(&s).ok())
        .and_then(|v| v.as_array().cloned())
        .and_then(|a| a.into_iter().find(|i| i.get("instance").and_then(Value::as_str) == Some(sig.as_str())))
        .and_then(|i| i.get("pid").and_then(Value::as_u64));
    let Some(pid) = pid else { return false };
    let (Ok(en_ejecucion), Ok(instalado)) = (std::fs::metadata(format!("/proc/{pid}/exe")), std::fs::metadata("/usr/bin/Hyprland")) else { return false };
    if en_ejecucion.dev() != instalado.dev() || en_ejecucion.ino() != instalado.ino() {
        return false;
    }
    match Command::new("timeout").args(["-k", "1s", "5s", "rpm", "-V", "hyprland"]).env("LC_ALL", "C").stderr(Stdio::null()).output() {
        Ok(o) if matches!(o.status.code(), Some(0 | 1)) => binario_verificado(o.status.success(), &String::from_utf8_lossy(&o.stdout)),
        _ => false,
    }
}

/// Lee la salida de `rpm -V hyprland`. Solo confirma el binario si la verificación es
/// concluyente: éxito, o un fallo cuyas líneas son todas de verificación y ninguna es de
/// `/usr/bin/Hyprland`. Un fallo sin salida o con líneas que no se entienden es
/// inconcluyente: `false`, y el parche queda `desconocido` (R-A).
pub fn binario_verificado(exito: bool, salida: &str) -> bool {
    if exito {
        return true;
    }
    let lineas: Vec<&str> = salida.lines().filter(|l| !l.trim().is_empty()).collect();
    if lineas.is_empty() {
        return false;
    }
    let de_verificacion = |l: &str| {
        let marca = l.split_whitespace().next().unwrap_or("");
        marca == "missing" || (marca.len() == 9 && marca.chars().all(|c| "SM5DLUGTP.?".contains(c)))
    };
    lineas.iter().all(|l| de_verificacion(l)) && !lineas.iter().any(|l| l.trim_end().ends_with("/usr/bin/Hyprland"))
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn v3a_solo_lee_el_estado_de_la_version_conocida() {
        for (valor, esperado) in [("activo", "activo"), ("inactivo", "ausente"), ("sin_fijar", "desconocido"), ("otro", "desconocido")] {
            let v = json!({"version":1,"parche":{"redibujado":valor},"sesiones":[{"id":7,"tipo":"monitor","monitor":"eDP-1","compartiendo":true}]});
            assert_eq!(estado_parche(Some(&v.to_string()), false), esperado);
        }
    }

    #[test]
    fn a57_orden_ausente_solo_confirma_un_original_verificado() {
        assert_eq!(estado_parche(Some("unknown request"), true), "ausente");
        assert_eq!(estado_parche(Some("unknown request"), false), "desconocido");
        for respuesta in [None, Some(""), Some("ok"), Some("{}"), Some(r#"{"version":2,"parche":{"redibujado":"activo"},"sesiones":[]}"#),
            Some(r#"{"version":1,"parche":{"redibujado":"activo"}}"#),
            Some(r#"{"version":1,"parche":{"redibujado":"activo","redibujado":"inactivo"},"sesiones":[]}"#)] {
            assert_eq!(estado_parche(respuesta, true), "desconocido");
        }
    }

    #[test]
    fn rpm_v_inconcluyente_no_confirma_el_binario() {
        assert!(binario_verificado(true, ""));
        assert!(!binario_verificado(false, ""), "fallo sin salida");
        assert!(!binario_verificado(false, "error: rpmdb open failed"), "salida que no es de verificación");
        assert!(!binario_verificado(false, "S.5....T.    /usr/bin/Hyprland"), "el binario cambió");
        assert!(!binario_verificado(false, "missing     /usr/bin/Hyprland"));
        assert!(binario_verificado(false, ".......T.  c /usr/share/hypr/hyprland.conf"), "solo cambió otro archivo");
    }

    #[test]
    fn portal_y_consumidor() {
        let mut o = HashMap::new();
        o.insert(10, json!({"id":10,"type":"PipeWire:Interface:Node","info":{"props":{"node.name":NODO_PORTAL,"media.class":"Video/Source","media.name":"título privado"}}}));
        o.insert(20, json!({"id":20,"type":"PipeWire:Interface:Node","info":{"props":{"node.name":"Firefox","client.id":30}}}));
        o.insert(30, json!({"id":30,"type":"PipeWire:Interface:Client","info":{"props":{"application.name":"Firefox","application.process.binary":"firefox","pipewire.access.portal.app_id":"org.mozilla.firefox","application.process.id":1234,"pipewire.sec.pid":"77"}}}));
        o.insert(40, json!({"id":40,"type":"PipeWire:Interface:Link","info":{"output-node-id":10,"input-node-id":20}}));
        // Otro cliente con el mismo app_id que no está enlazado: no es consumidor (D16c).
        o.insert(31, json!({"id":31,"type":"PipeWire:Interface:Client","info":{"props":{"pipewire.access.portal.app_id":"org.mozilla.firefox"}}}));
        let (n, c) = portal(&o);
        assert_eq!(n, BTreeSet::from([10]));
        assert_eq!(c.len(), 1);
        assert_eq!(c[0].app_id.as_deref(), Some("org.mozilla.firefox"));
        assert_eq!((c[0].sec_pid, c[0].pid_declarado), (Some(77), Some(1234)));
        let pub_ = serde_json::to_string(&crate::identificacion::sin_identificar(&c[0], "identificando")).unwrap();
        assert!(!pub_.contains("1234") && !pub_.contains("77") && !pub_.contains("título"));
    }
}
