# ADR-0003: política de auto-ocultado local (D15)

- Estado: **aprobada como decisión documental** (por el usuario, el 2026-12-17, sobre la decimosexta versión). Aprueba D15a–D15f. No autoriza implementar nada ni da por validado el comportamiento en el equipo (ver "Pendiente de validación técnica").
- Fecha: 2026-12-17
- Versión: decimosexta (incorpora las quince revisiones del 2026-12-17). Tras la aprobación se añade la revisión R-D15b de D15b (orden nodo-evento y apps con fila desde ADR-0004), aprobada como decisión documental el 2026-12-19 con la opción B
- Relacionada: `docs/arquitectura-v0.2.md` (D2, D3, D4, D5, D12, D15, D17; secciones 2.1, 2.2, 2.3, 2.5 y 4.1), ADR-0001

## Alcance: qué controla y qué no

Esta decisión controla **solo la visibilidad local** de Ghost: si sus superficies se ven en la pantalla del usuario.

**No** resuelve la exclusión de captura, es decir, que Ghost siga visible para el usuario y no aparezca en la imagen transmitida. Ese es el requisito central del producto y depende del compositor y de la ruta de captura (`no_screen_share`, compartir ventana o workspace; P0a, P0b, matriz de compatibilidad). El auto-ocultado es una medida opcional para cuando esa exclusión no está disponible o deja un hueco. No es la solución general, y ocultar localmente no garantiza que Ghost no salga en la captura (arquitectura, 2.3: "Ocultar no es excluir").

Reparto de responsabilidades:

| Módulo | Qué hace en D15 | Qué no hace |
| --- | --- | --- |
| Capture Observer | Detecta eventos de Hyprland y PipeWire; registra el instante del evento 1 de cada sesión con reloj monotónico; publica la gracia y la histéresis vigentes (D12); informa la aparición y desaparición del nodo, los cambios de estado y las señales tardías | No retrasa eventos, no decide cuándo ocultar a Ghost y no cambia su clasificación según la configuración de ocultado |
| Capture Policy | Decide si se oculta, cuándo, qué superficies y cuándo se restaura; calcula el vencimiento de la gracia; mantiene la ocultación provisional mientras espera; reevalúa ante señales tardías | No tiene una gracia propia: usa la que publica el Observer |
| UI Controller | Ejecuta la ocultación y la restauración y muestra el motivo | No interpreta capturas |

"Ocultar ante la duda" es una decisión de la Policy: no convierte un `desconocido` en `omitido_con_hueco` ni altera nada de lo que informa el Observer. Lo mismo vale para "ocultar también ante capturas persistentes sin portal detectables": una captura sin portal sigue siendo `captura_sin_portal`.

## Contexto

Decisiones que esta política respeta:

| Decisión | Contenido |
| --- | --- |
| D2 | `indeterminado` no provoca ocultación por defecto; "ocultar ante la duda" es una opción explícita |
| D3 | El auto-ocultado está desactivado por defecto |
| D4 | No se restaura automáticamente por defecto |
| D5 | Pausar la IA es independiente del auto-ocultado |
| D12 | Gracia (2 s) e histéresis (1,5 s) del Observer, provisionales |

Datos medidos (P0a, P0c, R1–R6, S1–S5): con Firefox, el nodo del portal aparece entre 2 y 400 ms después del evento `screencastv2>>1`; el nodo llega **antes** del evento en P0c (37 ms), con Zoom compartiendo ventana (70 ms, R3) y con Discord (1,2 a 1,5 s, R5, R6, S4 y S5) (R-D15b); `grim` produce eventos de 12 a 200 ms sin nodo; el selector de XDPH se puede observar como ventana `hyprland-share-picker`, y cancelarlo no deja otro rastro.

## Propuesta

Todo lo que sigue aplica solo si el usuario activó el auto-ocultado (D3).

### D15a: qué lo activa

| Valoración | ¿Activa el auto-ocultado por defecto? |
| --- | --- |
| `efecto_visual = omitido_con_hueco` con evidencia `receptor` aplicable a esa combinación de transmisión por el portal (hoy: `monitor` con Firefox, Zoom y Discord en 0.56.2) | Sí |
| `captura_sin_portal` confirmada: el Observer la detecta y sigue activa al vencer la gracia. El Observer no puede saber qué herramienta de screencopy la hace, así que su valoración es siempre `desconocido`: la medición de `grim` de monitor de P0a (`captura_local`) es documentación, no una fila aplicable (ADR-0004) | **No** por defecto. **Sí** con el ajuste avanzado "ocultar también ante capturas persistentes sin portal detectables" (D15b) |
| `efecto_visual = omitido_sin_hueco` con evidencia `receptor` (hoy: Firefox 160 + `window`) | No |
| `efecto_visual = desconocido`, `nivel = indeterminado` u observación parcial | **No** (respeta D2). Solo con el ajuste avanzado "ocultar ante la duda" |
| `efecto_esperado` de una fila `laboratorio` o `codigo` | No: lo esperado no cuenta como evidencia. Solo con "ocultar ante la duda" |

"Ocultar en cualquier transmisión" se refiere a las transmisiones por el portal; las capturas sin portal solo se cubren con "ocultar también ante capturas persistentes sin portal detectables".

Consecuencia que conviene conocer: compartir el monitor desde una app sin fila en la matriz (hoy Brave) da `desconocido` y **no** oculta a Ghost por defecto, aunque probablemente deje hueco. Es el precio de no inventar evidencia. Con el sistema migrado, compartir el monitor desde Zoom o Discord tiene filas `omitido_sin_hueco`, que no se aplican mientras el parche sea `desconocido` (ADR-0004, R-A); en 0.56.2, `omitido_con_hueco`.

**Cómo se presenta al usuario.** Al activar el auto-ocultado, la pantalla de configuración explica, sin pedir más decisiones:

1. Ghost se oculta cuando hay evidencia aplicable de que la captura dejaría un hueco con su forma.
2. Ante estados desconocidos o indeterminados no se oculta.
3. En los primeros instantes de una transmisión por el portal, antes de confirmarla, Ghost sigue visible (D15b y R-D15b; el primer fotograma no se ha medido). Las capturas sin portal (grabaciones locales por screencopy) no lo ocultan por defecto.

"Ocultar ante la duda", "ocultar en cualquier transmisión" y "ocultar también ante capturas persistentes sin portal detectables" **no** se preguntan en el primer uso. Son ajustes avanzados, desactivados por defecto, cada uno con el texto de sus consecuencias: más ocultaciones, incluidas algunas innecesarias; en el caso de "ocultar ante la duda", ocultarse también cuando una fuente del Observer falla; en el de las capturas sin portal, lo que dice D15b.

### D15b: en qué momento

| Momento | Estado |
| --- | --- |
| Al confirmar (la sesión pasa a `fase = confirmada`) | **Por defecto.** Deja un margen con Ghost visible, que se explica antes de activar la función (D15a) |
| Al primer indicio (evento 1) | Ajuste avanzado. Oculta antes de saber qué captura es: también por capturas breves como `grim`, que se restauran con la excepción E1 (parpadeos de unos 2 s), y por capturas cuya confirmación no cumple D15a, que se restauran con la excepción E2 (D15e) |
| Al abrir el selector | Experimental y desactivado (D17) |

