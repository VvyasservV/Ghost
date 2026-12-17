# Arquitectura v0.2 de Ghost: módulos y contratos

- Estado: **borrador para revisión.** Define responsabilidades y contratos; no autoriza implementar nada.
- Fecha: 2026-12-17
- Sustituye: los límites entre módulos de la arquitectura v0.1 (`GHOST_CONTEXT.md`, sección 5.6). El resto de la v0.1 sigue vigente mientras no se contradiga con este documento.
- Se apoya en: ADR-0001 (procesos `ghostd`, `ghost-ui`, `ghostctl`), ADR-0002 (proveedores de IA), P0a, P0b, P0c y P2.

Restricciones de esta fase: no se modifica código ni configuración del sistema, no se instalan paquetes, no se actualiza Hyprland y no se integra el prototipo P0c. Los tipos que aparecen abajo describen contratos; no son código.

## 0. Principios

1. **Ghost no promete invisibilidad universal.** Solo puede afirmar lo que sus señales observan. Hay mecanismos que no dejan rastro en ellas (captura KMS, comprobada en P0c; cámaras o hardware externo; grabación desde otra máquina), y la arquitectura no depende de que todos respeten `no_screen_share`. Ningún texto, estado ni icono de Ghost puede decir "estás protegido" o "nadie te ve".
2. **Observar, clasificar y decidir son tres pasos separados.** El observador informa lo que ve; la política decide qué significa; la interfaz lo comunica. Ninguna capa salta a otra.
3. **Ante la duda, el estado es "no sé", nunca "todo bien".** Si una señal falla o la combinación no tiene evidencia, el resultado es `indeterminado` o `advertencia`, no `compatible`.
4. **Los controles manuales no dependen de la detección.** Ocultar, mostrar y pausar la privacidad funcionan aunque el observador, la política, la IA o la UI hayan fallado.
5. **No interrumpir la reunión.** Ningún aviso roba el foco, suena ni abre ventanas nuevas.
6. **El estado de captura no sale del equipo.** Ni se envía al proveedor de IA ni se registra con títulos de ventanas.
7. **La evidencia tiene fecha y versión.** Cada afirmación de compatibilidad cita la prueba, la versión de Hyprland y el grado de evidencia.

## 1. Módulos y responsabilidades

Los cinco módulos se reparten en los procesos de ADR-0001: Core, Capture Observer, Capture Policy y AI/Context Engine viven en `ghostd`; UI Controller vive en `ghostd` (estado) y en `ghost-ui` (dibujo); `ghostctl` es el cliente de los atajos.

| Módulo | Qué hace | Fuera de su alcance |
| --- | --- | --- |
| **Ghost Core** | Arranca y supervisa los demás módulos; bus de eventos interno; configuración; socket IPC versionado con `ghost-ui` y `ghostctl`; **puerta de privacidad** (pausar y reanudar captura, envíos y generaciones); registro local | Lógica de captura, de compatibilidad o de IA. No interpreta eventos, solo los enruta y aplica órdenes |
| **Capture Observer** | Lee el socket2 de Hyprland (`screencastv2`) y el registro de PipeWire (nodo `xdg-desktop-portal-hyprland`); mantiene la máquina de estados de P0c; publica `Observacion`; informa su salud y su cobertura | Decidir si algo es compatible o peligroso; identificar la reunión; leer contenido de pantalla o audio; detectar KMS o hardware |
| **Capture Policy** | Convierte cada `Observacion` en una `Valoracion` usando la matriz de compatibilidad (versionada y con evidencia) y la configuración del usuario; decide qué acciones están permitidas | Observar el sistema; ejecutar acciones; mostrar textos (solo da un identificador de mensaje) |
| **UI Controller** | Estado de visibilidad (visible/oculta) y de cada superficie; ejecuta ocultar/mostrar; recibe atajos vía `ghostctl`; muestra el indicador de captura sin robar foco; ejecuta el auto-ocultado si la política lo permite y el usuario lo activó | Decidir compatibilidad; contenido de IA; la captura de audio |
| **AI / Context Engine** | Captura de audio (PipeWire), VAD, eco; sesiones con proveedores (ADR-0002); coordinador de solicitudes; contexto y transcripción; historial | Estado de captura de pantalla (no lo recibe); decidir pausas por su cuenta (obedece a la puerta de privacidad del Core) |

