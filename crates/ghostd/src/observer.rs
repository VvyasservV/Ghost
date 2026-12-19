//! Capture Observer (arquitectura 2.1): combina la máquina de estados con la salud de las
//! fuentes y publica `Observacion`.

use crate::maquina::{Asociacion, Cambio, Estado, Fase, Maquina, Nota};
use hmac::{Hmac, Mac};
use serde::Serialize;
use sha2::Sha256;
use std::collections::BTreeSet;

pub const GRACIA_MS: i64 = 2000;
pub const HISTERESIS_MS: i64 = 1500;

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Salud {
    Ok,
    Desconectado,
    Desconocido,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Confianza {
    Completa,
    Parcial,
    Nula,
}

#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct Consumidor {
    pub nombre: Option<String>,
    pub binario: Option<String>,
    pub app_id_portal: Option<String>,
    /// Inferidos con el proceso de la app (D16c). `None` = `no_disponible`; solo se rellenan
    /// si la app está `identificada`.
    pub version_app: Option<String>,
    pub backend: Option<String>,
    /// `identificada`, `parcial`, `contradictoria` o `no_identificada` (ADR-0004, D16c).
    pub identificacion: &'static str,
    /// Por qué no está identificada (`origen_incoherente`, `sin_ficha_confirmada`...).
    pub motivo: Option<&'static str>,
    /// Notas de una app identificada: `version_no_disponible`, `backend_contradictorio`...
    pub detalle: Vec<&'static str>,
}

#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct Entorno {
    pub version_hyprland: Option<String>,
    pub version_xdph: Option<String>,
    pub parche_captura: &'static str,
    pub sesion: &'static str,
}

impl Default for Entorno {
    fn default() -> Self {
        Entorno { version_hyprland: None, version_xdph: None, parche_captura: "desconocido", sesion: "desconocida" }
    }
}

#[derive(Clone, Debug, Serialize)]
pub struct Sesion {
    pub id: String,
    pub tipo: String,
    pub aperturas: u32,
    pub t_evento1_mono_ms: i64,
}

#[derive(Clone, Debug, Serialize)]
pub struct SaludFuentes {
    pub hyprland: Salud,
    pub pipewire: Salud,
}

#[derive(Clone, Debug, Serialize)]
pub struct Parametros {
    pub gracia_ms: i64,
    pub histeresis_ms: i64,
}

#[derive(Clone, Debug, Serialize)]
pub struct Observacion {
    pub version: u32,
    pub t_mono_ms: i64,
    pub t_pared: f64,
    pub estado: Estado,
    pub fase: Option<Fase>,
    pub asociacion: Option<Asociacion>,
    pub tipos: Vec<String>,
    pub tipos_provisionales: Vec<String>,
    pub sesiones: Vec<Sesion>,
    pub consumidores: Vec<Consumidor>,
    pub notas: Vec<Nota>,
    pub salud: SaludFuentes,
    pub confianza: Confianza,
    pub cobertura_actividad: &'static str,
    pub hyprland_observado_desde: Option<i64>,
    pub pipewire_observado_desde: Option<i64>,
    pub observacion_continua_desde: Option<i64>,
    pub entorno: Entorno,
    pub parametros: Parametros,
    pub causa: String,
}

/// Capturas que el Observer puede y no puede ver (`capacidades()`).
pub const OBSERVA: &[&str] = &["screencopy de Hyprland", "portal de Hyprland"];
pub const NO_OBSERVA: &[&str] = &["KMS/DRM directo", "cámara o hardware externo", "otra máquina", "apps que no usen Hyprland ni el portal"];

pub struct Observer {
    maquina: Maquina,
    clave_hmac: [u8; 32],
    hypr: Salud,
    pw: Salud,
    hypr_desde: Option<i64>,
    pw_desde: Option<i64>,
    consumidores: Vec<Consumidor>,
    pub entorno: Entorno,
    ultima: Option<Observacion>,
}

impl Observer {
    pub fn new(clave_hmac: [u8; 32]) -> Self {
        Observer {
            maquina: Maquina::new(GRACIA_MS, HISTERESIS_MS),
            clave_hmac,
            hypr: Salud::Desconocido,
            pw: Salud::Desconocido,
            hypr_desde: None,
            pw_desde: None,
            consumidores: vec![],
            entorno: Entorno::default(),
            ultima: None,
        }
    }

