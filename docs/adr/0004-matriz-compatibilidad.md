# ADR-0004: matriz de compatibilidad del entorno prioritario (D16)

- Estado: **aprobada como decisión documental el 2026-12-19** (ver "Decisiones de la aprobación"). No autoriza implementar nada.
- Fecha: 2026-12-17
- Versión del borrador: undécima (incorpora cuatro revisiones, la comprobación de D16d, la revisión de coherencia, A36, las pruebas de receptor R1–R6, P0d y las pruebas S1–S5, del 2026-12-17 al 2026-12-19). Tras la aprobación: R-B y R-A aprobadas (ver "Revisiones tras la aprobación")
- Relacionada: `docs/arquitectura-v0.2.md` (2.1 `Consumidor` y `entorno`, 2.2 `MatrizCompatibilidad`, 8, D16), ADR-0003 (D15a usa la evidencia de esta matriz), `docs/pruebas/P0a.md` (parte 3, preparada), `docs/pruebas/P0d.md` (parche para compartir el monitor sin hueco)

## Alcance

D16 decide qué hace falta para que una fila de la matriz se aplique a una transmisión, y qué filas tiene que reunir Ghost en su **entorno prioritario**:

| Dimensión | Valor |
| --- | --- |
| Equipo | ASUS Zenbook 14, sesión real (DRM) |
| Sistema | Fedora 45 |
| Compositor | Hyprland 0.56.2 |
| Portal | xdg-desktop-portal-hyprland 1.4.1 |

**Fuera del alcance:** Hyprland 0.57 (sus filas siguen como `laboratorio` o `codigo`, arquitectura 8), otras distribuciones, otros compositores y otros equipos. D16 no promete compatibilidad multiplataforma: cada entorno nuevo empieza sin filas.

## Reglas que esta propuesta respeta

| Regla | Contenido |
| --- | --- |
| Evidencia `receptor` | Es la única que permite afirmar que una combinación excluye a Ghost de lo que recibe otra persona |
| Evidencia `captura_local` | Describe lo que produjo una herramienta de captura; no dice qué recibió nadie |
| `laboratorio` y `codigo` | Orientan pruebas; nunca dan compatibilidad |
| Datos desconocidos | No se rellenan con suposiciones: quedan `no_disponible` |
| Combinación concreta | La compatibilidad se evalúa por combinación, no por nombre de aplicación. No hay herencia entre aplicaciones, versiones, modos, backends ni sesiones |

## Propuesta

### D16a: dimensiones de una fila

| Dimensión | Clase | Papel | Cómo la conoce Ghost |
| --- | --- | --- | --- |
| Hyprland | Observable | Obligatoria | Versión y *release* del paquete (`rpm -q hyprland`). `hyprctl version` no basta: un binario parcheado da la misma versión y el mismo commit que el original |
| Parche de captura (P0d) | Inferible | Obligatoria | Según R-A (aprobada el 2026-12-19): `activo` solo con una señal de la instancia observada que dé el valor efectivo del parche (consulta del parche v3; el v2 nunca da `activo`); `ausente` solo si el paquete no es un *release* `ghostp0d` y se comprobó que el binario en ejecución es el instalado; `desconocido` en todo lo demás. La variable heredada por Ghost ya no decide. Sustituye la regla aprobada con el ADR, que daba `activo` con el *release* y la variable |
| XDPH | Observable | Obligatoria | Versión del paquete (`rpm -q`) |
| Modo | Observable | Obligatoria | Evento `screencastv2` |
| Aplicación | Observable | Obligatoria | Nivel `identificada` de D16c: conexión abierta por el portal, `app_id` del portal y proceso de la app con binario o sandbox coherentes con una ficha confirmada. Cualquier otro nivel cuenta como no disponible |
| Sesión | Inferible, validada en este entorno | Obligatoria | Ver D16d. `desconocida` impide `compatible` |
| Versión de la app | Inferible | Obligatoria | Ver D16c, "Versión" |
| Backend de la app (Wayland o XWayland) | Inferible | Obligatoria | Ver D16c, "Backend" |

Ya no hay dimensiones "registradas": la versión y el backend pasan a ser obligatorias, por la misma razón. Si no se conocen, no se sabe si la transmisión corresponde a la combinación probada, y aplicar la fila sería herencia implícita.

**Regla de búsqueda** (arquitectura 2.2). Cada dimensión de la transmisión está en uno de estos estados:

| Estado del dato | Qué significa | Efecto sobre una fila |
| --- | --- | --- |
| Conocido y coincide | Se obtuvo y es el de la fila | La dimensión no impide aplicarla |
| Conocido y no coincide | Se obtuvo y es otro | No se aplica |
| `no_disponible` | No se pudo obtener | No se aplica |
| `contradictorio` | Hay evidencia incompatible (dos fuentes dan valores distintos) | No se aplica, y se registra el motivo |

`no_disponible` y `contradictorio` son estados distintos y se registran por separado, pero tienen el mismo efecto: impiden aplicar cualquier fila. Toda fila declara explícitamente todas sus dimensiones, incluidas la versión y el backend: una fila sin backend o sin versión no es una fila válida, y no vale como excepción implícita para cualquier valor.

### D16b: cuánto dura una fila (versiones)

Firefox y Brave sacan una versión mayor cada cuatro semanas. Si cada versión mayor exige su propia fila `receptor`, la matriz caduca cada mes y Ghost pasa a `advertencia` hasta repetir la prueba.

| Opción | Qué implica |
| --- | --- |
| A. Una fila por versión mayor | Lo más estricto. Obliga a repetir la prueba con cada versión mayor, unas 13 veces al año por navegador |
| B. Fila válida desde la versión probada en adelante, hasta que una prueba la contradiga | Menos trabajo, pero da por buena una versión que nadie probó: contradice la regla de no rellenar datos desconocidos |
| C. Opción A, con un aviso que distinga "versión nueva, sin probar" de "sin evidencia" (**aprobada por el usuario el 2026-12-18**, paso 3 de D16f) | El nivel sigue siendo `advertencia`, pero la UI dice que la versión anterior sí estaba probada |

**Propuesta: opción C** (postura de la revisión del 2026-12-17). Sin herencia implícita:

- La fila de Firefox 160 **no** se aplica a Firefox 161. La valoración de la 161 es la de una combinación sin fila: `ghost_visible = desconocido`, `efecto_visual = desconocido`, `nivel = advertencia`.
- Lo único que cambia es el texto: "versión nueva, sin probar; última versión probada: 160". El antecedente es información para el usuario, no evidencia: no entra en la valoración, no cuenta para D15a y no permite `compatible`.
- El antecedente solo se muestra si la fila anterior es de la misma app, el mismo modo, la misma sesión y el mismo backend, y su versión es menor que la observada.

### D16c: identificar la aplicación, su versión y su backend

La aplicación, la versión y el backend son dimensiones obligatorias (D16a). Esta sección define cuándo una app cuenta como identificada. Firefox y Brave son RPM; Zoom y Discord, Flatpak. Todo lo que dice "por verificar" se comprueba en el paso 2 del orden de trabajo (D16f), no antes.

#### Quién afirma cada dato

