//! P1 variante B: GTK4 nativo + gtk4-layer-shell, todo en Rust.
//!
//! Control externo (como hará ghostctl):
//!   SIGUSR1 -> alterna click-through (región de entrada vacía en la gdk::Surface)
//!   SIGUSR2 -> alterna teclado: None <-> OnDemand
//!
//! Prototipo desechable: no es código de Ghost.

use std::cell::Cell;
use std::rc::Rc;

use gtk4 as gtk;
use gtk::prelude::*;
use gtk4_layer_shell::{Edge, KeyboardMode, Layer, LayerShell};

const ANCHO: i32 = 360;
const ALTO: i32 = 140;

const CSS: &str = "
window { background: transparent; }
.card { background: rgba(20,20,24,0.55); border-radius: 14px; padding: 14px 16px;
        color: #eee; border: 1px solid rgba(255,255,255,0.08); }
.t { font-weight: 600; }
";

fn main() -> glib::ExitCode {
    let app = gtk::Application::builder().application_id("dev.ghost.p1b").build();
    app.connect_activate(construir);
    app.run_with_args::<&str>(&[])
}

fn construir(app: &gtk::Application) {
    let provider = gtk::CssProvider::new();
    #[allow(deprecated)]
    provider.load_from_data(CSS);
    gtk::style_context_add_provider_for_display(
        &gtk::gdk::Display::default().expect("sin display"),
        &provider,
        gtk::STYLE_PROVIDER_PRIORITY_APPLICATION,
    );

    let win = gtk::ApplicationWindow::new(app);
    win.set_default_size(ANCHO, ALTO);
    win.set_decorated(false);
    win.init_layer_shell();
    win.set_layer(Layer::Overlay);
    win.set_namespace(Some("ghost-p1-b"));
    win.set_keyboard_mode(KeyboardMode::None);
    win.set_anchor(Edge::Top, true);
    win.set_margin(Edge::Top, 12);

    let caja = gtk::Box::new(gtk::Orientation::Vertical, 6);
    caja.add_css_class("card");
    let titulo = gtk::Label::new(Some("P1 · B · GTK4 + gtk4-layer-shell"));
    titulo.add_css_class("t");
    titulo.set_xalign(0.0);
    let reloj = gtk::Label::new(Some("--:--:--"));
    reloj.set_xalign(0.0);
    let entrada = gtk::Entry::new();
    entrada.set_placeholder_text(Some("Prueba de teclado (SIGUSR2 = on_demand)"));
    caja.append(&titulo);
    caja.append(&reloj);
    caja.append(&entrada);
    win.set_child(Some(&caja));

    // Reloj: confirma que la superficie sigue pintando sin foco.
    glib::timeout_add_local(std::time::Duration::from_millis(500), move || {
        let ahora = glib::DateTime::now_local().ok().and_then(|d| d.format("%H:%M:%S").ok());
        reloj.set_text(ahora.as_deref().unwrap_or("?"));
        glib::ControlFlow::Continue
    });

    win.present();
    eprintln!("[p1-b] pid={} listo", std::process::id());

    let click_through = Rc::new(Cell::new(false));
    let w = win.clone();
    glib::unix_signal_add_local(libc::SIGUSR1, move || {
        let nuevo = !click_through.get();
        click_through.set(nuevo);
        if let Some(surface) = w.surface() {
            let region = if nuevo {
                gtk::cairo::Region::create()
            } else {
                gtk::cairo::Region::create_rectangle(&gtk::cairo::RectangleInt::new(0, 0, ANCHO, ALTO))
            };
            surface.set_input_region(&region);
        }
        eprintln!("[p1-b] click-through={nuevo}");
        glib::ControlFlow::Continue
    });

    let teclado = Rc::new(Cell::new(false));
    let w2 = win.clone();
    glib::unix_signal_add_local(libc::SIGUSR2, move || {
        let nuevo = !teclado.get();
        teclado.set(nuevo);
        w2.set_keyboard_mode(if nuevo { KeyboardMode::OnDemand } else { KeyboardMode::None });
        eprintln!("[p1-b] teclado on_demand={nuevo}");
        glib::ControlFlow::Continue
    });
}