## 2. Interfaces y contratos

Todos los mensajes llevan `version` (entero; esta es la 1) y marcas `t_mono_ms` (reloj monótono, para ordenar) y `t_pared` (para registros). Un consumidor que recibe una versión mayor que la que conoce la trata como `indeterminado` y lo registra.

### 2.1 Capture Observer

**Entradas.** Eventos `screencastv2>>A,TIPO,NOMBRE` del socket2; cambios del registro de PipeWire (suscripción, no sondeo; el sondeo de 0,25 s de P0c era solo del prototipo); `version_hyprland` al arrancar y cuando cambie.

**Salida: `Observacion`**, publicada en cada cambio de estado, de tipos o de salud, y como nota sin cambio de estado.

| Campo | Valores | Notas |
| --- | --- | --- |
| `estado` | `sin_transmision`, `pendiente`, `captura_sin_portal`, `portal_sin_actividad`, `transmitiendo`, `pausada`, `terminada`, `indeterminado` | Los siete primeros como en P0c. `indeterminado` es nuevo: una señal no está disponible |
| `tipos` | lista de `window`, `workspace`, `monitor`, `region` | Solo sesiones confirmadas; en `pausada`/`terminada`, las últimas conocidas |
| `sesiones` | lista de `{id, tipo}` | `id` = HMAC del nombre con una clave aleatoria por arranque; nunca el título |
| `consumidores` | lista de nombres de aplicación | **Auxiliar.** No identifica la reunión ni la app que inició la captura |
| `notas` | p. ej. `{clase: captura_superpuesta, tipo, duracion_ms}` | No cambian estado ni tipos |
| `salud` | `{hyprland: ok\|desconectado\|desconocido, pipewire: ok\|desconectado, version_hyprland}` | Cualquier valor distinto de `ok` fuerza `estado = indeterminado` |
| `causa` | texto corto | Para registro y depuración |

**Cobertura (`capacidades()`).** Lista estática de lo que observa (`screencopy de Hyprland`, `portal de Hyprland`) y de lo que **no** puede observar (`KMS/DRM directo`, `cámara o hardware externo`, `otra máquina`, `apps que no usen Hyprland ni el portal`). La UI la muestra en la pantalla de privacidad; la política la usa para no afirmar de más.

**Parámetros.** `gracia` = 2 s, `histéresis` = 1,5 s (provisionales, de P0c).

**Errores.** `SocketHyprlandPerdido`, `PipeWireNoDisponible`, `EventoDesconocido` (formato de evento que no reconoce: se registra sin datos del nombre y se ignora), `VersionNoSoportada`. Ninguno detiene a `ghostd`: el observador se reconecta con espera creciente y mientras tanto publica `indeterminado`.

**Dependencias.** Socket2 de Hyprland, PipeWire. Nada más.

### 2.2 Capture Policy

**Entradas.** `Observacion`, `MatrizCompatibilidad`, configuración del usuario.

**`MatrizCompatibilidad`.** Archivo de datos versionado. Cada fila: `{rango_hyprland, tipo, ghost_en_captura, grado_evidencia, fuente}`. Grados: `en_vivo` (probado en el hardware real), `laboratorio` (sesión anidada o repetición), `codigo` (deducido del código fuente), `ninguna`. Filas iniciales:

| Hyprland | Tipo | Ghost en la captura | Evidencia |
| --- | --- | --- | --- |
| 0.56.x | `window` | oculto | `en_vivo`, P0a (Meet/Firefox) |
| 0.56.x | `monitor` | recuadro negro | `en_vivo`, P0a |
| 0.56.x | sin portal (screencopy) | recuadro negro | `en_vivo`, P0a (`grim`) |
| 0.57.x | `workspace` | oculto | `laboratorio`, P0b (anidado) |
| 0.57.x | `monitor`, `region` | recuadro negro | `codigo`, P0b |
| 0.57.x | `window` | oculto | `codigo` (sin probar) |
| otra | cualquiera | desconocido | `ninguna` |