| Dato | Quién lo afirma | Confianza por sí solo | Uso |
| --- | --- | --- | --- |
| `pipewire.sec.pid` | El núcleo (credenciales del socket) | Alta, pero dice **quién abrió la conexión**, no quién la usa | Comprobar que la conexión la abrió el portal. En una transmisión por el portal es el proceso de `xdg-desktop-portal`, no la app (A36, prueba 1) |
| `/proc/PID/exe` | El núcleo | Alta para apps del sistema. En un Flatpak, la ruta es la de dentro del sandbox (`/app/...`) | Binario real |
| `/proc/PID/stat`, campo 22 | El núcleo | Alta | Instante de arranque, contra PID reciclados |
| `/proc/PID/root/.flatpak-info` | El sandbox de Flatpak (solo lectura para la app) | Alta | Si existe, la app es un Flatpak: `[Application] name` y `[Instance] app-commit` |
| `pipewire.access.portal.app_id` | El portal | Media: lo asigna un tercero. En un Flatpak sale del sandbox; en una app del sistema, el portal lo deduce de una forma que está por verificar y que la app podría influir | Identidad de la app según el portal. Que la app no pueda cambiar las propiedades `pipewire.*` después de recibir la conexión está por verificar |
| `application.process.id` | La propia app | Baja por sí solo | **PID candidato de la app.** Solo se acepta si el proceso al que apunta (o, en un Flatpak, el que se resuelve con la regla de abajo) tiene el binario o el sandbox de la ficha de ese `app_id` |
| `application.process.binary`, `application.name` | La propia app | Baja: la app puede poner cualquier cosa | Solo para comprobar coherencia; nunca identifican |
| `rpm -qf <exe>` | La base de datos RPM | Alta para lo instalado | Versión de una app RPM |
| `flatpak info --show-commit <app_id>` y `flatpak info <app_id>` | La instalación de Flatpak | Alta para lo instalado | Versión de una app Flatpak |
| `hyprctl clients` (`pid`, `xwayland`) | El compositor | Alta | Backend |

#### Proceso del portal y proceso de la app

La prueba 1 de A36 (Firefox, 2026-12-17) mostró que el portal abre la conexión con PipeWire y se la pasa a la app. Por eso hay dos procesos, y cada dato sale de uno:

| Proceso | De dónde sale | Qué se comprueba | Para qué sirve |
| --- | --- | --- | --- |
| **Del portal** | `pipewire.sec.pid` | Su `/proc/PID/exe` es el binario de `xdg-desktop-portal` (paquete RPM `xdg-desktop-portal`) | Confirma que la conexión pasó por el portal, y con ella que el `app_id` lo puso el portal |
| **De la app** | `application.process.id`, resuelto como dice abajo | Su binario (RPM) o su `.flatpak-info` (Flatpak) coincide con la ficha del `app_id` | Identidad, versión y backend |

Si `pipewire.sec.pid` no es el portal y aun así el cliente tiene `app_id` del portal, el origen es incoherente: `contradictoria` (`origen_incoherente`). Si es un proceso con el mismo binario que la app (la app abrió ella misma la conexión), no hay `app_id` de portal que comprobar y la app queda `parcial`.

**Resolver el PID de la app:**
- **RPM:** el PID declarado se busca en `/proc` del sistema.
- **Flatpak:** el PID declarado puede ser el del espacio de nombres del sandbox. Se busca el único proceso del sistema que tiene `.flatpak-info` con `name` igual al `app_id` y cuyo último valor de `NSpid` (`/proc/X/status`) es el PID declarado. Si hay cero o más de uno, la app queda `parcial`. Comprobado con Zoom y Discord (pruebas 3 y 4): un único candidato en las dos.

**Límite.** Una app del sistema (sin sandbox) podría declarar el PID de otro proceso con el binario correcto. La comprobación cruzada (`app_id` del portal más binario de la ficha) solo descarta incoherencias, no a un proceso local malicioso del mismo usuario. Ghost no es una barrera contra eso; la regla evita identificaciones erróneas por accidente.

#### Ficha esperada de cada app

Cada app de la matriz tiene una ficha con lo que debe coincidir. Ghost no deduce fichas nuevas: una app sin ficha no está identificada.

**Fichas confirmadas por el usuario el 2026-12-17**, tras observarlas en A36: Firefox, Zoom y Discord. Una ficha solo vale para lo que se observó (tipo de paquete, `app_id`, binario o sandbox). Una app nueva, o una de estas instalada de otra forma (Firefox en Flatpak, Zoom en RPM), no tiene ficha y queda `parcial`. Brave no dio `app_id` y queda sin ficha: no se adaptó la regla para que encaje.

| App | Tipo | `app_id` esperado | Comprobación del binario o del sandbox | Versión |
| --- | --- | --- | --- | --- |
| Firefox | RPM | `org.mozilla.firefox` (observado en la prueba 1 repetida, 2026-12-17; **confirmada**) | `/proc/PID/exe` del proceso de la app pertenece al paquete `firefox` (`rpm -qf`). Observado: `/usr/lib64/firefox/firefox`, resolución directa | `rpm -qf` (observado: 160.0) |
| Brave | RPM | **Vacío** (observado en la prueba 2, 2026-12-17): el portal no le asigna `app_id`. Sin ficha mientras no haya un `app_id` coherente; no se adapta la regla para que encaje | Observado: `/opt/brave.com/brave/brave`, paquete `brave-browser`, resolución directa | `rpm -qf` (observado: 1.100.59) |
| Zoom | Flatpak | `us.zoom.Zoom` (observado en la prueba 3, 2026-12-17; **confirmada**) | `.flatpak-info` con `name=us.zoom.Zoom`. Observado: proceso `/app/extra/zoom/zoom` resuelto por `NSpid` | `flatpak info`, si el commit coincide (observado: 7.2.5.6661) |
| Discord | Flatpak | `com.discordapp.Discord` (observado en la prueba 4, 2026-12-17; **confirmada**) | `.flatpak-info` con `name=com.discordapp.Discord`. Observado: proceso `/app/discord/Discord` resuelto por `NSpid` | Ídem (observado: 1.0.172) |

#### Estabilidad del proceso durante la lectura

Un PID no identifica un proceso de forma permanente: el sistema lo reutiliza. Por eso cada consulta se ata al par **(PID, instante de arranque)**, tanto la del proceso del portal como la del proceso de la app:

1. Se lee el instante de arranque (`/proc/PID/stat`, campo 22) y se abre el directorio `/proc/PID` como descriptor. Las demás lecturas (`exe`, `status`, `root/.flatpak-info`) se hacen relativas a ese descriptor: si el proceso termina, fallan, y nunca leen datos de otro proceso que haya heredado el número.
2. Al terminar, se vuelve a leer el instante de arranque por el mismo descriptor.
3. Si el proceso desapareció en algún momento, el resultado es `parcial` (si quedan `app_id` y ficha) o `no_identificada`. Si el instante cambió, `contradictoria` (`pid_reciclado`).

Una identidad solo se conserva mientras el mismo par siga vivo. Si el proceso termina o cambia, se descarta la identidad anterior y la siguiente observación empieza de cero: nunca se arrastra una identidad vieja.

Las lecturas del sistema (`rpm -qf`, `flatpak info`, `hyprctl clients`) no dependen del descriptor. Por eso se hacen entre los pasos 1 y 2, y si el paso 2 falla se descarta todo lo leído.

#### Niveles de identificación