"Al confirmar" reduce la exposición, no la elimina.

**Qué es "confirmar".** Es el paso de la sesión a `fase = confirmada` en el Observer (arquitectura, 2.1), que ocurre de una de dos formas:

| Ruta de la captura | Cuándo se confirma | Margen con Ghost visible |
| --- | --- | --- |
| Por el portal | Aparece el nodo del portal, o llega el evento si el nodo ya esperaba (R-D15b) | Evento primero: de unos milisegundos a 400 ms; nodo primero: 0 ms (intervalo evento–confirmación, no la exposición) |
| Sin portal (screencopy) | Vence la gracia (2 s) y la sesión sigue activa | La gracia completa, 2 s |

Esta definición es técnica: dice cuándo el Observer sabe qué clase de captura es. **No** decide por sí sola que Ghost se oculte. Confirmar una captura persistente no es lo mismo que confirmar que Ghost se está transmitiendo a otras personas:

| Concepto | Qué se sabe | Qué no se sabe |
| --- | --- | --- |
| Captura persistente sin portal detectada (`captura_sin_portal`, `fase = confirmada`) | Que una herramienta de screencopy lleva más de la gracia capturando | Si es una grabación local o llega a alguien; qué imagen sale de ella más allá de la herramienta medida |
| Transmisión por el portal confirmada (`transmitiendo`, `fase = confirmada`) | Que una app captura por el portal | Si es una reunión (el consumidor es auxiliar) |
| Exclusión de Ghost demostrada | Que en esa combinación un receptor independiente no vio a Ghost (`receptor`) o la herramienta no lo capturó (`captura_local`) | `captura_local` no dice qué recibe un tercero: no tiene el mismo grado de certeza que `receptor` |

Por eso, con "al confirmar", una captura sin portal confirmada **no** oculta a Ghost por defecto, aunque P0a midiera que `grim` de monitor deja su hueco (`captura_local`). Razones:

1. **Los 2 s de gracia no protegen.** Una grabación sin portal incluiría a Ghost (o su hueco) durante ese intervalo, así que ocultarlo después no cumple el requisito de que no aparezca.
2. **Una captura persistente no es una transmisión.** Puede ser una grabación local; el Observer detecta actividad de captura, no un destinatario remoto.
3. **`captura_local` no es evidencia de receptor.** No se presenta con la misma certeza.

**Ajuste avanzado "ocultar también ante capturas persistentes sin portal detectables"** (decisión de producto del 2026-12-17). Es una preferencia legítima de privacidad, por ejemplo que Ghost desaparezca durante una grabación local aunque no se comparta con nadie, pero no se impone a todos:

| Aspecto | Comportamiento |
| --- | --- |
| Predeterminado | Desactivado |
| Activación | Explícita, en ajustes avanzados; por perfil, con la precedencia de D15f |
| Alcance | Capturas sin portal que el Observer **detecta** y que siguen activas al vencer la gracia. No cubre lo que el Observer no ve: KMS (`gpu-screen-recorder`, P0c), hardware externo, otra máquina, ni las capturas sin portal anteriores a `observacion_continua_desde`, ni las que no llegan a observarse o terminan antes de confirmarse |
| Momento | Al confirmar: al vencer la gracia (2 s). Con "al primer indicio", la ocultación provisional se mantiene al confirmarse (E2 no restaura) |
| Captura breve (`grim`, más corta que la gracia) | No oculta a Ghost con "al confirmar" |
| Captura persistente | Oculta a Ghost |
| Qué no significa | No implica que un tercero reciba la imagen, ni que Ghost no haya aparecido en los 2 s de gracia |
| Clasificación del Observer | No cambia: la sesión sigue siendo `captura_sin_portal`, no `transmitiendo` |

Texto del ajuste: "Ocultar a Ghost también cuando detecte una captura de pantalla persistente que no usa el portal (por ejemplo, una grabación local). No cubre todas las grabaciones: algunas, como las que leen la pantalla directamente de la tarjeta gráfica, no se pueden detectar. Ghost puede aparecer en los primeros 2 segundos."

No se deriva de llamar "confirmada" a la sesión: es una elección explícita del usuario.

### D15c: qué superficies se ocultan localmente

- **Lista global por defecto:** todas las superficies de Ghost marcadas con `no_screen_share`. Con `monitor` en 0.56.2 todas dejan hueco, así que ocultar solo una parte no evita el rastro.
- **Excepciones por perfil:** cada perfil de la especificación (General, Technical, Presentation) puede tener su propia lista; si no la tiene, usa la global (D15f). Por ejemplo, Presentation podría mantener visible el teleprompter aceptando su hueco.
- **Regla:** una superficie que no está en la lista vigente **nunca** la oculta una política automática, aunque otras superficies de Ghost sí se oculten. El atajo manual sigue ocultando todo.
- Sin animación, guardando posición, tamaño y opacidad, como el atajo manual.
- Esta sección define el contrato (lista global, lista por perfil, la regla), no la interfaz para editarlo, que queda para otra fase.
- No define cómo mantener a Ghost visible mientras se comparte; eso es exclusión de captura (ver "Alcance").

### D15d: si el usuario muestra a Ghost durante una transmisión

Gana el usuario: Ghost se muestra y queda en vigor una **anulación manual**.

La Policy lleva la cuenta de la **actividad de captura**: el intervalo que empieza cuando el Observer informa una sesión estando todo en reposo y termina cuando vuelve a informar reposo. Dentro de una actividad puede haber varias sesiones, simultáneas o sucesivas.

- Al ocultarse, la Policy anota qué sesiones (identificadores del Observer, arquitectura 2.1) motivaron la ocultación, para el motivo y el registro.
- Al mostrar el usuario a Ghost, la anulación dura lo que dure la actividad: cubre las sesiones que motivaron la ocultación y cualquier otra que empiece antes de que la actividad termine.
- Una sesión en `pausada` sigue activa. Un estado `indeterminado` o parcial tampoco termina la actividad: no saber si una sesión terminó no equivale a que terminó.
- La actividad, y con ella la anulación, termina **solo** cuando el Observer informa, después de reconciliar sus fuentes, `sin_transmision` con `confianza = completa` **y** sin hueco de observación durante la actividad, es decir, con `observacion_continua_desde` anterior al inicio de la actividad (arquitectura, 2.1). Esa marca es la continuidad **conjunta** de las dos fuentes: se reinicia si se interrumpe el socket2 de Hyprland **o** la suscripción a PipeWire, porque durante una desconexión de PipeWire una captura por el portal puede empezar y terminar sin que se vea su nodo. La salud de las fuentes no basta: pueden estar sanas y desconocer una captura sin portal que empezó durante un hueco de conexión. La condición no exige `cobertura_actividad = completa`, que casi nunca se puede afirmar (por ejemplo, en el primer arranque no se ven las capturas anteriores a `ghostd`); exige que el Observer haya visto sin interrupción toda la actividad que motivó la anulación. Esta condición no depende de los identificadores de sesión, que cambian si el Observer se reinicia (su clave HMAC es por arranque).
- Una desconexión de PipeWire durante la actividad también es un hueco, aunque el socket2 siga conectado: al reconectar, `observacion_continua_desde` queda posterior al inicio de la actividad.
- Tras un reinicio del Observer o una reanudación, el Observer publica `inicializando` hasta conectar el socket2 y leer el registro completo de PipeWire (arquitectura, 2.1). `inicializando` no termina la actividad: mientras dura, la anulación y cualquier ocultación siguen como estaban. Una transmisión por el portal se recupera por su nodo; una captura sin portal que empezó antes del reinicio no se puede ver (Hyprland 0.56.2 no permite consultarlas) y queda en el mismo caso que KMS. Desde ese momento `observacion_continua_desde` es posterior al inicio de la actividad: hay un hueco de observación.
- **Hueco de observación con una anulación en vigor.** La anulación se mantiene: el auto-ocultado queda en pausa y Ghost sigue visible, que es la dirección conservadora de D2 (ante la duda no se oculta). Sin anulación en vigor, el hueco no cambia nada: la política sigue actuando sobre las sesiones nuevas, que sí se observan. La anulación sale de este estado solo por una acción del usuario, porque Hyprland 0.56.2 no da ninguna señal verificable que demuestre que no queda una captura sin portal activa:
  1. **"Reactivar el auto-ocultado"** (ver abajo).
  2. **Atajo de ocultar:** una ocultación manual reemplaza la anulación (gana la última acción del usuario) y nunca se deshace sola.
