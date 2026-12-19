//! Capture Policy, valoración (arquitectura 2.2). Función pura: misma observación y matriz,
//! misma valoración. Este corte no incluye la decisión de visibilidad automática (D15):
//! el auto-ocultado está desactivado por defecto (D3) y queda para otro corte.

use crate::maquina::{Asociacion, Estado, Fase};
use crate::observer::{Confianza, Consumidor, Observacion};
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
    /// D16b, opción C: última versión probada de esta combinación. Es información para el
    /// usuario, no evidencia: no entra en la valoración ni en D15a.
    pub version_probada_anterior: Option<String>,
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
        version_probada_anterior: None,
        observacion_ref: o.t_mono_ms,
    }
}

/// La versión observada coincide con la de la fila si es igual o si la fila fija solo la
/// versión mayor (`160` frente a `160.0`). `160` nunca valida `161` (D16b, opción C).
fn misma_version(observada: &str, fila: &str) -> bool {
    observada == fila || observada.strip_prefix(fila).is_some_and(|r| r.starts_with('.'))
}

/// Versión y release del paquete de Hyprland sin la etiqueta de la distribución (`.fc45`).
/// Las filas fijan el release exacto: `0.56.2-4` no vale para `0.56.2-40` ni para `0.56.2-4.1`.
fn sin_etiqueta_dist(v: &str) -> &str {
    match v.rsplit_once('.') {
        Some((resto, dist)) if dist.len() > 2 && dist.starts_with("fc") && dist[2..].bytes().all(|b| b.is_ascii_digit()) => resto,
        _ => v,
    }
}

/// Compara versiones por componentes numéricos.
fn menor(a: &str, b: &str) -> bool {
    let n = |x: &str| x.split('.').map(|c| c.parse::<u64>().unwrap_or(0)).collect::<Vec<_>>();
    n(a) < n(b)
}

enum Busqueda<'a> {
    Fila(&'a Fila),
    /// Sin fila; con el antecedente de opción C si lo hay: información, no evidencia.
    SinFila(&'static str, Option<String>),
}

/// Busca la fila que coincide en todas las dimensiones de D16a para un consumidor. Cualquier
/// dato `no_disponible` (aquí, `None`) impide aplicarla.
fn buscar<'a>(o: &Observacion, c: &Consumidor, m: &'a Matriz, modo: &str) -> Busqueda<'a> {
    if c.identificacion != "identificada" {
        return Busqueda::SinFila("aplicación no identificada (D16c)", None);
    }
    let Some(app) = &c.app_id_portal else { return Busqueda::SinFila("aplicación no identificada (D16c)", None) };
    let (Some(ver), Some(be)) = (&c.version_app, &c.backend) else {
        return Busqueda::SinFila(if c.version_app.is_none() { "app identificada, versión no disponible" } else { "app identificada, backend no disponible" }, None);
    };
    let e = &o.entorno;
    let (Some(h), Some(x)) = (&e.version_hyprland, &e.version_xdph) else {
        return Busqueda::SinFila("versión de Hyprland o XDPH no disponible", None);
    };
    if e.sesion == "desconocida" || e.parche_captura == "desconocido" {
        return Busqueda::SinFila("sesión o parche de captura desconocidos (D16d, R-A)", None);
    }
    let entorno = |f: &Fila| sin_etiqueta_dist(h) == f.hyprland && *x == f.xdph && e.parche_captura == f.parche_captura && e.sesion == f.sesion;
    let misma_combinacion = |f: &Fila| entorno(f) && *app == f.app_id && *be == f.backend && modo == f.modo;
    if let Some(f) = m.filas.iter().find(|f| misma_combinacion(f) && misma_version(ver, &f.version_app)) {
        return Busqueda::Fila(f);
    }
    let antecedente = m.filas.iter().filter(|f| misma_combinacion(f) && menor(&f.version_app, ver)).map(|f| f.version_app.clone()).max_by(|a, b| if menor(a, b) { std::cmp::Ordering::Less } else { std::cmp::Ordering::Greater });
    Busqueda::SinFila(if antecedente.is_some() { "versión nueva, sin probar" } else { "sin fila para esta combinación" }, antecedente)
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
    if o.consumidores.is_empty() {
        return base(o, Nivel::Advertencia, "transmision_sin_evidencia", "sin consumidor del portal");
    }
    // D16c: cada consumidor se valora por separado y se usa el resultado más desfavorable. Si
    // alguno no tiene fila, la transmisión queda sin evidencia.
    let mut peor: Option<Valoracion> = None;
    for c in &o.consumidores {
        let v = match buscar(o, c, m, modo) {
            Busqueda::SinFila(motivo, antecedente) => {
                let mut v = base(o, Nivel::Advertencia, if antecedente.is_some() { "transmision_version_nueva" } else { "transmision_sin_evidencia" }, motivo);
                v.version_probada_anterior = antecedente;
                return v;
            }
            Busqueda::Fila(f) => valorar_fila(o, f),
        };
        let empeora = match &peor {
            None => true,
            Some(p) => v.nivel < p.nivel || (v.nivel == p.nivel && gravedad(&v.efecto_visual) > gravedad(&p.efecto_visual)),
        };
        if empeora {
            peor = Some(v);
        }
    }
    peor.expect("al menos un consumidor")
}

