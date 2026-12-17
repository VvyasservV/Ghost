# P0c: detector de estado de compartición (prototipo de solo lectura)

Estado: **congelado el 2026-12-17.** Sus decisiones pasan a la [arquitectura v0.2](../arquitectura-v0.2.md). Prototipo de investigación aprobado, no aprobado para integrarse en Ghost. Probado en Hyprland 0.56.2 y sobre los registros de P0b (0.57.2 anidado). No es código de Ghost y no se amplía más.

Código: `prototipos/p0c-detector/detector.py` (máquina de estados, lector en vivo y repetición de logs) y `test_detector.py` (17 pruebas). Evidencia: `evidencia/P0c/`.

## Qué observa y cómo identifica cada señal

| Señal | Fuente | Cómo se identifica | Limitaciones |
| --- | --- | --- | --- |
| Sesión de captura de Hyprland | socket2, evento `screencastv2>>A,TIPO,NOMBRE` | `A` = 1 activa / 0 inactiva; `TIPO` = `window`, `monitor`, `region` (0.57+) o `workspace` (0.57+) | No dice qué app captura. Dos capturas simultáneas del mismo monitor se ven como una. En 0.56.2 una región llega como `monitor`. Cambia a 0 en cada pausa (ver abajo) |
| Transmisión por el portal | `pw-dump` cada 0,25 s | Nodo con `media.class = Video/Source` **y** `node.name = xdg-desktop-portal-hyprland`. Los consumidores se obtienen de los `Link` cuyo `output-node-id` es ese nodo (p. ej., `firefox`) | Cualquier app que use el portal crea ese nodo: OBS grabando en local se vería igual que una reunión (por eso se muestra el consumidor). Cámaras (`v4l2`) y flujos de entrada de video de las apps se ignoran |

Privacidad: el título de una ventana compartida solo se usa para emparejar el 1 y el 0 de la misma sesión, reducido a un hash SHA-256 de 8 caracteres. No se guarda ni se muestra. `pw-dump` abre un cliente de PipeWire de solo lectura; no crea nodos.

## Máquina de estados

| Estado | Condición |
| --- | --- |
| `sin_transmision` | Ni sesión activa de Hyprland ni nodo del portal |
| `pendiente` | Evento 1 sin nodo todavía, dentro de la gracia (2 s) |
| `captura_sin_portal` | Evento 1 y, pasada la gracia, ningún nodo (captura directa por screencopy). **No se considera transmisión** |
| `portal_sin_actividad` | Nodo del portal sin sesión activa y sin confirmación previa |
| `transmitiendo` | Nodo del portal + sesión activa (confirma la sesión) |
| `pausada` | Nodo presente, sesión confirmada, y Hyprland en 0 durante más de 1,5 s (histéresis) |
| `terminada` | El nodo desaparece tras una sesión confirmada (transitorio; vuelve a reposo) |

La **interpretación** va aparte de la detección: el tipo se traduce a "Ghost oculto sin recuadro" (`window`, `workspace`) o "Ghost aparecería como recuadro negro" (`monitor`, `region`), citando la prueba de origen. Un `monitor` no significa que la transmisión falle.

## Problemas reales encontrados al repetir los registros de P0a y P0b [Ejecutado]

La primera versión de la máquina de estados falló con los datos reales. Ajustes:

1. **Parpadeo en 0.56.2:** al compartir una ventana, Hyprland alterna 0/1 aproximadamente una vez por segundo, con pausas de 100 a 400 ms (P0a, 12:58:48 a 12:59:07). Se añadió **histéresis de 1,5 s** antes de declarar `pausada`.
2. **Orden inverso al terminar:** el nodo desaparece entre 90 y 310 ms **antes** que el evento 0. Sin corrección, ese 0 tardío se tomaba como "captura sin portal". Ahora las sesiones cuyo nodo ya se fue se marcan como cerrándose y su 0 se ignora.
3. **Orden inverso al empezar:** en vivo, el nodo apareció 37 ms antes que el evento 1 (16:00:37). Se resuelve pasando por `portal_sin_actividad` durante unos milisegundos.
4. **Sesiones simultáneas:** P0a tuvo una ventana y un monitor a la vez (12:52:16). El detector ahora avisa también cuando cambia el conjunto de tipos activos, no solo el estado.

## Resultados en vivo, Hyprland 0.56.2 [Ejecutado 2026-12-17]

