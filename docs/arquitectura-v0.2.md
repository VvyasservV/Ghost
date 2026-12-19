# Arquitectura v0.2 de Ghost: módulos y contratos

- Estado: **borrador para revisión, tercera versión.** Define responsabilidades y contratos; no autoriza implementar nada.
- Fecha: 2026-12-17
- Sustituye: los límites entre módulos de la arquitectura v0.1 (`GHOST_CONTEXT.md`, sección 5.6). El resto de la v0.1 sigue vigente mientras no se contradiga con este documento.
- Se apoya en: ADR-0001 (procesos `ghostd`, `ghost-ui`, `ghostctl`), ADR-0002 (proveedores de IA), P0a, P0b, P0c y P2.
- Cambios de la segunda y la tercera versión: sección 10.

Restricciones de esta fase: no se modifica código ni configuración del sistema, no se instalan paquetes, no se actualiza Hyprland y no se integra el prototipo P0c. Los tipos que aparecen abajo describen contratos; no son código.

## 0. Principios

1. **Ghost no promete invisibilidad universal.** Solo puede afirmar lo que sus señales observan. Hay mecanismos que no dejan rastro en ellas (captura KMS, comprobada en P0c; cámaras o hardware externo; grabación desde otra máquina), y la arquitectura no depende de que todos respeten `no_screen_share`. Ningún texto, estado ni icono de Ghost puede decir "estás protegido" o "nadie te ve".
2. **Observar, clasificar y decidir son tres pasos separados.** El observador informa lo que ve; la política decide qué significa; la interfaz lo comunica. Ninguna capa salta a otra.
3. **Ante la duda, el estado es "no sé", nunca "todo bien".** Si una señal falla o la combinación no tiene evidencia, el resultado es `indeterminado` o `advertencia`, no `compatible`.
4. **Los controles manuales no dependen de la detección.** Ocultar, mostrar y pausar la privacidad funcionan aunque el observador, la política, la IA o la UI hayan fallado.
5. **No interrumpir la reunión.** Ningún aviso roba el foco, suena ni abre ventanas nuevas.
6. **El estado de captura no sale del equipo.** Ni se envía al proveedor de IA ni se registra con títulos de ventanas.
7. **La evidencia tiene fecha, versión y alcance.** Cada afirmación de compatibilidad cita la prueba y la combinación exacta en la que se hizo (Hyprland, XDPH, aplicación, modo, backend, sesión). Una combinación no hereda el resultado de otra.
8. **Detectar no es verificar lo que ve el receptor.** Que el observador clasifique bien una captura no dice nada de la imagen que recibe un tercero. El efecto visual solo se afirma con una prueba que mire esa imagen.

## 1. Módulos y responsabilidades

Los cinco módulos se reparten en los procesos de ADR-0001: Core, Capture Observer, Capture Policy y AI/Context Engine viven en `ghostd`; UI Controller vive en `ghostd` (estado) y en `ghost-ui` (dibujo); `ghostctl` es el cliente de los atajos.

| Módulo | Qué hace | Fuera de su alcance |
| --- | --- | --- |
| **Ghost Core** | Arranca y supervisa los demás módulos; bus de eventos interno; configuración; socket IPC versionado con `ghost-ui` y `ghostctl`; **puerta de privacidad** (pausar y reanudar captura, envíos y generaciones); registro local | Lógica de captura, de compatibilidad o de IA. No interpreta eventos, solo los enruta y aplica órdenes |
| **Capture Observer** | Lee el socket2 de Hyprland (`screencastv2`) y el registro de PipeWire (nodo `xdg-desktop-portal-hyprland`); mantiene la máquina de estados heredada de P0c; publica `Observacion` con la salud de cada fuente y la confianza; declara su cobertura | Decidir si algo es compatible; identificar la reunión; leer contenido de pantalla o audio; detectar KMS o hardware |
| **Capture Policy** | Convierte cada `Observacion` en una `Valoracion` con la matriz de compatibilidad y la configuración del usuario; decide qué acciones están permitidas y en qué fase | Observar el sistema; ejecutar acciones; redactar textos (solo da un identificador de mensaje) |
| **UI Controller** | Estado de visibilidad (visible/oculta) y de cada superficie; ejecuta ocultar/mostrar; recibe atajos vía `ghostctl`; muestra el indicador de captura sin robar foco; ejecuta el auto-ocultado si la política lo permite y el usuario lo activó | Decidir compatibilidad; contenido de IA; la captura de audio |
| **AI / Context Engine** | Captura de audio (PipeWire), VAD, eco; sesiones con proveedores (ADR-0002); coordinador de solicitudes; contexto y transcripción; historial | Estado de captura de pantalla (no lo recibe); decidir pausas por su cuenta (obedece a la puerta de privacidad del Core) |

## 2. Interfaces y contratos

Todos los mensajes llevan `version` (entero; esta es la 1) y marcas `t_mono_ms` (reloj monótono, para ordenar) y `t_pared` (para registros). Un consumidor que recibe una versión mayor que la que conoce la trata como `indeterminado` y lo registra.

### 2.1 Capture Observer

**Entradas.** Eventos `screencastv2>>A,TIPO,NOMBRE` del socket2; cambios del registro de PipeWire (suscripción, no sondeo; el sondeo de 0,25 s de P0c era solo del prototipo); `version_hyprland` y `version_xdph` al arrancar y cuando cambien.

**Salida: `Observacion`**, publicada en cada cambio de estado, de tipos, de salud o de confianza, y como nota sin cambio de estado.

| Campo | Valores | Notas |
| --- | --- | --- |
| `estado` | `sin_transmision`, `pendiente`, `captura_sin_portal`, `portal_sin_actividad`, `transmitiendo`, `pausada`, `terminada`, `sesion_sin_confirmar`, `portal_sin_confirmar`, `indeterminado`, `inicializando` | Los siete primeros como en P0c. Los tres siguientes son nuevos y describen observaciones parciales (ver abajo). `inicializando`: ver "Arranque, reinicio y reanudación" |
| `fase` | `provisional`, `confirmada` | `provisional` desde el primer evento 1 hasta que aparece el nodo del portal o vence la gracia. Si el nodo ya esperaba, la sesión nace `confirmada` con el evento 1 (R-D15b) |
| `asociacion` | `temporal`, `incierta` (por sesión de portal) | Cómo se asoció el nodo con la sesión: `temporal` con un solo candidato de cada lado en el instante de asociar; `incierta` con más candidatos, pareja rota o un segundo evento 1 dentro de la gracia. Ninguna señal vincula hoy nodo y sesión ([ADR-0003](adr/0003-auto-ocultado.md), R-D15b) |
| `tipos` | lista de `window`, `workspace`, `monitor`, `region` | Sesiones confirmadas; en `pausada`/`terminada`, las últimas conocidas. Se conservan aunque falle una fuente |
| `tipos_provisionales` | ídem | Sesiones de la fase provisional y candidatas a captura superpuesta |
| `sesiones` | lista de `{id, tipo, aperturas, t_evento1_mono_ms}` | Ver "Identificadores de sesión". `t_evento1_mono_ms`: instante del primer evento 1 de la sesión, con reloj monotónico (el mismo para todos los módulos de `ghostd`) |
| `consumidores` | lista de `Consumidor` (ver abajo) | **Auxiliar.** No identifica la reunión ni con certeza la app que inició la captura |
| `notas` | p. ej. `{clase: captura_superpuesta, tipo, duracion_ms}` | No cambian estado ni tipos |
| `salud` | `{hyprland: ok\|desconectado\|desconocido, pipewire: ok\|desconectado\|desconocido}` | Por fuente |
| `confianza` | `completa`, `parcial`, `nula` | Salud de las fuentes: `completa`: las dos `ok`; `parcial`: una; `nula`: ninguna |
| `cobertura_actividad` | `completa`, `incompleta` | Si el Observer conoce todas las capturas de Hyprland que siguen activas. Es independiente de `confianza`: las dos fuentes pueden estar sanas y la cobertura ser incompleta. Ver "Arranque, reinicio y reanudación" |
| `hyprland_observado_desde` | instante `CLOCK_BOOTTIME` | Desde cuándo el socket2 de la instancia actual está conectado sin interrupción. Ídem |
| `pipewire_observado_desde` | instante `CLOCK_BOOTTIME` | Desde cuándo la suscripción al registro de PipeWire está activa sin interrupción. Ídem |
| `observacion_continua_desde` | instante `CLOCK_BOOTTIME` | Continuidad conjunta: el más reciente de los dos anteriores. Ídem |
| `entorno` | `{version_hyprland, version_xdph, parche_captura: activo\|ausente\|desconocido, sesion: real\|anidada\|desconocida}` | Para la búsqueda en la matriz. `version_hyprland` es la versión y el *release* del paquete, y `parche_captura` sigue la dimensión de D16a (ADR-0004, R-A aprobada: `activo` solo con una señal del compositor observado, así que el parche v2 da `desconocido`). `sesion` sale de `hyprctl status` con la señal validada técnicamente para Fedora 45 + Hyprland 0.56.2 en este equipo (`drm` → `real`, `wayland` → `anidada`; ADR-0004, D16d); cualquier otro caso, `desconocida`. Nunca se supone `real` |
| `parametros` | `{gracia_ms, histeresis_ms}` | Valores vigentes (D12). La Policy los usa tal cual; no tiene copias propias (ADR-0003, E1) |
| `causa` | texto corto | Para registro y depuración |