**Salida: `Valoracion`.**

| Campo | Valores |
| --- | --- |
| `nivel` | `sin_transmision_detectada`, `compatible`, `advertencia`, `pausada`, `indeterminado` |
| `ghost_en_captura` | `oculto`, `recuadro_negro`, `desconocido` |
| `evidencia` | `{grado, fuente}` de la fila usada |
| `mensaje_id` | identificador del texto que mostrará la UI |
| `acciones_permitidas` | subconjunto de `avisar`, `auto_ocultar`, `pausar_ia`, `restaurar_al_terminar`, filtrado por la configuración del usuario |
| `observacion_ref` | `t_mono_ms` de la observación de origen |

La política es una función pura: misma observación, matriz y configuración, misma valoración. No tiene errores propios; ante una entrada que no entiende devuelve `indeterminado`.

### 2.3 UI Controller

**Órdenes (IPC, desde `ghostctl` o `ghost-ui`).** `ocultar`, `mostrar`, `pausar_privacidad`, `reanudar_privacidad`, `estado`. Respuesta: `{ok, estado_visibilidad, estado_privacidad}` o `{error}`.

**Estado que conserva.** Visibilidad global, y por superficie: abierta, posición, tamaño, opacidad. Vive en `ghostd` (ADR-0001), así que sobrevive a un fallo de `ghost-ui`.

**Eventos que consume.** `Valoracion` (para el indicador y el auto-ocultado) y el estado de privacidad del Core.

**Eventos que emite.** `VisibilidadCambiada`, `AutoOcultado{motivo}`, `Restaurado`.

**Garantías.** `ocultar` desmapea todas las superficies sin animación ni confirmación, aunque `ghost-ui` no responda (en ese caso el Core termina `ghost-ui` y lo relanza oculto). Ningún cambio de indicador toma el foco del teclado.

**Errores.** `UiNoResponde` (se relanza), `SuperficieNoMapeable` (se registra; las demás siguen).

**Dependencias.** Toolkit pendiente de P1; layer-shell o reglas de Hyprland; atajos `bind` de Hyprland que llaman a `ghostctl`.

### 2.4 AI / Context Engine

Contratos de proveedores: ADR-0002 (`Transcriber`, `Generador`). Lo que añade esta versión:

- **Entrada de control:** `EstadoPrivacidad {activa | pausada}` del Core. En `pausada` cierra flujos de audio, cancela generaciones y no envía nada.
- **No recibe** `Observacion` ni `Valoracion`. Si el usuario configuró "pausar la IA al compartir", es el Core quien la pausa al recibir `acciones_permitidas ∋ pausar_ia`.
- **Salidas:** texto en streaming hacia la UI, estado de conexión, uso (tokens, minutos).
- **Errores:** los de ADR-0002; nunca afectan al observador, la política ni la visibilidad.

### 2.5 Ghost Core

- **Supervisión:** si un módulo de `ghostd` falla, lo reinicia; mientras tanto, el estado de captura publicado es `indeterminado`.
- **Puerta de privacidad:** única fuente del `EstadoPrivacidad`. La puede cambiar el usuario (atajo o UI) o una acción permitida por la política.
- **Configuración:** incluye las opciones de auto-ocultado, pausa de IA y restauración, todas desactivadas por defecto.
- **Registro:** local, sin títulos, sin contenido de audio ni de pantalla (ver sección 6).

## 3. Flujo entre módulos

```mermaid
flowchart LR
  HY[socket2 Hyprland] --> OBS[Capture Observer]
  PW[Registro PipeWire] --> OBS
  OBS -->|Observacion| POL[Capture Policy]
  MAT[(Matriz de compatibilidad)] --> POL
  CFG[(Configuración)] --> POL
  POL -->|Valoracion| CORE[Ghost Core]
  CORE -->|Valoracion| UIC[UI Controller]
  CORE -->|EstadoPrivacidad| AI[AI / Context Engine]
  CTL[ghostctl / atajos] -->|órdenes| CORE
  UIC -->|dibujar| UI[ghost-ui]
  AI -->|texto| UIC
  AUD[Audio PipeWire] --> AI
  AI <-->|audio, texto| PROV[(Proveedor de IA)]
```

