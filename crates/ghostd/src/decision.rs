//! Decisión de visibilidad (D15, ADR-0003; arquitectura 2.2).
//!
//! Máquina de estados con el tiempo como entrada explícita:
//! `decidir(estado, entrada, t, ultima_reanudacion) → (estado', órdenes, próximo vencimiento)`.
//! No lee el reloj, no duerme y no hace E/S: las órdenes las ejecuta el UI Controller y el
//! Core la vuelve a llamar en el vencimiento que devuelve. Con el mismo estado y las mismas
//! entradas da las mismas salidas.

use crate::maquina::{Estado as Obs, Fase};
use crate::observer::{Confianza, Observacion};
use crate::policy::{Nivel, Valoracion};
use serde::Serialize;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Momento {
    AlConfirmar,
    AlPrimerIndicio,
}

/// Ajustes de D15. Todo desactivado por defecto salvo el momento "al confirmar" (D15f).
#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct Ajustes {
    pub activado: bool,
    pub momento: Momento,
    pub ante_la_duda: bool,
    pub cualquier_transmision: bool,
    pub sin_portal: bool,
    pub restaurar_al_terminar: bool,
}

impl Default for Ajustes {
    fn default() -> Self {
        Ajustes { activado: false, momento: Momento::AlConfirmar, ante_la_duda: false, cualquier_transmision: false, sin_portal: false, restaurar_al_terminar: false }
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Vis {
    Visible,
    Oculta,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Real {
    Visible,
    Oculta,
    Parcial,
    Desconocida,
}

impl Real {
    pub fn de_texto(s: &str) -> Real {
        match s {
            "visible" => Real::Visible,
            "oculta" => Real::Oculta,
            "parcial" => Real::Parcial,
            _ => Real::Desconocida,
        }
    }
    fn es(self, v: Vis) -> bool {
        matches!((self, v), (Real::Visible, Vis::Visible) | (Real::Oculta, Vis::Oculta))
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Origen {
    Inicial,
    Manual,
    AutoProvisional,
    AutoConfirmada,
    Restaurada,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Manual {
    Mostrar,
    Ocultar,
    Reactivar,
}

/// Instante de la última reanudación detectada, o `Desconocida` si el Core no puede
/// descartar una suspensión (arquitectura 2.5).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Reanudacion {
    Conocida(i64),
    Desconocida,
}

pub enum Entrada<'a> {
    Observacion(&'a Observacion, &'a Valoracion),
    Vencimiento,
    Completada { ultimo_id_aplicado: u64, real: Real },
    Fallida { id: u64, real: Real },
    Manual(Manual),
    UiPerdida,
}

#[derive(Clone, Debug, PartialEq, Eq, Serialize)]
pub struct Orden {
    pub id: u64,
    pub visibilidad: Vis,
}

#[derive(Debug, Default)]
pub struct Salida {
    pub ordenes: Vec<Orden>,
    pub eventos: Vec<String>,
    /// Ocultar falló dos veces: el Core termina `ghost-ui` y la relanza (2.3).
    pub recuperar_ui: bool,
    pub rechazo: Option<&'static str>,
    pub proximo_vencimiento: Option<i64>,
}

#[derive(Clone, Debug, Serialize)]
pub struct OrdenPendiente {
    pub id: u64,
    pub visibilidad: Vis,
    pub t_emision: i64,
    pub reintento: bool,
}

/// Actividad de captura (D15d): de la primera sesión estando todo en reposo al reposo.
#[derive(Clone, Debug, Serialize)]
pub struct Actividad {
    pub inicio: i64,
    /// Instantánea de los ajustes al empezar (D15f).
    pub ajustes: Ajustes,
    pub anulacion: bool,
    /// Hubo un hueco de observación durante la actividad.
    pub hueco: bool,
    /// Ocultación automática provisional y las sesiones que la motivaron.
    pub provisional: Option<Provisional>,
    pub vence_e1: Option<i64>,
    /// Ya hubo una restauración automática (E1 o E2): como mucho una por actividad.
    pub restaurada: bool,
}

#[derive(Clone, Debug, Serialize)]
pub struct Provisional {
    /// `t_evento1` más antiguo de las sesiones que la motivaron (continuidad desde aquí).
    pub desde: i64,
    /// `t_evento1` más reciente, para el vencimiento de E1.
    pub ultimo: i64,
    pub ids: Vec<String>,
    pub tipos: Vec<String>,
}

#[derive(Debug, Serialize)]
pub struct Decision {
    /// Configuración vigente. Una actividad usa su instantánea.
    pub ajustes: Ajustes,
    pub actividad: Option<Actividad>,
    pub deseada: Vis,
    pub origen: Origen,
    pub motivo: Option<&'static str>,
    pub ultimo_id: u64,
    pub pendiente: Option<OrdenPendiente>,
    pub confirmada: Real,
    pub ultimo_id_confirmado: u64,
    pub fallo_visibilidad: bool,
    pub plazo_confirmacion_ms: i64,
    #[serde(skip)]
    ultima: Option<(Observacion, Valoracion)>,
    /// Última observación reconciliada sin sesiones ni nodo del portal.
    ultima_reconciliacion: Option<i64>,
}

const PLAZO_CONFIRMACION_MS: i64 = 1000;

impl Decision {
    pub fn new(ajustes: Ajustes) -> Self {
        Decision {
            ajustes,
            actividad: None,
            deseada: Vis::Visible,
            origen: Origen::Inicial,
            motivo: None,
            ultimo_id: 0,
            pendiente: None,
            confirmada: Real::Desconocida,
            ultimo_id_confirmado: 0,
            fallo_visibilidad: false,
            plazo_confirmacion_ms: PLAZO_CONFIRMACION_MS,
            ultima: None,
            ultima_reconciliacion: None,
        }
    }

    /// "Reactivar el auto-ocultado" solo existe con una anulación en vigor y un hueco.
    pub fn reactivar_disponible(&self) -> bool {
        self.actividad.as_ref().is_some_and(|a| a.anulacion && a.hueco)
    }

    pub fn decidir(&mut self, e: Entrada, t: i64, rean: Reanudacion) -> Salida {
        let mut s = Salida::default();
        match e {
            Entrada::Observacion(o, v) => self.observar(o, v, t, rean, &mut s),
            Entrada::Vencimiento => self.vencer(t, rean, &mut s),
            Entrada::Completada { ultimo_id_aplicado, real } => {
                // Una respuesta más antigua que la última conocida no cambia nada.
                if ultimo_id_aplicado >= self.ultimo_id_confirmado {
                    self.ultimo_id_confirmado = ultimo_id_aplicado;
                    self.confirmada = real;
                    if self.pendiente.as_ref().is_some_and(|p| p.id <= ultimo_id_aplicado) {
                        self.pendiente = None;
                    }
                    if real.es(self.deseada) {
                        self.fallo_visibilidad = false;
                    }
                }
            }
            Entrada::Fallida { id, real } => {
                if self.pendiente.as_ref().is_some_and(|p| p.id == id) {
                    self.confirmada = real;
                    self.orden_fallida(t, &mut s);
                }
            }
            Entrada::Manual(m) => self.manual(m, t, &mut s),
            Entrada::UiPerdida => self.confirmada = Real::Desconocida,
        }
        self.emitir(t, &mut s);
        s.proximo_vencimiento = self.proximo();
        s
    }

    pub fn proximo(&self) -> Option<i64> {
        let e1 = self.actividad.as_ref().and_then(|a| a.vence_e1);
        let orden = self.pendiente.as_ref().map(|p| p.t_emision + self.plazo_confirmacion_ms);
        [e1, orden].into_iter().flatten().min()
    }

    fn fijar(&mut self, v: Vis, origen: Origen, motivo: &'static str, s: &mut Salida) {
        if v != self.deseada || origen != self.origen {
            s.eventos.push(format!("{} ({motivo})", if v == Vis::Oculta { "ocultar" } else { "mostrar" }));
        }
        if v != self.deseada {
            self.fallo_visibilidad = false; // una decisión nueva vuelve a emitir órdenes
        }
        self.deseada = v;
        self.origen = origen;
        self.motivo = Some(motivo);
    }

    /// Se emite si la visibilidad deseada difiere de la confirmada o de la orden pendiente, y
    /// no hay ya una orden pendiente con la misma acción. Con una orden contraria pendiente se
    /// emite en el acto, con un `id` mayor, aunque la última confirmación coincida con lo
    /// deseado: la orden pendiente aún puede aplicarse (A23(f)).
    fn emitir(&mut self, t: i64, s: &mut Salida) {
        if self.fallo_visibilidad {
            return;
        }
        match &self.pendiente {
            Some(p) if p.visibilidad == self.deseada => return,
            Some(_) => {}
            None if self.confirmada.es(self.deseada) => return,
            None => {}
        }
        self.nueva_orden(t, false, s);
    }

    fn nueva_orden(&mut self, t: i64, reintento: bool, s: &mut Salida) {
        self.ultimo_id += 1;
        self.pendiente = Some(OrdenPendiente { id: self.ultimo_id, visibilidad: self.deseada, t_emision: t, reintento });
        s.ordenes.push(Orden { id: self.ultimo_id, visibilidad: self.deseada });
    }

    /// Respuesta ausente o fallida: un reintento con `id` nuevo; si vuelve a fallar,
    /// `fallo_visibilidad`. Con ocultar, el Core relanza `ghost-ui` oculta.
    fn orden_fallida(&mut self, t: i64, s: &mut Salida) {
        let Some(p) = self.pendiente.take() else { return };
        if !p.reintento {
            self.nueva_orden(t, true, s);
            return;
        }
        self.fallo_visibilidad = true;
        self.confirmada = Real::Desconocida;
        s.eventos.push(format!("fallo de visibilidad (orden {})", p.id));
        if self.deseada == Vis::Oculta {
            s.recuperar_ui = true;
        }
    }

    fn manual(&mut self, m: Manual, t: i64, s: &mut Salida) {
        match m {
            Manual::Mostrar => {
                self.fijar(Vis::Visible, Origen::Manual, "manual", s);
                if let Some(a) = &mut self.actividad {
                    a.anulacion = true; // dura lo que dure la actividad (D15d)
                    a.provisional = None;
                    a.vence_e1 = None;
                }
                self.fallo_visibilidad = false;
            }
            Manual::Ocultar => {
                self.fijar(Vis::Oculta, Origen::Manual, "manual", s);
                if let Some(a) = &mut self.actividad {
                    a.anulacion = false; // la ocultación manual reemplaza la anulación
                    a.provisional = None;
                    a.vence_e1 = None;
                }
                self.fallo_visibilidad = false;
            }
            Manual::Reactivar => {
                if !self.reactivar_disponible() {
                    s.rechazo = Some("reactivar solo existe con una anulación en vigor y un hueco de observación");
                    return;
                }
                self.actividad.as_mut().unwrap().anulacion = false;
                s.eventos.push("auto-ocultado reactivado".into());
                // Solo vuelve a ocultar una sesión observada que cumpla D15a.
                if let Some((o, v)) = self.ultima.clone() {
                    if !o.sesiones.is_empty() && o.confianza == Confianza::Completa {
                        self.aplicar_politica(&o, &v, t, s);
                    }
                }
            }
        }
    }

    fn observar(&mut self, o: &Observacion, v: &Valoracion, t: i64, rean: Reanudacion, s: &mut Salida) {
        self.ultima = Some((o.clone(), v.clone()));
        let reposo_completo = o.estado == Obs::SinTransmision && o.confianza == Confianza::Completa && o.sesiones.is_empty();
        if reposo_completo {
            self.ultima_reconciliacion = Some(o.t_mono_ms);
        }
        if self.actividad.is_none() && !o.sesiones.is_empty() {
            let inicio = o.sesiones.iter().map(|x| x.t_evento1_mono_ms).min().unwrap_or(o.t_mono_ms);
            self.actividad = Some(Actividad {
                inicio,
                ajustes: self.ajustes.clone(),
                anulacion: false,
                hueco: false,
                provisional: None,
                vence_e1: None,
                restaurada: false,
            });
        }
        let Some(a) = &mut self.actividad else { return };
        let continua = |desde: i64| o.observacion_continua_desde.is_some_and(|c| c <= desde);
        if !continua(a.inicio) {
            a.hueco = true;
        }

        if a.provisional.is_some() && self.origen == Origen::AutoProvisional {
            // Mientras haya una ocultación provisional, la decide E1 o E2, no el fin de la
            // actividad.
            self.aplicar_politica(o, v, t, s);
            self.revisar_provisional(o, v, t, rean, s);
            return;
        }
        if reposo_completo {
            if continua(a.inicio) {
                // Fin de la actividad, y con ella de la anulación.
                let restaurar = a.ajustes.restaurar_al_terminar && self.deseada == Vis::Oculta && self.origen == Origen::AutoConfirmada;
                self.actividad = None;
                if restaurar {
                    self.fijar(Vis::Visible, Origen::Restaurada, "restaurada_al_terminar", s);
                }
                return;
            }
            if !a.anulacion {
                // Sin anulación, el hueco no cambia nada: la actividad termina, pero sin
                // continuidad no se restaura nada (D4).
                self.actividad = None;
                return;
            }
            // Con anulación y hueco, la actividad sigue hasta Reactivar o el atajo (D15d).
            return;
        }
        self.aplicar_politica(o, v, t, s);
    }

    /// D15a y D15b: ¿hay que ocultar ahora?
    fn aplicar_politica(&mut self, o: &Observacion, v: &Valoracion, _t: i64, s: &mut Salida) {
        let Some(a) = &mut self.actividad else { return };
        let aj = a.ajustes.clone();
        if !aj.activado || a.anulacion || (self.origen == Origen::Manual && self.deseada == Vis::Oculta) {
            return;
        }
        let cumple = cumple_d15a(o, v, &aj);
        let confirmada = (o.fase == Some(Fase::Confirmada) && o.tipos_provisionales.is_empty()) || (aj.ante_la_duda && duda(o));
        if self.deseada == Vis::Visible {
            if cumple.is_some() && confirmada {
                self.fijar(Vis::Oculta, Origen::AutoConfirmada, cumple.unwrap(), s);
                if let Some(a) = &mut self.actividad {
                    a.provisional = None;
                    a.vence_e1 = None;
                }
                return;
            }
            // Al primer indicio: evento 1 de monitor o región (o de cualquier tipo, con
            // "cualquier transmisión"), aún provisional. Tras una restauración solo se oculta
            // como confirmada.
            if aj.momento == Momento::AlPrimerIndicio && !a.restaurada && a.provisional.is_none() {
                let motivo: Vec<&crate::observer::Sesion> = o
                    .sesiones
                    .iter()
                    .filter(|x| o.tipos_provisionales.contains(&x.tipo) && (aj.cualquier_transmision || x.tipo == "monitor" || x.tipo == "region"))
                    .collect();
                if !motivo.is_empty() {
                    a.provisional = Some(Provisional {
                        desde: motivo.iter().map(|x| x.t_evento1_mono_ms).min().unwrap(),
                        ultimo: motivo.iter().map(|x| x.t_evento1_mono_ms).max().unwrap(),
                        ids: motivo.iter().map(|x| x.id.clone()).collect(),
                        tipos: motivo.iter().map(|x| x.tipo.clone()).collect(),
                    });
                    a.vence_e1 = None;
                    self.fijar(Vis::Oculta, Origen::AutoProvisional, "auto_provisional", s);
                }
            }
        }
    }

    /// Sigue las sesiones que motivaron la ocultación provisional: si terminan, E1; si se
    /// confirman, D15a decide entre confirmarla y E2.
    fn revisar_provisional(&mut self, o: &Observacion, v: &Valoracion, t: i64, rean: Reanudacion, s: &mut Salida) {
        let Some(a) = &mut self.actividad else { return };
        let Some(p) = a.provisional.clone() else { return };
        let vivas: Vec<&crate::observer::Sesion> = o.sesiones.iter().filter(|x| p.ids.contains(&x.id)).collect();
        if vivas.is_empty() {
            // E1: terminó la sesión que causó la ocultación. El vencimiento cuenta desde el
            // instante original, no desde ahora.
            if a.vence_e1.is_none() {
                a.vence_e1 = Some(p.ultimo + o.parametros.gracia_ms);
            }
            if t >= a.vence_e1.unwrap() {
                self.vencer(t, rean, s);
            }
            return;
        }
        a.vence_e1 = None;
        let sigue_provisional = vivas.iter().any(|x| o.tipos_provisionales.contains(&x.tipo));
        if o.fase != Some(Fase::Confirmada) || sigue_provisional {
            return;
        }
        let aj = a.ajustes.clone();
        if let Some(m) = cumple_d15a(o, v, &aj) {
            // Se confirma: desde aquí ni E1 ni E2.
            a.provisional = None;
            self.fijar(Vis::Oculta, Origen::AutoConfirmada, m, s);
            return;
        }
        // E2: la confirmación no cumple D15a. Solo con una confirmación clara.
        let clara = o.confianza == Confianza::Completa && v.nivel != Nivel::Indeterminado && o.observacion_continua_desde.is_some_and(|c| c <= p.desde);
        let restaurada = a.restaurada;
        let puede = clara && !restaurada && self.reanudacion_ok(p.desde, rean);
        let a = self.actividad.as_mut().unwrap();
        a.provisional = None;
        if puede {
            a.restaurada = true;
            let motivo = if o.estado == Obs::CapturaSinPortal { "restaurada_e2_sin_portal" } else { "restaurada_e2" };
            self.fijar(Vis::Visible, Origen::Restaurada, motivo, s);
        } else {
            // No saber no autoriza a mostrar a Ghost: la ocultación sigue según D4.
            self.fijar(Vis::Oculta, Origen::AutoConfirmada, "oculto_sin_confirmar", s);
        }
    }

    fn vencer(&mut self, t: i64, rean: Reanudacion, s: &mut Salida) {
        if self.pendiente.as_ref().is_some_and(|p| t >= p.t_emision + self.plazo_confirmacion_ms) {
            self.orden_fallida(t, s);
        }
        let Some(a) = &mut self.actividad else { return };
        if a.vence_e1.is_none_or(|v| t < v) {
            return;
        }
        a.vence_e1 = None;
        let (Some(p), Origen::AutoProvisional) = (a.provisional.clone(), self.origen) else { return };
        // E1: hasta el vencimiento no apareció el nodo y las sesiones que motivaron la
        // ocultación terminaron. Exige continuidad conjunta desde `t_evento1` y descartar una
        // suspensión.
        let ok = self.ultima.as_ref().is_some_and(|(o, _)| {
            o.confianza == Confianza::Completa && !o.sesiones.iter().any(|x| p.ids.contains(&x.id)) && o.observacion_continua_desde.is_some_and(|c| c <= p.desde)
        });
        let restaurada = a.restaurada;
        let puede = ok && !restaurada && self.reanudacion_ok(p.desde, rean);
        let a = self.actividad.as_mut().unwrap();
        a.provisional = None;
        if puede {
            a.restaurada = true;
            self.fijar(Vis::Visible, Origen::Restaurada, "restaurada_e1", s);
        } else {
            self.fijar(Vis::Oculta, Origen::AutoConfirmada, "oculto_sin_confirmar", s);
        }
        // Si ya está todo en reposo y se observó sin interrupción, la actividad termina.
        let (inicio, anulacion) = { let a = self.actividad.as_ref().unwrap(); (a.inicio, a.anulacion) };
        let fin = self.ultima.as_ref().is_some_and(|(o, _)| o.estado == Obs::SinTransmision && o.confianza == Confianza::Completa && o.sesiones.is_empty());
        let continua = self.ultima.as_ref().is_some_and(|(o, _)| o.observacion_continua_desde.is_some_and(|c| c <= inicio));
        if fin && (continua || !anulacion) {
            self.actividad = None;
        }
    }

    /// E1 y E2 solo restauran si la última reanudación es conocida y anterior a `t1`, o si
    /// después llegó una observación reconciliada sin sesiones (arquitectura 2.5).
    fn reanudacion_ok(&self, t1: i64, rean: Reanudacion) -> bool {
        match rean {
            Reanudacion::Desconocida => false,
            Reanudacion::Conocida(tr) => tr < t1 || self.ultima_reconciliacion.is_some_and(|r| r > tr),
        }
    }
}

fn duda(o: &Observacion) -> bool {
    matches!(o.estado, Obs::Indeterminado | Obs::SesionSinConfirmar | Obs::PortalSinConfirmar | Obs::PortalSinActividad)
}

/// D15a con los ajustes efectivos. Devuelve el motivo si cumple.
fn cumple_d15a(o: &Observacion, v: &Valoracion, aj: &Ajustes) -> Option<&'static str> {
    match o.estado {
        Obs::Transmitiendo => {
            let receptor = v.evidencia.as_ref().is_some_and(|e| e.grado == "receptor");
            if v.efecto_visual == "omitido_con_hueco" && receptor {
                Some("auto_hueco")
            } else if aj.cualquier_transmision {
                Some("auto_cualquier_transmision")
            } else if aj.ante_la_duda && (v.efecto_visual == "desconocido" || v.nivel == Nivel::Indeterminado || o.confianza != Confianza::Completa) {
                Some("auto_ante_la_duda")
            } else {
                None
            }
        }
        // Las capturas sin portal solo se cubren con su ajuste (D15a).
        Obs::CapturaSinPortal => (aj.sin_portal && o.fase == Some(Fase::Confirmada)).then_some("auto_sin_portal"),
        _ if aj.ante_la_duda && duda(o) => Some("auto_ante_la_duda"),
        _ => None,
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::observer::{Consumidor, Entorno, Observer, Salud};
    use crate::policy::{valorar, Matriz};
    use std::collections::BTreeSet;

    const NUNCA: Reanudacion = Reanudacion::Conocida(i64::MIN);

    struct Escena {
        obs: Observer,
        dec: Decision,
        m: Matriz,
        rean: Reanudacion,
        /// Órdenes emitidas, en orden.
        ordenes: Vec<Orden>,
        recuperar: bool,
    }

    fn firefox() -> Consumidor {
        Consumidor {
            nombre: Some("Firefox".into()),
            binario: Some("firefox".into()),
            app_id_portal: Some("org.mozilla.firefox".into()),
            version_app: Some("160.0".into()),
            backend: Some("wayland".into()),
            identificacion: "identificada",
            motivo: None,
            detalle: vec![],
        }
    }

    fn brave() -> Consumidor {
        Consumidor { app_id_portal: None, identificacion: "parcial", motivo: Some("sin_app_id"), version_app: None, backend: None, ..firefox() }
    }

    impl Escena {
        /// 0.56.2 sin parche: compartir el monitor desde Firefox deja hueco (R2).
        fn new(ajustes: Ajustes) -> Escena {
            let mut obs = Observer::new([3; 32]);
            obs.entorno = Entorno { version_hyprland: Some("0.56.2-4.fc45".into()), version_xdph: Some("1.4.1".into()), parche_captura: "ausente", sesion: "real" };
            let mut e = Escena { obs, dec: Decision::new(ajustes), m: Matriz::incluida(), rean: NUNCA, ordenes: vec![], recuperar: false };
            let a = e.obs.salud_hyprland(0, Salud::Ok).into_iter().collect();
            e.pasar(0, a);
            let b = e.obs.salud_pipewire(0, Salud::Ok).into_iter().collect();
            e.pasar(0, b);
            e.ui_aplica(); // la UI confirma la orden inicial
            e
        }
        fn salida(&mut self, s: Salida) -> Salida {
            self.ordenes.extend(s.ordenes.iter().cloned());
            self.recuperar |= s.recuperar_ui;
            s
        }
        fn pasar(&mut self, t: i64, obs: Vec<Observacion>) {
            for o in obs {
                let v = valorar(&o, &self.m);
                let s = self.dec.decidir(Entrada::Observacion(&o, &v), t, self.rean);
                self.salida(s);
            }
        }
        fn ev(&mut self, t: i64, a: u8, tipo: &str) {
            let o = self.obs.evento_hyprland(t, &format!("screencastv2>>{a},{tipo},x"));
            self.pasar(t, o);
        }
        fn nodo(&mut self, t: i64, hay: bool, c: Consumidor) {
            self.nodos(t, if hay { &[9] } else { &[] }, c);
        }
        fn nodos(&mut self, t: i64, ids: &[u32], c: Consumidor) {
            let ids: BTreeSet<u32> = ids.iter().copied().collect();
            let cons = if ids.is_empty() { vec![] } else { vec![c] };
            let o = self.obs.nodos_portal(t, &ids, cons);
            self.pasar(t, o);
        }
        fn tick(&mut self, t: i64) {
            let o = self.obs.tick(t);
            self.pasar(t, o);
            let s = self.dec.decidir(Entrada::Vencimiento, t, self.rean);
            self.salida(s);
        }
        fn pw(&mut self, t: i64, salud: Salud) {
            let o = self.obs.salud_pipewire(t, salud).into_iter().collect();
            self.pasar(t, o);
        }
        fn manual(&mut self, t: i64, m: Manual) -> Salida {
            let s = self.dec.decidir(Entrada::Manual(m), t, self.rean);
            self.salida(s)
        }
        /// La UI aplica la última orden y responde.
        fn ui_aplica(&mut self) {
            if let Some(o) = self.ordenes.last().cloned() {
                let real = if o.visibilidad == Vis::Visible { Real::Visible } else { Real::Oculta };
                let s = self.dec.decidir(Entrada::Completada { ultimo_id_aplicado: o.id, real }, 0, self.rean);
                self.salida(s);
            }
        }
        /// Compartir el monitor desde `c`: evento, nodo (la sesión se confirma).
        fn compartir_monitor(&mut self, t: i64, c: Consumidor) {
            self.ev(t, 1, "monitor");
            self.nodo(t + 50, true, c);
            self.ui_aplica();
        }
        fn dejar_de_compartir(&mut self, t: i64) {
            self.ev(t, 0, "monitor");
            self.nodo(t + 10, false, firefox());
            self.tick(t + 3000); // histéresis y reposo
            self.ui_aplica();
        }
        fn deseada(&self) -> (Vis, Origen) {
            (self.dec.deseada, self.dec.origen)
        }
    }

    fn activado() -> Ajustes {
        Ajustes { activado: true, ..Ajustes::default() }
    }

    #[test]
    fn por_defecto_no_oculta() {
        let mut e = Escena::new(Ajustes::default());
        e.compartir_monitor(100, firefox());
        assert_eq!(e.deseada().0, Vis::Visible);
    }

    #[test]
    fn al_confirmar_oculta_con_hueco_y_no_antes() {
        let mut e = Escena::new(activado());
        e.ev(100, 1, "monitor");
        assert_eq!(e.deseada().0, Vis::Visible, "pendiente: Ghost sigue visible");
        e.nodo(150, true, firefox());
        assert_eq!(e.deseada(), (Vis::Oculta, Origen::AutoConfirmada));
        assert_eq!(e.dec.motivo, Some("auto_hueco"));
    }

    #[test]
    fn sin_fila_no_oculta_salvo_cualquier_transmision() {
        let mut e = Escena::new(activado());
        e.compartir_monitor(100, brave());
        assert_eq!(e.deseada().0, Vis::Visible);
        let mut e = Escena::new(Ajustes { cualquier_transmision: true, ..activado() });
        e.compartir_monitor(100, brave());
        assert_eq!(e.deseada().0, Vis::Oculta);
    }

    #[test]
    fn mostrar_crea_una_anulacion_para_toda_la_actividad() {
        let mut e = Escena::new(activado());
        e.compartir_monitor(100, firefox());
        assert_eq!(e.deseada().0, Vis::Oculta);
        e.manual(300, Manual::Mostrar);
        assert!(e.dec.actividad.as_ref().unwrap().anulacion);
        // Se añade una ventana, termina el monitor y vuelve a empezar: no se oculta.
        e.ev(400, 1, "window");
        e.nodos(450, &[9, 10], firefox());
        e.ev(1000, 0, "monitor");
        e.nodos(1010, &[10], firefox());
        e.tick(4000);
        e.ev(5000, 1, "monitor");
        e.nodos(5050, &[10, 11], firefox());
        e.tick(8000);
        assert_eq!(e.deseada(), (Vis::Visible, Origen::Manual));
        // Fin limpio de la actividad: la siguiente vuelve a ocultar.
        e.ev(9000, 0, "monitor");
        e.ev(9001, 0, "window");
        e.nodos(9010, &[], firefox());
        e.tick(12_000);
        assert!(e.dec.actividad.is_none());
        e.compartir_monitor(13_000, firefox());
        assert_eq!(e.deseada(), (Vis::Oculta, Origen::AutoConfirmada));
    }

    #[test]
    fn hueco_con_anulacion_y_reactivar() {
        let mut e = Escena::new(activado());
        e.compartir_monitor(100, firefox());
        e.manual(200, Manual::Mostrar);
        assert!(!e.dec.reactivar_disponible());
        assert!(e.manual(210, Manual::Reactivar).rechazo.is_some(), "sin hueco no existe");
        e.pw(300, Salud::Desconectado);
        e.pw(400, Salud::Ok);
        e.dejar_de_compartir(500);
        // La actividad no puede terminar: hubo hueco. La anulación sigue.
        assert!(e.dec.reactivar_disponible());
        assert_eq!(e.deseada().0, Vis::Visible);
        let s = e.manual(4000, Manual::Reactivar);
        assert!(s.rechazo.is_none());
        assert!(s.ordenes.is_empty(), "reactivar no oculta por sí mismo");
        assert!(!e.dec.actividad.as_ref().unwrap().anulacion);
        // Una sesión observada que cumple D15a vuelve a ocultar.
        e.compartir_monitor(5000, firefox());
        assert_eq!(e.deseada().0, Vis::Oculta);
    }

    #[test]
    fn ordenes_idempotentes_y_respuestas_antiguas() {
        let mut e = Escena::new(activado());
        let antes = e.ordenes.len();
        e.ev(100, 1, "monitor");
        e.nodo(150, true, firefox());
        e.nodo(160, true, firefox()); // misma observación otra vez
        assert_eq!(e.ordenes.len(), antes + 1);
        let id = e.ordenes.last().unwrap().id;
        e.ui_aplica();
        assert_eq!(e.dec.confirmada, Real::Oculta);
        // Respuesta antigua y tardía: no cambia nada.
        e.dec.decidir(Entrada::Completada { ultimo_id_aplicado: id - 1, real: Real::Visible }, 200, NUNCA);
        assert_eq!(e.dec.confirmada, Real::Oculta);
    }

    #[test]
    fn reintento_y_fallo_de_ocultar_relanza_la_ui() {
        let mut e = Escena::new(activado());
        e.ev(100, 1, "monitor");
        e.nodo(150, true, firefox());
        let primera = e.ordenes.last().unwrap().id;
        e.tick(1200);
        let reintento = e.ordenes.last().unwrap().id;
        assert!(reintento > primera, "el reintento lleva un id nuevo");
        assert!(!e.recuperar);
        e.tick(2300);
        assert!(e.recuperar, "ocultar falló dos veces");
        assert!(e.dec.fallo_visibilidad);
        assert_eq!(e.dec.confirmada, Real::Desconocida);
        // La UI relanzada aplica la orden vigente y responde: se resuelve.
        e.dec.decidir(Entrada::Completada { ultimo_id_aplicado: reintento, real: Real::Oculta }, 2500, NUNCA);
        assert!(!e.dec.fallo_visibilidad);
    }

    #[test]
    fn fallo_de_mostrar_no_fuerza_nada() {
        let mut e = Escena::new(activado());
        e.manual(100, Manual::Ocultar);
        e.ui_aplica();
        e.manual(200, Manual::Mostrar);
        e.tick(1300);
        e.tick(2400);
        assert!(e.dec.fallo_visibilidad && !e.recuperar);
        // La próxima acción manual vuelve a emitir.
        let s = e.manual(3000, Manual::Mostrar);
        assert_eq!(s.ordenes.len(), 1);
    }

    /// A23(f): Mostrar con Ocultar pendiente (y al revés) emite en el acto con un id mayor; la
    /// respuesta tardía a la orden sustituida no cambia nada.
    #[test]
    fn ordenes_cruzadas() {
        let mut e = Escena::new(activado());
        assert_eq!(e.dec.confirmada, Real::Visible);
        let oc = e.manual(100, Manual::Ocultar).ordenes;
        assert_eq!(oc.len(), 1);
        let mo = e.manual(150, Manual::Mostrar).ordenes;
        assert_eq!(mo.len(), 1, "Mostrar no espera a que se aplique Ocultar");
        assert!(mo[0].id > oc[0].id);
        assert_eq!(mo[0].visibilidad, Vis::Visible);
        // La UI aplicó Ocultar antes de recibir Mostrar: respuesta de la orden sustituida.
        e.dec.decidir(Entrada::Completada { ultimo_id_aplicado: oc[0].id, real: Real::Oculta }, 200, NUNCA);
        assert_eq!(e.dec.pendiente.as_ref().map(|p| p.id), Some(mo[0].id), "Mostrar sigue pendiente");
        let s = e.dec.decidir(Entrada::Vencimiento, 300, NUNCA);
        assert!(s.ordenes.is_empty(), "no se reenvía mientras Mostrar está en plazo");
        e.dec.decidir(Entrada::Completada { ultimo_id_aplicado: mo[0].id, real: Real::Visible }, 400, NUNCA);
        assert_eq!((e.dec.confirmada, e.dec.pendiente.is_none()), (Real::Visible, true));
        // Al revés: Ocultar con Mostrar pendiente.
        let mut e = Escena::new(activado());
        e.manual(100, Manual::Ocultar);
        e.ui_aplica();
        let mo = e.manual(200, Manual::Mostrar).ordenes;
        let oc = e.manual(250, Manual::Ocultar).ordenes;
        assert_eq!(oc.len(), 1, "Ocultar no espera a que se aplique Mostrar");
        assert!(oc[0].id > mo[0].id);
        e.dec.decidir(Entrada::Completada { ultimo_id_aplicado: mo[0].id, real: Real::Visible }, 300, NUNCA);
        e.dec.decidir(Entrada::Completada { ultimo_id_aplicado: oc[0].id, real: Real::Oculta }, 350, NUNCA);
        // Una respuesta aún más antigua que llega al final se ignora.
        e.dec.decidir(Entrada::Completada { ultimo_id_aplicado: mo[0].id, real: Real::Visible }, 400, NUNCA);
        assert_eq!(e.dec.confirmada, Real::Oculta);
    }

    fn primer_indicio() -> Ajustes {
        Ajustes { momento: Momento::AlPrimerIndicio, ..activado() }
    }

    #[test]
    fn e1_restaura_tras_una_captura_breve() {
        let mut e = Escena::new(primer_indicio());
        e.ev(100, 1, "monitor"); // grim
        assert_eq!(e.deseada(), (Vis::Oculta, Origen::AutoProvisional));
        e.ev(180, 0, "monitor");
        assert_eq!(e.deseada().0, Vis::Oculta, "espera hasta t_evento1 + gracia");
        assert_eq!(e.dec.actividad.as_ref().unwrap().vence_e1, Some(2100));
        e.tick(2100);
        assert_eq!(e.deseada(), (Vis::Visible, Origen::Restaurada));
        assert_eq!(e.dec.motivo, Some("restaurada_e1"));
    }

    #[test]
    fn e1_no_restaura_sin_poder_descartar_una_suspension() {
        let mut e = Escena::new(primer_indicio());
        e.rean = Reanudacion::Desconocida;
        e.ev(100, 1, "monitor");
        e.ev(180, 0, "monitor");
        e.tick(2100);
        assert_eq!(e.deseada(), (Vis::Oculta, Origen::AutoConfirmada));
    }

    #[test]
    fn e1_no_restaura_con_un_hueco_de_pipewire() {
        let mut e = Escena::new(primer_indicio());
        e.ev(100, 1, "monitor");
        e.pw(120, Salud::Desconectado);
        e.pw(150, Salud::Ok);
        e.ev(180, 0, "monitor");
        e.tick(2100);
        assert_eq!(e.deseada().0, Vis::Oculta);
    }

    #[test]
    fn e1_tras_una_reanudacion_exige_reconciliar() {
        let mut e = Escena::new(primer_indicio());
        e.ev(100, 1, "monitor");
        e.rean = Reanudacion::Conocida(150); // reanudación después del evento 1
        e.ev(180, 0, "monitor"); // observación reconciliada, posterior a la reanudación
        e.tick(2100);
        assert_eq!(e.deseada().0, Vis::Visible);
    }

    #[test]
    fn e2_restaura_si_la_confirmacion_no_cumple_d15a() {
        let mut e = Escena::new(primer_indicio());
        e.ev(100, 1, "monitor");
        assert_eq!(e.deseada().1, Origen::AutoProvisional);
        e.nodo(150, true, brave()); // sin fila: desconocido
        assert_eq!(e.deseada(), (Vis::Visible, Origen::Restaurada));
        assert_eq!(e.dec.motivo, Some("restaurada_e2"));
    }

    #[test]
    fn e2_no_restaura_con_cualquier_transmision() {
        let mut e = Escena::new(Ajustes { cualquier_transmision: true, ..primer_indicio() });
        e.ev(100, 1, "monitor");
        e.nodo(150, true, brave());
        assert_eq!(e.deseada(), (Vis::Oculta, Origen::AutoConfirmada));
    }

    #[test]
    fn grabacion_sin_portal_e2_y_su_ajuste() {
        let mut e = Escena::new(primer_indicio());
        e.ev(100, 1, "monitor");
        e.tick(2100); // vence la gracia con la sesión activa: captura sin portal confirmada
        assert_eq!(e.dec.motivo, Some("restaurada_e2_sin_portal"));
        let mut e = Escena::new(Ajustes { sin_portal: true, ..primer_indicio() });
        e.ev(100, 1, "monitor");
        e.tick(2100);
        assert_eq!((e.deseada().1, e.dec.motivo), (Origen::AutoConfirmada, Some("auto_sin_portal")));
    }

    #[test]
    fn como_mucho_una_restauracion_por_actividad() {
        let mut e = Escena::new(primer_indicio());
        e.ev(100, 1, "monitor");
        e.nodo(150, true, brave()); // E2: sin fila, se restaura
        assert_eq!(e.deseada().1, Origen::Restaurada);
        // Más tarde la misma transmisión cumple D15a (el consumidor queda identificado):
        // se oculta una vez, como confirmada, y ya no habrá otra restauración.
        e.nodo(900, true, firefox());
        assert_eq!((e.deseada().1, e.dec.motivo), (Origen::AutoConfirmada, Some("auto_hueco")));
        assert!(e.dec.actividad.as_ref().unwrap().restaurada);
    }

    #[test]
    fn ocultar_manual_durante_la_espera_cancela_e1() {
        let mut e = Escena::new(primer_indicio());
        e.ev(100, 1, "monitor");
        e.ev(180, 0, "monitor");
        e.manual(500, Manual::Ocultar);
        e.tick(2100);
        assert_eq!(e.deseada(), (Vis::Oculta, Origen::Manual));
    }

    #[test]
    fn restaurar_al_terminar() {
        let mut e = Escena::new(activado());
        e.compartir_monitor(100, firefox());
        e.dejar_de_compartir(1000);
        assert_eq!(e.deseada().0, Vis::Oculta, "D4: sigue oculto por defecto");
        let mut e = Escena::new(Ajustes { restaurar_al_terminar: true, ..activado() });
        e.compartir_monitor(100, firefox());
        e.dejar_de_compartir(1000);
        assert_eq!((e.deseada().0, e.dec.motivo), (Vis::Visible, Some("restaurada_al_terminar")));
    }

    #[test]
    fn los_ajustes_se_fijan_al_empezar_la_actividad() {
        let mut e = Escena::new(Ajustes::default());
        e.ev(100, 1, "monitor");
        e.dec.ajustes = activado(); // cambio durante la actividad
        e.nodo(150, true, firefox());
        assert_eq!(e.deseada().0, Vis::Visible, "se aplica a la siguiente");
        e.dejar_de_compartir(1000);
        e.compartir_monitor(5000, firefox());
        assert_eq!(e.deseada().0, Vis::Oculta);
    }

    /// Un `grim` de monitor mientras se comparte una ventana: el Observer lo trata como cambio
    /// de tipo de la sesión confirmada (P0c) y la valoración con dos tipos es `desconocido`.
    #[test]
    fn grim_durante_una_transmision() {
        let ventana_y_grim = |aj: Ajustes| {
            let mut e = Escena::new(aj);
            e.ev(100, 1, "window");
            e.nodo(150, true, firefox()); // 0.56.2, ventana: omitido_sin_hueco, no oculta
            let antes = e.deseada();
            e.ev(1000, 1, "monitor");
            e.ev(1080, 0, "monitor");
            e.tick(4000);
            (antes, e.deseada())
        };
        // Por defecto, nada.
        let (a, d) = ventana_y_grim(activado());
        assert_eq!((a.0, d.0), (Vis::Visible, Vis::Visible));
        // "Ante la duda": el grim oculta a Ghost como confirmada y no vuelve sola (D4).
        let (a, d) = ventana_y_grim(Ajustes { ante_la_duda: true, ..activado() });
        assert_eq!(a.0, Vis::Visible);
        assert_eq!(d, (Vis::Oculta, Origen::AutoConfirmada));
        // "Cualquier transmisión": ya estaba oculto por la ventana; el grim no cambia nada.
        let (a, d) = ventana_y_grim(Ajustes { cualquier_transmision: true, ..activado() });
        assert_eq!((a.0, d.0), (Vis::Oculta, Vis::Oculta));
    }

    #[test]
    fn primer_indicio_solo_monitor_o_region() {
        let mut e = Escena::new(primer_indicio());
        e.ev(100, 1, "window");
        assert_eq!(e.deseada().0, Vis::Visible, "una ventana no oculta de forma provisional");
        let mut e = Escena::new(Ajustes { cualquier_transmision: true, ..primer_indicio() });
        e.ev(100, 1, "window");
        assert_eq!(e.deseada().1, Origen::AutoProvisional);
        let mut e = Escena::new(primer_indicio());
        e.ev(100, 1, "region");
        assert_eq!(e.deseada().1, Origen::AutoProvisional);
    }

    #[test]
    fn ante_la_duda_y_sus_limites() {
        // Una fuente que falla durante la actividad: oculta solo con "ante la duda".
        for (duda, esperada) in [(false, Vis::Visible), (true, Vis::Oculta)] {
            let mut e = Escena::new(Ajustes { ante_la_duda: duda, ..activado() });
            e.ev(100, 1, "window");
            e.nodo(150, true, firefox());
            e.pw(500, Salud::Desconectado);
            assert_eq!(e.deseada().0, esperada, "ante la duda = {duda}");
        }
        // Las capturas sin portal no se cubren con "ante la duda", solo con su ajuste.
        let mut e = Escena::new(Ajustes { ante_la_duda: true, ..activado() });
        e.ev(100, 1, "monitor");
        e.tick(2100);
        assert_eq!(e.deseada().0, Vis::Visible);
    }

    #[test]
    fn es_determinista() {
        let correr = || {
            let mut e = Escena::new(primer_indicio());
            e.ev(100, 1, "monitor");
            e.ev(180, 0, "monitor");
            e.tick(2100);
            e.compartir_monitor(3000, firefox());
            serde_json::to_string(&(&e.dec, &e.ordenes)).unwrap()
        };
        assert_eq!(correr(), correr());
    }
}
