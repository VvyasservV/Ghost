//! Vigía de Auto-pantalla (modo Rápido). Solo corre mientras la interfaz lo enciende.
//!
//! Vigila una sola ventana, la que la interfaz fijó al encenderlo (su `address` de Hyprland). Si
//! pierde el foco, se pausa: nunca mira la ventana a la que cambió el usuario.
//!
//! Cada segundo pide a grim una miniatura a 1/16 de esa ventana, la reduce a 9×8 grises
//! y calcula un dHash de 64 bits. Si la imagen cambia mucho respecto a la última aceptada y se
//! mantiene estable al menos 0,8 s, avisa a la interfaz, que es quien toma la captura real.
//! ghostd nunca guarda ni reenvía píxeles: la miniatura vive lo que dura una iteración.

use crate::fuentes::Ev;
use crate::sesion;
use serde_json::Value;
use std::process::{Command, Stdio};
use std::sync::mpsc::Sender;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

/// Dirección de la ventana vigilada; `None` es el vigía apagado.
pub type Vigilada = Arc<Mutex<Option<String>>>;

/// Dirección tal como la da Hyprland: `0x` y hexadecimal.
pub fn direccion_valida(d: &str) -> bool {
    d.strip_prefix("0x").is_some_and(|h| (1..=16).contains(&h.len()) && h.bytes().all(|b| b.is_ascii_hexdigit()))
}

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
    /// La ventana perdió el foco: lo que llevara estable ya no cuenta, pero la base se conserva.
    pub fn interrumpir(&mut self) {
        self.candidato = None;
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

#[derive(Debug, PartialEq)]
enum Foco {
    /// La ventana vigilada está enfocada; su recuadro para grim.
    En(String),
    /// El foco está en otra ventana, o en ninguna.
    Fuera,
}

/// Compara la ventana activa con la vigilada. `None` si la respuesta de Hyprland no se entiende.
fn foco(activa: &Value, vigilada: &str) -> Option<Foco> {
    if activa.as_object()?.get("address").and_then(Value::as_str) != Some(vigilada) {
        return Some(Foco::Fuera);
    }
    let at = activa.get("at")?.as_array()?;
    let size = activa.get("size")?.as_array()?;
    let (x, y, w, h) = (at.first()?.as_i64()?, at.get(1)?.as_i64()?, size.first()?.as_i64()?, size.get(1)?.as_i64()?);
    (w >= 40 && h >= 40).then(|| Foco::En(format!("{x},{y} {w}x{h}")))
}

fn mirar(vigilada: &str) -> Option<Foco> {
    let mut c = Command::new("timeout");
    c.args(["-k", "1s", "2s", "hyprctl", "-j", "activewindow"]).stdin(Stdio::null()).stderr(Stdio::null());
    let o = sesion::aplicar(&mut c).output().ok()?;
    foco(&serde_json::from_slice(&o.stdout).ok()?, vigilada)
}

// Siempre con el recuadro de la ventana: el vigía nunca mira la pantalla entera.
fn args_miniatura(zona: &str) -> [&str; 11] {
    ["-k", "1s", "2s", "grim", "-s", "0.0625", "-t", "ppm", "-g", zona, "-"]
}

fn miniatura(zona: &str) -> Option<u64> {
    let mut c = Command::new("timeout");
    c.args(args_miniatura(zona)).stdin(Stdio::null()).stderr(Stdio::null());
    let o = sesion::aplicar(&mut c).output().ok()?;
    let (g, w, h) = ppm_a_grises(&o.stdout)?;
    dhash(&g, w, h)
}

pub fn hilo(vigilada: Vigilada, tx: Sender<Ev>) {
    let mut detector = Detector::default();
    let mut anterior: Option<String> = None;
    let mut enfocada: Option<bool> = None;
    let leer = || vigilada.lock().map(|v| v.clone()).unwrap_or(None);
    loop {
        let actual = leer();
        if actual != anterior {
            detector.reiniciar();
            enfocada = None;
            anterior = actual.clone();
        }
        let Some(ventana) = actual else {
            std::thread::sleep(Duration::from_millis(250));
            continue;
        };
        let inicio = Instant::now();
        if let Some(f) = mirar(&ventana) {
            let en = f != Foco::Fuera;
            if enfocada != Some(en) {
                enfocada = Some(en);
                if tx.send(Ev::VigiaFoco(en)).is_err() {
                    return;
                }
            }
            match f {
                Foco::Fuera => detector.interrumpir(),
                Foco::En(zona) => {
                    if let Some(h) = miniatura(&zona) {
                        // Pudo apagarse o cambiar de ventana mientras grim trabajaba.
                        if leer().as_ref() == Some(&ventana) && detector.muestra(h, Instant::now()) && tx.send(Ev::VigiaCambio).is_err() {
                            return;
                        }
                    }
                }
            }
        }
        std::thread::sleep(PERIODO.saturating_sub(inicio.elapsed()));
    }
}

#[cfg(test)]
mod pruebas {
    use super::*;

    #[test]
    fn la_miniatura_solo_lleva_el_recuadro_de_la_ventana() {
        let a = args_miniatura("10,40 1200x800");
        assert!(a.windows(2).any(|w| w == ["-g", "10,40 1200x800"]));
        assert!(!a.contains(&"-o"));
    }

    #[test]
    fn solo_mira_la_ventana_fijada() {
        let ventana = |dir: &str| serde_json::json!({"address": dir, "class": "firefox", "at": [10, 40], "size": [1200, 800]});
        assert_eq!(foco(&ventana("0xabc"), "0xabc"), Some(Foco::En("10,40 1200x800".into())));
        assert_eq!(foco(&ventana("0xdef"), "0xabc"), Some(Foco::Fuera), "otra ventana de la misma app tampoco vale");
        assert_eq!(foco(&serde_json::json!({}), "0xabc"), Some(Foco::Fuera), "sin ventana activa");
        assert_eq!(foco(&Value::Null, "0xabc"), None, "respuesta que no se entiende");
        assert_eq!(foco(&serde_json::json!({"address": "0xabc", "at": [0, 0], "size": [10, 10]}), "0xabc"), None);
    }

    #[test]
    fn la_direccion_se_valida() {
        assert!(direccion_valida("0x55d0c8a1b2f0"));
        for mala in ["", "0x", "55d0", "0xzz", "0x55 d0", "0x00000000000000000", "pid:12"] {
            assert!(!direccion_valida(mala), "{mala}");
        }
    }

    #[test]
    fn perder_el_foco_reinicia_la_espera_y_conserva_la_base() {
        let mut d = Detector::default();
        let t = Instant::now();
        let ms = |n| t + Duration::from_millis(n);
        assert!(!d.muestra(0, ms(0)));
        assert!(!d.muestra(u64::MAX, ms(1000)));
        d.interrumpir();
        assert!(!d.muestra(u64::MAX, ms(60_000)), "el tiempo fuera no cuenta como estable");
        assert!(d.muestra(u64::MAX, ms(61_000)), "al volver, el cambio pendiente se analiza");
        d.interrumpir();
        assert!(!d.muestra(u64::MAX, ms(120_000)) && !d.muestra(u64::MAX, ms(121_000)), "sin cambios no repite");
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