**`Consumidor`.** Cada campo lleva su origen: `observado` (leído tal cual de PipeWire o Hyprland), `inferido` (deducido con un paso adicional) o `no_disponible`.

| Campo | Origen | Fuente | Persistencia |
| --- | --- | --- | --- |
| `nombre` | observado | `node.name` del nodo consumidor y `application.name` de su cliente (los declara la app) | Puede registrarse |
| `binario` | observado | `application.process.binary` del cliente (lo declara la app) | Puede registrarse |
| `app_id_portal` | observado o `no_disponible` | `pipewire.access.portal.app_id` del cliente (lo asigna el portal) | Puede registrarse |
| `pid` | observado | Proceso de la app: `application.process.id` (lo declara la app), aceptado solo si su binario o su sandbox coinciden con la ficha del `app_id`; en un Flatpak se resuelve por `NSpid`. `pipewire.sec.pid` (lo da el núcleo) es el proceso del portal y solo confirma que la conexión pasó por él (ADR-0004, D16c). Toda lectura de `/proc` se ata al par (PID, instante de arranque) | **Solo en memoria**: nunca en registros ni mensajes persistentes |
| `version_app` | inferido, `no_disponible` | RPM: `/proc/PID/exe` → `rpm -qf`. Flatpak: `flatpak info`, si el `app-commit` de la instancia coincide con el instalado. `no_disponible` si la app se actualizó estando abierta (ADR-0004, D16c) | Puede registrarse |
| `backend` | inferido, `no_disponible` o `contradictorio` (`wayland`, `xwayland`) | Ventanas de `hyprctl clients` cuyo `pid` está en la cadena de padres de la misma app (ADR-0004, D16c) | Puede registrarse |
| `identificacion` | `identificada`, `parcial`, `contradictoria`, `no_identificada` | Niveles de ADR-0004, D16c. Solo `identificada` permite buscar filas | Puede registrarse (sin el PID) |

**Observaciones parciales.** Si una fuente falla, el observador conserva lo que sabe de la otra en lugar de descartarlo:

| Hyprland | PipeWire | Estado | Qué se conserva |
| --- | --- | --- | --- |
| `ok`, con sesión activa | caído | `sesion_sin_confirmar` | Tipos y sesiones de Hyprland; no se sabe si hay portal |
| caído | `ok`, con nodo del portal | `portal_sin_confirmar` | Nodos y consumidores; los últimos tipos conocidos, marcados como no actualizados |
| `ok`, sin sesión | caído | `indeterminado` | Que Hyprland no informa sesiones (pero el portal no se puede comprobar) |
| caído | caído | `indeterminado` | Los últimos tipos conocidos, marcados como no actualizados |

**Identificadores de sesión.** `id` = HMAC-SHA256 del par `tipo,nombre` con una clave aleatoria generada en cada arranque, que nunca se guarda. Propiedades del identificador:

- Es temporal: solo sirve dentro del proceso actual y no se reutiliza entre arranques.
- No identifica de forma única una ventana: dos sesiones con el mismo tipo y nombre (dos `grim` del mismo monitor, dos ventanas con el mismo título) comparten `id`.
- Por eso cada `id` lleva un contador `aperturas`: la sesión solo se cierra cuando llegan tantos 0 como 1 (comportamiento validado en vivo en P0c).
- No es una identidad de seguridad ni sirve para correlacionar entre registros.

**Cobertura (`capacidades()`).** Lista estática de lo que observa (`screencopy de Hyprland`, `portal de Hyprland`) y de lo que **no** puede observar (`KMS/DRM directo`, `cámara o hardware externo`, `otra máquina`, `apps que no usen Hyprland ni el portal`). La UI la muestra en la pantalla de privacidad; la política la usa para no afirmar de más.

**Parámetros.** `gracia` = 2 s, `histéresis` = 1,5 s (provisionales, de P0c). La gracia es el plazo máximo para clasificar una sesión como "sin portal"; la confirmación llega antes en cuanto aparece el nodo (de unos milisegundos a 400 ms en P0a, P0c y R1–R2). Si el nodo llega antes que el evento (Discord, Zoom en `window`), la sesión nace confirmada con el evento 1 ([ADR-0003](adr/0003-auto-ocultado.md), R-D15b, aprobada).

**Arranque, reinicio y reanudación.** Al arrancar, tras un reinicio del Observer y tras reanudar el equipo de una suspensión, el Observer publica `inicializando` con `confianza = nula` y no publica `sin_transmision` hasta reconciliar sus fuentes:

1. el socket2 de Hyprland está conectado;
2. ha leído el registro completo de PipeWire (la sincronización inicial ha terminado), así que conoce todos los nodos del portal que existen.

Lo que esta reconciliación no recupera: en 0.56.2, `hyprctl` no tiene ninguna consulta de capturas activas (comprobado en solo lectura con la lista de comandos y `hyprctl status`, 2026-12-17), y el socket2 solo informa cambios. Las transmisiones por el portal se recuperan por su nodo; una captura sin portal (screencopy, como `wf-recorder`) que empezó antes del reinicio no se puede ver, igual que KMS (principio 1). Por eso se distinguen tres cosas que no son equivalentes:

| Concepto | Campo | Qué garantiza |
| --- | --- | --- |
| Salud de las fuentes | `confianza` | Que Hyprland y PipeWire están conectados y responden |
| Cobertura real | `cobertura_actividad` | Si el Observer conoce todas las capturas de Hyprland que siguen activas |
| Continuidad de la observación | `hyprland_observado_desde`, `pipewire_observado_desde` y su conjunta `observacion_continua_desde` | Desde qué instante (`CLOCK_BOOTTIME`) el Observer observa sin interrupción **las dos** fuentes: ve toda captura que empiece después, tanto sus eventos de Hyprland como su nodo del portal |

Reglas de `cobertura_actividad`:

- Es `completa` solo si el Observer vio la instancia actual de Hyprland desde su inicio. En la práctica casi nunca puede afirmarlo: `ghostd` arranca después de Hyprland y entre los dos pudo empezar una captura sin portal que no se verá. Por eso es `incompleta` en el primer arranque, tras un reinicio del Observer o de `ghostd` y tras perder el socket. El Observer no la promueve a `completa` sin una señal que lo demuestre: ni el paso del tiempo ni un 0 de una sesión desconocida (que se registra y se ignora) bastan.
- Con `sin_transmision`, `completa` da una ausencia **confirmada** (dentro de lo que cubren las dos señales: KMS sigue fuera, principio 1) e `incompleta` una ausencia solo **observable**: no hay sesiones conocidas, pero puede seguir activa una captura sin portal anterior a `observacion_continua_desde`.

Reglas de continuidad:

- `hyprland_observado_desde` se fija al reconciliar tras conectar el socket2: en el primer arranque, tras un reinicio del Observer y tras recuperar un socket perdido.
- `pipewire_observado_desde` se fija cuando termina la sincronización inicial del registro de PipeWire: en el primer arranque, tras un reinicio del Observer y tras reconectar con PipeWire (por ejemplo, si se reinicia el servicio). Mientras PipeWire está desconectado, una captura por el portal puede empezar y terminar sin que su nodo llegue a verse, aunque el socket2 siga conectado.
- `observacion_continua_desde` es el más reciente de los dos: se reinicia cuando **cualquiera** de las fuentes pierde continuidad. Es el único valor que usa D15.
- Una suspensión no cambia ninguno si las dos conexiones siguieron abiertas: el proceso estaba congelado, igual que Hyprland y PipeWire, y no se pierden eventos. Si alguna se cerró, su marca se fija de nuevo al reconectar.
- Al cambiar la instancia de Hyprland (nueva `HYPRLAND_INSTANCE_SIGNATURE`), `hyprland_observado_desde` se fija de nuevo y el Observer lo informa como evento propio (`instancia_nueva`): las capturas por screencopy pertenecen al compositor y las de la instancia anterior terminaron con él. Para las capturas por el portal se infiere lo mismo, porque XDPH captura a través del compositor, pero no está verificado: el evento `instancia_nueva` no dice nada sobre ellas, y el estado del portal se sigue determinando solo por la presencia de su nodo en PipeWire. Entre el arranque de la instancia nueva y la reconexión del socket2 pudo empezar una captura sin portal que no se puede consultar, así que un cambio de instancia nunca levanta por sí solo una anulación (ADR-0003, D15d).

La Policy no necesita una cobertura `completa` para D15. Lo que usa es si hubo un **hueco de observación durante la actividad**: `observacion_continua_desde` (la continuidad conjunta de las dos fuentes) posterior al inicio de la actividad en curso (ADR-0003, D15d). En el primer arranque no hay actividad anterior ni anulación que conservar, así que la política actúa sobre las sesiones nuevas que observa sin afirmar nada sobre capturas anteriores.

