# Segundo corte de implementación

El usuario lo eligió el 2026-12-19, después del primer corte ([primer-corte.md](primer-corte.md)). Cubre la identificación de apps (ADR-0004, D16c), la decisión de visibilidad automática (ADR-0003, D15; arquitectura 2.2, `decidir`) y la recuperación de `ghost-ui` (arquitectura 2.3). Sigue sin incluir IA, audio ni historial.

## Qué hay

| Pieza | Dónde | Qué hace |
| --- | --- | --- |
| Identificación de apps | `crates/ghostd/src/identificacion.rs`, `datos/fichas.json` | Niveles `identificada`, `parcial`, `contradictoria` y `no_identificada` de D16c. Comprueba que la conexión la abrió `xdg-desktop-portal` (`rpm -qf` del ejecutable de `pipewire.sec.pid`) y que el proceso de la app coincide con una ficha confirmada (RPM por paquete, Flatpak por `.flatpak-info` y `NSpid`). La versión sale de `rpm -qf` o de `flatpak info` con el commit comprobado, y el backend de la cadena de padres de la misma app con las ventanas de `hyprctl clients`. Cada proceso se lee por un descriptor de `/proc/PID` y se comprueba que el instante de arranque no cambió. Es la lógica del recolector de A36 llevada a Rust. Corre en su propio hilo: las consultas a `rpm`, `flatpak` y `/proc` no retrasan la lectura de `pw-dump` |
| Fichas | `datos/fichas.json` | Firefox (RPM `firefox`), Zoom y Discord (Flatpak), confirmadas el 2026-12-17. Brave sigue sin ficha |
| Valoración | `crates/ghostd/src/policy.rs` | Ahora valora cada consumidor por separado y usa el más desfavorable (D16c). La versión de Hyprland se compara con el release exacto de la fila, sin la etiqueta de la distribución: `0.56.2-4` vale para `0.56.2-4.fc45`, no para `0.56.2-40` ni `0.56.2-4.1`. La versión de la app coincide si es igual o si la fila fija solo la versión mayor: `160` vale para `160.0`, nunca para `161.0`. Sin fila, pero con una fila anterior de la misma combinación, da `transmision_version_nueva` con `version_probada_anterior` (D16b, opción C), que no cuenta como evidencia |
| Decisión de visibilidad | `crates/ghostd/src/decision.rs` | Máquina de estados de D15 con el tiempo como entrada: actividad de captura e instantánea de ajustes, momento "al confirmar" o "al primer indicio", D15a con los ajustes avanzados, anulación manual, hueco de observación, Reactivar, E1, E2, "restaurar al terminar", como mucho una restauración por actividad, órdenes absolutas con `id` creciente, `plazo_confirmacion` de 1 s, un reintento y `fallo_visibilidad`. Con una orden contraria pendiente, la nueva se emite en el acto con un `id` mayor (A23(f)) |
| Supervisión de `ghost-ui` | `crates/ghostd/src/supervisor.rs` | Con `--ui ORDEN...`, el Core lanza la UI, la relanza con espera creciente si termina y, si ocultar falla dos veces, la termina (SIGTERM y SIGKILL al segundo, por pidfd) y la relanza. La UI arranca oculta y se muestra solo con la orden vigente del Core |
| Estado del parche | `crates/ghostd/src/fuentes.rs` | `ausente` solo si `rpm -V hyprland` es concluyente: éxito, o un fallo cuyas líneas son todas de verificación y ninguna es de `/usr/bin/Hyprland`. Un fallo sin salida o con líneas que no se entienden da `desconocido` (R-A) |
| Suspensión | `crates/ghostd/src/main.rs` (`Relojes`) | Compara cuánto avanzaron `CLOCK_BOOTTIME` y `CLOCK_MONOTONIC` antes de cada llamada a la Policy. Sin umbral ε, el resultado es `desconocida` |
| `ghostctl` | `crates/ghostctl` | Nueva orden `reactivar`. Muestra origen y motivo de la visibilidad, la actividad y la identificación de cada consumidor |