| Información | Produce | Consume | Decide |
| --- | --- | --- | --- |
| Qué captura hay | Observer | Policy | Nadie (es un hecho observado) |
| Qué significa para Ghost | Policy | Core, UI Controller | Policy |
| Si se oculta la interfaz | Usuario o Policy (si está permitido) | UI Controller | Usuario (configuración) |
| Si se pausa la IA | Usuario o Policy (si está permitido) | AI Engine | Core, según configuración |
| Texto de la IA | AI Engine | UI Controller | AI Engine (coordinador) |

**Ejemplo 1: Meet comparte el monitor en 0.56.2.** Observer: `pendiente` → `transmitiendo [monitor]`, consumidor `firefox`. Policy: `advertencia`, `recuadro_negro`, evidencia `en_vivo P0a`. Si el usuario activó el auto-ocultado: UI Controller oculta sin animación; si no, solo cambia el indicador, sin foco.

**Ejemplo 2: `grim` durante esa transmisión.** Observer emite una nota `captura_superpuesta` y no cambia el estado (validado en P0c). Policy no cambia la valoración.

**Ejemplo 3: se pierde el socket2.** Observer: `indeterminado`, `salud.hyprland = desconectado`. Policy: `indeterminado`, `desconocido`. UI: indicador "estado desconocido". Los atajos siguen funcionando.

## 4. Política de captura

| Situación observada | Nivel | Ghost en la captura | Comportamiento por defecto | Con auto-ocultado activado |
| --- | --- | --- | --- | --- |
| `window` | `compatible` si hay evidencia `en_vivo` para esa versión; si no, `advertencia` | oculto | Indicador discreto | Nada |
| `workspace` | Igual que `window` (hoy solo `laboratorio`, así que `advertencia`) | oculto | Indicador discreto | Nada |
| `monitor` | `advertencia` | recuadro negro | Indicador visible | Ocultar |
| `region` | `advertencia` | recuadro negro | Indicador visible | Ocultar |
| Varios tipos | El peor de ellos | El peor | Según el peor | Según el peor |
| `pendiente` (< 2 s) | Sin cambio respecto al anterior | — | Nada | Nada |
| `captura_sin_portal` | `advertencia` | recuadro negro (screencopy) | Indicador; las capturas más cortas que la gracia solo se registran | Ocultar solo si dura más que la gracia |
| `portal_sin_actividad` | `indeterminado` | desconocido | Indicador "estado desconocido" | Ocultar si el usuario eligió "ocultar ante la duda" |
| `pausada` | `pausada` | el del último tipo | Mantener el estado actual de Ghost | Mantener oculto |
| `terminada` | `sin_transmision_detectada` | — | Indicador vuelve a reposo | Restaurar solo si el usuario lo activó |
| `sin_transmision` | `sin_transmision_detectada` | — | Ningún aviso | — |
| `indeterminado` | `indeterminado` | desconocido | Ver sección 5 | Ver sección 5 |
| Mecanismos no observables (KMS, hardware, otra máquina) | No existe estado en vivo | — | Aviso permanente en la pantalla de privacidad y al primer uso | — |

Reglas de redacción: `sin_transmision_detectada` se muestra como "No detecto ninguna transmisión por Hyprland ni por el portal", nunca como "no te están grabando". `compatible` se muestra como "Esta transmisión no debería mostrar a Ghost (probado en …)", con la fuente. El consumidor (`firefox`, `obs`, …) puede aparecer como dato ("capturando: firefox"), nunca como "reunión de Meet".

## 5. Degradación segura

