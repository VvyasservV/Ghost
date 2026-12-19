//! Capture Policy, valoración (arquitectura 2.2). Función pura: misma observación y matriz,
//! misma valoración. Este corte no incluye la decisión de visibilidad automática (D15):
//! el auto-ocultado está desactivado por defecto (D3) y queda para otro corte.

use crate::maquina::{Asociacion, Estado, Fase};
use crate::observer::{Confianza, Observacion};
use serde::{Deserialize, Serialize};

#[derive(Clone, Debug, Deserialize)]
pub struct Evidencia {
    pub grado: String,
    pub fuente: String,
}

#[derive(Clone, Debug, Deserialize)]
pub struct Fila {
    pub hyprland: String,
    pub parche_captura: String,
    pub xdph: String,
    pub app_id: String,
    pub version_app: String,
    pub backend: String,
    pub sesion: String,
    pub modo: String,
    pub ghost_visible: String,
    pub efecto_visual: String,
    pub evidencia: Evidencia,
    /// R-B: dos inicios independientes con grabación del receptor e informe del recolector.
    pub prueba_repetida_rb: bool,
}

#[derive(Clone, Debug, Deserialize)]
pub struct Matriz {
    pub version: u32,
    pub filas: Vec<Fila>,
}

impl Matriz {
    pub fn incluida() -> Matriz {
        let m: Matriz = serde_json::from_str(include_str!("../../../datos/matriz.json")).expect("datos/matriz.json válido");
        assert_eq!(m.version, 1, "versión de la matriz no soportada");
        m
    }
}

#[derive(Clone, Copy, Debug, PartialEq, Eq, PartialOrd, Ord, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Nivel {
    // El orden importa: `min` da el nivel más conservador.
    Indeterminado,
    Advertencia,
    Pausada,
    SinTransmisionDetectada,
    Compatible,
}

#[derive(Clone, Debug, Serialize)]
pub struct EvidenciaUsada {
    pub grado: String,
    pub fuente: String,
}

#[derive(Clone, Debug, Serialize)]
pub struct Valoracion {
    pub version: u32,
    pub nivel: Nivel,
    pub ghost_visible: &'static str,
    pub efecto_visual: String,
    /// R-D15b, opción B: el efecto viene de una asociación temporal y se muestra como estimado.
    pub efecto_estimado: bool,
    pub evidencia: Option<EvidenciaUsada>,
    pub fase: Option<Fase>,
    pub mensaje_id: &'static str,
    pub acciones_permitidas: Vec<&'static str>,
    pub motivo: String,
    pub observacion_ref: i64,
}

fn base(o: &Observacion, nivel: Nivel, mensaje_id: &'static str, motivo: &str) -> Valoracion {
    Valoracion {
        version: 1,
        nivel,
        ghost_visible: "desconocido",
        efecto_visual: "desconocido".into(),
        efecto_estimado: false,
        evidencia: None,
        fase: o.fase,
        mensaje_id,
        acciones_permitidas: vec![],
        motivo: motivo.into(),
        observacion_ref: o.t_mono_ms,
    }
}

/// Busca la fila que coincide en todas las dimensiones de D16a. Cualquier dato
/// `no_disponible` (aquí, `None`) impide aplicarla.
fn buscar<'a>(o: &Observacion, m: &'a Matriz, modo: &str) -> Result<&'a Fila, &'static str> {
    if o.consumidores.len() != 1 {
        return Err("sin un único consumidor del portal");
    }
    let c = &o.consumidores[0];
    if c.identificacion != "identificada" {
        return Err("aplicación no identificada (D16c)");
    }
    let (Some(app), Some(ver), Some(be)) = (&c.app_id_portal, &c.version_app, &c.backend) else {
        return Err("versión o backend de la app no disponibles");
    };
    let e = &o.entorno;
    let (Some(h), Some(x)) = (&e.version_hyprland, &e.version_xdph) else {
        return Err("versión de Hyprland o XDPH no disponible");
    };
    if e.sesion == "desconocida" || e.parche_captura == "desconocido" {
        return Err("sesión o parche de captura desconocidos (D16d, R-A)");
    }
    m.filas
        .iter()
        .find(|f| {
            h.starts_with(&f.hyprland) && *x == f.xdph && e.parche_captura == f.parche_captura && *app == f.app_id
                && *ver == f.version_app && *be == f.backend && e.sesion == f.sesion && modo == f.modo
        })
        .ok_or("sin fila para esta combinación")
}