    /// `id` de sesión: HMAC-SHA256 de `tipo,nombre` con una clave de este arranque. El nombre
    /// (que puede ser un título) no sale de aquí.
    pub fn id_sesion(&self, tipo: &str, nombre: &str) -> String {
        let mut mac = Hmac::<Sha256>::new_from_slice(&self.clave_hmac).expect("clave HMAC");
        mac.update(tipo.as_bytes());
        mac.update(b",");
        mac.update(nombre.as_bytes());
        let r = mac.finalize().into_bytes();
        r[..8].iter().map(|b| format!("{b:02x}")).collect()
    }

    pub fn evento_hyprland(&mut self, t: i64, linea: &str) -> Vec<Observacion> {
        let Some(resto) = linea.strip_prefix("screencastv2>>") else { return vec![] };
        let mut p = resto.splitn(3, ',');
        let (Some(a), Some(tipo)) = (p.next(), p.next()) else { return vec![] };
        if !matches!(tipo, "window" | "workspace" | "monitor" | "region") || !matches!(a, "0" | "1") {
            return vec![]; // EventoDesconocido: se ignora sin registrar el nombre
        }
        let nombre = p.next().unwrap_or("");
        let id = self.id_sesion(tipo, nombre);
        let c = self.maquina.evento(t, a == "1", tipo, &id);
        self.publicar_cambios(t, c)
    }

    pub fn nodos_portal(&mut self, t: i64, ids: &BTreeSet<u32>, consumidores: Vec<Consumidor>) -> Vec<Observacion> {
        let cambio_cons = consumidores != self.consumidores;
        self.consumidores = consumidores;
        let c = self.maquina.nodos_portal(t, ids);
        if c.is_empty() && cambio_cons {
            return self.publicar(t, "cambio de consumidores".into(), None).into_iter().collect();
        }
        self.publicar_cambios(t, c)
    }

    pub fn proxima_revision(&self) -> Option<i64> {
        self.maquina.proxima_revision()
    }

    pub fn tick(&mut self, t: i64) -> Vec<Observacion> {
        let c = self.maquina.tick(t);
        self.publicar_cambios(t, c)
    }

    pub fn actualizar_entorno(&mut self, t: i64, entorno: Entorno) -> Option<Observacion> {
        if self.hypr != Salud::Ok || self.entorno == entorno {
            return None;
        }
        self.entorno = entorno;
        self.publicar(t, "entorno de Hyprland".into(), None)
    }

    pub fn actualizar_parche(&mut self, t: i64, estado: &'static str) -> Option<Observacion> {
        if self.hypr != Salud::Ok || self.entorno.parche_captura != "desconocido" || estado == "desconocido" {
            return None;
        }
        self.entorno.parche_captura = estado;
        self.publicar(t, "configreloaded".into(), None)
    }

    pub fn salud_hyprland(&mut self, t: i64, s: Salud) -> Option<Observacion> {
        if s == self.hypr {
            return None;
        }
        // Una conexión nueva no puede heredar las filas de la instancia anterior.
        if s != Salud::Ok {
            self.entorno = Entorno::default();
        }
        self.hypr = s;
        self.hypr_desde = if s == Salud::Ok { Some(t) } else { None };
        self.publicar(t, format!("hyprland: {s:?}").to_lowercase(), None)
    }

    pub fn salud_pipewire(&mut self, t: i64, s: Salud) -> Option<Observacion> {
        if s == self.pw {
            return None;
        }
        self.pw = s;
        self.pw_desde = if s == Salud::Ok { Some(t) } else { None };
        self.publicar(t, format!("pipewire: {s:?}").to_lowercase(), None)
    }

    pub fn ultima(&self) -> Option<&Observacion> {
        self.ultima.as_ref()
    }

    /// Cada cambio se publica con su propio estado y tipos: una transición puede dar dos
    /// cambios seguidos (`terminada` y luego `sin_transmision`) y los dos deben verse.
    fn publicar_cambios(&mut self, t: i64, cambios: Vec<Cambio>) -> Vec<Observacion> {
        cambios.into_iter().filter_map(|c| self.publicar_con(t, c.causa, c.nota, Some((c.estado, c.tipos)))).collect()
    }