- **Cambio de instancia de Hyprland** (reinicio del compositor sin reiniciar `ghostd`) con una anulación en vigor: **no** levanta la anulación por sí solo. Las capturas por screencopy de la instancia anterior terminaron con ella, pero entre el arranque de la instancia nueva y la reconexión del socket2 pudo empezar una captura sin portal que siga activa, y no se puede consultar. Que PipeWire se sincronice sin nodos del portal tampoco lo demuestra: solo descarta las capturas por el portal (cuya terminación con el compositor es además una inferencia no verificada). La anulación se conserva hasta "Reactivar" o el atajo. Si `ghostd` también se reinicia (por ejemplo, al cerrar e iniciar sesión), no hay anulación anterior que conservar: no se guarda entre arranques.
- Una sesión que empiece en una actividad nueva puede volver a activar la política.

**"Reactivar el auto-ocultado".** Control explícito del panel, visible solo mientras hay una anulación en vigor y un hueco de observación durante la actividad. Se presenta así, separado de "Ocultar":

> **Reactivar el auto-ocultado**
> La actividad de captura no puede determinarse por completo. Al reactivar esta función, Ghost volverá a aplicar las reglas de ocultación cuando exista evidencia suficiente.

Qué hace y qué no hace:

| Aspecto | Comportamiento |
| --- | --- |
| Qué hace | Levanta la anulación manual de la actividad en curso, de forma explícita: es su único efecto. No oculta a Ghost por sí mismo |
| Qué no cambia | `cobertura_actividad`, `observacion_continua_desde`, `confianza`, el estado de las fuentes ni nada de lo que informa el Observer. El hueco sigue existiendo y el panel lo sigue indicando |
| Qué no significa | No confirma que no haya captura. Ghost nunca presenta el estado como "sin transmisión confirmada" por haberse pulsado |
| Cuándo vuelve a ocultar | Solo cuando una sesión **observada** cumple D15a con los ajustes efectivos de la actividad (por defecto, evidencia `receptor` aplicable; con los ajustes avanzados, lo que estos añadan). Una ausencia solo observable nunca oculta a Ghost, tampoco con "ocultar ante la duda", que se aplica a valoraciones de sesiones, no a ausencias |
| Diferencia con "Mostrar" | "Mostrar" crea una anulación; "Reactivar" la levanta. Son acciones distintas y no se confunden en la interfaz |

Si después de reactivar el Observer vuelve a `inicializando`, pasa a `indeterminado` o pierde una fuente, rige el comportamiento conservador de siempre: D2 (no se oculta ante la duda) y ninguna restauración de E1 ni de E2 sin una observación reconciliada. La reactivación no se guarda: no vale como confirmación para un `ghostd` reiniciado ni para otra actividad. Si el usuario vuelve a mostrar a Ghost, se crea una anulación nueva con las mismas reglas.

Ejemplo: se comparte una ventana, luego el monitor, Ghost se oculta, el usuario lo muestra, termina el monitor y sigue la ventana: no se vuelve a ocultar. Si después se comparte otra vez el monitor sin que la ventana haya terminado, tampoco.

### D15e: recuperación

| Situación | Qué hace Ghost |
| --- | --- |
| Ocultación automática confirmada; la transmisión pasa a `pausada`, `indeterminado` o a una observación parcial | Sigue oculto |
| Ocultación automática confirmada; la captura termina (transmisión por el portal o, con el ajuste de D15b, captura sin portal) | Sigue oculto, salvo que el usuario activara "restaurar al terminar" (D4) |
| Ocultación manual (atajo) | Nunca se restaura sola |
| El usuario muestra a Ghost | Se muestra; se aplica D15d |
| Ocultación automática **provisional** y la sesión termina sin nodo del portal | Excepción E1 |
| Ocultación automática **provisional** y la sesión se confirma, pero su valoración no cumple D15a | Excepción E2 |

**Excepción E1 a D4.** Junto con E2, es la única restauración automática por defecto, y solo se aplica a una ocultación automática **provisional** (momento "al primer indicio"):

1. El Observer informa el fin de la sesión que causó la ocultación (evento 0).
2. La Policy calcula el vencimiento a partir del instante original: `vence = t_evento1 + gracia`, con los dos valores tal como los publica el Observer y el mismo reloj monotónico. No arranca una espera nueva al recibir la observación: si la recibe 500 ms después del evento 1, quedan 1500 ms; si ya venció, decide en el acto.
3. Si hasta `vence` no aparece el nodo del portal, era una captura breve sin portal: Ghost se restaura. Esto solo vale si **las dos fuentes** se observaron sin interrupción durante todo el intervalo entre `t_evento1` y `vence`: `observacion_continua_desde` (la continuidad conjunta, arquitectura 2.1) anterior a `t_evento1`. Si PipeWire se desconectó en ese intervalo, el nodo pudo aparecer y desaparecer sin verse; si se desconectó el socket2, pudo empezar una captura sin portal que siga activa al vencer la gracia. En los dos casos E1 no se aplica y la ocultación sigue la regla general de D4 (no se restaura sola).
4. Si el nodo aparece antes de `vence` (señal tardía durante la espera), la ocultación pasa a confirmada: no se restaura.

E1 nunca restaura una ocultación manual ni una automática confirmada. Si el usuario oculta a Ghost con el atajo durante la espera, la ocultación pasa a manual y E1 deja de aplicarse.

**Excepción E2 a D4: confirmación que no cumple D15a.** Con "al primer indicio", Ghost se oculta con el evento 1 de tipo `monitor`/`region`, antes de saber qué captura es. Si la sesión se confirma y su valoración **no** cumple D15a con los ajustes efectivos de la actividad (D15f), la ocultación provisional se revierte. Casos de hoy:

- una transmisión por el portal desde una app sin fila en la matriz (hoy, Brave): `desconocido`, que por defecto no activa el auto-ocultado;
- una grabación larga sin portal, que por defecto no lo activa (D15b), salvo con el ajuste "ocultar también ante capturas persistentes sin portal detectables".

