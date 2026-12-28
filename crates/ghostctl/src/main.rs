//! ghostctl: cliente de ghostd para los atajos de Hyprland.
//!
//! Uso: ghostctl [--json] estado|ocultar|mostrar|alternar|reactivar|pausar-privacidad|reanudar-privacidad
//!      ghostctl fase-siguiente|fase-anterior|mas-opaco|menos-opaco|atravesar|fix|portapapeles
//!      ghostctl copiar|solucion|fases|capturar|escribir|posicion
//!      ghostctl rapido anexar|resolver|reanalizar|limpiar
//! `alternar` oculta Ghost si se ve y lo muestra si no (para un solo atajo de teclado).
//! Las del segundo grupo son acciones de la interfaz para atajos globales de Hyprland.

use serde_json::{json, Value};
use std::io::{BufRead, BufReader, Write};
use std::os::unix::net::UnixStream;
use std::process::ExitCode;

fn main() -> ExitCode {
    let mut args: Vec<String> = std::env::args().skip(1).collect();
    let crudo = args.iter().any(|a| a == "--json");
    args.retain(|a| a != "--json");
    const USO: &str = "uso: ghostctl [--json] estado|ocultar|mostrar|alternar|reactivar|pausar-privacidad|reanudar-privacidad\n       ghostctl fase-siguiente|fase-anterior|mas-opaco|menos-opaco|atravesar|fix|portapapeles\n       ghostctl copiar|solucion|fases|capturar|escribir|posicion\n       ghostctl rapido anexar|resolver|reanalizar|limpiar";
    let accion = match args.first().map(String::as_str) {
        Some(a @ ("fase-siguiente" | "fase-anterior" | "mas-opaco" | "menos-opaco" | "atravesar" | "fix" | "portapapeles" | "copiar" | "solucion" | "fases" | "capturar" | "escribir" | "posicion")) => {
            Some(a.replace('-', "_"))
        }
        Some("rapido") => match args.get(1).map(String::as_str) {
            Some(s @ ("anexar" | "resolver" | "reanalizar" | "limpiar")) => Some(format!("rapido_{s}")),
            _ => {
                eprintln!("uso: ghostctl rapido anexar|resolver|reanalizar|limpiar");
                return ExitCode::from(2);
            }
        },
        _ => None,
    };
    if let Some(a) = accion {
        let Ok(rt) = std::env::var("XDG_RUNTIME_DIR") else {
            eprintln!("falta XDG_RUNTIME_DIR");
            return ExitCode::from(2);
        };
        return match enviar(&format!("{rt}/ghost/ghostd.sock"), json!({"version": 1, "orden": "accion", "accion": a})) {
            Ok(v) if v.get("error").is_none() => ExitCode::SUCCESS,
            Ok(v) => {
                eprintln!("error: {}", v["error"]);
                ExitCode::from(1)
            }
            Err(e) => {
                eprintln!("{e}");
                ExitCode::from(1)
            }
        };
    }
    let orden = match args.first().map(String::as_str) {
        Some("estado") | None => "estado",
        Some("ocultar") => "ocultar",
        Some("mostrar") => "mostrar",
        Some("alternar") => "alternar",
        Some("reactivar") => "reactivar",
        Some("pausar-privacidad") => "pausar_privacidad",
        Some("reanudar-privacidad") => "reanudar_privacidad",
        Some(otra) => {
            eprintln!("orden desconocida: {otra}\n{USO}");
            return ExitCode::from(2);
        }
    };
    let Ok(rt) = std::env::var("XDG_RUNTIME_DIR") else {
        eprintln!("falta XDG_RUNTIME_DIR");
        return ExitCode::from(2);
    };
    let ruta = format!("{rt}/ghost/ghostd.sock");
    let orden = if orden == "alternar" {
        match pedir(&ruta, "estado") {
            Ok(v) if v.pointer("/visibilidad/deseada").and_then(Value::as_str) == Some("visible") => "ocultar",
            Ok(_) => "mostrar",
            Err(e) => {
                eprintln!("{e}");
                return ExitCode::from(1);
            }
        }
    } else {
        orden
    };
    let (v, linea) = match pedir_linea(&ruta, orden) {
        Ok(r) => r,
        Err(e) => {
            eprintln!("{e}");
            return ExitCode::from(1);
        }
    };
    if crudo {
        salida(&format!("{}\n", serde_json::to_string_pretty(&v).unwrap_or(linea)));
        return ExitCode::SUCCESS;
    }
    if let Some(e) = v.get("error") {
        eprintln!("error: {e}");
        return ExitCode::from(1);
    }
    let mut out = String::new();
    macro_rules! linea {
        ($($t:tt)*) => {{
            out.push_str(&format!($($t)*));
            out.push('\n');
        }};
    }
    let g = |p: &str| v.pointer(p).map(|x| x.as_str().map(String::from).unwrap_or_else(|| x.to_string())).unwrap_or_else(|| "-".into());
    linea!("visibilidad: {} (confirmada: {}, origen: {}, motivo: {}, ui: {})", g("/visibilidad/deseada"), g("/visibilidad/confirmada"),
        g("/visibilidad/origen"), g("/visibilidad/motivo"), g("/visibilidad/ui_conectada"));
    if v.pointer("/actividad").is_some_and(|a| !a.is_null()) {
        linea!("actividad:   anulación {}, hueco {}, reactivar disponible: {}", g("/actividad/anulacion"), g("/actividad/hueco"), g("/reactivar_disponible"));
    }
    linea!("privacidad:  {}", g("/privacidad"));
    linea!("captura:     {} {} (confianza {})", g("/observacion/estado"), g("/observacion/tipos"), g("/observacion/confianza"));
    if let Some(cs) = v.pointer("/observacion/consumidores").and_then(Value::as_array).filter(|c| !c.is_empty()) {
        for c in cs {
            let f = |k: &str| c.get(k).map(|x| x.as_str().map(String::from).unwrap_or_else(|| x.to_string())).unwrap_or_default();
            linea!("consumidor:  {} {} (versión {}, backend {}{})", f("app_id_portal"), f("identificacion"), f("version_app"), f("backend"),
                if f("motivo") == "null" { String::new() } else { format!(", {}", f("motivo")) });
        }
    }
    linea!("valoración:  {}; efecto en la captura: {} ({})", g("/valoracion/nivel"), g("/valoracion/efecto_visual"), g("/valoracion/motivo"));
    salida(&out);
    ExitCode::SUCCESS
}