Opciones de `ghostd` (todas desactivadas por defecto, D3 y D15f): `--auto-ocultar`, `--al-primer-indicio`, `--ante-la-duda`, `--cualquier-transmision`, `--sin-portal`, `--restaurar-al-terminar`, `--epsilon-us N` (experimental) y `--ui ORDEN ARGS...` (al final).

## Interpretaciones que conviene revisar

El contrato no fija estos puntos, o los fija de una forma que en la práctica bloquea algo. Elegí la opción conservadora y lo dejo anotado:

1. **Sin umbral ε: lo que se observa frente a lo que se permite restaurar.** La arquitectura 2.5 dice que, sin ε medido, el Core no puede descartar una suspensión, y E1 y E2 exigen descartarla. Separo dos cosas. El **permiso para restaurar** se niega: sin ε, `ultima_reanudacion` es `desconocida`, E1 y E2 nunca restauran y, con "al primer indicio", toda ocultación provisional acaba como `oculto_sin_confirmar` (sigue oculta, D4). El **estado observable** no se toca: la regla 3 de 2.5 dice que el estado publicado pasa a `indeterminado`, pero no lo aplico, porque con ε sin medir sería siempre `indeterminado` y el indicador dejaría de servir. "Al confirmar", el valor por defecto, no depende de ε. Hace falta medir ε para que E1 y E2 funcionen.
2. **Excepción: fin de actividad con hueco y sin anulación.** D15d dice que la actividad termina solo con continuidad desde su inicio. Aplico esa regla cuando hay una anulación en vigor, que es lo que protege Reactivar. Sin anulación, un reposo con `confianza = completa` termina la actividad aunque haya habido un hueco, pero no restaura nada: "restaurar al terminar" exige continuidad y una ocultación automática sigue oculta (D4). Sin esta excepción, una actividad con un hueco no terminaría hasta reiniciar `ghostd`, y su instantánea de ajustes y su cupo de una restauración quedarían fijos para siempre.
3. **"Al primer indicio" solo mira sesiones aún provisionales de `monitor` o `region`**, o de cualquier tipo con "cualquier transmisión". La ocultación provisional se sigue por los `id` de esas sesiones: E1 empieza cuando todas terminan y E2 cuando se confirman.
4. **Cambio de tipo durante una transmisión.** Si ya se comparte una ventana y llega un evento de `monitor` (por ejemplo, un `grim`), el Observer lo trata como cambio de tipo de una sesión confirmada (P0c), no como sesión nueva. Con dos tipos a la vez la valoración es `desconocido`. Por defecto no oculta. Con "ante la duda", un `grim` durante una transmisión que no ocultaba oculta a Ghost como confirmada y, por D4, no vuelve sola. Con "cualquier transmisión" Ghost ya estaba oculto por la ventana y el `grim` no cambia nada. Lo cubre la prueba `grim_durante_una_transmision`.
5. **"Ante la duda"** también oculta con `indeterminado`, `sesion_sin_confirmar` o `portal_sin_confirmar` durante una actividad, sin esperar a una fase confirmada (D15a: "ocultarse también cuando una fuente del Observer falla"). Las capturas sin portal solo se cubren con su propio ajuste.
6. **Identificación en dos pasos.** El nodo del portal se publica en cuanto aparece, con los consumidores nuevos como `no_identificada` (motivo `identificando`). La identidad se calcula en otro hilo y llega en una segunda observación, para no retrasar el nodo ni los bloques siguientes de `pw-dump` (el orden nodo-evento importa, R-D15b). Si el cliente ya no está cuando llega el resultado, se descarta: una identidad tardía nunca decide sobre un nodo que ya se fue. Una decisión tomada antes de la identidad usa la valoración sin ella, que es la más conservadora. Lo cubre la prueba `un_resultado_tardio_no_decide_sobre_un_cliente_que_se_fue`.

## Qué queda fuera, a propósito

