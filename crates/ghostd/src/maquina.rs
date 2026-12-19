//! Máquina de estados de la observación (portada de P0c, con las reglas de R-D15b).
//!
//! Es pura: recibe eventos de Hyprland, el conjunto de nodos del portal y el tiempo como
//! entradas explícitas (milisegundos de `CLOCK_BOOTTIME`). No lee el reloj ni hace E/S.
//! Las sesiones llegan ya identificadas por una clave opaca (HMAC del tipo y el nombre),
//! así que aquí nunca se ve un título de ventana.

use serde::Serialize;
use std::collections::{BTreeMap, BTreeSet, HashSet};

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Estado {
    SinTransmision,
    Pendiente,
    CapturaSinPortal,
    PortalSinActividad,
    Transmitiendo,
    Pausada,
    Terminada,
    SesionSinConfirmar,
    PortalSinConfirmar,
    Indeterminado,
    Inicializando,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Fase {
    Provisional,
    Confirmada,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Asociacion {
    Temporal,
    Incierta,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct Nota {
    pub clase: &'static str,
    pub tipo: String,
    pub duracion_ms: i64,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Cambio {
    pub t: i64,
    pub estado: Estado,
    pub tipos: Vec<String>,
    pub causa: String,
    pub nota: Option<Nota>,
}

pub struct Maquina {
    pub gracia: i64,
    pub histeresis: i64,
    pub estado: Estado,
    tipos_mostrados: Vec<String>,
    tipos_ultimos: Vec<String>,
    /// clave -> tipo, sesiones cuyo último evento fue 1
    activas: BTreeMap<String, String>,
    /// clave -> capturas abiertas con esa clave (dos `grim` del mismo monitor la comparten)
    aperturas: BTreeMap<String, u32>,
    /// clave -> instante: tipo nuevo durante una transmisión, aún sin confirmar
    candidatas: BTreeMap<String, i64>,
    /// clave -> instante del primer evento 1
    t_evento1_sesion: BTreeMap<String, i64>,
    t_cambio_nodos: i64,
    ignoradas: HashSet<String>,
    nodos: BTreeSet<u32>,
    confirmada: bool,
    t_evento1: Option<i64>,
    t_sin_activas: Option<i64>,
    t_inicio_estado: i64,
    t_asociacion: Option<i64>,
    asociacion: Option<Asociacion>,
}

impl Maquina {
    pub fn new(gracia: i64, histeresis: i64) -> Self {
        Maquina {
            gracia,
            histeresis,
            estado: Estado::SinTransmision,
            tipos_mostrados: vec![],
            tipos_ultimos: vec![],
            activas: BTreeMap::new(),
            aperturas: BTreeMap::new(),
            candidatas: BTreeMap::new(),
            t_evento1_sesion: BTreeMap::new(),
            t_cambio_nodos: i64::MIN / 2,
            ignoradas: HashSet::new(),
            nodos: BTreeSet::new(),
            confirmada: false,
            t_evento1: None,
            t_sin_activas: None,
            t_inicio_estado: 0,
            t_asociacion: None,
            asociacion: None,
        }
    }

    // --- consultas ---
    pub fn hay_sesiones(&self) -> bool {
        !self.activas.is_empty()
    }
    pub fn hay_nodos(&self) -> bool {
        !self.nodos.is_empty()
    }
    pub fn tipos(&self) -> Vec<String> {
        self.tipos_mostrados.clone()
    }
    pub fn tipos_provisionales(&self) -> Vec<String> {
        let mut v: Vec<String> = self.candidatas.keys().filter_map(|c| self.activas.get(c).cloned()).collect();
        if self.estado == Estado::Pendiente {
            v.extend(self.activas.values().cloned());
        }
        v.sort();
        v.dedup();
        v
    }
    pub fn sesiones(&self) -> Vec<(String, String, u32, i64)> {
        self.activas
            .iter()
            .map(|(c, t)| (c.clone(), t.clone(), *self.aperturas.get(c).unwrap_or(&0), *self.t_evento1_sesion.get(c).unwrap_or(&0)))
            .collect()
    }
    pub fn fase(&self) -> Option<Fase> {
        match self.estado {
            Estado::Pendiente => Some(Fase::Provisional),
            Estado::Transmitiendo | Estado::Pausada | Estado::CapturaSinPortal | Estado::Terminada => Some(Fase::Confirmada),
            _ => None,
        }
    }
    pub fn asociacion(&self) -> Option<Asociacion> {
        self.asociacion
    }

    // --- entradas ---
    pub fn evento(&mut self, t: i64, activo: bool, tipo: &str, clave: &str) -> Vec<Cambio> {
        let clave = clave.to_string();
        if activo {
            self.ignoradas.remove(&clave);
            let nueva = !self.activas.contains_key(&clave);
            // R-D15b: otra sesión dentro de la gracia desde la asociación, con la primera activa,
            // vuelve incierta la asociación (no la reasigna).
            if nueva && self.confirmada && !self.activas.is_empty() {
                if let Some(ta) = self.t_asociacion {
                    if t - ta < self.gracia {
                        self.asociacion = Some(Asociacion::Incierta);
                    }
                }
            }
            // P0c: un tipo nuevo en plena transmisión sin cambio reciente de nodos puede ser una
            // captura puntual superpuesta; queda como candidata durante la gracia.
            if nueva && !self.activas.is_empty() && self.estado == Estado::Transmitiendo && t - self.t_cambio_nodos >= self.gracia {
                self.candidatas.insert(clave.clone(), t);
            }
            self.activas.insert(clave.clone(), tipo.to_string());
            *self.aperturas.entry(clave.clone()).or_insert(0) += 1;
            self.t_evento1_sesion.entry(clave.clone()).or_insert(t);
            self.t_sin_activas = None;
            if self.t_evento1.is_none() {
                self.t_evento1 = Some(t);
            }
        } else {
            if self.ignoradas.remove(&clave) {
                return vec![];
            }
            if !self.activas.contains_key(&clave) {
                return vec![]; // un 0 de una sesión desconocida se ignora
            }
            let n = self.aperturas.get_mut(&clave).unwrap();
            *n -= 1;
            if *n > 0 {
                return vec![];
            }
            self.aperturas.remove(&clave);
            self.activas.remove(&clave);
            self.t_evento1_sesion.remove(&clave);
            if let Some(t_cand) = self.candidatas.remove(&clave) {
                if !self.activas.is_empty() {
                    return vec![Cambio {
                        t,
                        estado: self.estado,
                        tipos: self.tipos_mostrados.clone(),
                        causa: "captura puntual superpuesta; no cambia el tipo".into(),
                        nota: Some(Nota { clase: "captura_superpuesta", tipo: tipo.into(), duracion_ms: t - t_cand }),
                    }];
                }
            }
            if self.activas.is_empty() {
                self.t_sin_activas = Some(t);
            }
        }
        self.recalcular(t, if activo { "evento 1" } else { "evento 0" })
    }

    pub fn nodos_portal(&mut self, t: i64, ids: &BTreeSet<u32>) -> Vec<Cambio> {
        if *ids == self.nodos {
            return vec![];
        }
        self.nodos = ids.clone();
        self.t_cambio_nodos = t;
        self.candidatas.clear(); // cambió el portal: los tipos nuevos son sesiones reales
        self.recalcular(t, "cambio de nodos del portal")
    }

    pub fn proxima_revision(&self) -> Option<i64> {
        let mut v = vec![];
        if self.estado == Estado::Pendiente {
            if let Some(t1) = self.t_evento1 {
                v.push(t1 + self.gracia);
            }
        }
        if self.estado == Estado::Transmitiendo && self.activas.is_empty() {
            if let Some(ts) = self.t_sin_activas {
                v.push(ts + self.histeresis);
            }
        }
        if let Some(m) = self.candidatas.values().min() {
            v.push(m + self.gracia);
        }
        v.into_iter().min()
    }

    pub fn tick(&mut self, t: i64) -> Vec<Cambio> {
        if self.proxima_revision().is_some() {
            self.recalcular(t, "revisión de tiempo")
        } else {
            vec![]
        }
    }

    // --- lógica ---
    fn tipos_visibles(&self) -> Vec<String> {
        let mut v: Vec<String> = self.activas.iter().filter(|(c, _)| !self.candidatas.contains_key(*c)).map(|(_, t)| t.clone()).collect();
        v.sort();
        v.dedup();
        v
    }

    fn deducir(&self, t: i64) -> Estado {
        if !self.nodos.is_empty() {
            if !self.activas.is_empty() {
                return Estado::Transmitiendo;
            }
            if self.confirmada {
                if let Some(ts) = self.t_sin_activas {
                    if t - ts < self.histeresis {
                        return Estado::Transmitiendo; // parpadeo de Hyprland: aún no es pausa
                    }
                }
                return Estado::Pausada;
            }
            return Estado::PortalSinActividad;
        }
        if self.confirmada {
            return Estado::Terminada;
        }
        if !self.activas.is_empty() {
            if let Some(t1) = self.t_evento1 {
                if t - t1 < self.gracia {
                    return Estado::Pendiente;
                }
            }
            return Estado::CapturaSinPortal;
        }
        Estado::SinTransmision
    }

    fn recalcular(&mut self, t: i64, motivo: &str) -> Vec<Cambio> {
        let mut causa = motivo.to_string();
        let vencidas: Vec<String> = self.candidatas.iter().filter(|(_, tc)| t - **tc >= self.gracia).map(|(c, _)| c.clone()).collect();
        for c in vencidas {
            self.candidatas.remove(&c); // duró más que una captura puntual: es una sesión real
            causa = "tipo confirmado tras la gracia".into();
        }
        let visibles = self.tipos_visibles();
        if !self.activas.is_empty() && !visibles.is_empty() {
            self.tipos_ultimos = visibles.clone();
        }

        let mut cambios = vec![];
        // R-D15b, pareja rota: la sesión terminó antes de la gracia desde la asociación y el nodo
        // sigue vivo sin otra sesión. Era una captura breve (p. ej. `grim`) junto a un nodo que
        // esperaba: el nodo vuelve a esperar.
        if self.confirmada && !self.nodos.is_empty() && self.activas.is_empty() {
            if let (Some(ts), Some(ta)) = (self.t_sin_activas, self.t_asociacion) {
                if t - ts >= self.histeresis && ts - ta < self.gracia {
                    let tipo = self.tipos_ultimos.join(",");
                    self.confirmada = false;
                    self.asociacion = None;
                    self.t_asociacion = None;
                    self.t_evento1 = None;
                    self.t_sin_activas = None;
                    self.tipos_ultimos.clear();
                    let nuevo = self.deducir(t);
                    cambios.push(self.cambio(t, nuevo, vec![], "pareja rota: captura breve junto a un nodo que esperaba".into(),
                        Some(Nota { clase: "captura_superpuesta", tipo, duracion_ms: ts - ta })));
                    return cambios;
                }
            }
        }

        let nuevo = self.deducir(t);
        if nuevo == Estado::Transmitiendo && !self.confirmada {
            self.confirmada = true;
            self.t_asociacion = Some(t);
            // R-D15b: con un solo candidato de cada lado en el instante de asociar, `temporal`.
            self.asociacion = Some(if self.nodos.len() == 1 && self.activas.len() == 1 { Asociacion::Temporal } else { Asociacion::Incierta });
        }
        let tipos = if nuevo == Estado::SinTransmision {
            vec![]
        } else if !visibles.is_empty() {
            visibles
        } else {
            self.tipos_ultimos.clone()
        };
        if nuevo != self.estado || tipos != self.tipos_mostrados {
            let mut detalle = causa.clone();
            if nuevo == Estado::SinTransmision && matches!(self.estado, Estado::Pendiente | Estado::CapturaSinPortal) {
                detalle = format!("{causa}; captura sin portal de {} ms", t - self.t_inicio_estado);
            } else if nuevo == self.estado {
                detalle = format!("cambio de tipo: {causa}");
            }
            cambios.push(self.cambio(t, nuevo, tipos, detalle, None));
        }
        if nuevo == Estado::Terminada {
            // el nodo ya no existe: las sesiones que Hyprland aún marca activas están cerrándose
            for c in self.activas.keys() {
                self.ignoradas.insert(c.clone());
            }
            self.activas.clear();
            self.aperturas.clear();
            self.candidatas.clear();
            self.t_evento1_sesion.clear();
            self.confirmada = false;
            self.asociacion = None;
            self.t_asociacion = None;
            self.t_evento1 = None;
            self.t_sin_activas = None;
            let e = self.deducir(t);
            cambios.push(self.cambio(t, e, vec![], "reposo tras terminar".into(), None));
        }
        if self.activas.is_empty() && self.nodos.is_empty() {
            self.t_evento1 = None;
            self.tipos_ultimos.clear();
        }
        cambios
    }

    fn cambio(&mut self, t: i64, estado: Estado, tipos: Vec<String>, causa: String, nota: Option<Nota>) -> Cambio {
        self.estado = estado;
        self.tipos_mostrados = tipos.clone();
        self.t_inicio_estado = t;
        Cambio { t, estado, tipos, causa, nota }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use Estado::*;

    fn m() -> Maquina {
        Maquina::new(2000, 1500)
    }
    fn n(ids: &[u32]) -> BTreeSet<u32> {
        ids.iter().copied().collect()
    }
    fn est(c: &[Cambio]) -> Vec<Estado> {
        c.iter().map(|x| x.estado).collect()
    }

    // --- portadas de P0c ---
    #[test]
    fn grim_es_captura_sin_portal() {
        let mut d = m();
        assert_eq!(est(&d.evento(0, true, "monitor", "k")), vec![Pendiente]);
        let c = d.evento(80, false, "monitor", "k");
        assert_eq!(est(&c), vec![SinTransmision]);
        assert!(c[0].causa.contains("captura sin portal de 80 ms"));
    }

    #[test]
    fn evento_sin_nodo_tras_gracia() {
        let mut d = m();
        d.evento(0, true, "monitor", "k");
        assert_eq!(d.proxima_revision(), Some(2000));
        assert_eq!(est(&d.tick(2000)), vec![CapturaSinPortal]);
        assert_eq!(d.fase(), Some(Fase::Confirmada));
    }

    #[test]
    fn ventana_por_portal_ciclo_completo() {
        let mut d = m();
        d.evento(0, true, "window", "w");
        assert_eq!(d.fase(), Some(Fase::Provisional));
        assert_eq!(est(&d.nodos_portal(200, &n(&[90]))), vec![Transmitiendo]);
        assert_eq!(d.asociacion(), Some(Asociacion::Temporal));
        assert_eq!(est(&d.nodos_portal(10_000, &n(&[]))), vec![Terminada, SinTransmision]);
        assert!(d.evento(10_200, false, "window", "w").is_empty());
    }

    #[test]
    fn parpadeo_corto_no_es_pausa() {
        let mut d = m();
        d.evento(0, true, "window", "w");
        d.nodos_portal(100, &n(&[1]));
        assert!(d.evento(5000, false, "window", "w").is_empty());
        assert_eq!(d.proxima_revision(), Some(6500));
        assert!(d.evento(5300, true, "window", "w").is_empty());
        assert_eq!(d.proxima_revision(), None);
    }

    #[test]
    fn pausa_larga() {
        let mut d = m();
        d.evento(0, true, "workspace", "3");
        d.nodos_portal(100, &n(&[1]));
        d.evento(5000, false, "workspace", "3");
        assert_eq!(est(&d.tick(6500)), vec![Pausada]);
        assert_eq!(est(&d.evento(9000, true, "workspace", "3")), vec![Transmitiendo]);
    }

    #[test]
    fn nodo_sin_evento_no_confirma() {
        let mut d = m();
        assert_eq!(est(&d.nodos_portal(0, &n(&[5]))), vec![PortalSinActividad]);
        assert_eq!(est(&d.nodos_portal(1000, &n(&[]))), vec![SinTransmision]);
    }

    #[test]
    fn dos_sesiones_y_cambio_de_tipo() {
        let mut d = m();
        d.evento(0, true, "window", "a");
        d.nodos_portal(100, &n(&[1]));
        assert!(d.evento(3000, true, "monitor", "m").is_empty(), "candidata: aún no cambia el tipo");
        let c = d.tick(5000);
        assert_eq!(c.last().unwrap().tipos, vec!["monitor".to_string(), "window".to_string()]);
        let c = d.evento(6000, false, "window", "a");
        assert_eq!(c.last().unwrap().tipos, vec!["monitor".to_string()]);
    }

    #[test]
    fn conjunto_vacio_no_confirma() {
        let mut d = m();
        d.evento(0, true, "monitor", "k");
        assert!(d.nodos_portal(100, &n(&[])).is_empty());
        assert_eq!(d.estado, Pendiente);
    }

    #[test]
    fn grim_durante_ventana_no_cambia_tipo() {
        let mut d = m();
        d.evento(0, true, "window", "w");
        d.nodos_portal(100, &n(&[115]));
        assert!(d.evento(20_000, true, "monitor", "k").is_empty());
        let c = d.evento(20_019, false, "monitor", "k");
        assert_eq!(c.len(), 1);
        assert_eq!(c[0].tipos, vec!["window".to_string()]);
        assert_eq!(c[0].nota.as_ref().unwrap().clase, "captura_superpuesta");
    }

    #[test]
    fn grim_durante_monitor_no_produce_pausa() {
        let mut d = m();
        d.evento(0, true, "monitor", "k");
        d.nodos_portal(100, &n(&[99]));
        assert!(d.evento(10_000, true, "monitor", "k").is_empty());
        assert!(d.evento(10_200, false, "monitor", "k").is_empty());
        assert_eq!(d.proxima_revision(), None);
        assert_eq!(d.estado, Transmitiendo);
    }

    #[test]
    fn cambio_de_fuente_con_nodo_nuevo_antes() {
        let mut d = m();
        d.evento(0, true, "window", "w");
        d.nodos_portal(100, &n(&[115]));
        d.nodos_portal(30_000, &n(&[115, 77]));
        let c = d.evento(30_100, true, "monitor", "k");
        assert_eq!(c.last().unwrap().tipos, vec!["monitor".to_string(), "window".to_string()]);
    }

    // --- R-D15b ---
    #[test]
    fn a49_nodo_primero_confirma_con_el_evento() {
        for antes in [37, 70, 1200, 1500] {
            let mut d = m();
            assert_eq!(est(&d.nodos_portal(0, &n(&[7]))), vec![PortalSinActividad]);
            let c = d.evento(antes, true, "window", "w");
            assert_eq!(est(&c), vec![Transmitiendo], "una sola observación, ya confirmada");
            assert_eq!(d.fase(), Some(Fase::Confirmada));
            assert_eq!(d.asociacion(), Some(Asociacion::Temporal));
        }
    }

    #[test]
    fn a52a_dos_nodos_esperando_incierta() {
        let mut d = m();
        d.nodos_portal(0, &n(&[1, 2]));
        d.evento(500, true, "window", "w");
        assert_eq!(d.asociacion(), Some(Asociacion::Incierta));
        d.nodos_portal(800, &n(&[1]));
        assert_eq!(d.asociacion(), Some(Asociacion::Incierta), "no vuelve a temporal");
    }

    #[test]
    fn a52d_pareja_rota_por_grim() {
        let mut d = m();
        d.nodos_portal(0, &n(&[7]));
        d.evento(1000, true, "monitor", "g");
        assert_eq!(d.asociacion(), Some(Asociacion::Temporal));
        d.evento(1200, false, "monitor", "g");
        let c = d.tick(2700);
        assert_eq!(est(&c), vec![PortalSinActividad]);
        assert_eq!(c[0].nota.as_ref().unwrap().clase, "captura_superpuesta");
        assert_eq!(d.asociacion(), None);
        let c = d.evento(4000, true, "window", "w");
        assert_eq!(est(&c), vec![Transmitiendo]);
        assert_eq!(d.asociacion(), Some(Asociacion::Temporal));
    }

    #[test]
    fn a52g1_evento_real_con_grim_activo_dentro_de_la_gracia() {
        let mut d = m();
        d.nodos_portal(0, &n(&[7]));
        d.evento(1000, true, "monitor", "g");
        d.evento(1800, true, "window", "w");
        assert_eq!(d.asociacion(), Some(Asociacion::Incierta));
    }

    #[test]
    fn a52g2_evento_real_dentro_de_la_histeresis_es_una_pausa() {
        let mut d = m();
        d.nodos_portal(0, &n(&[7]));
        d.evento(1000, true, "monitor", "g");
        d.evento(1200, false, "monitor", "g");
        d.evento(1800, true, "window", "w");
        assert_eq!(d.asociacion(), Some(Asociacion::Temporal), "límite documentado");
        assert_eq!(d.estado, Transmitiendo);
    }

    #[test]
    fn a52g3_evento_real_pasada_la_gracia() {
        let mut d = m();
        d.nodos_portal(0, &n(&[7]));
        d.evento(1000, true, "monitor", "g");
        d.evento(1200, false, "monitor", "g");
        d.tick(2700);
        let c = d.evento(3500, true, "window", "w");
        assert_eq!(est(&c), vec![Transmitiendo]);
        assert_eq!(d.asociacion(), Some(Asociacion::Temporal));
    }

    #[test]
    fn a52f_pausa_breve_conserva_la_asociacion() {
        let mut d = m();
        d.evento(0, true, "window", "w");
        d.nodos_portal(100, &n(&[7]));
        d.evento(5000, false, "window", "w");
        d.evento(5300, true, "window", "w");
        assert_eq!(d.asociacion(), Some(Asociacion::Temporal));
    }
}