Condiciones, todas necesarias:

1. La confirmación es clara: `confianza = completa` y las mismas condiciones de observación que E1, es decir, continuidad conjunta desde `t_evento1` (`observacion_continua_desde` anterior a `t_evento1`) y ninguna posible suspensión sin una observación reconciliada posterior (arquitectura, 2.5). Si la valoración en la confirmación es `indeterminado` o parcial, no hay restauración: la ocultación sigue según D4. No saber no autoriza a mostrar a Ghost.
2. Ninguna otra sesión activa de la actividad cumple D15a. Si alguna lo cumple, la ocultación pasa a confirmada por esa sesión.
3. La ocultación sigue siendo automática y provisional: E2 nunca restaura una ocultación manual ni una confirmada. Un atajo de ocultar durante la espera la convierte en manual.

Si el usuario tiene "ocultar ante la duda" o "cualquier transmisión", una valoración `desconocido` sí cumple D15a con esos ajustes y E2 no restaura. Del mismo modo, con "ocultar también ante capturas persistentes sin portal detectables" activado, una captura sin portal confirmada cumple D15a y E2 no restaura; con el ajuste desactivado, E2 la restaura si se cumplen sus condiciones.

**Señales tardías después de restaurar.** Si el nodo aparece después de que E1 restaurara a Ghost, el Observer lo informa como sesión confirmada y la Policy reevalúa desde D15a, con estas reglas para que no haya ciclos:

- Si hay una anulación manual en vigor (el usuario mostró a Ghost en esta actividad), no se oculta.
- Si no la hay y D15a lo pide, se oculta una vez, como ocultación confirmada. Desde ese momento ni E1 ni E2 vuelven a aplicarse en esa actividad.
- Lo mismo tras una restauración por E2: si más tarde una sesión de la actividad cumple D15a, se oculta una vez, como confirmada.
- En una actividad hay como mucho **una** restauración automática, por E1 o por E2. La secuencia más larga posible sin intervención del usuario es: oculta (provisional), restaura (E1 o E2), oculta (confirmada).

Por qué la gracia y no la histéresis: la gracia responde a "¿va a aparecer el nodo?", que es el riesgo de E1; la histéresis responde a "¿este 0 es un parpadeo?", y en P0c solo se aplica a sesiones ya confirmadas. Diferencia con el prototipo: en P0c, una sesión `pendiente` que recibe el 0 pasa a `sin_transmision` en el acto y la gracia es una constante interna; el contrato v0.2 del Observer publica `t_evento1` por sesión y la gracia vigente (arquitectura, 2.1).

**Plazos, suspensión y temporizadores** (arquitectura, 2.5). Todas las marcas y plazos usan un solo reloj, `CLOCK_BOOTTIME`, que sigue avanzando durante la suspensión. El Core guarda un único vencimiento pendiente y cada llamada a la Policy lo sustituye. La reanudación se detecta con la señal `PrepareForSleep` de logind y, siempre, comparando cuánto avanzaron `CLOCK_BOOTTIME` y `CLOCK_MONOTONIC` (que no avanza en suspensión) desde la muestra anterior, con un umbral derivado de la resolución y el error medido de los relojes (pendiente de medir; cualquier Δ por encima cuenta como posible suspensión, también una suspensión de menos de un segundo); si no se puede determinar, el estado pasa a `indeterminado` y no se ejecuta ninguna restauración pendiente.

**Regla de E1 y E2 tras una posible suspensión.** Ni un vencimiento de E1 ni una confirmación evaluada por E2 ejecutan una restauración hasta que el Core haya descartado una suspensión en ese mismo instante y, si la hubo después del evento 1, el Observer haya publicado una observación reconciliada. Si no se puede determinar si hubo suspensión, Ghost sigue oculto (arquitectura, 2.5: "Carrera al reanudar"). Al reanudar el equipo, el vencimiento pendiente se descarta y el Observer vuelve a `inicializando`: un plazo antiguo nunca restaura a Ghost con información anterior a la suspensión. E1 y E2 solo se aplican con una observación reconciliada.

Coste: con "al primer indicio", una captura de pantalla con `grim` oculta a Ghost unos 2 s. Es otra razón para que "al confirmar" sea el momento por defecto.

### D15f: configuración y precedencia

Cada ajuste de D15 (activación, momento, "ocultar ante la duda", "ocultar en cualquier transmisión", "ocultar también ante capturas persistentes sin portal detectables", "restaurar al terminar", lista de superficies) se resuelve por niveles:

| Precedencia | Nivel | Función |
| --- | --- | --- |
| 1 | Acción manual del usuario (mostrar, ocultar, reactivar) | Prioridad inmediata, en cualquier momento |
| 2 | Configuración del perfil (General, Technical, Presentation) | Excepciones que el usuario define para ese perfil |
| 3 | Configuración global | Preferencias generales del usuario |
| 4 | Valor predeterminado | Comportamiento inicial de Ghost (todo lo de D15 desactivado, salvo el momento "al confirmar" y la lista global de superficies) |

Las tres acciones manuales y su efecto:

| Acción | Efecto |
| --- | --- |
| Mostrar | Muestra a Ghost y crea una anulación manual para la actividad en curso (D15d) |
| Reactivar el auto-ocultado | Levanta exclusivamente esa anulación. No muestra ni oculta nada |
| Ocultar (atajo) | Crea una ocultación manual, que prevalece sobre la política automática y nunca se deshace sola |

Ninguna de las tres cambia la cobertura, la confianza ni nada de lo que informa el Observer. Si dos acciones manuales se suceden, gana la última.

- Un perfil solo tiene los ajustes que el usuario configuró en él; los demás los hereda del nivel global. Ningún perfil cambia un ajuste global.
- **Instantánea por actividad:** al empezar una actividad de captura (D15d), la Policy fija los ajustes efectivos. Cambiar de perfil o de configuración durante la actividad se aplica a la siguiente. Las acciones manuales (mostrar, ocultar, reactivar) siguen teniendo efecto inmediato.

### Motivo al volver a mostrarse

Mientras Ghost está oculto no hay indicadores en pantalla. Al volver a mostrarse, el panel indica qué pasó, sin robar el foco y con un mensaje distinto por tipo de ocultación:

| Tipo | Mensaje (ejemplo) |
| --- | --- |
| Automática confirmada | "Me oculté a las 16:32 porque se compartía el monitor de una forma que deja hueco." |
| Automática confirmada por una captura sin portal (ajuste de D15b) | "Me oculté a las 16:32 porque detecté una captura de pantalla persistente sin portal, como una grabación local." |
| Provisional restaurada por E1 | "Me oculté 2 s a las 16:32 por una captura breve sin portal, como una captura de pantalla." |
| Provisional restaurada por E2 | "Me oculté a las 16:32 al empezar una captura. Vuelvo porque no hay pruebas de que esta captura deje mi hueco." (o "porque es una grabación sin portal", según el caso) |
| Manual (atajo) | Sin explicación: solo "Oculto con el atajo desde las 16:32" en el estado del panel |

## Pruebas de aceptación

Son los criterios con los que se comprobará la implementación cuando se autorice. Ninguno se ha ejecutado todavía.