| Fallo o duda | Qué ve el usuario | Qué hace Ghost |
| --- | --- | --- |
| Socket2 perdido o Hyprland reiniciado | "Estado de captura desconocido" | Reconecta con espera creciente; `indeterminado` hasta reconectar |
| PipeWire no disponible | Igual | Igual; además la IA pierde el audio (lo informa por su lado) |
| Versión de Hyprland sin filas en la matriz (p. ej. tras un `dnf upgrade`) | "Versión de Hyprland sin verificar" | Toda transmisión es `advertencia`; nunca `compatible` |
| Mensaje con versión desconocida | "Estado desconocido" | `indeterminado` y registro |
| Observer o Policy caídos | "Estado desconocido" | El Core los reinicia |
| `ghost-ui` colgada | Nada (si estaba oculta) o la UI desaparece | El Core la termina y la relanza en el último estado de visibilidad; si se pidió `ocultar`, la relanza oculta |
| Proveedor de IA caído | Estado de conexión en el panel | Ningún efecto sobre captura ni visibilidad |
| Cualquier caso no previsto | "Estado desconocido" | `indeterminado` |

En `indeterminado`, por defecto Ghost **no** se oculta solo (ocultarse durante una reunión sin motivo también es un fallo), pero muestra el estado en el indicador. El usuario puede elegir "ocultar ante la duda". Los atajos de ocultar y pausar no dependen de nada de esta tabla.

## 6. Privacidad

| Módulo | Puede observar | Puede conservar | Puede transmitir fuera del equipo |
| --- | --- | --- | --- |
| Capture Observer | Eventos `screencastv2` (incluido el título de la ventana compartida, solo en memoria y el tiempo justo para calcular el HMAC); nodos y enlaces de PipeWire (nombres de aplicación) | Nada en disco por sí mismo | Nada |
| Capture Policy | `Observacion`, matriz, configuración | Nada | Nada |
| UI Controller | Estado de visibilidad, valoraciones, texto de IA | Posiciones y tamaños de superficies (configuración) | Nada |
| AI / Context Engine | Audio de sistema y micrófono mientras la privacidad esté activa; capturas de pantalla solo si el usuario las pide | Transcripciones e historial solo si el usuario lo activa | Audio, transcripción, contexto y capturas autorizadas al proveedor configurado. **Nunca** el estado de captura |
| Ghost Core | Todo lo que enruta | Registro local: estados, tipos, ids HMAC, consumidores, errores. Sin títulos, audio ni imágenes. Retención propuesta: 7 días | Nada |

El HMAC con clave por arranque sustituye al SHA-256 sin clave de P0c: con un hash sin clave, un título corto se podría adivinar probando títulos comunes.

## 7. Pruebas de aceptación

Cada contrato se acepta cuando pasan sus pruebas; las de tipo "vivo" se repiten en el hardware real con la versión de Hyprland correspondiente.

| # | Contrato | Criterio verificable | Tipo |
| --- | --- | --- | --- |
| A1 | Observer | Las 17 pruebas de P0c pasan contra la implementación nueva | Automática |
| A2 | Observer | La repetición de los registros de P0a, P0b y P0c (`evidencia/`) produce la misma secuencia de estados y tipos que el prototipo | Automática (regresión) |
| A3 | Observer | Cortar el socket2 simulado produce `indeterminado` en menos de 1 s y vuelve al estado real al reconectar | Automática |
| A4 | Observer | Ningún registro ni mensaje contiene el título de una ventana compartida (búsqueda del título en todas las salidas tras compartir una ventana con título conocido) | Automática y vivo |
| A5 | Observer | `capacidades()` declara KMS, hardware externo y otra máquina como no observables | Automática |
| A6 | Policy | Cada fila de la sección 4 tiene una prueba: entrada → nivel, `ghost_en_captura` y acciones esperadas | Automática |
| A7 | Policy | Con una versión de Hyprland ausente de la matriz, ninguna entrada produce `compatible` | Automática |
| A8 | Policy | Ningún `mensaje_id` corresponde a un texto que afirme protección total (revisión de la tabla de textos) | Revisión |
| A9 | UI Controller | `ghostctl ocultar` desmapea todas las superficies en menos de 100 ms (umbral provisional), con `ghost-ui` sin foco y también colgada | Vivo |
| A10 | UI Controller | Un cambio de indicador o un auto-ocultado no cambia la ventana activa (`activewindow` igual antes y después) | Vivo |
| A11 | UI Controller | Tras matar `ghost-ui` estando oculta, vuelve oculta y con el mismo estado de superficies | Vivo |
| A12 | AI Engine | Con la privacidad en `pausada`, no sale ningún paquete hacia el proveedor (proveedor simulado que registra peticiones) | Automática |
| A13 | AI Engine | Ninguna petición al proveedor contiene campos de `Observacion` o `Valoracion` | Automática |
| A14 | Core | Matar el Observer no afecta a los atajos ni a la IA; el estado publicado es `indeterminado` hasta que se reinicia | Automática |
| A15 | Integración | Las pruebas en vivo de P0c (ventana, monitor, cambio de fuente, arranque rápido, selector cancelado, `grim` durante monitor, `wf-recorder`) dan la valoración de la sección 4 | Vivo |

