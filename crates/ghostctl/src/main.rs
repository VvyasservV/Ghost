//! ghostctl: cliente de ghostd para los atajos de Hyprland.
//!
//! Uso: ghostctl [--json] estado|ocultar|mostrar|pausar-privacidad|reanudar-privacidad

use serde_json::{json, Value};
use std::io::{BufRead, BufReader, Write};
use std::os::unix::net::UnixStream;
use std::process::ExitCode;

fn main() -> ExitCode {
    let mut args: Vec<String> = std::env::args().skip(1).collect();
    let crudo = args.iter().any(|a| a == "--json");
    args.retain(|a| a != "--json");
    let orden = match args.first().map(String::as_str) {
        Some("estado") | None => "estado",
        Some("ocultar") => "ocultar",
        Some("mostrar") => "mostrar",
        Some("pausar-privacidad") => "pausar_privacidad",
        Some("reanudar-privacidad") => "reanudar_privacidad",
        Some(otra) => {
            eprintln!("orden desconocida: {otra}\nuso: ghostctl [--json] estado|ocultar|mostrar|pausar-privacidad|reanudar-privacidad");
            return ExitCode::from(2);
        }
    };
    let Ok(rt) = std::env::var("XDG_RUNTIME_DIR") else {
        eprintln!("falta XDG_RUNTIME_DIR");
        return ExitCode::from(2);
    };
    let ruta = format!("{rt}/ghost/ghostd.sock");
    let mut s = match UnixStream::connect(&ruta) {
        Ok(s) => s,
        Err(e) => {
            eprintln!("ghostd no responde ({e})");
            return ExitCode::from(1);
        }
    };
    let _ = s.set_read_timeout(Some(std::time::Duration::from_secs(2)));
    if writeln!(s, "{}", json!({"version": 1, "orden": orden})).is_err() {
        eprintln!("no se pudo enviar la orden");
        return ExitCode::from(1);
    }
    let mut linea = String::new();
    if BufReader::new(&s).read_line(&mut linea).is_err() || linea.is_empty() {
        eprintln!("ghostd no respondió");
        return ExitCode::from(1);
    }
    let v: Value = serde_json::from_str(&linea).unwrap_or(Value::Null);
    if crudo {
        println!("{}", serde_json::to_string_pretty(&v).unwrap_or(linea));
        return ExitCode::SUCCESS;
    }
    if let Some(e) = v.get("error") {
        eprintln!("error: {e}");
        return ExitCode::from(1);
    }
    let g = |p: &str| v.pointer(p).map(|x| x.as_str().map(String::from).unwrap_or_else(|| x.to_string())).unwrap_or_else(|| "-".into());
    println!("visibilidad: {} (confirmada: {}, ui: {})", g("/visibilidad/deseada"), g("/visibilidad/confirmada"), g("/visibilidad/ui_conectada"));
    println!("privacidad:  {}", g("/privacidad"));
    println!("captura:     {} {} (confianza {})", g("/observacion/estado"), g("/observacion/tipos"), g("/observacion/confianza"));
    println!("valoración:  {}; efecto en la captura: {} ({})", g("/valoracion/nivel"), g("/valoracion/efecto_visual"), g("/valoracion/motivo"));
    ExitCode::SUCCESS
}