| Nivel | Condición | Efecto |
| --- | --- | --- |
| `identificada` | `pipewire.sec.pid` es el proceso del portal; el `app_id` del portal coincide con una ficha **confirmada**; el PID declarado se resuelve a un proceso cuyo binario (RPM) o `.flatpak-info` (Flatpak) coincide con esa misma ficha; y los pares (PID, instante de arranque) de los dos procesos se mantuvieron durante toda la lectura | Se pueden aplicar filas de esa app. Versión y backend se infieren con el proceso de la app, nunca con el del portal |
| `parcial` | Ningún dato contradice a otro, pero falta alguno necesario: no hay `pipewire.sec.pid`, no hay `app_id`, no hay PID declarado o no se resuelve a un único proceso, alguno de los procesos terminó durante la lectura, o la app no tiene ficha confirmada | **Ninguna fila se aplica** (`desconocido`). La UI puede decir "probablemente Firefox, sin identificar", sin que cuente para nada |
| `contradictoria` | Dos datos se contradicen: el cliente tiene `app_id` del portal pero `pipewire.sec.pid` no es el portal; o el `app_id` apunta a una ficha y el binario o el `.flatpak-info` del proceso de la app a otra; o un instante de arranque cambió durante la lectura | **Ninguna fila se aplica** (`desconocido`). Se registra el motivo (`origen_incoherente`, `app_id_incoherente`, `pid_reciclado`) |
| `no_identificada` | No hay consumidor o no hay ningún dato | Ninguna fila se aplica |

Ghost nunca elige en silencio entre dos datos que discrepan: una discrepancia da `contradictoria`, y una falta da `parcial`. Solo `identificada` permite usar la matriz.

Que el PID declarado no coincida con `pipewire.sec.pid` es lo normal en una transmisión por el portal y no cuenta como contradicción (A36, prueba 1): lo que se comprueba es que el primero sea la app y el segundo el portal.

#### Versión

| Caso | Versión |
| --- | --- |
| RPM, `/proc/PID/exe` resuelve a un archivo del paquete | `rpm -qf` → versión, origen `inferido` |
| RPM, el ejecutable aparece como `(deleted)` (el paquete se actualizó con la app abierta) | `no_disponible`: lo instalado ya no es lo que se ejecuta |
| Flatpak, el `app-commit` de `.flatpak-info` coincide con `flatpak info --show-commit` | La versión de `flatpak info`, origen `inferido` |
| Flatpak, los commits no coinciden (se actualizó con la app abierta) | `no_disponible` |
| Cualquier lectura falla | `no_disponible` |

Hay que distinguir dos estados:
- **App identificada con versión conocida:** se buscan filas de esa versión (D16b).
- **App identificada con versión `no_disponible`:** la identidad es suficiente, pero no se aplica ninguna fila, porque todas fijan una versión. El resultado es `desconocido`, con el texto "app identificada, versión no disponible".

Que la app esté identificada y que su versión o su backend se conozcan son cosas distintas: la identidad es requisito para buscar filas, y la versión y el backend, para que una fila concreta coincida.

#### Backend

Qué dice y qué no: el backend dice si las ventanas de la app se muestran por Wayland o por XWayland. Solo sirve para separar filas (Firefox en Wayland frente a Firefox en XWayland). No dice qué proceso hace la captura: la captura por el portal es la misma con los dos backends.

El proceso cliente de PipeWire puede no tener ventana: Brave y las apps Electron capturan desde un proceso auxiliar. Propuesta de recorrido, todavía por verificar con las cuatro apps:

1. **Cadena.** Desde el proceso de la app, se sube por los padres (`PPid` en `/proc/PID/status`, leído con la regla de estabilidad de arriba para cada proceso), como mucho 8 niveles.
2. **Misma aplicación.** Un padre sigue en la cadena solo si pertenece a la misma app:
   - RPM: su `/proc/X/exe` es el mismo archivo (mismo dispositivo e inodo) que el del proceso de la app.
   - Flatpak: tiene `.flatpak-info` con el mismo `[Instance] instance-id`. Dentro del mismo sandbox se admiten procesos intermedios con otro binario (ayudantes del propio Flatpak o de Electron), porque los une el `instance-id`, no el binario.
   - En los dos casos, mismo UID.
3. **Dónde se corta.** En el primer padre que no cumple el punto 2. Así nunca se cruza a procesos compartidos del escritorio (`systemd --user`, `dbus`, Hyprland, la terminal o el lanzador desde el que se abrió la app), que tienen otro binario y, en un Flatpak, quedan fuera del sandbox.
4. **Ventanas.** Se toman de `hyprctl clients` (solo `pid`, `class` y `xwayland`) las ventanas cuyo `pid` está en la cadena, no por clase ni por título.
5. **Resultado.**
   - Ninguna ventana en la cadena: `no_disponible`.
   - Una o varias, todas con el mismo `xwayland`: ese backend, origen `inferido`.
   - Varias con `xwayland` distinto (por ejemplo, dos procesos principales, uno en cada backend): `contradictorio`.

   En los dos casos sin backend, ninguna fila se aplica (D16a). El resultado es `desconocido`, con el texto "app identificada, backend no disponible" o "backend contradictorio".

Límite conocido: en una ventana XWayland, el `pid` que informa Hyprland puede salir de una propiedad X que declara el propio cliente, no del núcleo. Está por verificar cómo lo obtiene 0.56.2. Si el recorrido no da una relación inequívoca, el resultado es `no_disponible`: un backend mal inferido es peor que uno desconocido, y como el backend es obligatorio, desconocerlo nunca da una fila por buena.

#### Consumidores de una transmisión

Un **consumidor** de una transmisión es el cliente PipeWire dueño de un nodo **enlazado al nodo fuente del portal de esa sesión** (el que publica XDPH para ella). No cuenta como consumidor ningún otro nodo del sistema: ni otros flujos de video, ni los de audio, ni los de otras sesiones. Tampoco otro cliente con el mismo `app_id` que no esté enlazado: en la prueba 1 había dos clientes de Firefox con `app_id` del portal y solo uno era consumidor.

- La sesión y su nodo del portal los asocia el Observer (arquitectura 2.1). Si no puede atribuir con certeza un nodo del portal a una sesión (por ejemplo, dos sesiones que empiezan a la vez), los consumidores de ese nodo cuentan para todas las sesiones candidatas. Es la opción conservadora.
- Si la transmisión tiene varios consumidores (por ejemplo, la app de reunión y un grabador conectado al mismo nodo), cada uno se identifica por separado. Si alguno no está `identificado`, la valoración es `desconocido`. Si todos lo están, se valora cada uno con su fila y se usa el resultado más desfavorable.
- Una app que no está enlazada a ese nodo no puede degradar la transmisión, aunque también esté capturando por otra vía. Esa otra captura es otra sesión, con su propia valoración.

### D16d: sesión real o anidada

La sesión es obligatoria: sin un método comprobado ninguna fila puede dar `compatible`. Este punto quedó validado técnicamente (ver abajo).

Candidata observable: `hyprctl status` devuelve `backend: drm` en la sesión real del Zenbook (comprobado hoy). En una sesión anidada debería devolver otro backend (`wayland`).

**Propuesta: aceptarla con condición.** Será una señal validada **para este entorno** (Hyprland 0.56.2 en el Zenbook), no una regla universal:

- Solo se acepta si en una sesión anidada de Hyprland 0.56.2 devuelve `wayland`. Si devuelve `drm` o no responde, no se busca otra interpretación: la sesión sigue `desconocida` hasta encontrar otra señal comprobada.
- `drm` → `real`; `wayland` (el valor observado en la sesión anidada) → `anidada`; cualquier otro valor, o que `hyprctl status` falle → `desconocida`.
- Con otra versión de Hyprland la señal no está validada y la sesión es `desconocida` hasta repetir la comprobación.
- El nombre de las salidas (`eDP-1`) no sirve como señal: una salida externa cambia el nombre sin cambiar la sesión.

**Comprobación ejecutada el 2026-12-17** (autorizada; solo lectura sobre la sesión real, más una sesión anidada temporal):

