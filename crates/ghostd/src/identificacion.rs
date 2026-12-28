//! Identificación de la app que consume una transmisión (ADR-0004, D16c). Es la lógica del
//! recolector de A36 (`prototipos/a36-recolector`), verificada con Firefox, Brave, Zoom y
//! Discord, llevada a Rust.
//!
//! Los PID solo viven en memoria, en este módulo y en `fuentes`. Nunca salen en la
//! observación ni en el registro.

use crate::observer::Consumidor;
use serde::Deserialize;

#[derive(Clone, Debug, Deserialize)]
pub struct Ficha {
    pub app_id: String,
    /// `rpm` o `flatpak`.
    pub tipo: String,
    #[serde(default)]
    pub paquete: Option<String>,
    pub confirmada: bool,
}

#[derive(Clone, Debug, Deserialize)]
pub struct Fichas {
    pub version: u32,
    pub paquete_portal: String,
    pub fichas: Vec<Ficha>,
}

impl Fichas {
    pub fn incluidas() -> Fichas {
        let f: Fichas = serde_json::from_str(include_str!("../../../datos/fichas.json")).expect("datos/fichas.json válido");
        assert_eq!(f.version, 1, "versión de las fichas no soportada");
        f
    }

    /// Ghost no deduce fichas: una app sin ficha confirmada no está identificada.
    fn confirmada(&self, app_id: &str) -> Option<&Ficha> {
        self.fichas.iter().find(|f| f.confirmada && f.app_id == app_id)
    }
}

/// Lo que PipeWire dice del cliente dueño de un nodo enlazado al portal.
#[derive(Clone, Debug, PartialEq, Eq, Hash)]
pub struct ClientePw {
    pub id_cliente: u64,
    pub sec_pid: Option<u32>,
    pub pid_declarado: Option<u32>,
    pub app_id: Option<String>,
    pub nombre: Option<String>,
    pub binario: Option<String>,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct InfoFlatpak {
    pub name: Option<String>,
    pub commit: Option<String>,
    pub instancia: Option<String>,
}

#[derive(Clone, Debug, Default, PartialEq)]
pub struct InfoProc {
    pub exe: Option<String>,
    pub exe_id: Option<(u64, u64)>,
    pub ppid: Option<u32>,
    pub uid: Option<u32>,
    /// Último valor de `NSpid`: el PID dentro del espacio de nombres del proceso.
    pub nspid_interno: Option<u32>,
    pub flatpak: Option<InfoFlatpak>,
}

#[derive(Clone, Debug, PartialEq)]
pub enum Rpm {
    Paquete(String, String),
    Ninguno,
    Error,
}

/// Acceso al sistema. Se abstrae para probar las reglas sin procesos reales.
pub trait Sistema {
    type Asa;
    /// Abre `/proc/PID` como descriptor y lee los datos relativos a él.
    fn abrir(&self, pid: u32) -> Option<(InfoProc, Self::Asa)>;
    /// Relee el instante de arranque por el mismo descriptor: `Some(true)` si no cambió,
    /// `Some(false)` si cambió, `None` si el proceso desapareció.
    fn sigue(&self, asa: &Self::Asa) -> Option<bool>;
    fn pids(&self) -> Vec<u32>;
    fn paquete_rpm(&self, ruta: &str) -> Rpm;
    /// Commit instalado y versión de un Flatpak.
    fn flatpak_instalado(&self, app_id: &str) -> Option<(String, Option<String>)>;
    /// Ventanas del compositor: `(pid, xwayland)`.
    fn ventanas(&self) -> Option<Vec<(u32, bool)>>;
}

const MAX_PADRES: usize = 8;

#[derive(Default)]
struct Hallazgos {
    parcial: Option<&'static str>,
    contradiccion: Option<&'static str>,
}

impl Hallazgos {
    fn falta(&mut self, m: &'static str) {
        self.parcial.get_or_insert(m);
    }
    fn discrepa(&mut self, m: &'static str) {
        self.contradiccion.get_or_insert(m);
    }
}

/// Identidades de los clientes actuales. El nodo se publica en cuanto aparece, con los
/// clientes nuevos como `no_identificada` (`identificando`); la identidad llega después y se
/// descarta si el cliente ya no está, para que un resultado tardío nunca decida sobre un nodo
/// que ya se fue.
#[derive(Default)]
pub struct Identidades {
    actuales: Vec<ClientePw>,
    conocidas: std::collections::HashMap<ClientePw, Consumidor>,
    pedidas: std::collections::HashSet<ClientePw>,
}

impl Identidades {
    /// Nuevos clientes de PipeWire. Devuelve los consumidores para publicar y los clientes cuya
    /// identidad hay que pedir (cada uno una sola vez).
    pub fn actualizar(&mut self, clientes: Vec<ClientePw>) -> (Vec<Consumidor>, Vec<ClientePw>) {
        self.conocidas.retain(|c, _| clientes.contains(c));
        self.pedidas.retain(|c| clientes.contains(c));
        let pedir: Vec<ClientePw> = clientes.iter().filter(|c| !self.conocidas.contains_key(*c) && !self.pedidas.contains(*c)).cloned().collect();
        self.pedidas.extend(pedir.iter().cloned());
        self.actuales = clientes;
        (self.consumidores(), pedir)
    }

