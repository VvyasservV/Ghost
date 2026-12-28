//! Sesión de Hyprland a la que está unido ghostd.
//!
//! ghostd puede sobrevivir a un reinicio de Hyprland, y su entorno conserva entonces la firma
//! de la sesión que ya no existe. Aquí se busca la sesión viva; las órdenes a `hyprctl`, las
//! capturas y la interfaz reciben su firma y su pantalla de Wayland, no las del entorno.

use std::os::unix::net::UnixStream;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::RwLock;

#[derive(Clone, Debug, PartialEq)]
pub struct Sesion {
    pub firma: String,
    pub wayland: Option<String>,
}

static ACTUAL: RwLock<Option<Sesion>> = RwLock::new(None);

fn carpeta() -> Option<PathBuf> {
    Some(Path::new(&std::env::var_os("XDG_RUNTIME_DIR")?).join("hypr"))
}

fn socket2(carpeta: &Path, firma: &str) -> PathBuf {
    carpeta.join(firma).join(".socket2.sock")
}

/// La segunda línea de `hyprland.lock` es el socket de Wayland de esa sesión.
fn leer(carpeta: &Path, firma: &str) -> Sesion {
    let wayland = std::fs::read_to_string(carpeta.join(firma).join("hyprland.lock")).ok()
        .and_then(|t| t.lines().nth(1).map(|l| l.trim().to_string()))
        .filter(|w| !w.is_empty());
    Sesion { firma: firma.to_string(), wayland }
}

/// La sesión `preferida` mientras responda; si no, la más reciente de las que responden.
pub fn buscar(carpeta: &Path, preferida: Option<&str>) -> Option<Sesion> {
    let viva = |firma: &str| UnixStream::connect(socket2(carpeta, firma)).is_ok();
    if let Some(f) = preferida.filter(|f| !f.is_empty() && viva(f)) {
        return Some(leer(carpeta, f));
    }
    let mut otras: Vec<_> = std::fs::read_dir(carpeta).ok()?.flatten()
        .filter_map(|e| Some((e.metadata().ok()?.modified().ok()?, e.file_name().into_string().ok()?)))
        .collect();
    otras.sort();
    otras.iter().rev().find(|(_, f)| viva(f)).map(|(_, f)| leer(carpeta, f))
}

/// La última sesión encontrada; antes de la primera búsqueda, la del entorno.
pub fn actual() -> Option<Sesion> {
    if let Some(s) = ACTUAL.read().ok().and_then(|a| a.clone()) {
        return Some(s);
    }
    let firma = std::env::var("HYPRLAND_INSTANCE_SIGNATURE").ok().filter(|f| !f.is_empty())?;
    Some(Sesion { firma, wayland: std::env::var("WAYLAND_DISPLAY").ok() })
}

pub fn firma() -> Option<String> {
    actual().map(|s| s.firma)
}

/// Busca la sesión viva y la recuerda. Si no hay ninguna, conserva la anterior.
pub fn actualizar() -> Option<Sesion> {
    let viva = buscar(&carpeta()?, firma().as_deref())?;
    if let Ok(mut a) = ACTUAL.write() {
        *a = Some(viva.clone());
    }
    Some(viva)
}

/// Eventos de la sesión viva, si hay una.
pub fn conectar() -> Option<UnixStream> {
    let s = actualizar()?;
    UnixStream::connect(socket2(&carpeta()?, &s.firma)).ok()
}

/// El proceso habla con la sesión viva, no con la del entorno de ghostd.
pub fn aplicar(c: &mut Command) -> &mut Command {
    if let Some(s) = actual() {
        c.env("HYPRLAND_INSTANCE_SIGNATURE", &s.firma);
        if let Some(w) = &s.wayland {
            c.env("WAYLAND_DISPLAY", w);
        }
    }
    c
}

#[cfg(test)]
mod pruebas {
    use super::*;
    use std::os::unix::net::UnixListener;

    #[test]
    fn sigue_a_la_sesion_viva() {
        let base = std::env::temp_dir().join(format!("ghost-sesion-{}", std::process::id()));
        let abrir = |firma: &str, wayland: &str| {
            std::fs::create_dir_all(base.join(firma)).unwrap();
            std::fs::write(base.join(firma).join("hyprland.lock"), format!("123\n{wayland}\n")).unwrap();
            UnixListener::bind(socket2(&base, firma)).unwrap()
        };
        assert_eq!(buscar(&base, Some("vieja")), None, "sin carpeta");
        let vieja = abrir("vieja", "wayland-1");
        let sesion = |f: &str, w: &str| Some(Sesion { firma: f.into(), wayland: Some(w.into()) });
        assert_eq!(buscar(&base, Some("vieja")), sesion("vieja", "wayland-1"));
        std::thread::sleep(std::time::Duration::from_millis(20));
        let nueva = abrir("nueva", "wayland-2");
        assert_eq!(buscar(&base, Some("vieja")), sesion("vieja", "wayland-1"), "otra sesión (una anidada) no la desplaza");
        drop(vieja); // el socket queda en disco, pero ya nadie responde
        assert_eq!(buscar(&base, Some("vieja")), sesion("nueva", "wayland-2"));
        assert_eq!(buscar(&base, None), sesion("nueva", "wayland-2"));
        drop(nueva);
        assert_eq!(buscar(&base, Some("vieja")), None, "ninguna responde");
        std::fs::remove_dir_all(&base).unwrap();
    }
}