fn gravedad(efecto: &str) -> u8 {
    match efecto {
        "omitido_sin_hueco" => 0,
        "omitido_con_hueco" => 1,
        "visible" => 2,
        _ => 3,
    }
}

fn valorar_fila(o: &Observacion, f: &Fila) -> Valoracion {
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
            version_app: Some("160.0".into()),
            backend: Some("wayland".into()),
            identificacion: if identificada { "identificada" } else { "no_identificada" },
            motivo: None,
            detalle: vec![],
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
    fn v3_activo_no_hereda_evidencia_del_v2() {
        let mut e = e057("activo");
        e.version_hyprland = Some("0.57.2-6.ghostp0d3.fc45".into());
        let v = valorar(&transmitiendo("window", firefox(true), e), &Matriz::incluida());
        assert_eq!(v.nivel, Nivel::Advertencia);
        assert_eq!(v.efecto_visual, "desconocido");
        assert!(v.evidencia.is_none());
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
        c.version_app = Some("161.0".into());
        let o = transmitiendo("window", c, e057("activo"));
        let v = valorar(&o, &Matriz::incluida());
        assert!(v.evidencia.is_none());
        assert_eq!(v.efecto_visual, "desconocido");
        // Opción C: el antecedente se informa, pero no es evidencia.
        assert_eq!(v.mensaje_id, "transmision_version_nueva");
        assert_eq!(v.version_probada_anterior.as_deref(), Some("160"));
        assert_eq!(v.nivel, Nivel::Advertencia);
    }

    #[test]
    fn release_de_hyprland_exacto() {
        assert_eq!(sin_etiqueta_dist("0.57.2-5.ghostp0d2.fc45"), "0.57.2-5.ghostp0d2");
        assert_eq!(sin_etiqueta_dist("0.56.2-4.fc45"), "0.56.2-4");
        assert_eq!(sin_etiqueta_dist("0.56.2-4"), "0.56.2-4");
        let e = |v: &str| Entorno { version_hyprland: Some(v.into()), version_xdph: Some("1.4.1".into()), parche_captura: "ausente", sesion: "real" };
        let m = Matriz::incluida();
        assert!(valorar(&transmitiendo("monitor", firefox(true), e("0.56.2-4.fc45")), &m).evidencia.is_some());
        for otro in ["0.56.2-40.fc45", "0.56.2-4.1.fc45", "0.56.2-41"] {
            assert!(valorar(&transmitiendo("monitor", firefox(true), e(otro)), &m).evidencia.is_none(), "{otro}");
        }
    }

    #[test]
    fn version_160_no_es_1600_ni_16() {
        assert!(misma_version("160.0", "160"));
        assert!(misma_version("160", "160"));
        assert!(!misma_version("1600", "160"));
        assert!(!misma_version("16.0", "160"));
        assert!(!misma_version("161.0", "160"));
    }

    #[test]
    fn un_consumidor_sin_identificar_degrada_la_transmision() {
        let mut o = transmitiendo("window", firefox(true), e057("activo"));
        o.consumidores.push(firefox(false));
        let v = valorar(&o, &Matriz::incluida());
        assert!(v.evidencia.is_none());
        assert_eq!(v.efecto_visual, "desconocido");
    }

    #[test]
    fn version_o_backend_no_disponibles() {
        let mut c = firefox(true);
        c.backend = None;
        let v = valorar(&transmitiendo("window", c, e057("activo")), &Matriz::incluida());
        assert_eq!(v.motivo, "app identificada, backend no disponible");
        assert!(v.evidencia.is_none());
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