    /// Llega una identidad. `None` si el cliente ya no está: se descarta.
    pub fn resultado(&mut self, c: ClientePw, id: Consumidor) -> Option<Vec<Consumidor>> {
        self.pedidas.remove(&c);
        if !self.actuales.contains(&c) {
            return None;
        }
        self.conocidas.insert(c, id);
        Some(self.consumidores())
    }

    fn consumidores(&self) -> Vec<Consumidor> {
        self.actuales.iter().map(|c| self.conocidas.get(c).cloned().unwrap_or_else(|| sin_identificar(c, "identificando"))).collect()
    }
}

pub fn sin_identificar(c: &ClientePw, motivo: &'static str) -> Consumidor {
    Consumidor {
        nombre: c.nombre.clone(),
        binario: c.binario.clone(),
        app_id_portal: c.app_id.clone(),
        version_app: None,
        backend: None,
        identificacion: "no_identificada",
        motivo: Some(motivo),
        detalle: vec![],
    }
}

/// Niveles de D16c. Una discrepancia da `contradictoria` y una falta da `parcial`; Ghost
/// nunca elige en silencio entre dos datos que discrepan.
pub fn identificar<S: Sistema>(c: &ClientePw, s: &S, f: &Fichas) -> Consumidor {
    if c.sec_pid.is_none() && c.pid_declarado.is_none() && c.app_id.is_none() {
        return sin_identificar(c, "sin_datos");
    }
    let mut h = Hallazgos::default();
    let mut asas: Vec<S::Asa> = vec![];
    let mut detalle = vec![];

    // Proceso del portal: confirma que el app_id lo puso el portal.
    match c.sec_pid.map(|p| s.abrir(p)) {
        None => h.falta("sin_pipewire_sec_pid"),
        Some(None) => h.falta("proceso_del_portal_terminado"),
        Some(Some((info, asa))) => {
            asas.push(asa);
            let es_portal = info.flatpak.is_none()
                && matches!(info.exe.as_deref().map(|e| s.paquete_rpm(e)), Some(Rpm::Paquete(n, _)) if n == f.paquete_portal);
            if !es_portal {
                if c.app_id.is_some() {
                    h.discrepa("origen_incoherente");
                } else {
                    h.falta("conexion_abierta_por_la_app");
                }
            }
        }
    }

    let ficha = match &c.app_id {
        None => {
            h.falta("sin_app_id");
            None
        }
        Some(a) => {
            let fi = f.confirmada(a);
            if fi.is_none() {
                h.falta("sin_ficha_confirmada");
            }
            fi
        }
    };
    if c.pid_declarado.is_none() {
        h.falta("sin_pid_declarado");
    }

    let mut version = None;
    let mut backend = None;
    if let (Some(fi), Some(declarado)) = (ficha, c.pid_declarado) {
        let app = if fi.tipo == "flatpak" {
            resolver_flatpak(s, &fi.app_id, declarado, &mut h)
        } else {
            let r = s.abrir(declarado).map(|(i, a)| (declarado, i, a));
            if r.is_none() {
                h.falta("proceso_de_la_app_terminado");
            }
            r
        };
        if let Some((pid_app, info, asa)) = app {
            asas.push(asa);
            version = if fi.tipo == "flatpak" {
                if info.flatpak.as_ref().and_then(|x| x.name.as_deref()) != Some(fi.app_id.as_str()) {
                    h.discrepa("app_id_incoherente");
                }
                version_flatpak(s, &fi.app_id, &info)
            } else {
                version_rpm(s, fi, &info, &mut h)
            };
            if version.is_none() {
                detalle.push("version_no_disponible");
            }
            let (b, mut asas_cadena, nota) = backend_por_cadena(s, pid_app, &info, fi.tipo == "flatpak");
            asas.append(&mut asas_cadena);
            backend = b;
            if let Some(n) = nota {
                detalle.push(n);
            }
        }
    }

    // Estabilidad: el par (PID, instante de arranque) de cada proceso leído.
    for asa in &asas {
        match s.sigue(asa) {
            Some(true) => {}
            Some(false) => h.discrepa("pid_reciclado"),
            None => h.falta("proceso_terminado_durante_la_lectura"),
        }
    }

    let (nivel, motivo) = match (h.contradiccion, h.parcial) {
        (Some(m), _) => ("contradictoria", Some(m)),
        (None, Some(m)) => ("parcial", Some(m)),
        (None, None) => ("identificada", None),
    };
    let identificada = nivel == "identificada";
    Consumidor {
        nombre: c.nombre.clone(),
        binario: c.binario.clone(),
        app_id_portal: c.app_id.clone(),
        version_app: if identificada { version } else { None },
        backend: if identificada { backend } else { None },
        identificacion: nivel,
        motivo,
        detalle: if identificada { detalle } else { vec![] },
    }
}

/// Flatpak: el único proceso del sistema con `.flatpak-info` de ese `app_id` cuyo último
/// `NSpid` es el PID declarado.
fn resolver_flatpak<S: Sistema>(s: &S, app_id: &str, declarado: u32, h: &mut Hallazgos) -> Option<(u32, InfoProc, S::Asa)> {
    let mut candidatos = vec![];
    for p in s.pids() {
        if let Some((info, asa)) = s.abrir(p) {
            let nombre = info.flatpak.as_ref().and_then(|x| x.name.as_deref());
            if nombre == Some(app_id) && info.nspid_interno == Some(declarado) {
                candidatos.push((p, info, asa));
            }
        }
    }
    if candidatos.len() != 1 {
        h.falta("pid_sin_resolver");
        return None;
    }
    candidatos.pop()
}

fn version_rpm<S: Sistema>(s: &S, fi: &Ficha, info: &InfoProc, h: &mut Hallazgos) -> Option<String> {
    if info.flatpak.is_some() {
        h.discrepa("app_id_incoherente");
        return None;
    }
    let Some(exe) = &info.exe else {
        h.falta("binario_ilegible");
        return None;
    };
    let borrado = exe.ends_with(" (deleted)");
    let ruta = exe.trim_end_matches(" (deleted)");
    match s.paquete_rpm(ruta) {
        Rpm::Paquete(n, v) if Some(&n) == fi.paquete.as_ref() => (!borrado).then_some(v),
        Rpm::Paquete(..) | Rpm::Ninguno => {
            h.discrepa("app_id_incoherente");
            None
        }
        Rpm::Error => {
            h.falta("rpm_no_responde");
            None
        }
    }
}

fn version_flatpak<S: Sistema>(s: &S, app_id: &str, info: &InfoProc) -> Option<String> {
    let leido = info.flatpak.as_ref()?.commit.as_ref()?;
    let (instalado, version) = s.flatpak_instalado(app_id)?;
    (instalado == *leido).then_some(version).flatten()
}

fn misma_app(base: &InfoProc, otro: &InfoProc, flatpak: bool) -> bool {
    if otro.uid.is_none() || otro.uid != base.uid {
        return false;
    }
    if flatpak {
        let inst = |i: &InfoProc| i.flatpak.as_ref().and_then(|x| x.instancia.clone());
        inst(base).is_some() && inst(otro) == inst(base)
    } else {
        base.exe_id.is_some() && otro.exe_id == base.exe_id
    }
}

/// Backend por la cadena de padres de la misma app (D16c), con las ventanas de Hyprland cuyo
/// `pid` está en la cadena. `pid_app` es el PID del proceso de la app en el sistema.
fn backend_por_cadena<S: Sistema>(s: &S, pid_app: u32, base: &InfoProc, flatpak: bool) -> (Option<String>, Vec<S::Asa>, Option<&'static str>) {
    let mut asas = vec![];
    let mut cadena = vec![pid_app];
    let mut actual = base.clone();
    for _ in 0..MAX_PADRES {
        let Some(padre) = actual.ppid.filter(|p| *p > 1) else { break };
        let Some((info, asa)) = s.abrir(padre) else { break };
        if !misma_app(base, &info, flatpak) {
            break; // se corta en el primer padre de otra app: nunca cruza al escritorio
        }
        cadena.push(padre);
        asas.push(asa);
        actual = info;
    }
    let Some(ventanas) = s.ventanas() else { return (None, asas, Some("backend_no_disponible")) };
    let propias: Vec<bool> = ventanas.iter().filter(|(p, _)| cadena.contains(p)).map(|(_, x)| *x).collect();
    match propias.as_slice() {
        [] => (None, asas, Some("backend_no_disponible")),
        [x, resto @ ..] if resto.iter().all(|y| y == x) => (Some(if *x { "xwayland" } else { "wayland" }.into()), asas, None),
        _ => (None, asas, Some("backend_contradictorio")),
    }
}

// --- Sistema real ---

use std::ffi::CString;
use std::fs::File;
use std::io::Read;
use std::os::fd::{AsRawFd, FromRawFd};
use std::process::{Command, Stdio};

pub struct SistemaReal;

pub struct AsaProc {
    dir: File,
    inicio: u64,
}

fn abrir_en(dir: &File, nombre: &str) -> Option<File> {
    let c = CString::new(nombre).ok()?;
    // SAFETY: `dir` es un descriptor válido y `c` termina en NUL; el descriptor devuelto pasa
    // a ser propiedad del `File`.
    let fd = unsafe { libc::openat(dir.as_raw_fd(), c.as_ptr(), libc::O_RDONLY | libc::O_CLOEXEC) };
    (fd >= 0).then(|| unsafe { File::from_raw_fd(fd) })
}

fn leer_en(dir: &File, nombre: &str) -> Option<String> {
    let mut s = String::new();
    abrir_en(dir, nombre)?.read_to_string(&mut s).ok()?;
    Some(s)
}

/// Campo 22 de `stat`: instante de arranque. El nombre del proceso va entre paréntesis y
/// puede contener espacios, así que se cuenta desde el último `)`.
fn inicio_en(dir: &File) -> Option<u64> {
    let s = leer_en(dir, "stat")?;
    s[s.rfind(')')? + 2..].split_whitespace().nth(19)?.parse().ok()
}

fn exe_en(dir: &File) -> (Option<String>, Option<(u64, u64)>) {
    let c = CString::new("exe").unwrap();
    let mut buf = vec![0u8; 4096];
    // SAFETY: búfer del tamaño indicado; readlinkat no escribe NUL.
    let n = unsafe { libc::readlinkat(dir.as_raw_fd(), c.as_ptr(), buf.as_mut_ptr().cast(), buf.len()) };
    let ruta = (n > 0).then(|| String::from_utf8_lossy(&buf[..n as usize]).into_owned());
    // SAFETY: `st` es memoria propia del tamaño de `stat`.
    let mut st: libc::stat = unsafe { std::mem::zeroed() };
    let ok = unsafe { libc::fstatat(dir.as_raw_fd(), c.as_ptr(), &mut st, 0) } == 0;
    (ruta, ok.then_some((st.st_dev, st.st_ino)))
}

pub fn leer_flatpak_info(texto: &str) -> InfoFlatpak {
    let mut f = InfoFlatpak::default();
    let mut seccion = "";
    for l in texto.lines().map(str::trim) {
        if l.starts_with('[') {
            seccion = l;
        } else if let Some((k, v)) = l.split_once('=') {
            match (seccion, k) {
                ("[Application]", "name") => f.name = Some(v.into()),
                ("[Instance]", "app-commit") => f.commit = Some(v.into()),
                ("[Instance]", "instance-id") => f.instancia = Some(v.into()),
                _ => {}
            }
        }
    }
    f
}

fn salida(cmd: &str, args: &[&str]) -> Option<(bool, String)> {
    let mut c = Command::new(cmd);
    c.args(args).env("LC_ALL", "C").stdin(Stdio::null()).stderr(Stdio::null());
    let o = crate::sesion::aplicar(&mut c).output().ok()?;
    Some((o.status.success(), String::from_utf8_lossy(&o.stdout).trim().to_string()))
}

impl Sistema for SistemaReal {
    type Asa = AsaProc;

