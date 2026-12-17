# ADR-0001: separar núcleo, interfaz y control (ghostd, ghost-ui, ghostctl)

- Estado: **aceptada en principio** (dirección aprobada por el usuario el 2026-12-16; los detalles dependen de P1)
- Fecha: 2026-12-16

## Contexto

La arquitectura v0.1 dejaba abierta la elección entre un proceso o varios. Los riesgos principales están en la interfaz (WebKitGTK o el toolkit que salga de P1, sobre layer-shell), mientras que el audio y la sesión con el proveedor deben sobrevivir a fallos de la UI durante una reunión.

## Decisión

| Proceso | Responsabilidad | Lenguaje |
| --- | --- | --- |
| `ghostd` | Captura PipeWire, VAD, sesiones con proveedores (ADR-0002), coordinador, contexto, historial (SQLite), privacidad, eventos IPC de Hyprland | Rust (tokio) |
| `ghost-ui` | Paneles layer-shell; solo muestra datos y envía órdenes | Según P1 |
| `ghostctl` | CLI que invocan los atajos de Hyprland (`hide`, `show`, `pause-privacy`…) | Rust |

Los tres se comunican por un socket Unix local (`$XDG_RUNTIME_DIR/ghost/ghostd.sock`) con mensajes versionados.

## Consecuencias

- Un fallo de la UI no corta el audio ni la sesión. `ghostd` puede relanzar la UI.
- El toolkit de la UI se puede cambiar sin tocar el núcleo.
- `ghostctl` funciona aunque la UI no tenga foco o esté colgada.
- Costo: hay que definir y versionar el protocolo IPC, y el estado de visibilidad vive en `ghostd`.