- **Perfiles y lista de superficies (D15c, D15f):** los ajustes vienen de la línea de órdenes, sin perfiles ni configuración guardada. Hay una sola superficie, así que las órdenes no llevan lista.
- **`PrepareForSleep` de logind** y la vuelta del Observer a `inicializando` al reanudar: no implementados. Con `--epsilon-us`, una posible suspensión solo bloquea E1 y E2 hasta una observación reconciliada.
- **Cambio de instancia de Hyprland:** sigue sin detectarse.
- **Señal que vincule el nodo con la sesión:** no existe con el parche v2, así que `asociacion` sigue siendo `temporal` y el nivel, como mucho, `advertencia` (opción B).
- **Exclusión de captura de la superficie de prueba:** el corte no añade reglas `no_screen_share` ni cambia la configuración de Hyprland.

## Privacidad

Las reglas del primer corte siguen. Además, los PID de PipeWire (`pipewire.sec.pid`, `application.process.id`) solo viven en memoria, en `fuentes` e `identificacion`: no salen en la observación, en el registro ni en `ghostctl`. Una prueba lo comprueba. Las rutas de los ejecutables tampoco se publican.

## Cómo se prueba

```bash
cargo test --workspace --offline
```

Pasan 76 pruebas en total. Las nuevas: 14 de identificación con un sistema simulado (Firefox, Zoom por `NSpid`, origen que no es el portal, binario de otra app, PID reciclado, proceso que termina, ejecutable borrado, Flatpak actualizado con la app abierta, cadena que no cruza a la terminal, resultado tardío), 24 de la decisión con observaciones sintéticas del Observer real (estilo A23, incluidas las órdenes cruzadas de A23(f)), y las del release exacto de Hyprland y la lectura de `rpm -V`.

En vivo:

```bash
./target/debug/ghostd --ui qs -p ui/quickshell-temporal
```

## Pruebas en vivo (2026-12-19, Hyprland 0.57.2-5.ghostp0d2, sesión real)

| Prueba | Resultado |
| --- | --- |
| Arranque con `--ui` | La UI arranca y confirma `visible` |
| UI terminada con SIGKILL estando Ghost oculto | Se relanza al segundo, oculta: la capa `ghost-ui` no llega a aparecer y la UI confirma `oculta`. La ventana activa no cambia |
| UI terminada con Ghost visible | Se relanza visible; la ventana activa no cambia |
| UI congelada (SIGSTOP) y `ghostctl ocultar` | Al cabo de 3 s (1 s de plazo, un reintento y SIGKILL), el Core la termina y la relanza oculta. Mientras tanto la superficie congelada sigue en pantalla |
| `ghostd` terminado con SIGTERM | La UI termina con él (`PR_SET_PDEATHSIG`) |
| Meet en Firefox, pantalla completa, con `--auto-ocultar --cualquier-transmision` | Consumidor `org.mozilla.firefox` **identificado**, versión 160.0, backend `wayland`. Valoración `advertencia` con efecto `desconocido`: el parche es `desconocido` (R-A). Ghost se oculta al confirmarse la transmisión (`auto_cualquier_transmision`); `ghostctl mostrar` crea la anulación; al dejar de compartir, la actividad termina y la anulación se levanta |
| Ghost real con Meet en Firefox, pantalla completa, ajustes por defecto y regla temporal `no_screen_share` para la capa `ghost-ui` ([G1](../evidencia/receptor-ghost/g1-firefox-monitor.md)) | En el iPhone, la pantalla normal, sin Ghost ni hueco; en el portátil, Ghost sigue visible. Firefox identificado; valoración `advertencia` porque el parche es `desconocido` (R-A) |

Estas pruebas no comprueban lo que ve el receptor con Zoom, Discord o Brave, ni E1 o E2 en vivo (que sin ε no restauran). Tampoco comprueban "al confirmar" con los ajustes por defecto: con el parche `desconocido` no se aplica ninguna fila, así que por defecto Ghost nunca se oculta en este sistema.
