//! Supervisión de `ghost-ui` (arquitectura 2.3, "Recuperación de `ghost-ui`").
//!
//! El Core lanza la UI, la relanza si termina y, cuando una orden de ocultar falla dos veces,
//! la termina y la relanza. La UI relanzada reconstruye su estado desde el Core: la visibilidad
//! del último `id` aceptado en ese momento, no la de la orden que causó la recuperación.
//!
//! La señal se manda por un pidfd abierto antes de que el proceso pueda terminar, así que
//! nunca llega a otro proceso que haya heredado el número.

use crate::fuentes::Ev;
use crate::sesion;
use std::os::fd::{AsRawFd, FromRawFd, OwnedFd};
use std::os::unix::process::CommandExt;
use std::process::{Command, Stdio};
use std::sync::mpsc::Sender;
use std::sync::Arc;
use std::time::Duration;

pub struct Supervisor {
    cmd: Vec<String>,
    tx: Sender<Ev>,
    pidfd: Option<Arc<OwnedFd>>,
    pub generacion: u64,
    fallos_seguidos: u32,
    /// Sesión de Hyprland en la que se lanzó la UI vigente.
    firma: Option<String>,
}

fn pidfd_open(pid: u32) -> Option<OwnedFd> {
    // SAFETY: syscall sin punteros; el descriptor devuelto pasa a ser nuestro.
    let fd = unsafe { libc::syscall(libc::SYS_pidfd_open, pid as libc::pid_t, 0) };
    (fd >= 0).then(|| unsafe { OwnedFd::from_raw_fd(fd as i32) })
}

fn senal(fd: &OwnedFd, sig: i32) {
    // SAFETY: descriptor válido; `info` nulo está permitido.
    unsafe { libc::syscall(libc::SYS_pidfd_send_signal, fd.as_raw_fd(), sig, std::ptr::null::<libc::siginfo_t>(), 0) };
}

impl Supervisor {
    pub fn new(cmd: Vec<String>, tx: Sender<Ev>) -> Self {
        Supervisor { cmd, tx, pidfd: None, generacion: 0, fallos_seguidos: 0, firma: None }
    }

    pub fn activo(&self) -> bool {
        !self.cmd.is_empty()
    }

    pub fn lanzar(&mut self) {
        if self.cmd.is_empty() {
            return;
        }
        let mut c = Command::new(&self.cmd[0]);
        c.args(&self.cmd[1..]).stdin(Stdio::null()).stdout(Stdio::null()).stderr(Stdio::null());
        sesion::actualizar();
        self.firma = sesion::firma();
        sesion::aplicar(&mut c);
        // SAFETY: prctl es seguro entre fork y exec. Si ghostd muere, la UI recibe SIGTERM.
        unsafe {
            c.pre_exec(|| {
                libc::prctl(libc::PR_SET_PDEATHSIG, libc::SIGTERM);
                Ok(())
            });
        }
        self.generacion += 1;
        let gen = self.generacion;
        match c.spawn() {
            Ok(mut hijo) => {
                self.pidfd = pidfd_open(hijo.id()).map(Arc::new);
                let tx = self.tx.clone();
                std::thread::spawn(move || {
                    let _ = hijo.wait();
                    let _ = tx.send(Ev::UiTerminada(gen));
                });
            }
            Err(e) => {
                eprintln!("ghostd: no se pudo lanzar ghost-ui: {e}");
                let _ = self.tx.send(Ev::UiTerminada(gen));
            }
        }
    }

    /// Termina la UI en marcha (SIGTERM y, si no basta, SIGKILL al segundo) y lanza otra.
    pub fn recuperar(&mut self) {
        if let Some(fd) = self.pidfd.take() {
            senal(&fd, libc::SIGTERM);
            std::thread::spawn(move || {
                std::thread::sleep(Duration::from_secs(1));
                senal(&fd, libc::SIGKILL); // si ya terminó, el pidfd da ESRCH y no pasa nada
            });
        }
        self.lanzar();
    }

    /// La UI de la generación `gen` terminó. Si es la vigente y no la terminó el Core, se
    /// relanza con espera creciente.
    pub fn terminada(&mut self, gen: u64) {
        if gen != self.generacion || self.cmd.is_empty() {
            return; // una UI anterior, ya reemplazada
        }
        self.pidfd = None;
        let espera = Duration::from_millis((1000u64 << self.fallos_seguidos.min(5)).min(30_000));
        self.fallos_seguidos += 1;
        eprintln!("ghostd: ghost-ui terminó; se relanza en {} ms", espera.as_millis());
        let tx = self.tx.clone();
        std::thread::spawn(move || {
            std::thread::sleep(espera);
            let _ = tx.send(Ev::UiRelanzar(gen));
        });
    }

    pub fn relanzar(&mut self, gen: u64) {
        if gen == self.generacion && self.pidfd.is_none() {
            self.lanzar();
        }
    }

    /// ghostd se unió a una sesión de Hyprland. Si la UI se lanzó en otra, no puede moverse ni
    /// capturar en esta: se cambia por una nueva, sin esperar al próximo reintento.
    pub fn sesion_cambiada(&mut self) {
        if self.generacion > 0 && self.firma != sesion::firma() {
            self.fallos_seguidos = 0;
            self.recuperar();
        }
    }

    pub fn conectada(&mut self) {
        self.fallos_seguidos = 0;
    }
}
