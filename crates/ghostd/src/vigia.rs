//! Vigía de Auto-pantalla (modo Rápido). Solo corre mientras la interfaz lo enciende.
//!
//! Cada segundo pide a grim una miniatura a 1/16 de la ventana activa, la reduce a 9×8 grises
//! y calcula un dHash de 64 bits. Si la imagen cambia mucho respecto a la última aceptada y se
//! mantiene estable al menos 0,8 s, avisa a la interfaz, que es quien toma la captura real.
//! ghostd nunca guarda ni reenvía píxeles: la miniatura vive lo que dura una iteración.

use crate::fuentes::Ev;
use serde_json::Value;
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::Sender;
use std::sync::Arc;
use std::time::{Duration, Instant};

/// Bits distintos (de 64) para considerar que la pantalla cambió.
pub const UMBRAL_CAMBIO: u32 = 12;
/// Bits distintos tolerados entre dos muestras para considerar la imagen estable.
pub const UMBRAL_ESTABLE: u32 = 4;
pub const ESTABLE_MIN: Duration = Duration::from_millis(800);
const PERIODO: Duration = Duration::from_millis(1000);

/// dHash de una imagen en grises: compara cada celda con su vecina derecha en una rejilla 9×8.
pub fn dhash(grises: &[u8], ancho: usize, alto: usize) -> Option<u64> {
    if ancho < 9 || alto < 8 || grises.len() < ancho * alto {
        return None;
    }
    let celda = |cx: usize, cy: usize| -> u32 {
        let (x0, x1) = (cx * ancho / 9, ((cx + 1) * ancho / 9).max(cx * ancho / 9 + 1));
        let (y0, y1) = (cy * alto / 8, ((cy + 1) * alto / 8).max(cy * alto / 8 + 1));
        let mut suma = 0u32;
        for y in y0..y1 {
            for x in x0..x1 {
                suma += grises[y * ancho + x] as u32;
            }
        }
        suma / ((x1 - x0) * (y1 - y0)) as u32
    };
    let mut h = 0u64;
    for y in 0..8 {
        for x in 0..8 {
            h = (h << 1) | u64::from(celda(x, y) > celda(x + 1, y));
        }
    }
    Some(h)
}

/// Convierte un PPM binario (P6, 8 bits) en grises.
pub fn ppm_a_grises(ppm: &[u8]) -> Option<(Vec<u8>, usize, usize)> {
    let mut campos = Vec::new();
    let mut i = 0;
    while campos.len() < 4 && i < ppm.len() {
        while i < ppm.len() && ppm[i].is_ascii_whitespace() {
            i += 1;
        }
        if i < ppm.len() && ppm[i] == b'#' {
            while i < ppm.len() && ppm[i] != b'\n' {
                i += 1;
            }
            continue;
        }
        let ini = i;
        while i < ppm.len() && !ppm[i].is_ascii_whitespace() {
            i += 1;
        }
        campos.push(std::str::from_utf8(&ppm[ini..i]).ok()?.to_string());
    }
    if campos.len() < 4 || campos[0] != "P6" || campos[3] != "255" {
        return None;
    }
    let (ancho, alto): (usize, usize) = (campos[1].parse().ok()?, campos[2].parse().ok()?);
    let datos = ppm.get(i + 1..)?;
    if ancho == 0 || alto == 0 || ancho * alto > 4_000_000 || datos.len() < ancho * alto * 3 {
        return None;
    }
    let grises = datos.chunks_exact(3).take(ancho * alto)
        .map(|p| ((p[0] as u32 * 299 + p[1] as u32 * 587 + p[2] as u32 * 114) / 1000) as u8)
        .collect();
    Some((grises, ancho, alto))
}

/// Decide cuándo un cambio es grande y estable. Separado del hilo para probarlo sin pantalla.
#[derive(Default)]
pub struct Detector {
    base: Option<u64>,
    candidato: Option<(u64, Instant)>,
}

impl Detector {
    pub fn reiniciar(&mut self) {
        *self = Detector::default();
    }
    /// Devuelve true una sola vez por cambio, cuando lleva estable `ESTABLE_MIN`.
    pub fn muestra(&mut self, h: u64, ahora: Instant) -> bool {
        let Some(base) = self.base else {
            self.base = Some(h);
            return false;
        };
        if (h ^ base).count_ones() < UMBRAL_CAMBIO {
            self.candidato = None;
            return false;
        }
        match self.candidato {
            Some((c, desde)) if (h ^ c).count_ones() <= UMBRAL_ESTABLE => {
                if ahora.duration_since(desde) >= ESTABLE_MIN {
                    self.base = Some(h);
                    self.candidato = None;
                    return true;
                }
            }
            _ => self.candidato = Some((h, ahora)),
        }
        false
    }
}

