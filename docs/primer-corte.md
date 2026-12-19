# Primer corte de implementación

Autorizado por el usuario el 2026-12-19. Cubre Observer, Policy (valoración), indicador y visibilidad manual, con una superficie de prueba sin contenido sensible. No incluye IA, audio, historial ni auto-ocultado.

## Qué hay

| Pieza | Dónde | Qué hace |
| --- | --- | --- |
| `ghostd` | `crates/ghostd` (Rust) | Core: bucle de eventos, socket IPC, estado de visibilidad y de privacidad |
| Capture Observer | `crates/ghostd/src/maquina.rs`, `observer.rs`, `fuentes.rs` | Máquina de estados de P0c con las reglas de R-D15b (confirmación con el nodo primero, `asociacion`, pareja rota, segundo evento dentro de la gracia). Lee el socket2 de Hyprland y `pw-dump -m` (suscripción, sin sondeo). Publica `Observacion` con salud, confianza, continuidad y entorno |
| Capture Policy | `crates/ghostd/src/policy.rs` | `valorar(observacion, matriz)`, función pura con las reglas de la arquitectura 2.2: búsqueda por todas las dimensiones de D16a, R-A, R-B y la opción B de R-D15b |
| Matriz | `datos/matriz.json` | Las doce filas de ADR-0004 |
| `ghostctl` | `crates/ghostctl` (Rust) | `estado`, `ocultar`, `mostrar`, `pausar-privacidad`, `reanudar-privacidad`; `--json` para la respuesta completa |
| `ghost-ui` temporal | `ui/quickshell-temporal/shell.qml` | Superficie de prueba con el indicador. Ejecuta las órdenes de visibilidad y responde `orden_completada`. Quickshell no es el toolkit de producto: D9 sigue pendiente |

IPC: `$XDG_RUNTIME_DIR/ghost/ghostd.sock` (directorio 0700), una orden JSON por línea con `version: 1`. Las órdenes de visibilidad son absolutas y llevan un `id` creciente asignado por el Core; la UI aplica solo un `id` mayor que el último y, al reconectarse, reconstruye su estado con la orden vigente.

## Qué queda fuera, a propósito

- **Identificación de apps (D16c):** el Observer lee `app_id_portal`, nombre y binario, pero no comprueba la ficha, la versión ni el backend. Todo consumidor queda `no_identificada`, así que **ninguna fila se aplica** y la valoración de una transmisión es `advertencia` con efecto `desconocido`. Con el parche v2, además, `parche_captura` es siempre `desconocido` (R-A), y las filas de 0.57.2 tampoco se aplicarían.
- **Auto-ocultado (D15, `decidir`):** desactivado por defecto (D3); no hay máquina de visibilidad automática, reintentos ni `plazo_confirmacion`.
- **Recuperación de `ghost-ui`:** el Core no la relanza; si la UI se cae, la visibilidad confirmada pasa a `desconocida`.
- **Suspensión y cambio de instancia de Hyprland:** sin detección de reanudación ni de `instancia_nueva`. `cobertura_actividad` es siempre `incompleta`.
- **Asociación por sesión:** se calcula por actividad (una sola asociación a la vez), una simplificación de la regla por sesión de R-D15b.
- **Exclusión de captura de la superficie de prueba:** no se añade ninguna regla `no_screen_share`; el corte no cambia la configuración de Hyprland.

## Privacidad

- Los títulos de ventana no salen de la función que calcula el `id` de sesión (HMAC-SHA256 con una clave aleatoria de cada arranque).
- La salida de `pw-dump` se procesa en memoria y nunca se escribe; `media.name` no se lee y los PID no se publican.
- El registro de `ghostd` (stderr) solo lleva estado, tipos, nivel y causa.

## Cómo probarlo

```bash
cargo test
cargo run -p ghostd
qs -p ui/quickshell-temporal
cargo run -p ghostctl -- ocultar
cargo run -p ghostctl -- mostrar
```

## Prueba en vivo (2026-12-19)

En el portátil real (Hyprland 0.57.2-5.ghostp0d2, sesión `drm`), con Meet en Firefox:

| Paso | Estado del Observer | Valoración | Indicador |
| --- | --- | --- | --- |
| Arranque | `inicializando` y luego `sin_transmision` | `sin_transmision_detectada` | gris |
| `grim` de 8 a 83 ms | `pendiente` y luego `sin_transmision` (captura sin portal) | `advertencia` un instante | sin cambio apreciable |
| Compartir ventana | `portal_sin_actividad` (nodo primero) y luego `transmitiendo [window]`, `asociacion: temporal` | `advertencia` | ámbar |
| Dejar de compartir | `sin_transmision` | `sin_transmision_detectada` | gris |
| Compartir pantalla completa | `portal_sin_actividad` y luego `transmitiendo [monitor]`, `asociacion: temporal` | `advertencia` | ámbar |
| `ghostctl ocultar` / `mostrar` | sin cambio | sin cambio | la superficie desaparece y vuelve; la UI confirma cada orden |

En Meet el nodo del portal llegó antes que el evento de Hyprland en los dos modos, el caso de R-D15b. El registro de esta prueba mostró un fallo que ya está corregido: al terminar, el Observer publicaba dos veces `sin_transmision` en vez de `terminada` seguido de `sin_transmision`. La prueba `terminada_se_publica_antes_del_reposo` cubre ese caso.

Esta prueba no comprueba lo que ve el receptor.