pub fn valorar(o: &Observacion, m: &Matriz) -> Valoracion {
    if o.version != 1 {
        return base(o, Nivel::Indeterminado, "indeterminado", "versión de observación no soportada");
    }
    let mut v = match o.estado {
        Estado::SinTransmision => base(o, Nivel::SinTransmisionDetectada, "sin_transmision_observable",
            "sin sesiones conocidas; puede seguir activa una captura sin portal anterior (cobertura incompleta)"),
        Estado::Pausada => base(o, Nivel::Pausada, "transmision_pausada", "transmisión en pausa"),
        Estado::Terminada => base(o, Nivel::SinTransmisionDetectada, "sin_transmision_observable", "la transmisión terminó"),
        Estado::Pendiente => base(o, Nivel::Advertencia, "transmision_sin_confirmar", "captura iniciada, sin confirmar"),
        Estado::CapturaSinPortal => base(o, Nivel::Advertencia, "captura_sin_portal", "captura persistente sin portal: herramienta desconocida"),
        Estado::Transmitiendo => valorar_transmision(o, m),
        Estado::PortalSinActividad => base(o, Nivel::Indeterminado, "estado_desconocido", "nodo del portal esperando una sesión"),
        _ => base(o, Nivel::Indeterminado, "estado_desconocido", "observación incompleta"),
    };
    match o.confianza {
        Confianza::Nula => {
            v.nivel = Nivel::Indeterminado;
            v.mensaje_id = "estado_desconocido";
        }
        Confianza::Parcial => v.nivel = v.nivel.min(Nivel::Advertencia),
        Confianza::Completa => {}
    }
    if matches!(o.estado, Estado::Pendiente | Estado::CapturaSinPortal | Estado::Transmitiendo | Estado::Pausada | Estado::SesionSinConfirmar | Estado::PortalSinConfirmar) {
        v.acciones_permitidas.push("avisar");
    }
    v
}