| # | Criterio |
| --- | --- |
| A19 | Con D15a por defecto: compartir una ventana con evidencia `receptor` no oculta a Ghost; compartir el monitor oculta a Ghost **solo** si la combinación tiene una valoración `omitido_con_hueco` con evidencia aplicable (hoy, Firefox, Zoom y Discord en 0.56.2). Con Brave (sin fila), compartir el monitor no lo oculta salvo con "ocultar ante la duda", y la valoración sigue siendo `desconocido` con ese ajuste activado |
| A20 | Tras una anulación manual, ninguna sesión de la misma actividad vuelve a ocultar a Ghost: sesiones simultáneas (ventana + monitor), el fin de una mientras sigue la otra, una sesión en `pausada`, un paso por `indeterminado` y un reinicio del Observer (identificadores nuevos). Caso específico: reiniciar el Observer durante una transmisión por el portal; mientras está en `inicializando` la anulación no desaparece, y tras reconciliar recupera la transmisión por su nodo. Tras ese reinicio, aunque el Observer publique `sin_transmision` con `confianza = completa`, la anulación sigue porque hubo un hueco de observación durante la actividad, y solo termina con "Reactivar el auto-ocultado" o con el atajo de ocultar; un cambio de instancia de Hyprland no la levanta. Caso PipeWire: durante una actividad con anulación, PipeWire se desconecta con el socket2 conectado; en ese intervalo empieza y termina una captura por el portal; PipeWire reconecta y el nodo ya no existe. Aunque el Observer publique `sin_transmision` con las dos fuentes sanas, la anulación sigue, porque `pipewire_observado_desde` y con ella la continuidad conjunta son posteriores al inicio de la actividad. Sin hueco en ninguna fuente, cuando el Observer informa `sin_transmision` con `confianza = completa`, la actividad termina y una sesión nueva sí puede ocultarlo |
| A21 | Con "restaurar al terminar" desactivado, una ocultación confirmada sigue tras `pausada`, `indeterminado` y `terminada`; una provisional se revierte por E1 o E2 cuando se cumplen sus condiciones; una manual nunca se revierte. Una superficie excluida de la lista del perfil nunca se oculta automáticamente |
| A22 | Al primer indicio, con capturas breves (`grim` de monitor y de región, y otra herramienta de screencopy disponible): se miden `t_ocultar` (evento 1 → todas las superficies desmapeadas) y `t_restaurar` (vencimiento de la gracia sin nodo → todas las superficies de nuevo mapeadas y dibujadas). Objetivo provisional de `t_restaurar`: 300 ms, así que la ausencia total esperada es de unos 2,3 s desde el evento 1. La ventana activa no cambia y el selector de captura, si está abierto, no pierde el foco ni se cierra. `grim` no representa todas las capturas breves posibles |
| A23 | Con registros sintéticos se comprueba la **secuencia completa de órdenes** a la UI, no solo que llega la señal: (a) nodo durante la espera: oculta y no restaura; (b) nodo después de restaurar, sin anulación: oculta, restaura, oculta, y nada más aunque sigan llegando eventos 0/1 o nodos en esa actividad; (c) nodo después de restaurar, con anulación: ninguna ocultación; (d) observación recibida tarde (500 ms después del evento 1): restaura en `t_evento1 + gracia`, no 2 s después de recibirla; (e) atajo durante la espera: no restaura; (f) órdenes duplicadas: la misma observación entregada dos veces no produce dos órdenes, tampoco si la segunda llega mientras `ocultar` está pendiente; una respuesta del UI Controller que llega después de `plazo_confirmacion` no genera órdenes; una orden fallida se reintenta una sola vez y después queda `fallo_visibilidad`; si la decisión cambia con una orden pendiente, la nueva lleva un `id` mayor y la respuesta de la anterior se ignora; un reintento lleva un `id` nuevo; **finalización fuera de orden:** la orden 10 (`ocultar`) se retrasa, la 11 (`mostrar`) se aplica y la respuesta de la 10 llega después: el estado final es el de la 11 y `visibilidad_confirmada` no retrocede; tras un fallo con `visibilidad_real = desconocida`, `ocultar` acaba en `oculta` por la garantía del Core y `mostrar` deja `fallo_visibilidad` sin forzar nada; (g) un vencimiento obsoleto (sustituido por otro) no produce órdenes; (h) suspensión durante la espera: al reanudar no se restaura hasta la observación reconciliada, con la reanudación detectada por `PrepareForSleep`, por la comparación de relojes y, sin ninguno de los dos, quedando en `indeterminado`; (i) carrera al reanudar: el vencimiento de E1 se procesa antes de que llegue la señal de logind y no restaura, porque la comparación de relojes de ese instante detecta la suspensión; (j) dos relojes con un desfase inicial grande y sin suspensión: Δ ≈ 0 y no se detecta ninguna; (k) suspensión breve: a E1 le quedan 300 ms y el equipo se suspende 600 ms; Δ ≈ 600 ms > ε, cuenta como posible suspensión y no se restaura hasta la observación reconciliada; (l) ε sin medir: el resultado es `desconocido` y E1 no restaura; (m) recuperación de `ghost-ui` obsoleta: la orden 10 (`ocultar`) provoca terminar y relanzar `ghost-ui`, el usuario pulsa Mostrar (orden 11) durante la recuperación y `ghost-ui` arranca visible; la recuperación no aplica el contenido de la orden 10 y no cambia la ventana activa; (n) desconexión de PipeWire con el socket2 conectado durante una espera de E1: E1 no se aplica y Ghost sigue oculto según D4, también si tras reconectar no hay nodo, porque pudo aparecer y desaparecer durante el hueco; (o) desconexión del socket2 con PipeWire conectado durante una espera de E1: en el hueco empieza una captura sin portal que sigue activa al vencer la gracia; E1 no se aplica y Ghost sigue oculto según D4; (p) cambio de instancia de Hyprland con una anulación en vigor: la anulación se conserva en todos los casos, con un nodo del portal tras la sincronización de PipeWire, con PipeWire no disponible y también sin nodos, incluido el escenario de una captura sin portal que empieza en la instancia nueva antes de que el socket2 se reconecte; solo "Reactivar" o el atajo la levantan; (q) capturas sin portal con "al confirmar": (q1) con los ajustes por defecto, una grabación sin portal del monitor pasa a `fase = confirmada` al vencer la gracia y **no** oculta a Ghost; el indicador la muestra como captura sin portal, no como transmisión; (q2) con "ocultar también ante capturas persistentes sin portal detectables" activado, la misma grabación sí oculta a Ghost al vencer la gracia, también una sin fila en la matriz (`wf-recorder` de región), sin restauración posterior por E1 ni E2; (q3) en los dos casos la sesión sigue clasificada como `captura_sin_portal`, nunca `transmitiendo`; (q4) con el ajuste activado, un `grim` más corto que la gracia no oculta a Ghost; (q5) con el ajuste activado, una grabación por KMS (`gpu-screen-recorder`) no produce ninguna sesión observable (ni evento de Hyprland ni nodo del portal, como en P0c) y no oculta a Ghost |
| A24 | Los mensajes de recuperación (automática confirmada por el portal, automática confirmada por una captura sin portal, E1, E2 y manual) son distintos entre sí y ninguno cambia la ventana activa |
| A25 | Precedencia (D15f): un ajuste de perfil prevalece sobre el global solo si el usuario lo configuró en ese perfil; cambiar de perfil durante una actividad no cambia la visibilidad hasta la actividad siguiente; mostrar u ocultar a mano tiene efecto inmediato |
| A26 | "Reactivar el auto-ocultado", con un hueco de observación y una anulación en vigor: (a) solo aparece en ese estado; (b) al pulsarlo, `cobertura_actividad`, `observacion_continua_desde`, `confianza` y el estado publicado no cambian, y ningún texto dice "sin transmisión confirmada"; (c) no oculta a Ghost por sí mismo, ni después ante un `sin_transmision` solo observable, tampoco con "ocultar ante la duda"; (d) una sesión observada con `omitido_con_hueco` aplicable sí lo oculta; (e) tras un paso por `inicializando` o `indeterminado` no se oculta por D2, y tras reiniciar `ghostd` la reactivación no se conserva |
| A27 | Primer arranque de `ghostd`: `cobertura_actividad = incompleta` y `observacion_continua_desde` = instante de la reconciliación inicial. Sin anulación previa, una sesión nueva observada con `omitido_con_hueco` aplicable oculta a Ghost. Si el usuario lo muestra, la anulación termina normalmente con `sin_transmision` y `confianza = completa` (no hubo hueco durante la actividad), sin necesitar "Reactivar". En ningún momento el estado se presenta como "sin transmisión confirmada" |
| A28 | Excepción E2, con "al primer indicio" y registros sintéticos: (a) transmisión por el portal desde Brave (`desconocido`): oculta con el evento 1 y restaura al confirmarse; (b) grabación sin portal de 5 s: oculta con el evento 1 y, con "ocultar también ante capturas persistentes sin portal detectables" desactivado, restaura al vencer la gracia; con el ajuste activado, la ocultación pasa a confirmada y no restaura; (c) con "ocultar ante la duda", el caso (a) no restaura; (d) confirmación con `confianza = parcial` o con un hueco de observación desde `t_evento1`: no restaura; (e) otra sesión activa que cumple D15a (Firefox + `monitor`): no restaura y la ocultación pasa a confirmada; (f) tras restaurar por E2, una sesión que cumple D15a oculta una vez y no hay más restauraciones automáticas en esa actividad; (g) atajo durante la espera: no restaura; (h) el mensaje de E2 es distinto de los de E1 y de la ocultación confirmada |