/// Escribe sin entrar en pánico si la salida se cerró (por ejemplo, `ghostctl | head -1`).
fn salida(texto: &str) {
    let mut o = std::io::stdout().lock();
    let _ = o.write_all(texto.as_bytes()).and_then(|_| o.flush());
}

fn pedir(ruta: &str, orden: &str) -> Result<Value, String> {
    pedir_linea(ruta, orden).map(|(v, _)| v)
}

fn enviar(ruta: &str, m: Value) -> Result<Value, String> {
    let mut s = UnixStream::connect(ruta).map_err(|e| format!("ghostd no responde ({e})"))?;
    let _ = s.set_read_timeout(Some(std::time::Duration::from_secs(2)));
    writeln!(s, "{m}").map_err(|_| "no se pudo enviar la orden".to_string())?;
    let mut linea = String::new();
    if BufReader::new(&s).read_line(&mut linea).is_err() || linea.is_empty() {
        return Err("ghostd no respondió".into());
    }
    Ok(serde_json::from_str(&linea).unwrap_or(Value::Null))
}

fn pedir_linea(ruta: &str, orden: &str) -> Result<(Value, String), String> {
    let mut s = UnixStream::connect(ruta).map_err(|e| format!("ghostd no responde ({e})"))?;
    let _ = s.set_read_timeout(Some(std::time::Duration::from_secs(2)));
    writeln!(s, "{}", json!({"version": 1, "orden": orden})).map_err(|_| "no se pudo enviar la orden".to_string())?;
    let mut linea = String::new();
    if BufReader::new(&s).read_line(&mut linea).is_err() || linea.is_empty() {
        return Err("ghostd no respondió".into());
    }
    Ok((serde_json::from_str(&linea).unwrap_or(Value::Null), linea))
}