    fn abrir(&self, pid: u32) -> Option<(InfoProc, AsaProc)> {
        let dir = File::open(format!("/proc/{pid}")).ok()?;
        let inicio = inicio_en(&dir)?;
        let (exe, exe_id) = exe_en(&dir);
        let mut info = InfoProc { exe, exe_id, ..Default::default() };
        for l in leer_en(&dir, "status").unwrap_or_default().lines() {
            let mut p = l.split_whitespace();
            match p.next() {
                Some("NSpid:") => info.nspid_interno = p.last().and_then(|x| x.parse().ok()),
                Some("PPid:") => info.ppid = p.next().and_then(|x| x.parse().ok()),
                Some("Uid:") => info.uid = p.next().and_then(|x| x.parse().ok()),
                _ => {}
            }
        }
        info.flatpak = leer_en(&dir, "root/.flatpak-info").map(|t| leer_flatpak_info(&t));
        Some((info, AsaProc { dir, inicio }))
    }

    fn sigue(&self, asa: &AsaProc) -> Option<bool> {
        inicio_en(&asa.dir).map(|i| i == asa.inicio)
    }

    fn pids(&self) -> Vec<u32> {
        std::fs::read_dir("/proc")
            .map(|d| d.filter_map(|e| e.ok()?.file_name().to_str()?.parse().ok()).collect())
            .unwrap_or_default()
    }