fn zona_activa() -> Option<String> {
    let o = Command::new("timeout").args(["-k", "1s", "2s", "hyprctl", "-j", "activewindow"])
        .stdin(Stdio::null()).stderr(Stdio::null()).output().ok()?;
    let v: Value = serde_json::from_slice(&o.stdout).ok()?;
    if v.get("class").and_then(Value::as_str).unwrap_or("").starts_with("ghost") {
        return None;
    }
    let at = v.get("at")?.as_array()?;
    let size = v.get("size")?.as_array()?;
    let (x, y, w, h) = (at.first()?.as_i64()?, at.get(1)?.as_i64()?, size.first()?.as_i64()?, size.get(1)?.as_i64()?);
    (w >= 40 && h >= 40).then(|| format!("{x},{y} {w}x{h}"))
}

// Sin una ventana verificable no hay miniatura: el vigía nunca mira la pantalla entera.
fn args_miniatura(zona: Option<String>) -> Option<Vec<String>> {
    let z = zona?;
    Some(["-k", "1s", "2s", "grim", "-s", "0.0625", "-t", "ppm", "-g", &z, "-"].map(String::from).to_vec())
}

fn miniatura() -> Option<u64> {
    let args = args_miniatura(zona_activa())?;
    let o = Command::new("timeout").args(&args).stdin(Stdio::null()).stderr(Stdio::null()).output().ok()?;
    let (g, w, h) = ppm_a_grises(&o.stdout)?;
    dhash(&g, w, h)
}

pub fn hilo(activo: Arc<AtomicBool>, tx: Sender<Ev>) {
    let mut detector = Detector::default();
    let mut estaba = false;
    loop {
        if !activo.load(Ordering::Relaxed) {
            estaba = false;
            std::thread::sleep(Duration::from_millis(250));
            continue;
        }
        if !estaba {
            detector.reiniciar();
            estaba = true;
        }
        let inicio = Instant::now();
        if let Some(h) = miniatura() {
            if activo.load(Ordering::Relaxed) && detector.muestra(h, Instant::now()) && tx.send(Ev::VigiaCambio).is_err() {
                return;
            }
        }
        std::thread::sleep(PERIODO.saturating_sub(inicio.elapsed()));
    }
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn sin_ventana_no_hay_miniatura() {
        assert_eq!(args_miniatura(None), None);
        let a = args_miniatura(Some("10,40 1200x800".into())).unwrap();
        assert!(a.windows(2).any(|w| w == ["-g", "10,40 1200x800"]));
        assert!(!a.iter().any(|x| x == "-o"));
    }

    fn imagen(f: impl Fn(usize, usize) -> u8) -> Vec<u8> {
        (0..64 * 48).map(|i| f(i % 64, i / 64)).collect()
    }

    #[test]
    fn dhash_distingue_imagenes_y_tolera_ruido() {
        let a = dhash(&imagen(|x, _| (x * 4) as u8), 64, 48).unwrap();
        let ruido = dhash(&imagen(|x, y| ((x * 4) as u8).saturating_add(((x + y) % 2) as u8)), 64, 48).unwrap();
        let b = dhash(&imagen(|x, y| if (x / 8 + y / 8) % 2 == 0 { 230 } else { 20 }), 64, 48).unwrap();
        assert!((a ^ ruido).count_ones() <= UMBRAL_ESTABLE);
        assert!((a ^ b).count_ones() >= UMBRAL_CAMBIO);
        assert_eq!(dhash(&[0; 10], 3, 3), None);
    }

    #[test]
    fn ppm_se_lee_en_grises() {
        let mut ppm = b"P6\n# miniatura\n2 1\n255\n".to_vec();
        ppm.extend_from_slice(&[255, 255, 255, 0, 0, 0]);
        assert_eq!(ppm_a_grises(&ppm), Some((vec![255, 0], 2, 1)));
        assert_eq!(ppm_a_grises(b"P5\n2 1\n255\n\0\0"), None);
        assert_eq!(ppm_a_grises(b"P6\n2 1\n255\n\0"), None);
    }

    #[test]
    fn detector_avisa_una_vez_tras_estabilizarse() {
        let mut d = Detector::default();
        let t = Instant::now();
        let ms = |n| t + Duration::from_millis(n);
        assert!(!d.muestra(0, ms(0)), "la primera muestra es la base");
        assert!(!d.muestra(0b1, ms(1000)), "un cambio pequeño no cuenta");
        assert!(!d.muestra(u64::MAX, ms(2000)), "el cambio grande espera a estabilizarse");
        assert!(!d.muestra(u64::MAX >> 40, ms(2500)), "si sigue moviéndose, vuelve a esperar");
        assert!(!d.muestra(u64::MAX >> 40, ms(3000)), "estable solo 0,5 s");
        assert!(d.muestra(u64::MAX >> 40, ms(3400)), "estable 0,9 s: avisa");
        assert!(!d.muestra(u64::MAX >> 40, ms(4400)), "y no repite sin otro cambio");
    }
}