## Decisiones de las revisiones

| Pregunta | Decisión |
| --- | --- |
| Momento por defecto | Al confirmar |
| "Ocultar ante la duda" en el primer uso | No se pregunta; ajuste avanzado con sus consecuencias explicadas |
| Lista de superficies | Global por defecto, con excepciones por perfil |
| Riesgo de E1 | Aceptable solo con la espera de la gracia del Observer y el tratamiento de señales tardías |
| Quién espera la gracia | La Policy, con el instante del evento 1 y la gracia que publica el Observer |
| Capturas persistentes sin portal | Ajuste avanzado "ocultar también ante capturas persistentes sin portal detectables", desactivado por defecto, limitado a lo que el Observer detecta (decisión de producto, 2026-12-17) |
| Ajustes avanzados por perfil | Sí, con la precedencia de D15f y una instantánea por actividad |
| Filas de screencopy (ajuste de redacción tras ADR-0004, 2026-12-17) | Las mediciones de `grim` y `wf-recorder` son documentación, no filas aplicables: el Observer no identifica la herramienta de una captura sin portal. Sin cambio de comportamiento: por defecto no oculta, y el ajuste avanzado actúa sin mirar la matriz |
| Salida manual con un hueco de observación (antes: "cobertura incompleta") | "Reactivar el auto-ocultado", **aprobado como decisión de producto** (2026-12-17) con cinco condiciones: no cambia la cobertura, no confirma ausencia, no se salta D15a, se distingue de "Mostrar" y no sobrevive a estados indeterminados ni reinicios |

## Revisión tras la aprobación: orden nodo-evento (R-D15b, aprobada el 2026-12-19)

Pendiente desde la aprobación de ADR-0004 (decisión 3). **Aprobada por el usuario como decisión documental el 2026-12-19**, con la opción B; prevalece sobre el texto de arriba donde difieran, y las menciones de la lista "Menciones corregidas" ya están aplicadas. No autoriza implementar; A48–A55 siguen sin ejecutar. Cambia la definición de "confirmar" de la ruta por el portal, la cifra de exposición inicial y las menciones a apps sin fila. No cambia D15a, D15c, D15d, D15f ni las excepciones E1 y E2. Versión: cuarta (incorpora tres revisiones externas del 2026-12-19; la cuarta vuelve `incierta` la asociación ante un segundo evento 1 dentro de la gracia, añade A52(g) para el evento real tras un `grim` y registra la opción B: `temporal` no basta para `compatible`).

### Qué cambió en los datos

- **El nodo del portal puede llegar antes que el evento de Hyprland.** P0c ya lo había visto una vez, con 37 ms (`docs/pruebas/P0c.md`, hallazgo 3), y lo trató como un paso breve por `portal_sin_actividad`. R1–R6 (0.56.2) y S1–S5 (0.57.2 parcheado) muestran que no es raro ni breve: Firefox, evento primero (2 a 200 ms); Zoom compartiendo ventana, nodo primero (70 ms, R3); Discord, nodo primero (1,2 a 1,5 s, R5 y R6, y de nuevo en S4 y S5). Mientras el nodo espera al evento, el Observer está en `portal_sin_actividad` (`indeterminado`).
- **Zoom y Discord ya tienen filas** (ADR-0004): `window` sin hueco en los dos sistemas; `monitor` con hueco en 0.56.2 y sin hueco en 0.57.2 con el parche `activo`. La única app sin fila del entorno prioritario es Brave (`sin_ficha`).

### Ninguna señal vincula un nodo con una sesión de Hyprland

El evento `screencastv2` da el tipo y el nombre de lo capturado; el nodo del portal da el consumidor. Nada en ninguno de los dos identifica al otro. **Toda asociación entre un nodo y una sesión es temporal**: también la del orden evento primero que aprobó D15b ("aparece el nodo dentro de la gracia"). Por eso las reglas de abajo valen para los dos órdenes.

Una pareja nodo-evento puede ser una transmisión o una coincidencia: un nodo preparado (Discord antes de empezar) y un `grim`, o un evento de screencopy y el nodo de una app que acaba de abrir el portal.

### Estados de la asociación

| `asociacion` | Cuándo | Qué hace la Policy |
| --- | --- | --- |
| `temporal` | En el instante de asociar hay un solo candidato de cada lado: un nodo sin sesión y una sesión sin nodo. Se evalúa en ese instante (con el evento 1 si el nodo esperaba; con el nodo si el evento iba primero) y no depende de lo que llegue después | Aplica la fila del consumidor de ese nodo, con `nivel` como mucho `advertencia` salvo que una señal adicional vincule nodo y sesión (ver más abajo) |
| `incierta` | Al asociar hay más de un candidato en algún lado (dos nodos esperando, o dos sesiones sin nodo), o la pareja se rompe después por evidencia (ver "Pareja rota") | `nivel = indeterminado`, `efecto_visual = desconocido`, **no aplica ninguna fila**. Indicador "estado desconocido". Con "ocultar ante la duda", lo que D15a dice para `indeterminado` |