**Errores.** `SocketHyprlandPerdido`, `PipeWireNoDisponible`, `EventoDesconocido` (formato que no reconoce: se registra sin el nombre y se ignora), `VersionNoSoportada`. Ninguno detiene a `ghostd`: el observador se reconecta con espera creciente y mientras tanto publica la observación parcial que corresponda.

**Dependencias.** Socket2 de Hyprland, PipeWire. Nada más.

### 2.2 Capture Policy

**Entradas.** `Observacion`, `MatrizCompatibilidad`, configuración del usuario.

**`MatrizCompatibilidad`.** Archivo de datos versionado. Cada fila describe **una combinación probada** y su resultado:

Cada dimensión se clasifica según cómo la conoce Ghost en tiempo de ejecución. La clasificación sale de una inspección de solo lectura de `pw-dump` durante una transmisión de ventana con Meet en Firefox (2026-12-17); no se infiere ningún campo que no apareciera.

| Dimensión | Ejemplo | Clase | Fuente y límites |
| --- | --- | --- | --- |
| Hyprland | 0.56.2 | Observable | `hyprctl version` |
| XDPH | 1.4.1 | Observable | Versión del paquete (`rpm -q`) o `--version` del binario |
| Modo | `window` | Observable | Evento `screencastv2` |
| Aplicación | `firefox` | Observable | Cliente del nodo consumidor enlazado al nodo del portal de la sesión. Debe estar en nivel `identificada` (ADR-0004, D16c): conexión abierta por el portal, `app_id` del portal y proceso de la app con binario o sandbox coherentes con una ficha confirmada. `application.name` y `application.process.binary` los declara la propia app y nunca identifican por sí solos |
| Versión de la aplicación | 160 | Inferible | PipeWire no la expone. RPM: proceso de la app → `/proc/PID/exe` → `rpm -qf` (`firefox-160.0-1.fc45`). Flatpak: `flatpak info` con el commit comprobado. AppImage y otras: `no_disponible` (ADR-0004, D16c) |
| Backend de la aplicación | Wayland | Inferible | PipeWire no lo expone. `window.x11.display` **no sirve**: aparece también en XDPH, que es nativo de Wayland (es la variable `DISPLAY`). Ventanas cuyo `pid` está en la cadena de padres de la misma app (ADR-0004, D16c); sin ventana, `no_disponible`; ventanas con backend distinto, `contradictorio` |
| Sesión | real (Zenbook, DRM) / anidada | Inferible, validada técnicamente en este entorno | `hyprctl status`: `drm` → `real`, `wayland` → `anidada`, otro valor o fallo → `desconocida` (ADR-0004, D16d). El nombre de las salidas no sirve |
| Sitio o reunión | Meet | No disponible | Ghost no lo conoce ni debe intentarlo |
| Ruta interna de captura de la app | — | No disponible | — |
| Resultado: `ghost_visible` | `no` | — | — |
| Resultado: `efecto_visual` | `omitido_sin_hueco` | — | — |
| Evidencia | `receptor`, P0a 2026-12-17, iPhone | — | — |

`media.name` de los nodos no se usa: puede contener títulos.

Grados de evidencia:

| Grado | Qué demuestra |
| --- | --- |
| `receptor` | Qué imagen recibió un tercero: un dispositivo independiente recibe la transmisión en el hardware real y se mira la imagen |
| `captura_local` | Qué imagen produjo una herramienta de captura concreta en el hardware real: se mide la imagen que generó (p. ej. los píxeles del PNG de `grim`). No dice nada de transmisiones por otras aplicaciones |
| `laboratorio` | Comportamiento en una sesión anidada o en una repetición |
| `codigo` | Comportamiento deducido del código fuente |
| `ninguna` | — |

**Regla de búsqueda** (propuesta D16, ADR-0004). Todas las dimensiones son obligatorias: Hyprland, XDPH, modo, aplicación (identificada), sesión, versión y backend de la app. Cada dato de la transmisión está conocido, `no_disponible` o `contradictorio`:

| Estado del dato | Efecto sobre una fila |
| --- | --- |
| Conocido y coincide | La dimensión no impide aplicarla |
| Conocido y no coincide | No se aplica: Firefox 160 en Wayland nunca valida Firefox en XWayland ni Firefox 161 |
| `no_disponible` | No se aplica |
| `contradictorio` | No se aplica, y se registra el motivo |

`no_disponible` y `contradictorio` se registran por separado, pero los dos impiden aplicar la fila. Toda fila declara todas sus dimensiones; una fila sin versión o sin backend no es válida. `sesion = desconocida` cuenta como no disponible e impide `compatible`. Sin fila aplicable, `ghost_visible` y `efecto_visual` son `desconocido` y el nivel es `advertencia` mientras no haya evidencia para esa combinación. No hay herencia entre aplicaciones, versiones del portal, backends ni sesiones.

**Filas registradas** (ADR-0004, aprobado el 2026-12-19). Todas declaran las dimensiones de D16a; las del sistema actual son las de 0.57.2:

| Hyprland (paquete) | Parche | XDPH | App (`app_id`) | Versión | Backend | Sesión | Modo | `ghost_visible` | `efecto_visual` | Evidencia |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.57.2-5.ghostp0d2 | `activo` | 1.5.0 | Firefox (`org.mozilla.firefox`) | 160 | `wayland` | `real` | `window` | `no` | `omitido_sin_hueco` | `receptor`, S1 |
| 0.57.2-5.ghostp0d2 | `activo` | 1.5.0 | Firefox (`org.mozilla.firefox`) | 160 | `wayland` | `real` | `monitor` | `no` | `omitido_sin_hueco` | `receptor`, P0d H4 |
| 0.57.2-5.ghostp0d2 | `activo` | 1.5.0 | Zoom (`us.zoom.Zoom`) | 7.2.5.6661 | `xwayland` | `real` | `window` | `no` | `omitido_sin_hueco` | `receptor`, S2 |
| 0.57.2-5.ghostp0d2 | `activo` | 1.5.0 | Zoom (`us.zoom.Zoom`) | 7.2.5.6661 | `xwayland` | `real` | `monitor` | `no` | `omitido_sin_hueco` | `receptor`, S3 |
| 0.57.2-5.ghostp0d2 | `activo` | 1.5.0 | Discord (`com.discordapp.Discord`) | 1.0.172 | `wayland` | `real` | `window` | `no` | `omitido_sin_hueco` | `receptor`, S4 |
| 0.57.2-5.ghostp0d2 | `activo` | 1.5.0 | Discord (`com.discordapp.Discord`) | 1.0.172 | `wayland` | `real` | `monitor` | `no` | `omitido_sin_hueco` | `receptor`, S5 |
| 0.56.2-4 | `ausente` | 1.4.1 | Firefox (`org.mozilla.firefox`) | 160 | `wayland` | `real` | `window` | `no` | `omitido_sin_hueco` | `receptor`, R1 |
| 0.56.2-4 | `ausente` | 1.4.1 | Firefox (`org.mozilla.firefox`) | 160 | `wayland` | `real` | `monitor` | `no` | `omitido_con_hueco` | `receptor`, R2 |
| 0.56.2-4 | `ausente` | 1.4.1 | Zoom (`us.zoom.Zoom`) | 7.2.5.6661 | `xwayland` | `real` | `window` | `no` | `omitido_sin_hueco` | `receptor`, R3 |
| 0.56.2-4 | `ausente` | 1.4.1 | Zoom (`us.zoom.Zoom`) | 7.2.5.6661 | `xwayland` | `real` | `monitor` | `no` | `omitido_con_hueco` | `receptor`, R4 |
| 0.56.2-4 | `ausente` | 1.4.1 | Discord (`com.discordapp.Discord`) | 1.0.172 | `wayland` | `real` | `window` | `no` | `omitido_sin_hueco` | `receptor`, R5 |
| 0.56.2-4 | `ausente` | 1.4.1 | Discord (`com.discordapp.Discord`) | 1.0.172 | `wayland` | `real` | `monitor` | `no` | `omitido_con_hueco` | `receptor`, R6 |

**Documentación, no filas aplicables:** las capturas por screencopy (`grim` en `monitor` dejó `omitido_con_hueco` en 0.56.2, `captura_local`, P0a caso 1; `grim` en región y `wf-recorder` sin evidencia), porque el Observer no puede identificar la herramienta; y compartir `workspace` en 0.57.2 sin parche (`omitido_sin_hueco`, `laboratorio`, P0b).

**Salida: `Valoracion`.**

