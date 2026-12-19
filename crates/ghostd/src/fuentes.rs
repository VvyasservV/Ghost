//! Fuentes del Observer: socket2 de Hyprland, registro de PipeWire y entorno.
//!
//! PipeWire se sigue con `pw-dump -m` (suscripción: emite un bloque por cada cambio, sin
//! sondeo). Su salida contiene el nombre del equipo y del usuario: se procesa en memoria y
//! nunca se escribe en disco ni en el registro.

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
    Pw(BTreeSet<u32>, Vec<Consumidor>),
    PwSalud(Salud),
    ClienteNuevo(u64, Sender<String>),
    Cliente(u64, String),
    ClienteFuera(u64),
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
                    if l.starts_with("screencastv2>>") && tx.send(Ev::Hypr(l)).is_err() {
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
                let (nodos, cons) = portal(&objetos);
                if tx.send(Ev::Pw(nodos, cons)).is_err() {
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

fn props(o: &Value) -> Option<&serde_json::Map<String, Value>> {
    o.get("info")?.get("props")?.as_object()
}

fn texto(p: &serde_json::Map<String, Value>, k: &str) -> Option<String> {
    p.get(k).and_then(|v| v.as_str().map(String::from).or_else(|| v.as_i64().map(|n| n.to_string())))
}

/// Nodos del portal y consumidores enlazados a ellos. `media.name` nunca se lee (puede
/// contener títulos) y los PID no salen de aquí.
pub fn portal(objetos: &HashMap<u64, Value>) -> (BTreeSet<u32>, Vec<Consumidor>) {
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
    let mut cons: Vec<Consumidor> = vec![];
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
        let cliente = objetos.get(&e).and_then(props).and_then(|p| p.get("client.id")).and_then(Value::as_u64).and_then(|c| objetos.get(&c)).and_then(props);
        let c = Consumidor {
            nombre: cliente.and_then(|p| texto(p, "application.name")),
            binario: cliente.and_then(|p| texto(p, "application.process.binary")),
            app_id_portal: cliente.and_then(|p| texto(p, "pipewire.access.portal.app_id")),
            version_app: None,
            backend: None,
            identificacion: "no_identificada",
        };
        if !cons.contains(&c) {
            cons.push(c);
        }
    }
    (nodos, cons)
}

fn salida(cmd: &str, args: &[&str]) -> Option<String> {
    let o = Command::new(cmd).args(args).env("LC_ALL", "C").stderr(Stdio::null()).output().ok()?;
    o.status.success().then(|| String::from_utf8_lossy(&o.stdout).trim().to_string())
}

/// Entorno para la matriz. `parche_captura` sigue R-A (ADR-0004): con el parche v2 no hay
/// señal de la instancia observada, así que nunca da `activo`.
pub fn leer_entorno() -> Entorno {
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
    let parche_captura = match &version_hyprland {
        Some(v) if !v.contains("ghostp0d") && binario_es_el_instalado() => "ausente",
        _ => "desconocido",
    };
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
    // `rpm -V` sin salida para el binario: suma y tamaño coinciden con el paquete.
    Command::new("rpm").args(["-V", "hyprland"]).env("LC_ALL", "C").stderr(Stdio::null()).output()
        .map(|o| o.status.success() || !String::from_utf8_lossy(&o.stdout).lines().any(|l| l.ends_with("/usr/bin/Hyprland")))
        .unwrap_or(false)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn portal_y_consumidor() {
        let mut o = HashMap::new();
        o.insert(10, json!({"id":10,"type":"PipeWire:Interface:Node","info":{"props":{"node.name":NODO_PORTAL,"media.class":"Video/Source","media.name":"título privado"}}}));
        o.insert(20, json!({"id":20,"type":"PipeWire:Interface:Node","info":{"props":{"node.name":"Firefox","client.id":30}}}));
        o.insert(30, json!({"id":30,"type":"PipeWire:Interface:Client","info":{"props":{"application.name":"Firefox","application.process.binary":"firefox","pipewire.access.portal.app_id":"org.mozilla.firefox","application.process.id":1234}}}));
        o.insert(40, json!({"id":40,"type":"PipeWire:Interface:Link","info":{"output-node-id":10,"input-node-id":20}}));
        let (n, c) = portal(&o);
        assert_eq!(n, BTreeSet::from([10]));
        assert_eq!(c.len(), 1);
        assert_eq!(c[0].app_id_portal.as_deref(), Some("org.mozilla.firefox"));
        let txt = serde_json::to_string(&c).unwrap();
        assert!(!txt.contains("1234") && !txt.contains("título"));
    }
}