Reglas:

- **Una asociación `incierta` no vuelve a `temporal` durante la sesión afectada.** Que un candidato desaparezca no confirma el que queda: no hay señal que diga que el que se fue era el sobrante. El Observer conserva los consumidores de todos los candidatos (como pide D16e para los datos que no coinciden) y la fila sigue sin aplicarse hasta que la sesión termina.
- **Un evento 1 posterior no reasigna una asociación ya hecha, pero dentro de la gracia la vuelve `incierta`.** Si otra sesión empieza mientras la primera sigue activa y antes de que pasen 2 s (la gracia de D12) desde el instante de asociar, ya no se sabe cuál de las dos corresponde al nodo: puede ser un `grim` que se asoció primero y el evento real de la app. Las dos sesiones quedan `incierta`, con los consumidores conservados, y no se aplica ninguna fila hasta que terminan. Pasada la gracia, un evento 1 nuevo es una sesión nueva y sigue su propio camino (otro nodo, captura superpuesta o captura sin portal). La confirmación sigue siendo inmediata, así que no vuelve la contradicción de la segunda versión: lo que cambia después es la asociación, no el instante de confirmar. Una ocultación ya hecha con la asociación anterior sigue la regla D4.
- **Una pausa no rompe la asociación.** En 0.56.2, compartir una ventana alterna 0/1 con pausas de 100 a 400 ms (P0c, hallazgo 1). Un evento 0 seguido de un 1 dentro de la histéresis (1,5 s), con el nodo vivo, es la misma sesión y conserva su asociación.

**Caso que el Observer no distingue.** Si el `grim` termina y el evento real llega dentro de la histéresis (por ejemplo, el 0 del `grim` a los 200 ms y el 1 de la app a los 800 ms, con el nodo vivo), es idéntico a una pausa: el Observer lo trata como la misma sesión y conserva la asociación. El resultado final es correcto, porque el nodo sí pertenece a esa transmisión, pero se llegó a él por coincidencia: durante esos 200 ms la sesión `grim` aplicó la fila del nodo. No hay señal en 0.56.2 ni en 0.57.2 que separe los dos casos; queda escrito como límite.

**Pareja rota.** Si la sesión termina (un evento 0 no seguido de un 1 dentro de la histéresis) antes de la gracia y el nodo sigue vivo sin otra sesión, el Observer la reclasifica como captura breve (nota `captura_superpuesta`): la asociación pasa a `incierta` para esa sesión, y el nodo vuelve a `portal_sin_actividad`, disponible para una asociación nueva. El evento real de la app crea después una sesión nueva, que se asocia según la tabla.

Si con esa pareja ya hubo una ocultación confirmada (con "al confirmar" y una fila que oculte), rige D4: **la ocultación no se revierte sola** porque la captura fuera breve. Los 200 ms de `grim` describen la captura, no la duración de la ocultación. Con "restaurar al terminar", se restaura al terminar la actividad como siempre.

### Qué permite una asociación `temporal` (decidido: opción B, 2026-12-19)

Incluso con un solo candidato de cada lado, la pareja puede ser un `grim` y un nodo preparado: ninguna señal los vincula, solo la coincidencia en el tiempo. El usuario eligió la opción B:

- El Observer publica `asociacion = temporal` como dato.
- **`nivel = compatible` exige además una señal que vincule el nodo con la sesión**, y sigue sujeto a D16 y R-B. Sin ella, la Policy da como mucho `nivel = advertencia`.
- El `efecto_visual` y `ghost_visible` de la fila siguen disponibles para D15a, así que el auto-ocultado puede usarlos. La observación indica que su origen es una asociación temporal, y el indicador lo muestra como estimado. Es una elección consciente: un `grim` que coincida con un nodo preparado puede ocultar a Ghost, y la ocultación se queda por D4 hasta que el usuario lo muestre.

Descartada, la opción A: que `temporal` bastara para `compatible`. Hoy no se conoce ninguna señal de vínculo, así que, mientras no aparezca, ninguna transmisión por el portal llega a `compatible`; se registra como trabajo pendiente (candidatos a investigar: un identificador de sesión del portal visible en Hyprland, o el parche v3). [ADR-0006](0006-parche-v3.md) (aprobado el 2026-12-19) descarta el PID como señal de vínculo y deja pendiente una señal por flujo, que exigiría parchear xdph.

### Qué informa el Observer mientras el nodo espera

- `portal_sin_actividad`, con `confianza` según la salud de las fuentes, consumidores del nodo identificados como siempre (D16c), y **sin** tipo ni sesión.
- La Policy lo valora `indeterminado`. Por defecto muestra el indicador "estado desconocido", como dice la arquitectura (sección 4, fila `portal_sin_actividad`), y no activa el auto-ocultado (D2). Con "ocultar ante la duda", se aplica lo que D15a ya dice para `indeterminado`; esta revisión no lo cambia.
- No hay plazo: un nodo puede esperar indefinidamente (una app que preparó el portal y no empezó, o una transmisión pausada). Solo su desaparición o un evento cambian el estado.

### Confirmación y órdenes

| Orden | Qué publica el Observer | Cuándo pasa a `fase = confirmada` |
| --- | --- | --- |
| Evento primero | Evento 1 → sesión `provisional` | Al aparecer el nodo, dentro de la gracia (2 s), con la asociación que dé la tabla |
| Nodo primero | Nodo sin sesión → `portal_sin_actividad` | Con el evento 1: la sesión nace confirmada, con la asociación que dé la tabla, en una sola observación, sin una `provisional` intermedia |
| Evento sin nodo | Evento 1 → `provisional` | Al vencer la gracia, como captura sin portal si sigue activa. Sin cambios |
| Nodo sin evento | `portal_sin_actividad` mientras exista el nodo | Nunca. Si el nodo desaparece sin evento, `sin_transmision` |

Con el nodo primero, "al primer indicio" y "al confirmar" coinciden. Como el Observer publica una sola observación, la Policy evalúa una vez y emite como mucho una orden; si una implementación publicara igualmente una `provisional` y la confirmada casi a la vez, la regla de la arquitectura (2.2: no se emite una orden si hay una pendiente con la misma acción) evita la segunda. E1 no se aplica en este orden, porque el nodo ya existe cuando llega el evento.

### Intervalo evento–confirmación

Sustituye la cifra "20 a 400 ms" en D15a ("Cómo se presenta al usuario"), D15b ("Qué es confirmar") y la arquitectura (2.1 "Parámetros" y 4.1):

| Orden | Intervalo evento–confirmación | Fuente |
| --- | --- | --- |
| Evento primero | De unos milisegundos a 400 ms | P0a, P0c, R1, R2 |
| Nodo primero | 0 ms: la confirmación llega con el evento | P0c (37 ms), R3, R5, R6, S4, S5 |

Este intervalo no es la exposición. La exposición empieza con el primer fotograma transmitido, que no se ha medido en ningún orden. **Inferido, no verificado:** que en el orden nodo primero no se transmiten fotogramas antes del evento de Hyprland. XDPH obtiene la imagen del compositor, así que en principio no hay fotogramas sin una sesión de captura en Hyprland, pero no se ha comprobado. Hasta medirlo (A55), el texto al usuario dice "en los primeros instantes", sin cifra para este orden.