| Campo | Valores | Notas |
| --- | --- | --- |
| `nivel` | `sin_transmision_detectada`, `compatible`, `advertencia`, `pausada`, `indeterminado` | |
| `ghost_visible` | `no`, `si`, `desconocido` | Solo `no` o `si` con una fila `receptor` aplicable (las filas `captura_local` son documentación, no aplicables) |
| `efecto_visual` | `visible`, `omitido_sin_hueco`, `omitido_con_hueco`, `desconocido` | Ídem. Invariante: `ghost_visible = si` ⇔ `visible`; `no` ⇔ `omitido_*`; `desconocido` ⇔ `desconocido` |
| `efecto_esperado` | mismos valores, o vacío | Lo que sugieren filas `laboratorio` o `codigo`. Se puede mostrar como "esperado, sin verificar"; nunca cuenta como verificado |
| `evidencia` | `{grado, fuente}` de la fila usada, o `ninguna` | |
| `fase` | `provisional`, `confirmada` | Copiada de la observación |
| `mensaje_id` | identificador del texto que mostrará la UI | |
| `acciones_permitidas` | subconjunto de `avisar`, `auto_ocultar`, `pausar_ia`, `restaurar_al_terminar`, filtrado por la configuración y la fase | |
| `observacion_ref` | `t_mono_ms` de la observación de origen | |

Reglas:
- Solo una fila de transmisión con evidencia `receptor` puede producir `nivel = compatible`, y solo con `confianza = completa` y `fase = confirmada`.
- Una fila `monitor` además necesita la prueba repetida con grabación de ADR-0004 (R-B). Sin ella da `advertencia`, con su `ghost_visible` y su `efecto_visual` intactos para D15a.
- Con `asociacion = temporal`, el nivel es como mucho `advertencia` salvo que una señal adicional vincule el nodo con la sesión; el `ghost_visible` y el `efecto_visual` de la fila siguen disponibles para D15a, marcados como estimados. Con `asociacion = incierta`, `nivel = indeterminado` y no se aplica ninguna fila (R-D15b, opción B).
- Las filas `captura_local` documentan lo que produjo una herramienta de screencopy (P0a caso 1). No son aplicables: una captura sin portal no tiene consumidor de PipeWire, así que el Observer no sabe qué herramienta la hace y la valoración es siempre `desconocido` (ADR-0004).
- Con `confianza = parcial` el nivel es como mucho `advertencia`; con `nula`, `indeterminado`.
- `efecto_visual = omitido_con_hueco` es `advertencia` aunque Ghost no se vea: el hueco negro delata que hay algo.

La valoración es una función pura: misma observación, matriz y configuración, misma valoración. No tiene errores propios; ante una entrada que no entiende devuelve `indeterminado`.

**Decisión de visibilidad (D15, [ADR-0003](adr/0003-auto-ocultado.md), aprobada como decisión documental).** El auto-ocultado necesita estado (actividad de captura, anulación manual, ocultación provisional, instantánea de ajustes) y plazos (la gracia de E1). Para no romper la determinación, es una máquina de estados con el tiempo como entrada explícita: `decidir(estado, valoracion, observacion, t_mono_ms) → (estado', ordenes, proximo_vencimiento_ms)`. No lee el reloj ni duerme: el Core la vuelve a llamar en `proximo_vencimiento_ms`. Es determinista: con el mismo estado y las mismas entradas da las mismas salidas, sin variables globales, sin leer el reloj del sistema y sin efectos secundarios (las órdenes las ejecuta el UI Controller). Es idempotente gracias a tres valores de su estado:

| Valor | Qué es |
| --- | --- |
| `visibilidad_deseada` | Lo que la política quiere ahora |
| `orden_pendiente` | `{id, accion, t_emision}` de la última orden emitida que el UI Controller aún no ha respondido, o vacío |
| `visibilidad_confirmada` | Lo último que el UI Controller confirmó, con su origen (`manual`, `auto_provisional`, `auto_confirmada`) |

Reglas:

- Solo se emite una orden si `visibilidad_deseada` difiere de `visibilidad_confirmada` **y** no hay una orden pendiente con la misma acción. Una observación repetida, o la misma observación llegando mientras `ocultar` está pendiente, no emite nada.
- **Órdenes absolutas.** Cada orden fija un estado (`visibilidad = oculta` o `visible`, con la lista de superficies), nunca alterna. Aplicar dos veces la misma orden deja el mismo resultado.
- **Un `id` nuevo por emisión.** Toda orden emitida lleva un `id` estrictamente mayor que el anterior, también un reintento. Un reintento es una orden nueva con el mismo contenido.
- **Ejecución serializada en el UI Controller** (2.3). Aplica las órdenes de una en una, nunca en paralelo, y solo si su `id` es mayor que el último aplicado. Si llega una orden mientras ejecuta otra, termina o interrumpe la actual y después aplica la más reciente. Una operación antigua no puede terminar después de una más reciente ni sobrescribir su resultado, porque no hay dos en curso a la vez, y una orden con `id` menor o igual que el último aplicado se descarta sin efecto.
- **Respuestas.** `OrdenCompletada{id, visibilidad_real, ultimo_id_aplicado}` u `OrdenFallida{id, visibilidad_real, error}`, donde `visibilidad_real` es `visible`, `oculta`, `parcial` o `desconocida`. La Policy actualiza `visibilidad_confirmada` con una respuesta solo si su `ultimo_id_aplicado` es mayor o igual que el último que conoce; una respuesta más antigua (tardía, fuera de orden o de una orden ya reemplazada) se registra y no cambia nada. Las respuestas y las acciones manuales (`VisibilidadCambiada{origen: manual}`) son entradas de `decidir`, como las observaciones.
- **Si la decisión cambia con una orden pendiente** (por ejemplo, el usuario muestra a Ghost mientras `ocultar` está en curso), se emite la nueva con un `id` mayor y la serialización garantiza que el estado final es el suyo.
- **Respuesta ausente:** si no llega respuesta en `plazo_confirmacion` (parámetro del Core, 1 s provisional), la orden se trata como fallida y se reintenta con un `id` nuevo. Si después llega la respuesta de la primera, su `id` es menor que el del reintento: se registra y no cambia nada.
- **Fallo:** se reintenta **una** vez. Si vuelve a fallar, no hay más reintentos automáticos: la Policy pasa a `fallo_visibilidad` y solo una nueva decisión o una acción manual vuelve a emitir órdenes.
- **Visibilidad real desconocida** tras un fallo: si la decisión era ocultar, se aplica la garantía del Core (2.3): termina `ghost-ui` y la relanza oculta, así que el estado vuelve a ser conocido (`oculta`). Si la decisión era mostrar, Ghost no se fuerza a mostrarse: la Policy queda en `fallo_visibilidad` con `visibilidad_confirmada = desconocida`, el indicador lo señala y la próxima acción manual o decisión emite una orden absoluta que lo resuelve.

Un vencimiento que ya no corresponde al estado no produce nada. Así se prueba con registros sintéticos (A23).

### 2.3 UI Controller

**Órdenes (IPC, desde `ghostctl` o `ghost-ui`).** `ocultar`, `mostrar`, `pausar_privacidad`, `reanudar_privacidad`, `estado`. Respuesta: `{ok, estado_visibilidad, estado_privacidad}` o `{error}`. Las órdenes que vienen de la Policy son absolutas y llevan un `id` estrictamente creciente, también en los reintentos. El UI Controller las ejecuta de una en una, solo si su `id` supera al último aplicado, y responde `OrdenCompletada{id, visibilidad_real, ultimo_id_aplicado}` u `OrdenFallida{id, visibilidad_real, error}` (2.2).

**Estado que conserva.** Visibilidad global y, por superficie: abierta, posición, tamaño, opacidad. Distingue además si la ocultación fue manual, automática provisional o automática confirmada (ver sección 4.1). Vive en `ghostd` (ADR-0001), así que sobrevive a un fallo de `ghost-ui`.

**Eventos que consume.** `Valoracion` (para el indicador y el auto-ocultado) y el estado de privacidad del Core.

**Eventos que emite.** `VisibilidadCambiada`, `AutoOcultado{motivo, fase}`, `Restaurado{motivo}`.

**Garantías.** `ocultar` desmapea todas las superficies sin animación ni confirmación, aunque `ghost-ui` no responda (en ese caso el Core termina `ghost-ui` y la relanza, ver "Recuperación de `ghost-ui`").

**Recuperación de `ghost-ui`, subordinada a la orden vigente.**

- **Todas las órdenes llevan `id` del Core,** tanto las de la Policy como las acciones manuales (atajos, `ghostctl`, panel). Así una acción del usuario y una orden automática están en la misma secuencia.
- **El Core es la fuente del estado deseado.** Guarda el último `id` aceptado y la visibilidad deseada de esa orden, y los conserva aunque reinicie `ghost-ui`.
- **La serialización incluye recuperación y cancelación.** Terminar `ghost-ui`, relanzarla e interrumpir una orden en curso son operaciones de la misma cola que las órdenes normales, cada una asociada al `id` que la originó.
- **Una recuperación no aplica la orden que la originó.** Al relanzar, `ghost-ui` reconstruye su estado desde el Core: la visibilidad deseada del último `id` aceptado en ese momento, no el contenido de la orden antigua. Ejemplo: la orden 10 (`ocultar`) provoca la recuperación; mientras tanto el usuario pulsa Mostrar (orden 11); al terminar la recuperación, `ghost-ui` arranca visible, porque la orden vigente es la 11.
- **Una recuperación obsoleta no cambia nada.** Si al terminar ya no corresponde al último `id` aceptado, solo deja `ghost-ui` en marcha con el estado vigente; no modifica la visibilidad ni sobrescribe una acción manual posterior.
- **La garantía de `ocultar` se mantiene cuando `ocultar` es la orden vigente:** el relanzamiento arranca oculto.
- **Foco:** terminar y relanzar `ghost-ui` no debe cambiar la ventana activa ni tomar el foco del teclado, igual que los indicadores. Es un requisito del contrato; que el relanzamiento lo cumpla en Hyprland está sin verificar. Ningún cambio de indicador toma el foco del teclado. Una ocultación manual nunca se deshace automáticamente.