| Sesión | `hyprctl version` | `hyprctl status` | Salidas |
| --- | --- | --- | --- |
| Real (Zenbook, 20:59:05) | 0.56.2, commit `efb5099` | `configProvider: lua`, `backend: drm` | `eDP-1` |
| Anidada (20:59:33) | 0.56.2, commit `efb5099` (el mismo binario del sistema) | `configProvider: lua`, `backend: wayland` | `WAYLAND-1` |

Método: Hyprland 0.56.2 del sistema arrancado como ventana con `dbus-run-session` y una configuración mínima (una salida de 1280×800, validada antes con `--verify-config`), directorios XDG temporales y `HYPRLAND_NO_SD_VARS=1` y `HYPRLAND_NO_SD_TARGET=1`. La instancia se identificó por su PID (hijo del `dbus-run-session` lanzado por la prueba), y su firma por ese PID en `hyprctl instances`; el socket resultó ser `wayland-2`, sin darlo por supuesto. Se cerró con `SIGTERM` (sin forzar), se comprobó que solo quedaba la instancia real y después se borraron la carpeta temporal y la carpeta de ejecución de la instancia anidada. No se tocó `~/.config/hypr`, PipeWire ni el portal.

**Resultado:** `drm` en la real y `wayland` en la anidada. Cumple la condición de aceptación. Propuesta: aceptar la señal para Fedora 45 + Hyprland 0.56.2 en este equipo, con el mapeo `drm` → `real`, `wayland` → `anidada`, cualquier otro valor o un fallo → `desconocida`. No se generaliza a otros equipos ni versiones.

**Estado de D16d: validado técnicamente** (revisión del 2026-12-17), pendiente de aceptación documental formal con el resto del ADR. Desbloquea la dimensión sesión para las filas de este entorno, pero no convierte ninguna fila en `compatible`: las filas siguen necesitando las demás dimensiones y evidencia `receptor` válida.

### D16e: matriz objetivo del entorno prioritario

Apps instaladas hoy (consulta de solo lectura): Firefox 160 y Brave 1.100.59 como RPM; Zoom 7.2.5.6661 y Discord 1.0.172 como Flatpak.

Estados de una celda. Solo los tres últimos son resultados observados, y solo estos pueden dar una fila con `ghost_visible` distinto de `desconocido`:

| Estado | Significado | Efecto en la valoración |
| --- | --- | --- |
| `pendiente` | La prueba no se ha hecho | Sin fila: `desconocido` |
| `no_ofrecido` | La app no ofrece ese modo | Sin fila: `desconocido`. Si aun así aparece una transmisión de ese modo, se valora como sin fila |
| `no_comparte_por_portal` | La app ofrece el modo pero no pudo iniciarlo por el portal | Sin fila: `desconocido` |
| `sin_ficha` | La app no se puede identificar (D16c), así que ninguna fila suya podría aplicarse | Sin fila: `desconocido`. Hoy: Brave, sin `app_id`. Propuesta (pregunta abierta 2) |
| `captura_propia_sin_portal` | La captura no pasa por el mecanismo evaluado (la pestaña de Brave; una app en XWayland que captura por X11) | Sin fila: `desconocido`. Ghost no aparece por construcción, pero eso no prueba la regla |
| `visible` | El receptor ve a Ghost | Fila con `ghost_visible = si` |
| `omitido_con_hueco` | El receptor no ve a Ghost, pero sí su hueco | Fila con `ghost_visible = no`, nivel `advertencia` |
| `omitido_sin_hueco` | El receptor no ve a Ghost ni su hueco | Fila con `ghost_visible = no`; puede dar `compatible` solo si todas las dimensiones de la transmisión están conocidas y coinciden (D16a), con la app `identificada` y las demás condiciones de la arquitectura (2.2: `confianza = completa`, `fase = confirmada`) |

La ausencia de un modo nunca se convierte en un resultado favorable.

| App | `window` | `monitor` | `region` (secundaria) | `workspace` |
| --- | --- | --- | --- | --- |
| Firefox 160 (RPM, Wayland) | `omitido_sin_hueco`, `receptor`, R1 (antes P0a caso 4) | `omitido_con_hueco`, `receptor`, R2 (antes P0a caso 3) | `pendiente` | `no_ofrecido` en 0.56.2 |
| Brave 1.100 (RPM) | `sin_ficha` | `sin_ficha` | `sin_ficha` | `no_ofrecido` en 0.56.2 |
| Zoom 7.2.5 (Flatpak, XWayland) | `omitido_sin_hueco`, `receptor`, R3 | `omitido_con_hueco`, `receptor`, R4 | `pendiente` | `no_ofrecido` en 0.56.2 |
| Discord 1.0.172 (Flatpak, Wayland) | `omitido_sin_hueco`, `receptor`, R5 | `omitido_con_hueco`, `receptor`, R6 | `pendiente` | `no_ofrecido` en 0.56.2 |

Compartir `workspace` solo existe con XDPH 1.5 y Hyprland 0.57 (P0b).

**Filas registradas (pruebas de receptor, 2026-12-18).** Las seis declaran todas las dimensiones de D16a, con el método de D16c y la sesión de D16d:

| Hyprland | XDPH | App (`app_id`, tipo) | Versión | Backend | Sesión | Modo | `ghost_visible` | `efecto_visual` | Evidencia |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.56.2 | 1.4.1 | Firefox (`org.mozilla.firefox`, RPM) | 160 | `wayland` | `real` | `window` | `no` | `omitido_sin_hueco` | `receptor`, R1 |
| 0.56.2 | 1.4.1 | Firefox (`org.mozilla.firefox`, RPM) | 160 | `wayland` | `real` | `monitor` | `no` | `omitido_con_hueco` | `receptor`, R2 |
| 0.56.2 | 1.4.1 | Zoom (`us.zoom.Zoom`, Flatpak) | 7.2.5.6661 | `xwayland` | `real` | `window` | `no` | `omitido_sin_hueco` | `receptor`, R3 |
| 0.56.2 | 1.4.1 | Zoom (`us.zoom.Zoom`, Flatpak) | 7.2.5.6661 | `xwayland` | `real` | `monitor` | `no` | `omitido_con_hueco` | `receptor`, R4 |
| 0.56.2 | 1.4.1 | Discord (`com.discordapp.Discord`, Flatpak) | 1.0.172 | `wayland` | `real` | `window` | `no` | `omitido_sin_hueco` | `receptor`, R5 |
| 0.56.2 | 1.4.1 | Discord (`com.discordapp.Discord`, Flatpak) | 1.0.172 | `wayland` | `real` | `monitor` | `no` | `omitido_con_hueco` | `receptor`, R6 |

Con la regla de D16a, las filas de `window` (R1, R3, R5) podrían dar `compatible` y las de `monitor` (R2, R4, R6), `advertencia`, siempre con la app `identificada` y las condiciones de la arquitectura (2.2). Las de `monitor` son las que activan el auto-ocultado por defecto (ADR-0003, D15a). Nada de esto se aplica mientras el ADR sea una propuesta y no exista implementación.

**Filas de capturas por screencopy (`grim`, `wf-recorder`).** Una captura sin portal no tiene consumidor de PipeWire, así que el Observer no sabe qué herramienta la hace: la aplicación nunca puede estar `identificada`, y con la regla de D16a esas filas nunca se aplican. Una `captura_sin_portal` siempre se valora `desconocido`. Esto no cambia el comportamiento aprobado en ADR-0003: por defecto, una captura sin portal no oculta a Ghost con ninguna evidencia, y el ajuste avanzado actúa sin mirar la matriz. Pero sí deja sin uso la fila `captura_sin_portal` "con fila aplicable" de la sección 4 de la arquitectura y el ejemplo "hoy: `grim` de monitor" de ADR-0003 (D15a). Decidido (2026-12-17): las filas de screencopy son documentación de lo medido (P0a caso 1), no filas aplicables. La sección 4 de la arquitectura y el ejemplo de ADR-0003 (D15a) ya están ajustados, sin cambio de comportamiento.

