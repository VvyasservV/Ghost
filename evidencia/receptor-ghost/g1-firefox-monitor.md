# G1: Ghost real, Meet en Firefox, pantalla completa (2026-12-19)

- Sistema: Hyprland 0.57.2-5.ghostp0d2 (parche v2 activo), sesión real.
- Ghost: `ghostd --ui qs -p ui/quickshell-temporal`, ajustes por defecto (auto-ocultado desactivado).
- Regla temporal en memoria: `hl.layer_rule({ name = "ghost-ui-captura", match = { namespace = "^ghost-ui$" }, no_screen_share = true })`.
- Receptor: iPhone. Informado por el usuario: "se ve la pantalla normal en el iphone" (sin Ghost ni hueco).
- Local: "en el portatil se sigue viendo ghost". Capa `ghost-ui` presente; visibilidad deseada y confirmada `visible`, origen `inicial`.
- Observer: `transmitiendo ["monitor"]`, asociación `temporal`, confianza completa.
- Consumidor: `org.mozilla.firefox` identificada, versión 160.0, backend `wayland`.
- Valoración: `advertencia`, efecto `desconocido` (parche desconocido, R-A).