**Ocultar no es excluir.** Hay tres resultados independientes y ninguno implica otro:

| Resultado | Quién lo determina | Qué significa |
| --- | --- | --- |
| Exclusión en la imagen | El compositor y la ruta de captura (lo describe la matriz) | Si Ghost aparece, deja hueco o no deja rastro en lo que se captura |
| Ocultación local | UI Controller | Si Ghost se ve en la pantalla del usuario |
| Advertencia | Policy (decide) y UI Controller (muestra) | Si se avisa al usuario de que la ruta de captura puede mostrar a Ghost o dejar un hueco |

Ghost puede estar excluido de la captura y seguir visible para el usuario (es el objetivo del producto), y puede ocultarse localmente sin certeza de cómo queda la captura. El UI Controller nunca informa de una ocultación como si fuera una exclusión.

**Errores.** `UiNoResponde` (se relanza), `SuperficieNoMapeable` (se registra; las demás siguen).

**Dependencias.** Qt Quick y QML (ADR-0007): ventana flotante con reglas de Hyprland, o capa con layer-shell-qt; atajos `bind` de Hyprland que llaman a `ghostctl`.

### 2.4 AI / Context Engine

Contratos de proveedores: ADR-0002 (`Transcriber`, `Generador`). Lo que añade esta versión:

- **Entrada de control:** `EstadoPrivacidad {activa | pausada}` del Core. En `pausada` cierra flujos de audio, cancela generaciones y no envía nada.
- **No recibe** `Observacion` ni `Valoracion`. Si el usuario configuró "pausar la IA al compartir", es el Core quien la pausa cuando `acciones_permitidas` incluye `pausar_ia`. Esta opción es independiente del auto-ocultado.
- **Salidas:** texto en streaming hacia la UI, estado de conexión, uso (tokens, minutos).
- **Errores:** los de ADR-0002; nunca afectan al observador, la política ni la visibilidad.

### 2.5 Ghost Core

- **Supervisión:** si un módulo de `ghostd` falla, lo reinicia; mientras tanto, el estado de captura publicado es `indeterminado`.
- **Puerta de privacidad:** única fuente del `EstadoPrivacidad`. La puede cambiar el usuario (atajo o UI) o una acción permitida por la política.
- **Configuración:** opciones de auto-ocultado (y su momento, sección 4.1), pausa de IA y restauración, todas desactivadas por defecto. Se resuelven por niveles (acción manual, perfil, global, predeterminado) y la Policy fija los ajustes efectivos al empezar cada actividad de captura (ADR-0003, D15f).
- **Reloj:** un solo reloj para todas las marcas y plazos de `ghostd`: `CLOCK_BOOTTIME`, monotónico y que sigue avanzando durante la suspensión. Así un plazo nunca queda congelado ni se mezcla con otro reloj.
- **Temporizador:** guarda un único vencimiento pendiente, el último que devolvió la Policy; cada llamada lo sustituye, de modo que los anteriores quedan invalidados.
- **Suspensión.** Detección de la reanudación, por orden de preferencia (ninguna verificada todavía en este equipo):
  1. **Señal `PrepareForSleep` de logind** (D-Bus), que avisa antes de suspender y al reanudar. Su entrega puede llegar después de que venza un temporizador, así que no basta sola: la comparación de relojes del punto 2 se hace siempre, también cuando logind está disponible.
  2. **Comparación de dos relojes con semántica conocida:** `CLOCK_MONOTONIC` no avanza durante la suspensión y `CLOCK_BOOTTIME` sí. El Core toma una muestra de los dos relojes cada vez que va a llamar a la Policy (por un evento o por un vencimiento) y compara cuánto avanzó cada uno desde la muestra anterior: Δ = (B₂ − B₁) − (M₂ − M₁), con B = `CLOCK_BOOTTIME` y M = `CLOCK_MONOTONIC`. Según la documentación de Linux (`clock_gettime(2)`), `CLOCK_BOOTTIME` es `CLOCK_MONOTONIC` más el tiempo suspendido, así que sin suspensión Δ solo refleja el intervalo entre las dos lecturas y la resolución de los relojes. Reglas:
     - El umbral ε no es un valor arbitrario: sale de la resolución de los relojes (`clock_getres`) y del error medido entre lecturas consecutivas en este equipo, con margen. Está **pendiente de medir**; hasta entonces no hay valor aprobado. Que resulte del orden de milisegundos es solo una expectativa, no una premisa del diseño: si la medición muestra que el error normal de lectura no permite distinguir con seguridad una suspensión breve, el resultado sigue siendo `desconocido`.
     - Δ ≤ ε: no hubo suspensión.
     - Δ > ε: posible suspensión. Para E1 se trata como suspensión: no se restaura hasta una observación reconciliada. Un falso positivo solo retrasa la restauración; un falso negativo restauraría con información antigua, así que se prefiere el primero.
     - Si ε no está medido, o la resolución de los relojes no permite separar una suspensión de la variación normal, el resultado es `desconocido`: rige el punto 3. Se comparan avances, no valores, para que el desfase inicial entre los dos relojes no cuente como suspensión. `CLOCK_MONOTONIC` solo se usa para esta comparación; las marcas y los plazos siguen siendo de `CLOCK_BOOTTIME`.
  3. **Si ninguno de los dos está disponible** o el resultado no es concluyente, el Core no puede descartar una suspensión: el estado de captura publicado pasa a `indeterminado` y no se ejecuta ninguna restauración pendiente hasta una observación reconciliada.

  Al detectar una reanudación, el Core descarta el vencimiento pendiente y el Observer pasa a `inicializando`.

  **Carrera al reanudar.** Un vencimiento puede cumplirse durante la suspensión y procesarse justo al reanudar, antes de que llegue la señal de logind. Para que E1 o E2 nunca restauren con información anterior a la suspensión:

  - El Core nunca entrega un vencimiento a la Policy sin hacer antes la comparación de relojes de ese mismo instante.
  - El Core pasa a `decidir` el campo `ultima_reanudacion`: el instante (`CLOCK_BOOTTIME`) de la última reanudación detectada, o `desconocida` si no puede descartar una suspensión (punto 3).
  - La Policy solo ejecuta una restauración de E1 o de E2 si `ultima_reanudacion` es conocida y además (a) es anterior al `t_evento1` de la sesión, o (b) ha recibido después de ella una observación reconciliada que ya no muestra sesiones ni nodo del portal. En los dos casos se exige además la continuidad conjunta de las dos fuentes desde `t_evento1` (`observacion_continua_desde` anterior a `t_evento1`; ADR-0003, E1): si el socket2 o la conexión con PipeWire se cerraron durante la suspensión, E1 no se aplica. En cualquier otro caso, Ghost sigue oculto.
- **Registro:** local, sin títulos, sin contenido de audio ni de pantalla. Persistencia según D10 (ADR-0005).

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

**Ejemplo 1: Meet en Firefox comparte el monitor en 0.56.2.** Observer: `pendiente` (provisional, `monitor`) → `transmitiendo [monitor]` confirmado al aparecer el nodo, consumidor `firefox`. Policy: fila `receptor` P0a caso 3 → `advertencia`, `ghost_visible = no`, `omitido_con_hueco`. Si el usuario activó el auto-ocultado, el momento depende de la sección 4.1; si no, solo cambia el indicador, sin foco.

**Ejemplo 2: `grim` durante esa transmisión.** Observer: nota `captura_superpuesta`, sin cambio de estado. Validado en vivo con el prototipo corregido: Meet compartiendo el monitor y dos `grim` el 2026-12-17 a las 16:32 (`evidencia/P0c/cierre/`). `grim` durante una transmisión de **ventana**, el caso que originó la corrección, solo tiene pruebas sintéticas tras ella. Policy: misma valoración.

**Ejemplo 3: PipeWire se cae durante esa transmisión.** Observer: `sesion_sin_confirmar`, `tipos = [monitor]`, `confianza = parcial`. Policy: `advertencia`, `efecto_visual = desconocido`, nunca `compatible`. Los atajos siguen funcionando.

**Ejemplo 4: Brave comparte una ventana en 0.56.2.** No hay fila para Brave: `ghost_visible = desconocido`, `nivel = advertencia`, aunque exista una fila `receptor` para Firefox con el mismo modo.

## 4. Política de captura