## 8. Incertidumbres de Hyprland 0.57 en hardware real

Se mantienen abiertas hasta probarlas en el hardware real, sin migrar el sistema principal:

- Que compartir `workspace` oculte a Ghost con DRM real (solo visto en sesión anidada).
- La pausa por cambio de workspace (`screencastv2>>0` con el nodo vivo) con DRM real.
- El tipo `region` en el evento (solo leído en el código).
- Que compartir `window` siga ocultando a Ghost (sin probar en 0.57).
- Que XDPH 1.5 devuelva `source_type=VIRTUAL` sin romper Brave, Zoom o Discord (solo probado con Firefox).
- Qué paquete se usará: esperar a que `mineiro` publique 0.57 o migrar a `sdegler` (arrastra toda la familia libhyprutils).

Hasta entonces, la matriz marca esas filas como `laboratorio` o `codigo`, y la política no las da por `compatible`.

## 9. Decisiones pendientes

| # | Decisión | Opciones | Propuesta | Depende de |
| --- | --- | --- | --- | --- |
| D1 | Grado de evidencia mínimo para `compatible` | Solo `en_vivo` / también `laboratorio` | Solo `en_vivo` | Revisión |
| D2 | Comportamiento en `indeterminado` | No ocultar / ocultar / preguntar al primer uso | No ocultar por defecto; opción "ocultar ante la duda" | Revisión |
| D3 | Auto-ocultado ante `monitor`/`region` por defecto | Activado / desactivado | Desactivado; ofrecerlo en el primer uso | Revisión |
| D4 | Restaurar al terminar la transmisión | Sí / no / preguntar | No por defecto (lo pide la especificación) | Revisión |
| D5 | Pausar la IA al compartir | Nunca / al auto-ocultar / siempre | Configurable, desactivado por defecto | Revisión |
| D6 | Captura sin portal breve: ¿avisar? | Registrar solamente / avisar | Solo registrar si dura menos que la gracia | Revisión |
| D7 | Tercera señal por procesos de captura (`gsr-kms-server`, `wf-recorder`, `obs`) | No / solo informativa | No implementar todavía | Revisión |
| D8 | Versión de Hyprland soportada | 0.56 / 0.57 con `sdegler` / esperar a `mineiro` | Diseñar para ambas con la matriz; decidir tras probar 0.57 en hardware | P0b, prueba en hardware |
| D9 | Toolkit de UI | Tauri / Qt-QML / Quickshell | Pendiente | P1 (Toolbox sin autorizar) |
| D10 | Retención del registro local | 0 / 7 / 30 días | 7 días | Revisión |
| D11 | Umbral de latencia de `ocultar` | 50 / 100 / 200 ms | 100 ms provisional | P1 |
| D12 | Gracia (2 s) e histéresis (1,5 s) | Fijas / configurables | Fijas por ahora, revisables con más sesiones | Uso real |
| D13 | Cancelación de eco en producción | Módulo temporal (P2b) / recomendar auriculares / ambas | Pendiente | P2c |
| D14 | Formato del IPC | JSON por líneas / binario | JSON por líneas, versionado | Revisión |