| Prueba | Resultado del detector | ¿Correcto? |
| --- | --- | --- |
| `grim` de monitor | `pendiente` → `sin_transmision`, "captura sin portal de 193 ms" | Sí |
| `grim` de región | Igual (12 ms), tipo `monitor` | Sí; el tipo lo da así 0.56.2 |
| Ráfaga de 5 `grim` | 5 capturas sin portal de 150–213 ms; ninguna transmisión | Sí |
| Dos `grim` simultáneos | Un solo par de eventos | Limitación de Hyprland |
| Meet: compartir ventana (72 s) | `transmitiendo window`, consumidor `firefox` → `terminada` | Sí |
| Meet: compartir monitor (3 veces) | `transmitiendo monitor` con advertencia de recuadro → `terminada` | Sí |
| Meet: cambiar de ventana a monitor sin dejar de compartir | Sigue `transmitiendo`; tipo `window` → `monitor` | Sí (no estaba en el plan) |
| Meet: arrancar y parar rápido (4,3 s) | `transmitiendo` → `terminada` → reposo, sin estado residual | Sí |
| Cancelar el selector (repetida 16:08) | El selector se abrió a las 16:08:20.417 y se cerró con Super+Q a las 16:08:21.736 (`evidencia/P0c/prueba4/selector.log`). Ni eventos de captura ni nodo del portal: el detector siguió en `sin_transmision`. Meet mostró "Meet necesita permiso para compartir la pantalla" | Sí. En el primer intento no se pudo cerrar: el selector de XDPH 1.4.1 no tiene botón de cancelar |
| Captura de pantalla durante una transmisión | Primera versión: `transmitiendo monitor,window` durante 19 ms (**falso aviso**). Corregido después: ver "Captura puntual superpuesta" | Corregido (en pruebas) |

Repetición de P0b (0.57.2 anidado): tipo `workspace` en todas las sesiones y 6 pausas detectadas, que coinciden con los cambios de workspace y con la ventana anidada tapada.

## Estados verificados y pendientes

| Estado | Verificado | Dónde |
| --- | --- | --- |
| `sin_transmision`, `pendiente`, `transmitiendo`, `terminada` | Sí, en vivo | 0.56.2 |
| `portal_sin_actividad` | Sí, en vivo (37 ms al arrancar) | 0.56.2 |
| `pausada` | Sí, en repetición | P0b (0.57.2 anidado) |
| Cancelación del selector | Sí, en vivo | 0.56.2 |
| `captura_sin_portal` | Sí, en vivo (`wf-recorder`, 3,3 s) | 0.56.2 |
| Tipo `workspace` | Sí, en repetición | P0b |
| Tipo `region` (0.57+) | No | Pendiente de 0.57 real |

## Captura puntual superpuesta: corrección [Ejecutado]

Dos defectos, uno observado en vivo y otro deducido al revisarlo:

1. Un `grim` durante una transmisión de ventana mostraba `monitor,window` durante 19 ms.
2. Un `grim` durante una transmisión de **monitor** comparte la clave `monitor:eDP-1`. Su 0 borraba la sesión real y, pasados 1,5 s, el detector habría anunciado una **pausa falsa**.

Cambios en la máquina de estados:

- **Contador por clave:** dos capturas abiertas con la misma clave solo cierran la sesión cuando se cierran las dos.
- **Candidatas:** un tipo nuevo que aparece mientras otra sesión transmite, sin cambio reciente en los nodos del portal (menos de 2 s), queda como candidato y no se muestra. Se confirma si cambian los nodos (una sesión real del portal) o si dura más que la gracia. Si su 0 llega antes, se registra una **nota** ("captura puntual superpuesta") sin cambiar el tipo mostrado.
- Una sesión que vuelve a 1 tras su propio parpadeo no es candidata.

Pruebas nuevas (5): `grim` durante ventana, `grim` durante monitor, cambio de fuente en Meet con el nodo nuevo después y antes del evento, y tipo nuevo largo confirmado tras la gracia. Pasan las 17, incluida la repetición de P0a: la sesión doble real de las 12:52 se sigue detectando, ahora confirmada al cambiar el nodo (12:52:17.2).

## Captura directa por KMS: gpu-screen-recorder [Ejecutado 2026-12-17]

gpu-screen-recorder 6.1.7, `-w eDP-1` (KMS, mediante `gsr-kms-server`, que tiene `cap_sys_admin`), 3 s grabados al scratchpad y borrados sin abrir (`evidencia/P0c/kms/`).

| Señal | Durante la grabación |
| --- | --- |
| Eventos `screencast`/`screencastv2` de Hyprland | **Ninguno** |
| Nodos `xdg-desktop-portal-hyprland` | **Ninguno** |
| Estado del detector | `sin_transmision` todo el tiempo |
| Procesos | `gpu-screen-recorder` y `/usr/bin/gsr-kms-server` |

Conclusión: **una captura KMS es invisible para las dos señales del detector.** Lee el framebuffer que se envía a la pantalla, ya compuesto, así que `no_screen_share` no interviene y Ghost aparecería en la grabación. Esto se deduce de cómo funciona KMS; no se comprobó mirando el video. Es una captura local que el usuario tiene que iniciar a mano, no una transmisión de una reunión, pero confirma que **`sin_transmision` no garantiza que nada esté capturando la pantalla.**