La columna "Auto-ocultado por defecto" aplica D15a de [ADR-0003](adr/0003-auto-ocultado.md): con el auto-ocultado activado, Ghost se oculta **solo** con una valoración `omitido_con_hueco` respaldada por evidencia `receptor` aplicable para esa combinación. La evidencia `captura_local` (capturas sin portal) no basta por defecto. Una observación parcial, un `desconocido` o un `efecto_esperado` no bastan. La última columna recoge lo que añaden los ajustes avanzados, que el usuario activa de forma explícita.

| Situación observada | Nivel | `ghost_visible` / `efecto_visual` | Sin auto-ocultado | Auto-ocultado por defecto (D15a) | Con ajustes avanzados |
| --- | --- | --- | --- | --- | --- |
| `window` con fila `receptor` aplicable | `compatible` | los de la fila | Indicador discreto | Nada | "Cualquier transmisión": ocultar |
| `window` sin fila aplicable | `advertencia` | `desconocido` (más `efecto_esperado` si hay) | Indicador | Nada | "Ante la duda" o "cualquier transmisión": ocultar |
| `workspace` (hoy solo `laboratorio`) | `advertencia` | `desconocido`; esperado `omitido_sin_hueco` | Indicador | Nada | Igual que la fila anterior |
| `monitor`, `region` con fila aplicable `omitido_con_hueco` (hoy: Firefox 160 + `monitor` en 0.56.2) | `advertencia` | los de la fila | Indicador visible | Ocultar (momento: 4.1) | — |
| `monitor`, `region` sin fila aplicable (hoy: Brave; `region` en general) | `advertencia` | `desconocido` | Indicador visible | Nada | "Ante la duda" o "cualquier transmisión": ocultar |
| Varios tipos | El peor de ellos | El peor | Según el peor | Ocultar si alguno de los tipos cumple D15a | Según el peor |
| `pendiente` | Sin cambio de nivel visible | — | Nada | Ver 4.1 | Ver 4.1 |
| `captura_sin_portal` (cualquier herramienta de screencopy: el Observer no puede identificarla, así que no hay fila aplicable; ADR-0004) | `advertencia` | `desconocido` | Indicador "captura sin portal" (no "transmisión"); las más cortas que la gracia solo se registran | Nada: sin evidencia de receptor y la gracia ya dejó 2 s de exposición (ADR-0003, D15b) | "Capturas persistentes sin portal detectables" o "ante la duda": ocultar al vencer la gracia si sigue activa |
| `portal_sin_actividad` | `indeterminado` | `desconocido` | Indicador "estado desconocido" | Nada (D2) | "Ante la duda": ocultar |
| `sesion_sin_confirmar`, `portal_sin_confirmar` | `advertencia` | `desconocido` | Indicador "señal parcial" | Nada: una observación parcial no basta | "Ante la duda": ocultar si el tipo conocido es `monitor`/`region` |
| `pausada` | `pausada` | los del último tipo | Mantener el estado actual de Ghost | Mantener oculto si ya lo estaba | Igual |
| `terminada` | `sin_transmision_detectada` | — | Indicador vuelve a reposo | Sigue oculto (D4), salvo E1 | "Restaurar al terminar": restaurar si la ocultación fue automática |
| `sin_transmision` | `sin_transmision_detectada` | — | Ningún aviso | — | — |
| `indeterminado` | `indeterminado` | `desconocido` | Ver sección 5 | Nada (D2) | "Ante la duda": ocultar |
| Mecanismos no observables (KMS, hardware, otra máquina) | No existe estado en vivo | — | Aviso permanente en la pantalla de privacidad y al primer uso | — | — |

Reglas de redacción: `sin_transmision_detectada` se muestra como "No detecto ninguna transmisión por Hyprland ni por el portal", nunca como "no te están grabando". `compatible` se muestra como "Esta transmisión no debería mostrar a Ghost (probado con …)", con la fuente y la combinación. Un `efecto_esperado` se muestra como "esperado, sin verificar". El consumidor (`firefox`, `obs`, …) puede aparecer como dato ("capturando: firefox"), nunca como "reunión de Meet".

### 4.1 Fases de una sesión y momento del auto-ocultado

Una transmisión no espera a que Ghost la confirme. Por eso la política separa cuatro momentos:

| Momento | Cuándo ocurre (datos de P0a y P0c) | Qué sabe Ghost | Qué hace por defecto |
| --- | --- | --- | --- |
| 0. Selector abierto | Ventana `hyprland-share-picker` abierta (visto en P0c, prueba 4) | Que el usuario va a elegir qué compartir; no qué ni si lo hará | Nada (opción D17) |
| 1. Detección provisional | Evento `screencastv2>>1` | Tipo y que hay una captura; no si es transmisión o `grim` | Nada visible |
| 2. Confirmación | Aparece el nodo del portal: hasta 400 ms después del evento, o antes que el evento (hasta 1,5 s con Discord; R-D15b en ADR-0003) | Que es una captura por el portal | Indicador |
| 3. Clasificación sin portal | Vence la gracia (2 s) sin nodo | Que es screencopy sin portal; la sesión pasa a `fase = confirmada` si sigue activa | Indicador si sigue activa |

Con el auto-ocultado activado, el usuario elige el momento (decisión D15):

- **Al confirmar (momento 2 o 3, según la ruta).** Propuesta inicial. Actúa cuando la sesión pasa a `fase = confirmada`: al aparecer el nodo del portal (momento 2) o, para una captura sin portal que sigue activa, al vencer la gracia (momento 3). La confirmación sin portal es técnica: por defecto no oculta a Ghost, porque una captura persistente sin portal puede ser local, `captura_local` no es evidencia de receptor y los 2 s de gracia ya habrían expuesto a Ghost ([ADR-0003](adr/0003-auto-ocultado.md), D15b). Ocultarlo en ese caso es el ajuste avanzado "ocultar también ante capturas persistentes sin portal detectables", desactivado por defecto. Un `grim` que coincida con un nodo del portal que espera puede causar una ocultación, que se queda por D4 (R-D15b). **No elimina la exposición previa:** si el evento llega primero, entre el evento 1 y la confirmación pasan hasta 400 ms de transmisión (el primer fotograma no se ha medido), y en esos fotogramas Ghost aparece según diga la matriz para esa combinación (hueco, visible o desconocido). Con `monitor` en 0.56.2 y Firefox, sale como hueco negro (P0a caso 3); con otras apps no se sabe.
- **Al primer indicio (momento 1).** Oculta con el evento 1 de tipo `monitor`/`region`. Si la sesión acaba como captura breve sin portal, Ghost se restaura solo, porque la ocultación fue provisional, pero solo tras cumplirse la gracia del Observer sin nodo (excepción E1 de [ADR-0003](adr/0003-auto-ocultado.md)). Si la sesión se confirma y su valoración no cumple D15a (una app sin fila en la matriz, o una grabación larga sin portal), Ghost también se restaura, con una confirmación clara (excepción E2). Ante una valoración `indeterminado` o parcial no se restaura. En una actividad hay como mucho una restauración automática. Coste: cada `grim` del usuario oculta a Ghost unos 2 s.
- **Al abrir el selector (momento 0).** Oculta antes de cualquier fotograma y restaura si el selector se cierra sin sesión. Requiere observar eventos `openwindow` (solo la clase, sin títulos) y no está probado con XDPH 1.5 ni con otras apps.

Durante la fase provisional nunca se pausa la IA ni se muestra un aviso: solo se permite `auto_ocultar` y solo si el usuario eligió el momento 0 o 1.

Texto obligatorio en la opción de auto-ocultado: "Ocultar a Ghost reduce la exposición, no la elimina. Puede aparecer en los primeros instantes de una transmisión y en capturas que Ghost no detecta."

## 5. Degradación segura

| Fallo o duda | Qué ve el usuario | Qué hace Ghost |
| --- | --- | --- |
| Socket2 perdido o Hyprland reiniciado | "Señal parcial" o "estado desconocido" | Reconecta con espera creciente; publica la observación parcial que corresponda |
| PipeWire no disponible | Igual | Igual; además la IA pierde el audio (lo informa por su lado) |
| Versión de Hyprland o XDPH sin filas en la matriz (p. ej. tras un `dnf upgrade`) | "Versión sin verificar" | Ninguna fila se aplica: toda transmisión es `advertencia` |
| Aplicación sin filas en la matriz | "Sin pruebas con esta aplicación" | `advertencia`, `desconocido` |
| Mensaje con versión desconocida | "Estado desconocido" | `indeterminado` y registro |
| Observer o Policy caídos | "Estado desconocido" | El Core los reinicia |
| `ghost-ui` colgada | Nada (si estaba oculta) o la UI desaparece | El Core la termina y la relanza con la visibilidad deseada del último `id` aceptado (2.3, "Recuperación de `ghost-ui`") |
| Proveedor de IA caído | Estado de conexión en el panel | Ningún efecto sobre captura ni visibilidad |
| Cualquier caso no previsto | "Estado desconocido" | `indeterminado` |

