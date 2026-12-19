//! Un solo reloj para todas las marcas y plazos de `ghostd`: `CLOCK_BOOTTIME`, monotónico y
//! que sigue avanzando durante la suspensión (arquitectura 2.5).

pub fn ahora_ms() -> i64 {
    let mut ts = libc::timespec { tv_sec: 0, tv_nsec: 0 };
    // SAFETY: clock_gettime solo escribe en `ts`, que es válido.
    let r = unsafe { libc::clock_gettime(libc::CLOCK_BOOTTIME, &mut ts) };
    assert_eq!(r, 0, "CLOCK_BOOTTIME no disponible");
    ts.tv_sec * 1000 + ts.tv_nsec / 1_000_000
}

pub fn pared_s() -> f64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0)
}

fn microsegundos(reloj: libc::clockid_t) -> i64 {
    let mut ts = libc::timespec { tv_sec: 0, tv_nsec: 0 };
    // SAFETY: clock_gettime solo escribe en `ts`, que es válido.
    let r = unsafe { libc::clock_gettime(reloj, &mut ts) };
    assert_eq!(r, 0, "reloj no disponible");
    ts.tv_sec * 1_000_000 + ts.tv_nsec / 1000
}

/// Muestra de `CLOCK_BOOTTIME` y `CLOCK_MONOTONIC` para detectar una suspensión comparando
/// cuánto avanzó cada uno (arquitectura 2.5). `CLOCK_MONOTONIC` solo se usa para esto.
pub fn muestra_us() -> (i64, i64) {
    (microsegundos(libc::CLOCK_BOOTTIME), microsegundos(libc::CLOCK_MONOTONIC))
}