Una posible tercera señal, sin implementar: vigilar procesos de captura conocidos (`gsr-kms-server`, `wf-recorder`, `obs`). Solo son nombres de procesos, sin datos privados, pero es una heurística y nunca será completa.

## Contrato de salida del detector

Cada cambio es un registro con estos campos:

| Campo | Tipo | Significado |
| --- | --- | --- |
| `t` | número (s, reloj de pared en JSONL) | Momento en que el detector observó el cambio (no el instante exacto del evento: el sondeo de PipeWire añade hasta 0,25 s) |
| `estado` | uno de los 7 estados | Clasificación según la tabla de la máquina de estados |
| `tipo` | `window`, `monitor`, `region`, `workspace`, varios separados por coma, o `null` | Tipos de las sesiones activas y confirmadas. En `pausada` y `terminada`, los últimos conocidos |
| `compatibilidad` | texto o `null` | **Interpretación**, separada de la detección: qué verían los demás según las pruebas citadas. Solo en `transmitiendo` y `pausada` |
| `detalle` | texto | Motivo del cambio. Las notas (`nota: …`) no cambian ni el estado ni el tipo |

Garantías:

- Nunca contiene títulos de ventanas ni contenido de pantalla; solo hashes de 8 caracteres para emparejar sesiones.
- `transmitiendo` exige las dos señales: sesión de Hyprland **y** nodo del portal.
- `transmitiendo` significa "captura activa mediante el portal", **no** "reunión": OBS grabando por el portal se ve igual. El consumidor (`firefox`, `obs`…) va en `detalle`.

Incertidumbres que quien consuma estos datos debe tener en cuenta:

- **`sin_transmision` solo dice que estas dos señales no detectan nada.** No garantiza que no haya captura: KMS (comprobado) y cualquier método que no pase por Hyprland ni por el portal quedan fuera.
- `pendiente` dura hasta 2 s; Ghost no debería avisar al usuario en ese estado.
- `pausada` aparece con 1,5 s de retraso, y en 0.56.2 los parpadeos más cortos se absorben.
- Dos capturas simultáneas con la misma clave no se distinguen.
- En 0.56.2 una región llega como `monitor`.

Separación propuesta para Ghost: **observación** (eventos + nodos) → **clasificación** (este contrato) → **política** de Ghost (compatible, advertencia, pausada, sin transmisión detectada). La política decide qué decirle al usuario; el detector no decide nada.

## Pruebas de cierre [Ejecutado 2026-12-17]

Evidencia en `evidencia/P0c/cierre/`.

| Prueba | Resultado | ¿Correcto? |
| --- | --- | --- |
| `wf-recorder -o eDP-1` durante 5 s (screencopy, sin portal), video borrado sin abrir | `pendiente` → `captura_sin_portal` a los 2,0 s → `sin_transmision` ("captura sin portal de 3272 ms"). Ningún nodo del portal | Sí. En 0.56.2, Hyprland informa esta captura como `region` (en cambio, `grim` llega como `monitor`) |
| Meet compartiendo el monitor + dos `grim` a `/dev/null` (16:32:06 y 16:32:07) + 5 s de espera | Siguió en `transmitiendo monitor` sin ningún cambio: ni pausa falsa ni cambio de tipo. Terminó con `terminada` al dejar de compartir (16:32:29) | Sí: valida en vivo el contador por clave |

## Decisiones para la arquitectura v0.2

| Decisión | Criterio |
| --- | --- |
| Observación separada de clasificación | Mantener |
| Clasificación separada de la política de Ghost | Mantener |
| Histéresis de 1,5 s y gracia de 2 s | Mantener de forma provisional |
| Suscripción a PipeWire en lugar de sondeo | En la implementación real |
| Detección de procesos de captura KMS | No implementar todavía (heurística incompleta) |
| Registro sin títulos de ventanas | Obligatorio |
| Consumidor (`firefox`, `obs`…) | Información auxiliar, no identifica con certeza la app que inició la captura |
| Promesa al usuario | Ghost nunca promete invisibilidad universal: la captura KMS lo graba |

## Hipótesis y ajustes pendientes

1. **OBS u otra grabación local por el portal:** produciría `transmitiendo`; solo el nombre del consumidor ayuda a distinguirla.
2. **Pausa en el hardware real con 0.57.2:** la pausa por cambio de workspace se vio en la sesión anidada; falta confirmarla con DRM.
3. **Valores de gracia (2 s) e histéresis (1,5 s):** elegidos a partir de los retrasos observados (máx. 0,4 s entre nodo y evento; parpadeos de hasta 0,4 s). Faltan más sesiones para ajustarlos.
4. **Sondeo de `pw-dump` cada 0,25 s:** suficiente para el prototipo. Ghost debería suscribirse a los cambios del registro de PipeWire en lugar de sondear.
