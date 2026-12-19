//! P1 variante A: Tauri 2.12 + WebKitGTK dentro de una superficie layer-shell.
//!
//! Control externo (como hará ghostctl):
//!   SIGUSR1 -> alterna click-through (API portátil de Tauri: set_ignore_cursor_events)
//!   SIGUSR2 -> alterna teclado: None <-> OnDemand
//!
//! Prototipo desechable: no es código de Ghost.

use std::cell::Cell;
use std::rc::Rc;

use gtk_layer_shell::{Edge, KeyboardMode, Layer, LayerShell};
use tauri::{WebviewUrl, WebviewWindowBuilder};
use gtk::prelude::WidgetExt;

fn main() {
    tauri::Builder::default()
        .setup(|app| {
            let win = WebviewWindowBuilder::new(app, "panel", WebviewUrl::App("index.html".into()))
                .title("ghost-p1-a")
                .inner_size(360.0, 140.0)
                .decorations(false)
                .transparent(true)
                .resizable(false)
                .visible(false) // layer-shell debe inicializarse antes del primer mapeo
                .build()?;

            let gtk_win = win.gtk_window()?;
            gtk_win.init_layer_shell();
            gtk_win.set_layer(Layer::Overlay);
            gtk_win.set_namespace("ghost-p1-a");
            gtk_win.set_keyboard_mode(KeyboardMode::None);
            gtk_win.set_anchor(Edge::Top, true);
            gtk_win.set_layer_shell_margin(Edge::Top, 12);
            gtk_win.show_all();
            eprintln!("[p1-a] pid={} listo", std::process::id());

            let click_through = Rc::new(Cell::new(false));
            let w = win.clone();
            glib::unix_signal_add_local(libc::SIGUSR1, move || {
                let nuevo = !click_through.get();
                click_through.set(nuevo);
                let r = w.set_ignore_cursor_events(nuevo);
                eprintln!("[p1-a] click-through={nuevo} resultado={r:?}");
                glib::ControlFlow::Continue
            });

            let teclado = Rc::new(Cell::new(false));
            let g = gtk_win.clone();
            glib::unix_signal_add_local(libc::SIGUSR2, move || {
                let nuevo = !teclado.get();
                teclado.set(nuevo);
                g.set_keyboard_mode(if nuevo { KeyboardMode::OnDemand } else { KeyboardMode::None });
                eprintln!("[p1-a] teclado on_demand={nuevo}");
                glib::ControlFlow::Continue
            });
            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("error al iniciar el prototipo");
}