En `indeterminado`, por defecto Ghost **no** se oculta solo (ocultarse durante una reunión sin motivo también es un fallo), pero lo muestra en el indicador. El usuario puede elegir "ocultar ante la duda", un ajuste avanzado que no se ofrece en el primer uso ni cambia la clasificación del Observer. Los atajos de ocultar y pausar no dependen de nada de esta tabla.

## 6. Privacidad

| Módulo | Puede observar | Puede conservar | Puede transmitir fuera del equipo |
| --- | --- | --- | --- |
| Capture Observer | Eventos `screencastv2` (incluido el título de la ventana compartida, solo en memoria y el tiempo justo para calcular el HMAC); nodos y enlaces de PipeWire (nombre, binario y `app_id` del portal del consumidor; su PID solo en memoria, para inferir versión y backend); si se aprueba D17, la clase de la ventana del selector | Nada en disco por sí mismo | Nada |
| Capture Policy | `Observacion`, matriz, configuración | Nada | Nada |
| UI Controller | Estado de visibilidad, valoraciones, texto de IA | Posiciones y tamaños de superficies (configuración) | Nada |
| AI / Context Engine | Audio de sistema y micrófono mientras la privacidad esté activa; capturas de pantalla solo si el usuario las pide | Historial solo si el usuario lo activa, por perfil y cifrado (ADR-0005, D10b, D10c); uso agregado sin contenido (D10f). Al pausar la privacidad descarta el contexto volátil (D10h). Nunca audio ni capturas | Audio, transcripción, contexto y capturas autorizadas al proveedor configurado. **Nunca** el estado de captura |
| Ghost Core | Todo lo que enruta | Configuración, registro técnico sin contenido y, si el usuario lo activa, diagnóstico (ADR-0005, D10a, D10d, D10e). Nada persistente sobre capturas por defecto | Nada |

El HMAC con clave por arranque sustituye al SHA-256 sin clave de P0c: con un hash sin clave, un título corto se podría adivinar probando títulos comunes. Sus límites están en "Identificadores de sesión" (2.1).

## 7. Pruebas de aceptación

Cada contrato se acepta cuando pasan sus pruebas. "Vivo" significa en el hardware real; "receptor" significa además mirar la imagen que recibe un dispositivo independiente.

| # | Contrato | Criterio verificable | Tipo |
| --- | --- | --- | --- |
| A1 | Observer | Las 17 pruebas de P0c pasan contra la implementación nueva | Automática |
| A2 | Observer | La repetición de los registros de P0a, P0b y P0c (`evidencia/`) produce la misma secuencia de estados y tipos que el prototipo | Automática (regresión) |
| A3 | Observer | Cortar las dos fuentes simuladas produce `indeterminado` en menos de 1 s y vuelve al estado real al reconectar | Automática |
| A4 | Observer | Ningún registro ni mensaje contiene el título de una ventana compartida (búsqueda del título en todas las salidas tras compartir una ventana con título conocido) | Automática y vivo |
| A5 | Observer | `capacidades()` declara KMS, hardware externo y otra máquina como no observables | Automática |
| A6 | Policy | Cada fila de la sección 4 tiene una prueba: entrada → nivel, `ghost_visible`, `efecto_visual` y acciones esperadas | Automática |
| A7 | Policy | Con una versión de Hyprland o XDPH ausente de la matriz, ninguna entrada produce `compatible` | Automática |
| A8 | Policy | Ningún `mensaje_id` corresponde a un texto que afirme protección total (revisión de la tabla de textos) | Revisión |
| A9 | UI Controller | `ghostctl ocultar` desmapea todas las superficies en menos de 100 ms (objetivo provisional, D11), con `ghost-ui` sin foco y también colgada | Vivo |
| A10 | UI Controller | Un cambio de indicador o un auto-ocultado no cambia la ventana activa (`activewindow` igual antes y después) | Vivo |
| A11 | UI Controller | Tras matar `ghost-ui` estando oculta, vuelve oculta y con el mismo estado de superficies | Vivo |
| A12 | AI Engine | Con la privacidad en `pausada`, no sale ninguna petición hacia el proveedor (proveedor simulado que registra peticiones) | Automática |
| A13 | AI Engine | Ninguna petición al proveedor contiene campos de `Observacion` o `Valoracion` | Automática |
| A14 | Core | Matar el Observer no afecta a los atajos ni a la IA; el estado publicado es `indeterminado` hasta que se reinicia | Automática |
| A15a | Integración (clasificación) | Los casos en vivo de la tabla 7.1 producen la `Observacion` esperada con la implementación final. No valida efectos visuales | Vivo |
| A15b | Matriz (efecto visual) | Una fila de transmisión solo pasa a `receptor` con una prueba de receptor: un dispositivo independiente recibe la transmisión y se registra si Ghost se ve, si hay hueco o si no queda rastro, con la combinación exacta. Una fila `captura_local` (como la de `grim`) no cumple este criterio | Receptor |
| A16 | Policy (especificidad) | Con una fila `receptor` para Firefox 160 + Wayland + `window` + sesión real: (a) otra aplicación, otra versión de XDPH, sesión anidada o `desconocida`, backend conocido distinto (`xwayland`) o versión mayor conocida distinta producen `ghost_visible = desconocido` y nunca `compatible`; (b) con versión y backend `no_disponible` y el resto coincidente, la fila se aplica y la valoración registra los datos faltantes | Automática |
| A17 | Observer + Policy (señal parcial) | Con una sesión `monitor` activa, cortar PipeWire simulado: el Observer publica `sesion_sin_confirmar` conservando `tipos = [monitor]`, `salud.pipewire = desconectado`, `confianza = parcial`; la Policy da `advertencia` y no `compatible` | Automática |
| A18 | Policy + UI (fases) | Con auto-ocultado "al primer indicio": un evento `monitor` seguido de su 0 a los 200 ms sin nodo oculta a Ghost y lo restaura al vencer la gracia (E1); con "al confirmar", no lo oculta | Automática |

### 7.1 Estado de los casos de A15a

Todos se ejecutaron con el prototipo P0c en Hyprland 0.56.2, pero no todos con su versión final. La sesión de las 15:58–16:03 solo guardó la salida del detector, no los eventos originales, así que la versión corregida no se pudo repetir sobre ella. Con la implementación final hay que ejecutarlos todos.

| Caso | Ejecutado con el prototipo | Versión del prototipo | Evidencia |
| --- | --- | --- | --- |
| Compartir ventana (Meet) | Sí, en vivo | Primera (antes de la corrección de capturas superpuestas) | `evidencia/P0c/vivo.txt` |
| Compartir monitor (Meet) | Sí, en vivo | Primera | Ídem |
| Cambio de ventana a monitor sin dejar de compartir | Sí, en vivo | Primera | Ídem |
| Arranque y parada rápidos | Sí, en vivo | Primera | Ídem |
| Selector cancelado | Sí, en vivo | Primera (la corrección no afecta a este caso) | `evidencia/P0c/prueba4/` |
| `grim` durante monitor | Sí, en vivo | Corregida | `evidencia/P0c/cierre/` |
| `wf-recorder` (captura larga sin portal) | Sí, en vivo | Corregida | `evidencia/P0c/cierre/` |
| `grim` durante ventana | Solo pruebas sintéticas | Corregida | `test_detector.py` |

Aparte, y no como caso en vivo, la **regresión** con los registros capturados en P0a y P0b se ejecutó con la versión corregida (pruebas `Grabadas` de `test_detector.py`). Es la base de A2, no de A15a.

## 8. Incertidumbres de Hyprland 0.57 en hardware real

Se mantienen abiertas hasta probarlas en el hardware real, sin migrar el sistema principal:

- Que compartir `workspace` oculte a Ghost con DRM real (solo visto en sesión anidada).
- La pausa por cambio de workspace (`screencastv2>>0` con el nodo vivo) con DRM real.
- El tipo `region` en el evento (solo leído en el código).
- Que compartir `window` siga ocultando a Ghost (sin probar en 0.57).
- Que XDPH 1.5 devuelva `source_type=VIRTUAL` sin romper Brave, Zoom o Discord (solo probado con Firefox).
- Que la clase de la ventana del selector siga siendo `hyprland-share-picker` (relevante para D17).
- Qué paquete se usará: esperar a que `mineiro` publique 0.57 o migrar a `sdegler` (arrastra toda la familia libhyprutils).

Hasta entonces, la matriz marca esas filas como `laboratorio` o `codigo`, y la política no las da por verificadas.

## 9. Decisiones pendientes

"Postura de la revisión" recoge las evaluaciones del 2026-12-17 (segunda y tercera revisión). Aprobadas como decisiones documentales: D15 (ADR-0003, 2026-12-17; su revisión R-D15b, 2026-12-19), D16 (ADR-0004, 2026-12-19; sus revisiones R-A y R-B, 2026-12-19) y D10 (ADR-0005, 2026-12-19). Las demás filas recogen su postura, sin aprobación formal salvo que la fila diga otra cosa.