    fn paquete_rpm(&self, ruta: &str) -> Rpm {
        match salida("rpm", &["-qf", "--qf", "%{NAME} %{VERSION}\\n", ruta]) {
            Some((true, s)) => match s.lines().next().and_then(|l| l.split_once(' ')) {
                Some((n, v)) => Rpm::Paquete(n.into(), v.into()),
                None => Rpm::Error,
            },
            Some((false, s)) if s.contains("not owned") => Rpm::Ninguno,
            _ => Rpm::Error,
        }
    }

    fn flatpak_instalado(&self, app_id: &str) -> Option<(String, Option<String>)> {
        let (ok, commit) = salida("flatpak", &["info", "--show-commit", app_id])?;
        if !ok || commit.is_empty() {
            return None;
        }
        let version = salida("flatpak", &["info", app_id])
            .and_then(|(ok, s)| ok.then_some(s))
            .and_then(|s| s.lines().find_map(|l| l.trim().strip_prefix("Version:").map(|v| v.trim().to_string())));
        Some((commit, version))
    }

    fn ventanas(&self) -> Option<Vec<(u32, bool)>> {
        let (ok, s) = salida("hyprctl", &["clients", "-j"])?;
        let v: serde_json::Value = serde_json::from_str(&s).ok().filter(|_| ok)?;
        Some(
            v.as_array()?
                .iter()
                .filter_map(|w| Some((w.get("pid")?.as_u64()? as u32, w.get("xwayland")?.as_bool()?)))
                .collect(),
        )
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::RefCell;
    use std::collections::HashMap;

    #[derive(Default)]
    struct Falso {
        procs: HashMap<u32, InfoProc>,
        rpm: HashMap<String, Rpm>,
        flatpak: HashMap<String, (String, Option<String>)>,
        ventanas: Vec<(u32, bool)>,
        /// PID que desaparecen o se reciclan entre la lectura y la comprobación.
        terminan: Vec<u32>,
        reciclan: Vec<u32>,
        abiertos: RefCell<u32>,
    }

    impl Sistema for Falso {
        type Asa = u32;
        fn abrir(&self, pid: u32) -> Option<(InfoProc, u32)> {
            *self.abiertos.borrow_mut() += 1;
            self.procs.get(&pid).map(|i| (i.clone(), pid))
        }
        fn sigue(&self, pid: &u32) -> Option<bool> {
            if self.terminan.contains(pid) {
                None
            } else {
                Some(!self.reciclan.contains(pid))
            }
        }
        fn pids(&self) -> Vec<u32> {
            let mut v: Vec<u32> = self.procs.keys().copied().collect();
            v.sort();
            v
        }
        fn paquete_rpm(&self, ruta: &str) -> Rpm {
            self.rpm.get(ruta).cloned().unwrap_or(Rpm::Ninguno)
        }
        fn flatpak_instalado(&self, app_id: &str) -> Option<(String, Option<String>)> {
            self.flatpak.get(app_id).cloned()
        }
        fn ventanas(&self) -> Option<Vec<(u32, bool)>> {
            Some(self.ventanas.clone())
        }
    }

    const PORTAL: u32 = 900;

    fn proc(exe: &str, ino: u64, ppid: u32) -> InfoProc {
        InfoProc { exe: Some(exe.into()), exe_id: Some((1, ino)), ppid: Some(ppid), uid: Some(1000), nspid_interno: None, flatpak: None }
    }

    fn sistema() -> Falso {
        let mut s = Falso::default();
        s.procs.insert(PORTAL, proc("/usr/libexec/xdg-desktop-portal", 5, 1));
        s.rpm.insert("/usr/libexec/xdg-desktop-portal".into(), Rpm::Paquete("xdg-desktop-portal".into(), "1.20".into()));
        s
    }

    fn con_firefox() -> Falso {
        let mut s = sistema();
        // Proceso de captura (hijo) y proceso principal con la ventana, mismo binario.
        s.procs.insert(2001, proc("/usr/lib64/firefox/firefox", 7, 2000));
        s.procs.insert(2000, proc("/usr/lib64/firefox/firefox", 7, 50));
        s.procs.insert(50, proc("/usr/bin/kitty", 9, 1));
        s.rpm.insert("/usr/lib64/firefox/firefox".into(), Rpm::Paquete("firefox".into(), "160.0".into()));
        s.ventanas = vec![(2000, false), (50, false)];
        s
    }

    fn cliente(app_id: Option<&str>, sec: Option<u32>, declarado: Option<u32>) -> ClientePw {
        ClientePw { id_cliente: 1, sec_pid: sec, pid_declarado: declarado, app_id: app_id.map(String::from), nombre: Some("App".into()), binario: Some("app".into()) }
    }

    fn firefox() -> ClientePw {
        cliente(Some("org.mozilla.firefox"), Some(PORTAL), Some(2001))
    }

    #[test]
    fn firefox_identificado_con_version_y_backend() {
        let c = identificar(&firefox(), &con_firefox(), &Fichas::incluidas());
        assert_eq!(c.identificacion, "identificada", "{:?}", c.motivo);
        assert_eq!(c.version_app.as_deref(), Some("160.0"));
        assert_eq!(c.backend.as_deref(), Some("wayland"));
    }

    #[test]
    fn la_cadena_no_cruza_a_la_terminal() {
        let mut s = con_firefox();
        s.ventanas = vec![(50, true)]; // solo la terminal tiene ventana, en XWayland
        let c = identificar(&firefox(), &s, &Fichas::incluidas());
        assert_eq!(c.identificacion, "identificada");
        assert_eq!(c.backend, None);
        assert!(c.detalle.contains(&"backend_no_disponible"));
    }

    #[test]
    fn backend_contradictorio() {
        let mut s = con_firefox();
        s.ventanas = vec![(2000, false), (2001, true)];
        let c = identificar(&firefox(), &s, &Fichas::incluidas());
        assert_eq!(c.backend, None);
        assert!(c.detalle.contains(&"backend_contradictorio"));
    }

    #[test]
    fn app_id_con_origen_que_no_es_el_portal() {
        let mut s = con_firefox();
        s.procs.insert(PORTAL, proc("/usr/bin/otro", 11, 1));
        let c = identificar(&firefox(), &s, &Fichas::incluidas());
        assert_eq!((c.identificacion, c.motivo), ("contradictoria", Some("origen_incoherente")));
        assert_eq!(c.version_app, None);
    }

    #[test]
    fn app_id_de_firefox_con_otro_binario() {
        let mut s = con_firefox();
        s.rpm.insert("/usr/lib64/firefox/firefox".into(), Rpm::Paquete("brave-browser".into(), "1.0".into()));
        let c = identificar(&firefox(), &s, &Fichas::incluidas());
        assert_eq!((c.identificacion, c.motivo), ("contradictoria", Some("app_id_incoherente")));
    }

    #[test]
    fn sin_app_id_o_sin_ficha_es_parcial() {
        let s = con_firefox();
        let c = identificar(&cliente(None, Some(PORTAL), Some(2001)), &s, &Fichas::incluidas());
        assert_eq!((c.identificacion, c.motivo), ("parcial", Some("sin_app_id")));
        let c = identificar(&cliente(Some("com.brave.Browser"), Some(PORTAL), Some(2001)), &s, &Fichas::incluidas());
        assert_eq!((c.identificacion, c.motivo), ("parcial", Some("sin_ficha_confirmada")));
    }

    #[test]
    fn pid_reciclado_y_proceso_terminado() {
        let mut s = con_firefox();
        s.reciclan = vec![2001];
        assert_eq!(identificar(&firefox(), &s, &Fichas::incluidas()).motivo, Some("pid_reciclado"));
        let mut s = con_firefox();
        s.terminan = vec![PORTAL];
        let c = identificar(&firefox(), &s, &Fichas::incluidas());
        assert_eq!((c.identificacion, c.motivo), ("parcial", Some("proceso_terminado_durante_la_lectura")));
    }

    #[test]
    fn ejecutable_borrado_da_version_no_disponible() {
        let mut s = con_firefox();
        s.procs.get_mut(&2001).unwrap().exe = Some("/usr/lib64/firefox/firefox (deleted)".into());
        let c = identificar(&firefox(), &s, &Fichas::incluidas());
        assert_eq!(c.identificacion, "identificada");
        assert_eq!(c.version_app, None);
        assert!(c.detalle.contains(&"version_no_disponible"));
    }

    fn con_zoom(commit_instalado: &str) -> Falso {
        let mut s = sistema();
        let fp = |inst: &str| Some(InfoFlatpak { name: Some("us.zoom.Zoom".into()), commit: Some("abc".into()), instancia: Some(inst.into()) });
        let mut hijo = proc("/app/extra/zoom/zoom", 20, 3000);
        hijo.nspid_interno = Some(12);
        hijo.flatpak = fp("77");
        let mut padre = proc("/app/extra/zoom/ZoomLauncher", 21, 2999);
        padre.nspid_interno = Some(2);
        padre.flatpak = fp("77");
        s.procs.insert(3001, hijo);
        s.procs.insert(3000, padre);
        s.procs.insert(2999, proc("/usr/bin/bwrap", 22, 1)); // fuera del sandbox
        s.flatpak.insert("us.zoom.Zoom".into(), (commit_instalado.into(), Some("7.2.5.6661".into())));
        s.ventanas = vec![(3000, true)];
        s
    }

    #[test]
    fn zoom_flatpak_por_nspid() {
        let c = identificar(&cliente(Some("us.zoom.Zoom"), Some(PORTAL), Some(12)), &con_zoom("abc"), &Fichas::incluidas());
        assert_eq!(c.identificacion, "identificada", "{:?}", c.motivo);
        assert_eq!(c.version_app.as_deref(), Some("7.2.5.6661"));
        assert_eq!(c.backend.as_deref(), Some("xwayland"));
    }

    #[test]
    fn zoom_actualizado_con_la_app_abierta() {
        let c = identificar(&cliente(Some("us.zoom.Zoom"), Some(PORTAL), Some(12)), &con_zoom("def"), &Fichas::incluidas());
        assert_eq!(c.identificacion, "identificada");
        assert_eq!(c.version_app, None);
    }

    #[test]
    fn flatpak_sin_candidato_unico_es_parcial() {
        let c = identificar(&cliente(Some("us.zoom.Zoom"), Some(PORTAL), Some(99)), &con_zoom("abc"), &Fichas::incluidas());
        assert_eq!((c.identificacion, c.motivo), ("parcial", Some("pid_sin_resolver")));
    }

    #[test]
    fn el_consumidor_no_lleva_pid() {
        let c = identificar(&firefox(), &con_firefox(), &Fichas::incluidas());
        let txt = serde_json::to_string(&c).unwrap();
        assert!(!txt.contains("2001") && !txt.contains("900"));
    }

    #[test]
    fn un_resultado_tardio_no_decide_sobre_un_cliente_que_se_fue() {
        let mut ids = Identidades::default();
        let (cons, pedir) = ids.actualizar(vec![firefox()]);
        assert_eq!(cons[0].motivo, Some("identificando"));
        assert_eq!(pedir.len(), 1);
        assert!(ids.actualizar(vec![firefox()]).1.is_empty(), "no se pide dos veces");
        ids.actualizar(vec![]); // el nodo y su cliente desaparecen
        let tarde = identificar(&firefox(), &con_firefox(), &Fichas::incluidas());
        assert!(ids.resultado(firefox(), tarde.clone()).is_none(), "se descarta");
        // Si el cliente sigue, la identidad se publica.
        ids.actualizar(vec![firefox()]);
        assert_eq!(ids.resultado(firefox(), tarde).unwrap()[0].identificacion, "identificada");
        // Un cliente nuevo (otro proceso) no hereda la identidad del anterior.
        let otro = ClientePw { pid_declarado: Some(2002), ..firefox() };
        assert_eq!(ids.actualizar(vec![otro]).0[0].identificacion, "no_identificada");
    }

    #[test]
    fn lee_flatpak_info() {
        let f = leer_flatpak_info("[Application]\nname=us.zoom.Zoom\n[Instance]\ninstance-id=42\napp-commit=abc\n");
        assert_eq!(f, InfoFlatpak { name: Some("us.zoom.Zoom".into()), commit: Some("abc".into()), instancia: Some("42".into()) });
    }
}