**`region`, cobertura secundaria** (postura de la revisión; **aprobada por el usuario el 2026-12-18**, paso 3 de D16f). Entra en la matriz, pero no bloquea la aprobación de D16: una celda `region` en `pendiente` no impide aprobar el ADR, mientras que las de `window` y `monitor` sí deben tener un estado distinto de `pendiente`.

### D16f: orden de trabajo y protocolo

Orden (postura de la revisión), para no hacer pruebas cuyo resultado no se pueda asociar a una fila válida:

| Paso | Qué | Resultado esperado |
| --- | --- | --- |
| 1 | Cerrar D16d: `hyprctl status` en la sesión real y en una anidada | **Validado técnicamente (2026-12-17):** `drm` frente a `wayland`; pendiente de aceptación documental |
| 2 | Cerrar D16c: una transmisión de ventana por app para rellenar las fichas y verificar los puntos "por verificar" | Fichas completas y nivel `identificada` comprobado en las cuatro apps, o el motivo por el que no. **Hecho el 2026-12-17:** Firefox, Zoom y Discord `identificada` con ficha confirmada; Brave sin `app_id`, sin ficha |
| 3 | Aprobar D16b (C) y el alcance de `region` | Reglas cerradas. **Hecho el 2026-12-18:** las dos aprobadas por el usuario. El ADR sigue siendo una propuesta en conjunto |
| 4 | Ejecutar las pruebas de receptor, empezando por Firefox (referencia) y siguiendo con Brave, Zoom y Discord | Matriz rellenada. **Hecho el 2026-12-18 para `window` y `monitor`** (R1–R6, abajo). Brave no se probó porque no tiene ficha. `region` queda `pendiente` (secundaria) |
| 5 | Revisar A29–A37 | Valorar la aprobación documental |

Los pasos 1 y 2 necesitan una transmisión real o la sesión anidada, así que cada uno pide antes tu autorización.

**Protocolo del paso 2 (identificación).** No necesita reglas de Hyprland ni superficies de prueba: basta con compartir una ventana cualquiera de cada app hacia el iPhone. Por cada app, en solo lectura y mientras dura la transmisión:

1. Del cliente PipeWire del nodo consumidor: `app_id`, `application.name`, `application.process.binary`, `application.process.id` y `pipewire.sec.pid`. Nada más: la copia de `pw-dump` se queda en el scratchpad y se borra, porque contiene el nombre del equipo y del usuario.
2. Del proceso del portal (`pipewire.sec.pid`): solo destino de `exe` y campo 22 de `stat`. Del proceso de la app (PID declarado, resuelto según D16c), por un descriptor de `/proc/PID`: destino, dispositivo e inodo de `exe`, campo 22 de `stat` antes y después, y, si existe, `name`, `app-commit` e `instance-id` de `root/.flatpak-info`.
3. Versión: `rpm -qf` (RPM) o `flatpak info --show-commit` y `flatpak info` (Flatpak).
4. Backend: `hyprctl clients` (solo `pid`, `class` y `xwayland`, sin títulos) y el recorrido de padres de D16c, anotando cada eslabón (binario o `instance-id`) y dónde se cortó.
5. Consumidores: los clientes enlazados al nodo del portal de la sesión, para comprobar que solo cuentan esos.
6. Con eso, el nivel de identificación que saldría, y si coincide con lo esperado.

Los casos de incoherencia (`contradictoria`, PID reciclado, proceso terminado) no se pueden provocar sin manipular las apps: se cubren con registros sintéticos (A31).

El protocolo de las pruebas de receptor es la parte 3 de P0a, ya preparada, ampliada con `monitor`, `region` y los datos de D16c y D16d. Cada celda:

1. Superficies de prueba y reglas temporales en memoria con `hyprctl eval`, como en P0a parte 2. **Te enseño los comandos exactos antes de ejecutarlos**, y la reversión es regla por regla, sin `hyprctl reload`.
2. Tú compartes desde la app; el iPhone recibe y toma la captura.
3. Anoto, en solo lectura: versiones (Hyprland, XDPH, app), backend (`hyprctl clients`), evento `screencastv2` sin título, y del cliente PipeWire solo `app_id`, binario, `pipewire.sec.pid` y `application.process.id`. La copia de `pw-dump` se queda en el scratchpad y se borra: contiene el nombre del equipo y del usuario.
4. Verifico el resultado en el receptor: Ghost visible, ausente sin hueco o ausente con hueco.

Necesita tu participación, el iPhone, una reunión propia en Zoom y una segunda cuenta para la llamada de Discord. No instala nada ni cambia configuraciones permanentes.

## Pruebas de aceptación propuestas