fn valorar_transmision(o: &Observacion, m: &Matriz) -> Valoracion {
    if o.asociacion == Some(Asociacion::Incierta) {
        return base(o, Nivel::Indeterminado, "estado_desconocido", "asociación nodo-sesión incierta (R-D15b)");
    }
    if o.tipos.len() != 1 {
        return base(o, Nivel::Advertencia, "transmision_sin_evidencia", "varias sesiones a la vez");
    }
    let modo = &o.tipos[0];
    match buscar(o, m, modo) {
        Err(motivo) => base(o, Nivel::Advertencia, "transmision_sin_evidencia", motivo),
        Ok(f) => {
            let mut v = base(o, Nivel::Compatible, "transmision_compatible", "fila aplicable");
            v.ghost_visible = match f.ghost_visible.as_str() {
                "no" => "no",
                "si" => "si",
                _ => "desconocido",
            };
            v.efecto_visual = f.efecto_visual.clone();
            v.evidencia = Some(EvidenciaUsada { grado: f.evidencia.grado.clone(), fuente: f.evidencia.fuente.clone() });
            let tope = |n: Nivel, motivo: &str, v: &mut Valoracion| {
                if n < v.nivel {
                    v.nivel = n;
                    v.motivo = motivo.into();
                    v.mensaje_id = "transmision_advertencia";
                }
            };
            if f.evidencia.grado != "receptor" || o.confianza != Confianza::Completa || o.fase != Some(Fase::Confirmada) {
                tope(Nivel::Advertencia, "sin evidencia receptor confirmada", &mut v);
            }
            if f.modo == "monitor" && !f.prueba_repetida_rb {
                tope(Nivel::Advertencia, "fila monitor sin la prueba repetida de R-B", &mut v);
            }
            if f.efecto_visual == "omitido_con_hueco" {
                tope(Nivel::Advertencia, "el hueco negro delata que hay algo", &mut v);
            }
            if o.asociacion == Some(Asociacion::Temporal) {
                // Opción B: no hay señal que vincule nodo y sesión.
                v.efecto_estimado = true;
                tope(Nivel::Advertencia, "asociación temporal sin señal de vínculo (R-D15b, opción B)", &mut v);
            }
            v
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::observer::{Consumidor, Entorno, Observer, Salud};
    use std::collections::BTreeSet;

    fn firefox(identificada: bool) -> Consumidor {
        Consumidor {
            nombre: Some("Firefox".into()),
            binario: Some("firefox".into()),
            app_id_portal: Some("org.mozilla.firefox".into()),
            version_app: Some("160".into()),
            backend: Some("wayland".into()),
            identificacion: if identificada { "identificada" } else { "no_identificada" },
        }
    }

    fn transmitiendo(tipo: &str, c: Consumidor, entorno: Entorno) -> Observacion {
        let mut o = Observer::new([1; 32]);
        o.entorno = entorno;
        o.salud_hyprland(0, Salud::Ok);
        o.salud_pipewire(0, Salud::Ok);
        o.evento_hyprland(10, &format!("screencastv2>>1,{tipo},x"));
        o.nodos_portal(50, &BTreeSet::from([9]), vec![c]).pop().unwrap()
    }

    fn e057(parche: &'static str) -> Entorno {
        Entorno { version_hyprland: Some("0.57.2-5.ghostp0d2.fc45".into()), version_xdph: Some("1.5.0".into()), parche_captura: parche, sesion: "real" }
    }

    #[test]
    fn la_matriz_incluida_tiene_doce_filas() {
        assert_eq!(Matriz::incluida().filas.len(), 12);
    }

    #[test]
    fn parche_desconocido_no_aplica_filas() {
        let o = transmitiendo("window", firefox(true), e057("desconocido"));
        let v = valorar(&o, &Matriz::incluida());
        assert_eq!(v.nivel, Nivel::Advertencia);
        assert_eq!(v.efecto_visual, "desconocido");
        assert!(v.evidencia.is_none());
    }

    #[test]
    fn a48_temporal_limita_a_advertencia_aunque_haya_fila() {
        let o = transmitiendo("window", firefox(true), e057("activo"));
        let v = valorar(&o, &Matriz::incluida());
        assert_eq!(v.nivel, Nivel::Advertencia);
        assert_eq!(v.efecto_visual, "omitido_sin_hueco");
        assert!(v.efecto_estimado);
        assert_eq!(v.evidencia.unwrap().fuente, "S1");
    }

    #[test]
    fn no_identificada_no_aplica_filas() {
        let o = transmitiendo("window", firefox(false), e057("activo"));
        assert!(valorar(&o, &Matriz::incluida()).evidencia.is_none());
    }

    #[test]
    fn version_distinta_no_hereda() {
        let mut c = firefox(true);
        c.version_app = Some("161".into());
        let o = transmitiendo("window", c, e057("activo"));
        assert!(valorar(&o, &Matriz::incluida()).evidencia.is_none());
    }

    #[test]
    fn hueco_en_0562_es_advertencia() {
        let e = Entorno { version_hyprland: Some("0.56.2-4.fc45".into()), version_xdph: Some("1.4.1".into()), parche_captura: "ausente", sesion: "real" };
        let v = valorar(&transmitiendo("monitor", firefox(true), e), &Matriz::incluida());
        assert_eq!(v.efecto_visual, "omitido_con_hueco");
        assert_eq!(v.nivel, Nivel::Advertencia);
    }

    #[test]
    fn sin_transmision_y_estados_inciertos() {
        let mut o = Observer::new([1; 32]);
        o.salud_hyprland(0, Salud::Ok);
        let v = valorar(o.ultima().unwrap(), &Matriz::incluida());
        assert_eq!(v.nivel, Nivel::Indeterminado, "inicializando");
        let p = o.salud_pipewire(0, Salud::Ok).unwrap();
        assert_eq!(valorar(&p, &Matriz::incluida()).nivel, Nivel::SinTransmisionDetectada);
        let p = o.nodos_portal(10, &BTreeSet::from([3]), vec![]).pop().unwrap();
        assert_eq!(valorar(&p, &Matriz::incluida()).nivel, Nivel::Indeterminado, "portal_sin_actividad");
    }

    #[test]
    fn es_pura() {
        let o = transmitiendo("window", firefox(true), e057("activo"));
        let m = Matriz::incluida();
        assert_eq!(serde_json::to_string(&valorar(&o, &m)).unwrap(), serde_json::to_string(&valorar(&o, &m)).unwrap());
    }
}
