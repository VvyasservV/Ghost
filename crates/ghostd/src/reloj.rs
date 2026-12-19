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