    fn estado_publicado(&self, estado_maquina: Estado) -> Estado {
        let sincronizado = self.hypr_desde.is_some() && self.pw_desde.is_some();
        match (self.hypr, self.pw) {
            (Salud::Ok, Salud::Ok) => estado_maquina,
            (Salud::Ok, Salud::Desconectado) if self.maquina.hay_sesiones() => Estado::SesionSinConfirmar,
            (Salud::Desconectado, Salud::Ok) if self.maquina.hay_nodos() => Estado::PortalSinConfirmar,
            (Salud::Desconectado, _) | (_, Salud::Desconectado) => Estado::Indeterminado,
            _ if !sincronizado => Estado::Inicializando,
            _ => Estado::Indeterminado,
        }
    }

    fn publicar(&mut self, t: i64, causa: String, nota: Option<Nota>) -> Option<Observacion> {
        self.publicar_con(t, causa, nota, None)
    }

    fn publicar_con(&mut self, t: i64, causa: String, nota: Option<Nota>, cambio: Option<(Estado, Vec<String>)>) -> Option<Observacion> {
        let (estado_maquina, tipos) = cambio.unwrap_or_else(|| (self.maquina.estado, self.maquina.tipos()));
        let confianza = match (self.hypr, self.pw) {
            (Salud::Ok, Salud::Ok) => Confianza::Completa,
            (Salud::Ok, _) | (_, Salud::Ok) => Confianza::Parcial,
            _ => Confianza::Nula,
        };
        let estado = self.estado_publicado(estado_maquina);
        let continua = match (self.hypr_desde, self.pw_desde) {
            (Some(a), Some(b)) => Some(a.max(b)),
            _ => None,
        };
        let o = Observacion {
            version: 1,
            t_mono_ms: t,
            t_pared: crate::reloj::pared_s(),
            estado,
            fase: if estado == Estado::Terminada { Some(Fase::Confirmada) } else if estado == self.maquina.estado { self.maquina.fase() } else { None },
            asociacion: self.maquina.asociacion(),
            tipos,
            tipos_provisionales: self.maquina.tipos_provisionales(),
            sesiones: self
                .maquina
                .sesiones()
                .into_iter()
                .map(|(id, tipo, aperturas, t1)| Sesion { id, tipo, aperturas, t_evento1_mono_ms: t1 })
                .collect(),
            consumidores: self.consumidores.clone(),
            notas: nota.into_iter().collect(),
            salud: SaludFuentes { hyprland: self.hypr, pipewire: self.pw },
            confianza,
            // Nunca se promueve a `completa`: ghostd arranca después de Hyprland (2.1).
            cobertura_actividad: "incompleta",
            hyprland_observado_desde: self.hypr_desde,
            pipewire_observado_desde: self.pw_desde,
            observacion_continua_desde: continua,
            entorno: self.entorno.clone(),
            parametros: Parametros { gracia_ms: GRACIA_MS, histeresis_ms: HISTERESIS_MS },
            causa,
        };
        self.ultima = Some(o.clone());
        Some(o)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn obs() -> Observer {
        Observer::new([7; 32])
    }

    #[test]
    fn reconectar_invalida_el_entorno_hasta_recibir_la_lectura_nueva() {
        let mut o = obs();
        let entorno = Entorno { parche_captura: "activo", sesion: "real", ..Entorno::default() };
        o.salud_hyprland(1, Salud::Ok);
        let lectura = o.actualizar_entorno(2, entorno.clone()).unwrap();
        assert_eq!(lectura.entorno, entorno);
        assert_eq!(lectura.hyprland_observado_desde, Some(1));
        assert!(o.actualizar_entorno(3, entorno.clone()).is_none());
        let desconexion = o.salud_hyprland(4, Salud::Desconectado).unwrap();
        assert_eq!(desconexion.entorno, Entorno::default());
        assert!(o.actualizar_entorno(5, entorno).is_none());
        assert_eq!(o.salud_hyprland(6, Salud::Ok).unwrap().entorno, Entorno::default());
    }

    #[test]
    fn a56_publica_una_sola_vez_el_parche_al_corregir_la_configuracion() {
        let mut o = obs();
        o.salud_hyprland(0, Salud::Ok);
        o.salud_pipewire(1, Salud::Ok);
        assert!(o.actualizar_parche(2, "desconocido").is_none());
        let actual = o.actualizar_parche(3, "activo").unwrap();
        assert_eq!(actual.entorno.parche_captura, "activo");
        assert_eq!(actual.estado, Estado::SinTransmision);
        assert_eq!(actual.observacion_continua_desde, Some(1));
        assert!(o.actualizar_parche(4, "ausente").is_none());
        assert_eq!(o.ultima().unwrap().entorno.parche_captura, "activo");
    }

    #[test]
    fn una_respuesta_con_el_socket_desconectado_no_cambia_el_entorno() {
        let mut o = obs();
        o.salud_hyprland(0, Salud::Desconectado);
        assert!(o.actualizar_parche(1, "activo").is_none());
        assert_eq!(o.entorno.parche_captura, "desconocido");
    }

    #[test]
    fn inicializa_hasta_tener_las_dos_fuentes() {
        let mut o = obs();
        assert_eq!(o.salud_hyprland(0, Salud::Ok).unwrap().estado, Estado::Inicializando);
        let p = o.salud_pipewire(10, Salud::Ok).unwrap();
        assert_eq!(p.estado, Estado::SinTransmision);
        assert_eq!(p.confianza, Confianza::Completa);
        assert_eq!(p.observacion_continua_desde, Some(10));
        assert_eq!(p.cobertura_actividad, "incompleta");
    }

    #[test]
    fn el_titulo_no_aparece_en_la_observacion() {
        let mut o = obs();
        o.salud_hyprland(0, Salud::Ok);
        o.salud_pipewire(0, Salud::Ok);
        let v = o.evento_hyprland(100, "screencastv2>>1,window,Banco saldo 1234");
        let txt = serde_json::to_string(&v).unwrap();
        assert!(!txt.contains("Banco"));
        assert!(v[0].sesiones[0].id.len() == 16);
    }

    #[test]
    fn evento_desconocido_se_ignora() {
        let mut o = obs();
        assert!(o.evento_hyprland(0, "screencastv2>>1,otro,x").is_empty());
        assert!(o.evento_hyprland(0, "workspace>>3").is_empty());
    }

    #[test]
    fn observaciones_parciales() {
        let mut o = obs();
        o.salud_hyprland(0, Salud::Ok);
        o.salud_pipewire(0, Salud::Ok);
        o.evento_hyprland(100, "screencastv2>>1,monitor,eDP-1");
        let p = o.salud_pipewire(200, Salud::Desconectado).unwrap();
        assert_eq!(p.estado, Estado::SesionSinConfirmar);
        assert_eq!(p.confianza, Confianza::Parcial);
        assert_eq!(p.observacion_continua_desde, None);
        let p = o.salud_hyprland(300, Salud::Desconectado).unwrap();
        assert_eq!(p.estado, Estado::Indeterminado);
        assert_eq!(p.confianza, Confianza::Nula);
    }

    #[test]
    fn terminada_se_publica_antes_del_reposo() {
        let mut o = obs();
        o.salud_hyprland(0, Salud::Ok);
        o.salud_pipewire(0, Salud::Ok);
        o.evento_hyprland(10, "screencastv2>>1,window,w");
        o.nodos_portal(50, &BTreeSet::from([9]), vec![]);
        let v = o.nodos_portal(9000, &BTreeSet::new(), vec![]);
        let e: Vec<Estado> = v.iter().map(|x| x.estado).collect();
        assert_eq!(e, vec![Estado::Terminada, Estado::SinTransmision]);
        assert_eq!(v[0].tipos, vec!["window".to_string()]);
    }

    #[test]
    fn mismo_tipo_y_nombre_mismo_id() {
        let o = obs();
        assert_eq!(o.id_sesion("monitor", "eDP-1"), o.id_sesion("monitor", "eDP-1"));
        assert_ne!(o.id_sesion("monitor", "eDP-1"), Observer::new([8; 32]).id_sesion("monitor", "eDP-1"));
    }
}