### Menciones corregidas al aprobarla

- D15a, "Consecuencia que conviene conocer": "hoy Brave, Zoom y Discord" pasa a "hoy Brave". Con el sistema migrado, compartir el monitor desde Zoom o Discord tiene filas `omitido_sin_hueco` (que, con la revisión R-A de ADR-0004, no se aplican mientras el parche sea `desconocido`); en 0.56.2, `omitido_con_hueco`.
- E2, primer caso: "(Brave, Zoom, Discord)" pasa a "(hoy, Brave)".
- A19: el ejemplo "hoy, Firefox 160 en 0.56.2" pasa a "hoy, Firefox, Zoom y Discord en 0.56.2", y "Con Brave, Zoom o Discord (sin fila en la matriz)" pasa a "Con Brave (sin fila)".
- "Contexto", "Datos medidos": se añaden los nodos primero de R3, R5, R6, S4 y S5 junto al de 37 ms que ya figura.
- Arquitectura, sección 4, fila "`monitor`, `region` sin fila aplicable": "hoy: Brave, Zoom, Discord" pasa a "hoy: Brave; `region` en general".
- Arquitectura, 2.1: campo nuevo `asociacion` (`temporal`, `incierta`) por sesión, y su regla en la Policy (2.2). En 2.2, `temporal` sin señal de vínculo limita `nivel` a `advertencia`.

### Pruebas propuestas (sin ejecutar)

| # | Criterio |
| --- | --- |
| A48 | Registros sintéticos, orden evento primero (nodo a 20, 200 y 400 ms): la sesión pasa de `provisional` a `confirmada` con `asociacion = temporal`; con "al confirmar" y una valoración que oculta, una sola orden `ocultar`; aunque la fila cumpla R-B (dos inicios grabados), `nivel = advertencia` porque no hay señal de vínculo (opción B) |
| A49 | Orden nodo primero (nodo 37 ms, 70 ms, 1,2 s y 1,5 s antes del evento): mientras espera, `portal_sin_actividad` y ninguna orden por defecto; con el evento 1, una sola observación `confirmada`, `asociacion = temporal`, y una sola orden con "al confirmar" o "al primer indicio". Ninguna observación `provisional` para esa sesión; en los dos órdenes, `nivel = advertencia` como mucho (opción B), sin cambiar el número de órdenes |
| A50 | Nodo sin evento durante 60 s: `portal_sin_actividad` todo el tiempo, sin órdenes por defecto; al desaparecer el nodo, `sin_transmision` |
| A51 | Evento sin nodo: comportamiento de siempre (captura sin portal al vencer la gracia; E1 con "al primer indicio") |
| A52 | Asociación: (a) dos nodos esperando y un evento 1: `incierta`, `nivel = indeterminado`, ninguna fila y ninguna orden por defecto; cuando un nodo desaparece, **sigue** `incierta` hasta que la sesión termina, con los consumidores de los dos candidatos; (b) evento primero con dos sesiones sin nodo y un nodo: igual; (c) un evento 1 que llega después de una asociación `temporal`, pasada la gracia o con la primera sesión ya terminada, no la cambia y abre su propia sesión; si llega dentro de la gracia con la primera aún activa, rige (g1); (d) nodo esperando y `grim`: asociación `temporal` en el evento, pareja rota al terminar antes de la gracia (`captura_superpuesta`, la sesión pasa a `incierta`, el nodo vuelve a esperar) y, con el evento real, sesión nueva `temporal`; (e) si en (d) hubo ocultación confirmada, sigue oculta después de la captura breve (D4); (f) sesión asociada con un 0 de 300 ms seguido de un 1 y el nodo vivo: misma sesión, asociación sin cambios, sin pareja rota; (g) nodo esperando, `grim` asociado `temporal` y evento real de la app: (g1) el 1 real llega a los 800 ms mientras el `grim` sigue activo: las dos sesiones pasan a `incierta`, ninguna fila, y una ocultación previa sigue por D4; (g2) el 0 del `grim` a los 200 ms y el 1 real a los 800 ms, dentro de la histéresis: misma sesión, asociación conservada, sin pareja rota (límite documentado); (g3) el 1 real llega a los 2,5 s, pasada la gracia, con el `grim` ya terminado por histéresis: pareja rota en el `grim` y sesión nueva `temporal` con el nodo |
| A53 | En vivo, con Discord compartiendo `monitor`: el registro del Observer muestra el nodo antes del evento y una sola observación confirmada. Verifica el orden de las señales y la confirmación única, no el primer fotograma. Requiere autorización |
| A54 | En vivo, **orden entre el evento y el estado `running`**: con Discord y con Firefox, instante del evento de Hyprland frente al instante en que el nodo del portal pasa a `running`, leído en solo lectura. El estado del nodo no es la entrega de un búfer: no mide el primer fotograma. Requiere autorización |
| A55 | En vivo, **primer fotograma**: registrar el primer búfer con imagen válida que entrega el nodo del portal y la emisión del evento de Hyprland en el mismo reloj, o con relojes correlacionados y su error conocido. Solo con contenido sintético en pantalla y sin guardar la imagen (basta su marca de tiempo y que no esté vacía). El método exacto (consumidor de prueba o perfilador de PipeWire) se propone antes de ejecutarla. La grabación de R-B comprueba lo que vio el receptor, no este instante. Requiere autorización |

## Qué no demuestra esta aprobación

- Que Ghost pueda excluirse de todas las capturas: la exclusión de captura sigue dependiendo del compositor y de la ruta (ver "Alcance").
- Que el Observer reconozca todos los mecanismos de grabación: KMS, hardware externo y otra máquina quedan fuera (principio 1 de la arquitectura).
- Que el comportamiento descrito funcione en el equipo real.

## Pendiente de validación técnica

Estos puntos no son motivo para reabrir el ADR; se validarán cuando se autorice la implementación, en el Zenbook con Fedora 45 y Hyprland 0.56.2:

| Punto | Qué falta |
| --- | --- |
| Plazos de E1 y E2 en la Policy | Probar que el vencimiento se calcula desde `t_evento1` y que la Policy no tiene una gracia propia |
| Detección de la suspensión | Comprobar la señal `PrepareForSleep` de logind y la comparación de `CLOCK_BOOTTIME` con `CLOCK_MONOTONIC`; medir el umbral ε |
| Serialización de órdenes | Comprobar el orden, el descarte de `id` antiguos y las respuestas tardías en el UI Controller |
| Recuperación de `ghost-ui` | Comprobar que el relanzamiento toma el estado del Core y no cambia la ventana activa |
| Continuidad del Observer | Comprobar `inicializando`, la reconciliación y las marcas de continuidad de las dos fuentes |
| Latencias | Medir `t_ocultar` y `t_restaurar` (A22) |
| Cambio de instancia de Hyprland | Verificar si las capturas por el portal terminan con el compositor (hoy es una inferencia) |
| Evidencia de otras apps | Depende de D16: hoy solo Firefox 160 tiene filas `receptor` |

Lo que queda fuera de D15: D16 (qué combinaciones tienen evidencia aplicable) y D17 (el selector).