| # | Criterio |
| --- | --- |
| A29 | Cada fila de la matriz tiene todas sus dimensiones obligatorias con valor observado, el grado de evidencia y la fuente (documento y caso) |
| A30 | Sin herencia: una transmisión de Brave 1.100 en `window` no aplica ninguna fila de Firefox; una de Firefox en XWayland no aplica una fila de Firefox en Wayland; una de Firefox 161 da `desconocido` y `advertencia`, con el texto "versión nueva, sin probar; última versión probada: 160", y nunca `compatible` ni una ocultación por D15a |
| A31 | Identificación, con registros sintéticos: cada nivel de D16c sale en su caso: `identificada` con `pipewire.sec.pid` en el portal, `app_id`, PID declarado y binario o sandbox coherentes con una ficha confirmada; `parcial` sin `pipewire.sec.pid`, sin `app_id`, sin PID declarado, con un PID de Flatpak que no se resuelve a un único proceso, con ficha solo provisional o con un proceso terminado durante la lectura; `contradictoria` con `app_id` del portal y `pipewire.sec.pid` fuera del portal, con `app_id` y binario de fichas distintas y con un instante de arranque que cambia durante la lectura. Versión y backend nunca salen del proceso del portal. Una identidad no sobrevive a que su par (PID, instante) termine. Solo `identificada` aplica una fila. Versión: `(deleted)` o commits de Flatpak distintos dan `no_disponible`, y entonces no se aplica ninguna fila. Backend: un padre con otro binario (RPM) u otro `instance-id` (Flatpak) corta la cadena; dos ventanas en la cadena con `xwayland` distinto dan `contradictorio`; nunca se toma una ventana por su clase. Consumidores: solo cuentan los enlazados al nodo del portal de la sesión; un grabador enlazado y no identificado da `desconocido`; una app no enlazada no cambia nada |
| A32 | Sesión: `hyprctl status` da `drm` y `real` en el Zenbook y `wayland` y `anidada` en una sesión anidada de 0.56.2; si devuelve `drm` en la anidada, la señal se rechaza; si falla, o con otra versión de Hyprland, `desconocida`, y entonces ninguna fila da `compatible` |
| A33 | Una app sin fila (cualquier app fuera de la matriz) da `ghost_visible = desconocido` y `efecto_visual = desconocido` |
| A34 | Las celdas `pendiente`, `no_ofrecido`, `no_comparte_por_portal`, `sin_ficha` y `captura_propia_sin_portal` nunca producen `compatible`, `omitido_*` ni una ocultación por D15a |
| A35 | Cada celda de `window` y `monitor` de las cuatro apps tiene un estado distinto de `pendiente` antes de proponer la aprobación (2026-12-18: cumplido para Firefox, Zoom y Discord; Brave, `sin_ficha`, pendiente de la pregunta abierta 2); `region` puede quedar `pendiente` |
| A36 | Identificación real (paso 2): con las cuatro apps instaladas, cada una compartiendo una ventana, el nivel es `identificada` y la ficha queda completa; si alguna no llega, se documenta el dato que falta o que contradice, y esa app no tiene filas hasta resolverlo. Prueba 1 (Firefox, 2026-12-17): con la regla anterior salió `contradictoria`, porque `pipewire.sec.pid` era `xdg-desktop-portal`; motivó la octava versión (`evidencia/A36/firefox-regla-anterior.json`). Repetida con la regla nueva: origen en el portal, `app_id` `org.mozilla.firefox`, proceso de la app `/usr/lib64/firefox/firefox` (resolución directa), versión 160.0, backend `wayland`; coherente con la ficha provisional (`evidencia/A36/firefox.json`). Prueba 2 (Brave, 2026-12-17): origen en el portal, pero `app_id` vacío; proceso `/opt/brave.com/brave/brave`, versión 1.100.59, backend `wayland`. Queda `parcial` y sin filas (`evidencia/A36/brave.json`). Prueba 3 (Zoom, 2026-12-17): origen en el portal, `app_id` `us.zoom.Zoom`, proceso de la app resuelto por `NSpid` (`/app/extra/zoom/zoom`, sandbox `us.zoom.Zoom`), versión 7.2.5.6661 (commit coincidente), backend `xwayland` tras subir dos niveles dentro del sandbox; coherente con la ficha provisional (`evidencia/A36/zoom.json`). Prueba 4 (Discord, 2026-12-17): comparte por el portal; `app_id` `com.discordapp.Discord`, proceso resuelto por `NSpid` (`/app/discord/Discord`), versión 1.0.172, backend `wayland` tras subir tres niveles dentro del sandbox; coherente con la ficha provisional (`evidencia/A36/discord.json`) |
| A37 | Versión y backend obligatorios, con registros sintéticos: Firefox `identificada`, versión 160 conocida y backend `no_disponible` no aplica la fila de Firefox en Wayland ni una de Firefox en XWayland, y da `desconocido` con el texto "backend no disponible"; lo mismo con backend `contradictorio` (con su propio texto) y con versión `no_disponible` y backend conocido. Una fila de la matriz sin versión o sin backend se rechaza al cargarla |

## Resultados de las pruebas de receptor (2026-12-18)

Protocolo del paso 4, con autorización del usuario. Superficies simuladas de Ghost: una terminal `kitty --class ghost-p0a` (ventana) y el panel del prototipo P1 (`ghost-p1-qs`, capa), con las dos reglas temporales de P0a parte 2 aplicadas en memoria con `hyprctl eval`. Receptor: un iPhone, con otra cuenta en Meet y Discord y la app de Zoom. Por cada celda: recolector de A36 (identidad, versión y backend), detector de P0c (tipo de sesión, sin títulos) y lo que el usuario vio en el iPhone y en su pantalla. Informes en `evidencia/D16-receptor/`; las capturas del iPhone se quedan fuera del repositorio.

| Celda | App | Modo | iPhone | Pantalla local |
| --- | --- | --- | --- | --- |
| R1 | Firefox | `window` | Se ve la ventana compartida; ni Ghost ni hueco | Ghost visible y usable |
| R2 | Firefox | `monitor` | Recuadros negros en la terminal y en el panel | Ídem |
| R3 | Zoom | `window` | Como R1 | Ídem |
| R4 | Zoom | `monitor` | Como R2. Se pasó de `window` a `monitor` sin cortar la transmisión; el detector lo registró como cambio de tipo | Ídem |
| R5 | Discord | `window` | Como R1 | Ídem |
| R6 | Discord | `monitor` | Como R2 | Ídem |

Reversión al terminar: superficies cerradas, reglas desactivadas por nombre y comprobado con una terminal nueva de la misma clase (`no_screen_share = false`, sin flotar). Ningún archivo de configuración tocado.

### Orden entre el nodo del portal y el evento de Hyprland

P0a y P0c habían visto casi siempre el evento `screencastv2>>1` antes que el nodo del portal (20–400 ms); P0c vio una vez el nodo 37 ms antes (`docs/pruebas/P0c.md`, hallazgo 3) y lo trató como un paso breve. En R1–R6 el orden contrario apareció con más frecuencia y con esperas más largas:

| Celda | Orden | Diferencia aproximada |
| --- | --- | --- |
| R1, R2 (Firefox) | Evento primero | Entre 2 y 200 ms |
| R3 (Zoom, `window`) | **Nodo primero** | 70 ms |
| R5, R6 (Discord) | **Nodo primero** | Entre 1,2 y 1,5 s |

Mientras llega el evento, el detector está en `portal_sin_actividad` (`indeterminado`). Esto afecta a supuestos de ADR-0003 y de la sección 4.1 de la arquitectura: la confirmación "al aparecer el nodo" da por hecho que el evento llegó antes, y la cifra de exposición inicial (20–400 ms) no cubre este orden. Queda como pregunta abierta 3; ADR-0003 no se ha tocado.

### Por qué compartir el monitor deja hueco

Leído en el código de Hyprland 0.56.2 (`src/managers/screenshare/ScreenshareFrame.cpp`, `renderMonitor`): para compartir un monitor o una región, Hyprland copia la imagen ya compuesta de la pantalla (con Ghost incluido) y luego dibuja un rectángulo negro sobre cada superficie con `no_screen_share`. Lo que había detrás ya no está en esa imagen, así que no puede mostrarse sin volver a renderizar. Al compartir una ventana se renderiza solo esa ventana, y por eso no queda hueco. El código de 0.57.2 hace lo mismo: actualizar Hyprland no lo cambia.

**Compartir un workspace en 0.57.2 sí omite a Ghost sin hueco, según el código.** `renderWorkspace` no copia la imagen compuesta: vuelve a renderizar el workspace para la captura, y en ese render `CRenderContext::shouldRenderContent` salta las ventanas y capas con `no_screen_share` (`src/render/Renderer.cpp`, `Context.cpp`). Con el modo que incluye las capas del escritorio, el receptor ve el workspace casi como la pantalla completa, pero sin Ghost y sin recuadro. Límites: solo existe con Hyprland 0.57 y XDPH 1.5, que el sistema usaba cuando se escribió esto (desde P0d, 0.57.2 parcheado está instalado); se comparte un workspace, así que si cambias de workspace el receptor sigue viendo el compartido; y es evidencia de `codigo` (más el laboratorio anidado de P0b), no de `receptor`.