| # | Decisión | Propuesta del documento | Postura de la revisión | Depende de |
| --- | --- | --- | --- | --- |
| D1 | Evidencia mínima para `compatible` | Solo `receptor` | De acuerdo: `laboratorio` y `codigo` solo sirven para advertencias. Tercera revisión: aprobar con la distinción entre `captura_local` y `receptor` | — |
| D2 | Comportamiento en `indeterminado` | No ocultar; opción "ocultar ante la duda" | De acuerdo. Tercera revisión: Aprobar | — |
| D3 | Auto-ocultado por defecto | Desactivado; ofrecerlo en el primer uso | Desactivado, pero revisar contra el requisito de mantener a Ghost visible localmente. Tercera revisión: Aprobar: desactivado por defecto | Revisión |
| D4 | Restaurar al terminar | No por defecto. Excepciones aprobadas en ADR-0003: E1, restauración de una ocultación provisional tras la gracia sin nodo, y E2, restauración de una ocultación provisional cuya confirmación clara no cumple D15a ([ADR-0003](adr/0003-auto-ocultado.md)) | De acuerdo. Tercera revisión: Aprobar | — |
| D5 | Pausar la IA al compartir | Configurable, desactivado | Configurable e independiente del auto-ocultado. Tercera revisión: Aprobar | — |
| D6 | Capturas breves sin portal | Solo registrar | De acuerdo. Tercera revisión: Aprobar provisionalmente | — |
| D7 | Tercera señal por procesos de captura | No implementar | De acuerdo: no es universal y puede dar falsos positivos. Tercera revisión: Aprobar | — |
| D8 | Versión de Hyprland | Matriz versionada; decidir tras probar 0.57 | Matriz versionada; no migrar todavía. Tercera revisión: Aprobar: no migrar todavía | Prueba en hardware |
| D9 | Toolkit de UI | Qt Quick y QML | Aprobada en [ADR-0007](adr/0007-interfaz-qt.md) | P1 |
| D10 | Persistencia del registro de capturas | **Cambiada:** nada persistente por defecto; un modo de diagnóstico explícito, con propósito declarado (depurar o reunir evidencia para la matriz) y retención por definir | No aprobar 7 días sin definir qué aporta. Tercera revisión: Aprobar la no persistencia por defecto; el modo de diagnóstico, en otra decisión | **Aprobada como decisión documental el 2026-12-19** (ADR-0005, quinta versión). Desarrollo de toda la persistencia, incluido el modo de diagnóstico: [ADR-0005](adr/0005-persistencia.md). Sin implementar |
| D11 | Latencia de `ocultar` | 100 ms | Objetivo provisional, no garantía. Tercera revisión: Aprobar como objetivo provisional | P1 |
| D12 | Gracia e histéresis | Fijas, revisables. El Observer las publica en cada observación y la Policy no tiene copias propias (ADR-0003) | Mantener provisionales. Tercera revisión: Aprobar provisionalmente | Uso real |
| D13 | Cancelación de eco | Pendiente | Esperar P2c. Tercera revisión: Pendiente de P2c | P2c |
| D14 | Formato del IPC | JSON por líneas, versionado | Razonable para empezar. Tercera revisión: Aprobar | — |
| D15 | **Nueva.** Momento del auto-ocultado (solo si el usuario lo activa) | Elegible; propuesta inicial "al confirmar", con el aviso de que no elimina la ventana inicial (cifra histórica de 20–400 ms, sustituida por el intervalo evento–confirmación por orden de R-D15b). Ocultar no equivale a excluir (2.3). Desarrollo: [ADR-0003](adr/0003-auto-ocultado.md) | **Aprobada como decisión documental** el 2026-12-17 (ADR-0003, decimosexta versión); su revisión R-D15b (orden nodo-evento, opción B), el 2026-12-19. Sin implementar ni validar en el equipo | Validación técnica (ADR-0003) |
| D16 | **Nueva.** Dimensiones obligatorias de la matriz para `compatible` | Todas obligatorias: Hyprland, XDPH, modo, aplicación (nivel `identificada`), sesión, versión y backend de la app. Un dato `no_disponible` o `contradictorio` impide aplicar la fila, igual que uno que no coincide; toda fila declara todas sus dimensiones. Versión nueva sin evidencia: `desconocido` y `advertencia`, con el antecedente solo como texto (opción C). Dimensión "Parche de captura" añadida tras P0d. **Aprobada como decisión documental el 2026-12-19** | Inspección de PipeWire hecha (ver 2.2); sesión validada técnicamente (`drm` frente a `wayland`, ADR-0004 D16d) | Desarrollo: [ADR-0004](adr/0004-matriz-compatibilidad.md) (aprobado). A36 (2026-12-17): fichas confirmadas de Firefox, Zoom y Discord; Brave `sin_ficha`. Receptor: R1–R6 (0.56.2) y S1–S5 más P0d H4 (0.57.2 con parche), filas en 2.2. Orden nodo-evento: R-D15b en ADR-0003, aprobada el 2026-12-19 con la opción B |
| D17 | **Nueva.** Ocultar al abrir el selector | Opción experimental, desactivada, solo si se prueba con XDPH 1.5 y con varias apps | —. Tercera revisión: Mantener desactivado y experimental | Prueba |

## 10. Cambios de la segunda versión

| Punto de la revisión | Cambio |
| --- | --- |
| A. `ghost_en_captura` mezclaba visibilidad y efecto | Sustituido por `ghost_visible` y `efecto_visual` (`visible`, `omitido_sin_hueco`, `omitido_con_hueco`, `desconocido`), con invariante entre ambos. `omitido_con_hueco` sigue siendo `advertencia` |
| B. Evidencia de `grim` y de capturas sin portal | Precisado. La fila de `grim` de monitor se mantiene `en_vivo`: en P0a caso 1 se midieron los píxeles de la propia imagen de `grim` (100 % negro sobre las superficies marcadas). Lo que no está probado se separa: `grim` de región y `wf-recorder` pasan a `desconocido`. Ya no existe una fila genérica "sin portal" |
| C. La matriz generalizaba | Cada fila es una combinación (Hyprland, XDPH, aplicación y versión, modo, backend, sesión) y no se hereda entre combinaciones. Principio 7 ampliado y principio 8 nuevo. Ejemplo 4 (Brave) |
| D. Contradicción de `workspace` | Las filas `laboratorio` y `codigo` ya no producen `ghost_visible` ni `efecto_visual`: dan `desconocido` y, aparte, `efecto_esperado` |
| E. La salud borraba información | `salud` por fuente, `confianza` y dos estados parciales (`sesion_sin_confirmar`, `portal_sin_confirmar`) que conservan tipos y sesiones |
| F. Identidad de sesiones | Sección "Identificadores de sesión": temporal, no única, con contador de aperturas, sin valor de seguridad, no reutilizable entre arranques |
| G. Qué pasa durante `pendiente` | Sección 4.1: cuatro momentos (selector, detección provisional, confirmación, clasificación sin portal) con sus tiempos medidos y tres opciones de auto-ocultado (D15, D17) |
| Pruebas | A15 dividida en A15a (clasificación) y A15b (efecto visual con receptor). Nuevas A16, A17 y A18 |
| Decisiones | Columna con la postura de la revisión. D10 cambiada. Nuevas D15, D16 y D17 |

### Tercera versión

| Punto | Cambio |
| --- | --- |
| Evidencia de `grim` | El grado `en_vivo` se divide en `receptor` (lo que recibe un tercero) y `captura_local` (la imagen que produjo una herramienta). La fila de `grim` pasa a `captura_local`: conserva la medición de P0a, no cumple A15b y nunca da `compatible` |
| Afirmaciones sobre P0c | El ejemplo 2 cita la prueba en vivo de `grim` durante monitor (16:32, `evidencia/P0c/cierre/`) y aclara que `grim` durante ventana solo tiene pruebas sintéticas. Nueva tabla 7.1 con el estado y la versión del prototipo de cada caso de A15a |
| D15 | "Ocultar no es excluir" en el contrato del UI Controller: exclusión, ocultación local y advertencia son independientes. "Al confirmar" documenta la ventana de 20–400 ms y la opción lleva un texto obligatorio que no promete nada |
| D16 | Dimensiones de la matriz clasificadas en observables, inferibles y no disponibles según una inspección de solo lectura de `pw-dump` durante una transmisión. La aplicación se identifica por el `app_id` del portal y el binario; la versión y el backend solo se infieren por el PID; `window.x11.display` se descarta como señal; la sesión deja de depender de la configuración de Ghost |
| Decisiones | Postura de la tercera revisión añadida a D1–D17 |
| Ajustes de coherencia (última revisión) | `Consumidor` con `app_id_portal`, `pid` (solo en memoria), `version_app` y `backend`, cada uno con su origen. `sesion` admite `desconocida`, que impide `compatible`. La regla de búsqueda distingue dato no disponible de dato distinto; A16 y D16 se alinean con ella. La regresión de registros sale de la tabla de casos en vivo de A15a |
| Salvedad sobre D16 | La regla "versión mayor distinta produce `advertencia`", igual que el resto de D16, es una propuesta y no una decisión aprobada. D16 sigue abierta hasta comprobar Brave, Zoom y Discord y cómo identificar sesiones reales y anidadas |