Existe un PR abierto en Hyprland, [#11572](https://github.com/hyprwm/Hyprland/pull/11572), que dibuja la captura en un segundo destino de render (MRT) sin las superficies excluidas, en lugar del recuadro negro, y vuelve al recuadro si la GPU no lo admite. A 2026-12-18 sigue abierto, sin fusionar y con conflictos. Si se fusiona, hay que repetir R2, R4 y R6 con la versión que lo incluya.

### Compartir el monitor sin hueco con un parche (P0d, 2026-12-18)

Un parche a Hyprland 0.57.2 hace que compartir un monitor vuelva a dibujar la escena en modo captura, igual que la captura de workspace, en lugar de copiar la imagen y pintar recuadros. Detalle, pruebas y migración en `docs/pruebas/P0d.md`.

- Laboratorio anidado: `monitor` con el parche → `omitido_sin_hueco`; sin el parche → recuadro negro (control).
- **Hardware real, Meet en Firefox, receptor iPhone (H4, parche v2): `omitido_sin_hueco`**, con la terminal y el panel de capa visibles en local.
- Por autorización del usuario, el sistema quedó migrado a `hyprland-0.57.2-5.ghostp0d2` (COPR `sdegler`, XDPH 1.5.0, bloqueado con `versionlock`), con el parche activado en `env.lua`.

Consecuencias para esta matriz:

- El entorno del equipo ya no es Hyprland 0.56.2 + XDPH 1.4.1. Por D16a, las seis filas R1–R6 **no se aplican al sistema actual**; quedan como evidencia de la combinación anterior.
- El parche es una dimensión nueva de D16a ("Parche de captura"), y la versión de Hyprland se toma del paquete, porque `hyprctl version` no distingue un binario parcheado.

### Pruebas de receptor en el sistema migrado (S1–S5, 2026-12-19)

Mismo protocolo que R1–R6 (reglas temporales con `hyprctl eval`, terminal `ghost-p0a` y panel `ghost-p1-qs`, detector P0c y recolector de D16c, receptor iPhone con la segunda cuenta), en `hyprland-0.57.2-5.ghostp0d2` con el parche activo y XDPH 1.5.0. Evidencia en `evidencia/D16-receptor-0572/`. En las cinco, la app quedó coherente con su ficha y Ghost siguió visible en local.

| Hyprland (paquete) | Parche | XDPH | App (`app_id`, tipo) | Versión | Backend | Sesión | Modo | `ghost_visible` | `efecto_visual` | Evidencia |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 0.57.2-5.ghostp0d2 | `activo` | 1.5.0 | Firefox (`org.mozilla.firefox`, RPM) | 160 | `wayland` | `real` | `window` | `no` | `omitido_sin_hueco` | `receptor`, S1 |
| 0.57.2-5.ghostp0d2 | `activo` | 1.5.0 | Firefox (`org.mozilla.firefox`, RPM) | 160 | `wayland` | `real` | `monitor` | `no` | `omitido_sin_hueco` | `receptor`, P0d H4 (sin informe del recolector) |
| 0.57.2-5.ghostp0d2 | `activo` | 1.5.0 | Zoom (`us.zoom.Zoom`, Flatpak) | 7.2.5.6661 | `xwayland` | `real` | `window` | `no` | `omitido_sin_hueco` | `receptor`, S2 |
| 0.57.2-5.ghostp0d2 | `activo` | 1.5.0 | Zoom (`us.zoom.Zoom`, Flatpak) | 7.2.5.6661 | `xwayland` | `real` | `monitor` | `no` | `omitido_sin_hueco` | `receptor`, S3 |
| 0.57.2-5.ghostp0d2 | `activo` | 1.5.0 | Discord (`com.discordapp.Discord`, Flatpak) | 1.0.172 | `wayland` | `real` | `window` | `no` | `omitido_sin_hueco` | `receptor`, S4 |
| 0.57.2-5.ghostp0d2 | `activo` | 1.5.0 | Discord (`com.discordapp.Discord`, Flatpak) | 1.0.172 | `wayland` | `real` | `monitor` | `no` | `omitido_sin_hueco` | `receptor`, S5 |

Con estas filas, compartir ventana o monitor con las tres apps no activa el auto-ocultado de D15a (no hay `omitido_con_hueco`), y Ghost puede seguir visible mientras se comparte. Si el parche pasa a `ausente` o `desconocido`, ninguna de estas filas se aplica y vuelve la valoración conservadora.

Observaciones:

- Orden nodo-evento: con Discord, el nodo del portal llega alrededor de un segundo antes del evento de Hyprland, como en el 0.56.2. Con Firefox y Zoom, el evento llega primero.
- El detector P0c sigue valorando `monitor` como "recuadro negro" porque su tabla es la del sistema anterior. Es una limitación del prototipo, no de la matriz.
- Retraso y pocos fotogramas al compartir son de las apps (P0d, H2 y H3); no forman parte de la matriz.

## Relación con D15

Terminar D16 no deja a Ghost listo para ocultarse automáticamente. D16 aporta la evidencia que usa D15a; las pruebas de comportamiento de D15 (A19–A28) y su validación técnica (ADR-0003) siguen pendientes por separado.

## Decisiones de la aprobación (2026-12-19)

El usuario aprobó el ADR con estas cinco decisiones, que cerraban las preguntas abiertas:

1. **D16d aceptado:** `backend: drm` → `real`, `wayland` → `anidada`, cualquier otro valor → `desconocida`, solo en Fedora 45 de este equipo. Validado en 0.56.2; en 0.57.2 la sesión real da `drm`.
2. **`sin_ficha` aceptado** para Brave (sin `app_id` del portal). A35 exige celdas distintas de `pendiente` solo para las apps con ficha.
3. **Orden nodo-evento:** queda como revisión pendiente del ADR-0003 (confirmación de D15b, cifra de exposición inicial y arquitectura 4.1), sin bloquear D16. Discord envía el nodo del portal alrededor de un segundo antes del evento de Hyprland.
4. **Arquitectura 2.2:** sus filas iniciales se sustituyen por las registradas (R1–R6 y las del sistema migrado).
5. **Dimensión "Parche de captura" aceptada** tal como está en D16a.

## Revisiones tras la aprobación (2026-12-19)

Revisiones surgidas de la revisión externa del resumen del periodo. Estado de cada una:

| Revisión | Estado |
| --- | --- |
| R-A: detección del parche | **Aprobada como decisión documental** (2026-12-19, segunda versión). Sustituye la regla aprobada de D16a |
| R-B: evidencia repetible para `compatible` al compartir el monitor | **Aprobada como decisión documental** (2026-12-19) |

### R-A: detección del parche

**Problema.** La regla aprobada de D16a da `ausente` si Ghost no hereda `GHOST_NOSCREENSHARE_RERENDER=1`. Pero la variable de Ghost no es la del compositor:

- Si `ghostd` arranca como servicio de systemd de usuario, su entorno viene del gestor de systemd, no de Hyprland. Puede faltar la variable aunque el parche esté activo, o estar presente por configuración de systemd aunque el compositor tenga otro estado.
- El parche v2 lee la variable **una sola vez**, la primera vez que se comparte un monitor, y guarda el resultado (`static const bool ENABLED`, `evidencia/P0d/ghost-p0d-v2.patch`). Si después cambia `hl.env` y se recarga la configuración, el compositor sigue con el valor del primer uso.
- El paquete instalado puede no ser el binario en ejecución: si se actualiza o se revierte el RPM sin reiniciar la sesión, `rpm -q` describe el binario nuevo y el compositor sigue con el anterior.

**Señales disponibles hoy, sin cambiar el sistema** (comprobado en solo lectura el 2026-12-19):

| Señal | Qué demuestra | Límite |
| --- | --- | --- |
| *Release* del paquete (`rpm -q hyprland`) | Procedencia: si el binario instalado contiene el código del parche | No dice si es el binario en ejecución ni si está activado |
| `/proc/<PID de Hyprland>/exe` | Si el archivo que ejecuta el compositor fue sustituido después de arrancar: el enlace termina en `(deleted)` | **No confirma la identidad.** Que no termine en `(deleted)` no demuestra que el binario en ejecución sea el del paquete instalado (pudo cambiarse por otras vías). Haría falta comparar el binario en ejecución con el instalado, por ejemplo el `st_dev`/`st_ino` de `/proc/PID/exe` con los de `/usr/bin/Hyprland` y la suma de verificación con la del RPM (`rpm -V`). Sin esa comprobación, la señal solo sirve para detectar una sustitución |
| Variable en el entorno de Ghost | El valor que Hyprland exportó con `hl.env`, **solo si** Ghost desciende del proceso del compositor (lanzado con `exec-once` o desde un proceso que lanzó Hyprland) | No refleja el valor ya guardado por el parche si la configuración cambió después del primer uso |
| `/proc/<PID de Hyprland>/environ` | Nada útil: muestra el entorno con que arrancó el proceso, sin los cambios de `hl.env` | Descartada |
| `hyprctl eval` | Nada: ejecuta Lua en el compositor pero devuelve solo `ok`, sin el valor | Descartada (probado con `os.getenv`) |

**El falso `activo` que la primera versión permitía.** El parche fija su valor la primera vez que se comparte un monitor. Si en ese momento la variable no estaba (valor guardado `false`), y después se añade con `hl.env` y se recarga la configuración, un `ghostd` lanzado desde ese momento hereda `1` aunque el compositor siga sin redibujar. Ninguna señal externa distingue ese caso: el valor efectivo del parche v2 no se puede leer desde fuera.

**Regla aprobada (segunda versión):**

| Valor | Cuándo |
| --- | --- |
| `activo` | **Solo con una señal de la instancia observada** que dé el valor efectivo del parche (la consulta de la versión 3, abajo). Con el parche v2 no se puede obtener: v2 nunca produce `activo` |
| `ausente` | Desactivación comprobada: el paquete instalado no es un *release* `ghostp0d` **y** se comprobó que el binario en ejecución es el instalado (identidad de archivo y suma de verificación, no solo la ausencia de `(deleted)`) |
| `desconocido` | Todo lo demás, incluido el parche v2 en cualquier estado: su valor efectivo es incierto |

Consecuencia inmediata: con el parche v2, las filas de 0.57.2 `activo` (S1–S5, H4) siguen registradas pero ninguna se aplica, y la Policy da la valoración conservadora (sin fila aplicable). El auto-ocultado por defecto tampoco se activa por ellas. Para que esas filas sirvan, hace falta la versión 3 del parche.

Consecuencia para la implementación: con la versión 3, que `ghostd` sea un servicio de systemd o un hijo del compositor deja de importar, porque la señal ya no depende de su entorno.

**Señal fiable propuesta (requiere autorización, no está hecha):** que el propio compositor exponga su estado efectivo, el mismo valor que guardó el parche, en una consulta de la instancia observada, y que Ghost la repita al detectar `instancia_nueva`. Sería una versión 3 del parche (por ejemplo, una salida en `hyprctl` o un archivo en el directorio de la instancia en `$XDG_RUNTIME_DIR/hypr/`). Con ella: `activo` o `ausente` según lo que diga el compositor; `desconocido` si la consulta falla o no existe. El *release* del paquete queda como dato de procedencia. La forma concreta está en [ADR-0006](0006-parche-v3.md), aprobado como decisión documental el 2026-12-19.

**La versión del paquete sigue siendo obligatoria.** Un parche v3 cambiaría el *release* del RPM, y la versión de Hyprland es una dimensión obligatoria de D16a que se toma del paquete. Un `activo` del compositor v3 no hace aplicables las filas registradas con `0.57.2-5.ghostp0d2`: harían falta filas nuevas para el paquete exacto, con la evidencia de R-B obtenida en ese paquete.

### R-B: evidencia repetible para `compatible` al compartir el monitor

**Problema.** Las celdas S1–S5 y H4 se basan en una observación humana por celda, sin grabación del receptor. H4 (Firefox, monitor) además no tiene informe del recolector, así que no vincula todas las dimensiones de la fila a esa misma transmisión. Una observación basta para registrar lo que pasó; para que Ghost muestre "compatible" al compartir el monitor, el revisor pide una prueba repetible.

**Protocolo propuesto** (requiere autorización, una transmisión cada vez):

1. Celdas: `monitor` con Firefox (Meet), Zoom y Discord, con el desenfoque del dock activo y **dos inicios independientes por app** (cerrar la transmisión y volver a empezar).
2. Detrás de la superficie de prueba, un patrón sintético reconocible (por ejemplo, franjas de colores con texto grande), sin contenido personal.
3. El receptor graba su pantalla desde antes de empezar la transmisión hasta después de cerrarla, pasando por mover la superficie de prueba.
4. El recolector corre en cada inicio y su informe se guarda con la grabación.
5. Revisión de los primeros fotogramas y de las transiciones (inicio, movimiento, cierre), donde un destello se pierde a simple vista.
6. El recolector se guarda en el repositorio (`prototipos/`) antes de empezar.

`region` y `workspace` pueden esperar si quedan fuera del primer corte.

**Regla aprobada:** una fila `monitor` solo puede producir `nivel = compatible` si tiene esa prueba repetida con grabación (dos inicios independientes, cada uno con grabación del receptor e informe del recolector). Mientras falte, una fila `monitor` aplicable da **`nivel = advertencia`** y conserva su `ghost_visible` y su `efecto_visual` tal como se observaron, de modo que el auto-ocultado (D15a) sigue usando ese dato: una fila `omitido_sin_hueco` no oculta a Ghost y una `omitido_con_hueco` sí. La fila sigue registrada; lo único que cambia es la etiqueta.

## Posturas de la revisión del 2026-12-17

| Punto | Postura |
| --- | --- |
| D16b | Opción C, sin herencia implícita |
| D16c | Documentar todos los casos del PID; no elegir uno en silencio si discrepan |
| D16d | Aceptar `backend` con condición: señal validada para este entorno, no regla universal |
| D16e | `region` como cobertura secundaria; estados de celda separados de los resultados |
| D16f | Primero identificación y sesión; después las pruebas de receptor |
| D16d (segunda revisión) | Validado técnicamente para Fedora 45 + Hyprland 0.56.2 en este equipo; pendiente de aceptación documental |
| D16c (segunda revisión) | Antes de transmitir, definir cuándo una app está identificada y qué hacer si los datos faltan o no coinciden |
| D16c (tercera revisión) | Identidad atada al par (PID, instante de arranque); fichas provisionales hasta A36 y sin adaptar la de Brave; versión `no_disponible` no aplica filas con versión; recorrido de padres solo dentro de la misma app y con `no_disponible` ante la duda; consumidor = enlazado al nodo del portal de la sesión |
| Pruebas de receptor (2026-12-18) | R1–R6: `window` sin hueco y `monitor` con hueco en Firefox, Zoom y Discord. D16b (C) y `region` secundaria aprobadas. Nuevo: el nodo del portal puede llegar antes que el evento |
| A36, prueba 1 (2026-12-17) | `pipewire.sec.pid` es el proceso del portal, no la app. Pasa a servir para confirmar el origen; la identidad sale del `app_id` más el PID declarado, comprobado contra la ficha. Flatpak: resolución por `NSpid`, comprobada con Zoom y Discord (pruebas 3 y 4) |
| Coherencia (2026-12-17) | Revisión final de coherencia con la arquitectura: sin cambios conceptuales; ver la lista de la sección siguiente |
| D16a (cuarta revisión) | La versión y el backend pasan a ser obligatorios; `no_disponible` y `contradictorio` se distinguen pero los dos impiden aplicar una fila; toda fila declara todas sus dimensiones |
| Estado | Sigue como propuesta; sin pruebas ni cambios en el sistema |
