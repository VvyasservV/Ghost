# ADR-0005: persistencia local (D10)

- Estado: **aprobado como decisión documental** por el usuario el 2026-12-19, en su quinta versión. No autoriza implementar nada; las pruebas A38–A47 siguen sin ejecutar.
- Fecha: 2026-12-19
- Versión: quinta. Incorpora las respuestas de la revisión externa a las seis preguntas del primer borrador, aclara el fallo del llavero y el borrado, cierra el historial en memoria sin llavero y el reintento de borrado de la clave, y marca por generación cuándo se eliminaron los archivos (ver "Cambios").
- Relacionada: `docs/arquitectura-v0.2.md` (0, principio 6; 2.1; 2.5 "Registro"; 6; D10), ADR-0001 (procesos), ADR-0002 (claves en Secret Service, uso por evento `Fin`), ADR-0003 (configuración por niveles, D15f), `docs/GHOST_CONTEXT.md` (5.7 "Privacidad"; post-its, teleprompter, "Historial y contexto")

## Alcance

Decide qué guarda Ghost en el equipo cuando ninguna sesión está activa, dónde, durante cuánto tiempo, con qué protección y con qué consentimiento. Cubre todo lo que escriben `ghostd`, `ghost-ui` y `ghostctl`.

No cubre:

- Lo que el proveedor de IA conserva de lo que recibe. Depende de sus condiciones y se documenta por proveedor en `docs/proveedores/`.
- Lo que está solo en memoria durante una sesión (transcripción en curso, contexto, historial breve de Quick Response), salvo para fijar que no se escribe en disco y qué pasa con ello al pausar (D10h).
- La evidencia de las pruebas del proyecto (`evidencia/`), que es del repositorio y no del producto.

## Principios

1. **Por defecto, nada que el usuario no haya escrito o configurado.** Lo que Ghost oye, ve o genera no se guarda salvo que el usuario lo active.
2. **Audio y capturas de pantalla nunca van a disco.** Ningún ajuste lo cambia en esta versión.
3. **El estado de captura no se registra con títulos** (principio 6 de la arquitectura). Tampoco con el HMAC: su clave cambia en cada arranque, así que guardarlo no sirve para nada salvo para correlacionar.
4. **Cada dato persistente tiene dueño, propósito, retención y forma de borrarlo.** Lo que no encaje en la tabla de D10a no se guarda.
5. **Borrar es honesto.** Ghost elimina los archivos que controla y la clave que los descifra, pero no puede garantizar el borrado físico en un SSD ni alcanzar copias que no controla (D10g). El texto de la interfaz no promete más.

## D10a: inventario y predeterminados

| Categoría | Qué contiene | Quién la escribe | Predeterminado | Dónde | Retención |
| --- | --- | --- | --- | --- | --- |
| Configuración | Ajustes globales y por perfil (D15f), atajos, proveedor elegido, posiciones y tamaños de superficies | Core, UI Controller | Se guarda | `$XDG_CONFIG_HOME/ghost/` | Hasta que el usuario la cambie o la borre |
| Secretos | Claves de API de los proveedores; clave del historial y, si se activa, clave del contenido del usuario (D10c) | Core | Se guardan, solo en Secret Service | Llavero del usuario (ADR-0002) | Hasta que el usuario las borre |
| Contenido del usuario | Post-its, guiones del teleprompter, documentos de contexto que el usuario añade a un perfil (como rutas, no copias) | UI Controller, AI Engine | Se guarda (la especificación lo pide) | `$XDG_DATA_HOME/ghost/` | Hasta que el usuario lo borre |
| Audio | Micrófono y audio del sistema | AI Engine | **Nunca** en disco | Solo memoria, mientras se envía | — |
| Capturas de pantalla | Imágenes que el usuario pide adjuntar | AI Engine | **Nunca** en disco | Solo memoria, mientras se envía | — |
| Sesión en curso | Transcripción, resumen, contexto, historial breve de Quick Response | AI Engine | Solo memoria | — | Se descarta al cerrar la sesión y al pausar la privacidad (D10h) |
| Historial | Preguntas, respuestas generadas y, si se elige, fragmentos de transcripción | AI Engine | **Desactivado** (D10b) | `$XDG_DATA_HOME/ghost/historial/`, cifrado (D10c) | La que elija el usuario (D10b) |
| Registro técnico | Arranques, errores, reconexiones, versiones, estados de los módulos | Core | Se guarda, con campos permitidos (D10e) | `$XDG_STATE_HOME/ghost/registro/` | Rotación por tamaño (D10e) |
| Registro de capturas | Eventos del Observer y valoraciones de la Policy | Core | **Nada persistente** (D10 de la arquitectura, ya en revisión) | — | — |
| Diagnóstico | Registro de capturas detallado y datos del entorno, para depurar o reunir evidencia para la matriz | Core | **Desactivado**; modo explícito (D10d) | `$XDG_STATE_HOME/ghost/diagnostico/` | D10d |
| Uso y costo | Minutos de transcripción y tokens por día y por proveedor | AI Engine | Se guarda, solo agregados (D10f) | `$XDG_STATE_HOME/ghost/uso.db` | D10f |

Permisos: directorios `0700`, archivos `0600`. Ghost se niega a escribir en un directorio que no sea del usuario o que tenga permisos más abiertos, y lo registra.

El historial vive en su propio directorio (`historial/`) para que el borrado pueda eliminar la base, sus archivos auxiliares de SQLite (`-wal`, `-shm`, `-journal`) y las copias apartadas por corrupción sin tocar nada más (D10g).

## D10b: historial

El historial es lo único que guarda contenido de la reunión. Por eso:

- **Desactivado por defecto.** No se pregunta en el primer uso; se activa desde los ajustes.
- **Por perfil** (General, Technical, Presentation), con la precedencia de D15f. Antes de iniciar una sesión, Ghost muestra el nivel efectivo del perfil (por ejemplo, "Historial: preguntas y respuestas, 7 días"). Si un cambio de perfil, al iniciar o durante la sesión, **aumenta** lo que se guarda (de apagado a cualquier nivel, o a un nivel mayor), Ghost pide confirmación antes de aplicarlo; si no se confirma, sigue el nivel anterior. Reducir lo que se guarda no pide confirmación.
- **Qué guarda, por niveles:**
  1. Preguntas y respuestas de Ghost. **Nivel inicial** al activarlo.
  2. Además, los fragmentos de transcripción que se usaron como contexto de cada respuesta.
  3. Además, la transcripción completa de la sesión.
  Los niveles 2 y 3 solo se alcanzan con una elección explícita; nunca son el valor propuesto.
- **Aviso al elegir los niveles 2 y 3:** guardan lo que dicen otras personas. El texto recuerda que grabar a terceros puede requerir su consentimiento según el país o la organización, y que la responsabilidad es del usuario (especificación, 5.7). El nivel 1 también puede contener información de terceros que el usuario repita en sus preguntas; el aviso lo menciona.
- **Retención**, a elegir: hasta cerrar la sesión de Ghost, 7 días, 30 días o hasta que el usuario lo borre. **Valor inicial al activarlo: 7 días.** "Hasta cerrar la sesión" no escribe en disco: el historial se mantiene en memoria y se descarta al cerrar, sin pasar por el cifrado ni el llavero.
- **Uso del historial como contexto** en sesiones posteriores (enviarlo al proveedor): permiso aparte, también desactivado y también por perfil. Activar el historial no implica enviarlo, y el cambio de perfil que active el envío también pide confirmación.
- **"Pausar privacidad"** detiene la escritura del historial (D10h).
- **Ghost Interview** (expansión futura, fase 6 de la especificación) queda fuera de esta decisión. Cuando se diseñe, tendrá que decidir si admite historial, dados los límites éticos de la especificación.

## D10c: cifrado en reposo y fallo del llavero

**Historial:** cifrado. SQLite con cifrado de página o cifrado por registro; la elección de biblioteca queda para la implementación. La clave se genera al activar el historial y vive en Secret Service; Ghost no la escribe nunca en un archivo. Nunca se degrada a texto plano.

Cada clave del historial lleva en el llavero un identificador propio (un atributo con un UUID generado al crearla), que también figura en la cabecera de la base que cifra. Sirve para borrar exactamente esa clave y no otra (D10g).

**El historial que vive solo en memoria** (retención "hasta cerrar la sesión", D10b) no usa el llavero ni el cifrado: **funciona sin Secret Service**, con el llavero bloqueado o con la clave perdida.

**Qué pasa si el llavero falla:**

| Situación | Comportamiento |
| --- | --- |
| Activar el historial sin Secret Service, o sin poder guardar la clave | El historial no se activa y no se crea ningún archivo. Ghost dice por qué |
| Historial en disco activo y llavero bloqueado o no disponible al iniciar una sesión | Ghost no escribe en el historial ni lo lee, y lo indica junto al nivel efectivo antes de empezar ("Historial en pausa: llavero bloqueado"). Lo que pase en esa sesión no se guarda después: no hay cola en claro esperando al llavero. **Si el llavero se desbloquea durante la sesión, el historial se reanuda en la sesión siguiente, no en la actual**: la sesión empezó anunciando que no se guardaba, y Ghost no empieza a escribir a mitad de ella sin que el usuario lo vea |
| El llavero se bloquea durante una sesión | Se deja de escribir desde ese momento y se avisa. Lo ya escrito sigue cifrado en disco. Si se desbloquea antes de terminar la sesión, la escritura sigue en la siguiente, igual que en la fila anterior |
| La clave del historial falta en el llavero pero la base existe (borrada por fuera, llavero restablecido) | La base no se puede leer. Ghost no crea una clave nueva sobre ella: ofrece borrarla (D10g) y, solo después, empezar un historial nuevo. Mientras no se decida, no escribe |
| La clave existe pero no descifra la base | Se trata como base corrupta (ver "Degradación segura") |

**Contenido del usuario** (post-its, guiones): **texto plano con permisos `0600`** en el primer corte. El usuario escribe ese contenido a propósito y espera poder abrirlo, copiarlo o versionarlo con herramientas normales; cifrarlo lo ataría a que el llavero funcione. Si más adelante se añade cifrado opcional, usará una **clave distinta** de la del historial, para que borrar el historial (y su clave) no deje ilegibles las notas.

**Configuración, registro técnico y uso:** texto plano con permisos `0600`. No contienen contenido de la reunión.

## D10d: modo de diagnóstico

Es la decisión que la tercera revisión de la arquitectura dejó para otro ADR.

- **Propósito declarado al activarlo:** "depurar un problema" o "reunir evidencia para la matriz". El propósito queda escrito en la cabecera del archivo.
- **Activación:** explícita, desde los ajustes o con `ghostctl diagnostico activar`. Nunca automática. Un indicador visible en la UI mientras está activo.
- **Duración:** se apaga solo al cerrar la sesión de Ghost o a las 24 horas, lo que ocurra antes. **Al arrancar, el diagnóstico siempre está apagado**, también tras un cierre inesperado o un corte de energía: el cierre ya terminó la sesión en que se activó, y Ghost no lo reactiva por haber quedado una marca a medias.
- **Qué guarda:**
  - Eventos del Observer (tipo, modo, instantes en `CLOCK_BOOTTIME`, salud de las fuentes, confianza, cobertura) y valoraciones de la Policy.
  - Dimensiones de D16a de cada consumidor (Hyprland, XDPH, parche, app, versión, backend, sesión) y su origen.
  - Órdenes de visibilidad y sus resultados.
- **Qué no guarda:** títulos de ventana, HMAC, clases de ventana del usuario, PID, rutas con el nombre del usuario, contenido de audio, pantalla, transcripción o respuestas. Los identificadores de sesión se renumeran dentro del archivo (sesión 1, 2, 3).
- **Retención:** los archivos se borran a los 7 días o al pulsar "borrar diagnóstico". La limpieza corre **al arrancar** y cada día mientras Ghost está abierto, así que un equipo que estuvo apagado no conserva archivos vencidos más allá del siguiente arranque.
- **Exportar:** solo manual. Ghost no envía el diagnóstico a ningún sitio. Antes de exportar, muestra el contenido para que el usuario lo revise.

## D10e: registro técnico

- Siempre activo. Solo admite estos **campos permitidos**: instante, nivel, módulo, código de evento (de una lista cerrada), estado del módulo, versiones de componentes, duraciones, contadores, y para los errores su clase normalizada (`red`, `autenticacion`, `limite`, `servidor`, `formato`, `desconocido`), el código HTTP y el código de error del proveedor si lo da.
- **No se copian mensajes de error crudos** de los proveedores ni de bibliotecas: pueden repetir parte de la solicitud (texto, nombres de archivo, fragmentos de la clave). Tampoco títulos, texto de IA, transcripción, rutas absolutas (se escriben relativas a la variable XDG que corresponde) ni claves, tampoco truncadas.
- Niveles `error`, `aviso`, `info`. `depuracion` solo dentro del modo de diagnóstico, con sus mismas exclusiones.
- Rotación: 5 archivos de 1 MiB como máximo.
- Sin envío automático.

## D10f: uso y costo

- Agregados por día y proveedor: minutos de transcripción, tokens de entrada, salida y caché (evento `Fin` y `cerrar()` de ADR-0002). Sin marcas por solicitud ni texto.
- Retención: 90 días, para poder ver el costo de un mes completo con margen.
- Sirve para el límite de gasto si se diseña más adelante; esta decisión no lo crea.

## D10g: borrado

- **"Borrar historial"**, **"borrar diagnóstico"** y **"borrar uso"** por separado, en los ajustes.
- **"Borrar todos los datos de Ghost":** historial (y su clave), diagnóstico, uso y registro técnico. Pregunta aparte si borrar también la configuración, el contenido del usuario y las claves de API.

**Cómo se borra el historial.** Cada historial es una **generación**, identificada por el identificador de su clave (D10c), que también figura en la cabecera de su base. El borrado sigue este orden:

1. **Registra la operación antes de tocar nada.** Escribe en `$XDG_STATE_HOME/ghost/borrados-pendientes` el identificador de la generación y el instante, y fuerza la escritura a disco (`fsync` del archivo y del directorio). Nunca guarda la clave. Si no puede registrarla, **no empieza**: informa "el borrado no se inició" y no toca ni la clave ni los archivos.
2. Deja de escribir y cierra la base.
3. Elimina del llavero la clave con ese identificador. Si no puede (llavero bloqueado o no disponible), lo dice y sigue.
4. Elimina todo el directorio `historial/`: la base, sus archivos auxiliares (`-wal`, `-shm`, `-journal`) y las copias apartadas por corrupción, que están cifradas con la misma clave. Cuando comprueba que el directorio ya no existe, **marca en el registro que los archivos de esa generación están eliminados** y fuerza la escritura a disco. Desde esa marca, nada de esa generación vuelve a tocar `historial/`.
5. Comprueba por separado que la clave ya no está en el llavero y que la generación tiene la marca de archivos eliminados. **Solo si se cumplen las dos**, retira la generación del registro. Si falta alguna, la generación sigue registrada y el resultado lo dice ("archivos borrados; la clave sigue en el llavero", o al revés).

Borrar la clave antes que los archivos hace que, si el paso 4 se interrumpe, lo que quede en disco ya no se pueda descifrar.

**Reintento.** El registro sobrevive a los reinicios y a una interrupción en cualquier paso (un cierre de `ghostd`, un corte de energía). Ghost lo revisa al arrancar y cada vez que el llavero pasa a estar disponible, y para cada generación registrada repite los pasos que le faltan hasta que las dos comprobaciones se cumplen: sin la marca de archivos eliminados, los pasos 3 a 5; con la marca, solo los pasos 3 y 5, es decir, la clave con ese identificador. Así un reintento nunca borra el directorio de un historial nuevo que reutilice la ruta `historial/`. Mientras exista, los ajustes lo muestran ("Hay un borrado del historial pendiente"). "Borrar todos los datos de Ghost" también lo procesa.

**Un historial nuevo con un borrado pendiente.** Antes de crear un historial nuevo, Ghost comprueba que **todas** las generaciones registradas tienen la marca de archivos eliminados. Si a alguna le falta, reintenta sus pasos 3 a 5; si el directorio sigue existiendo o no puede escribir la marca, no crea el nuevo y lo dice. Que el directorio no exista no basta: sin la marca, un reintento posterior lo trataría como pendiente. El historial nuevo recibe una clave con **otro identificador**, y el reintento borra solo la clave registrada: la del historial nuevo se conserva.

**Borrado por retención** (las entradas vencidas, D10b): se borran las filas, se hace un *checkpoint* del WAL y se compacta la base (`VACUUM`). Con cifrado por página, las páginas liberadas siguen cifradas; aun así, la garantía es la de un borrado lógico, no física.

**Qué no alcanza el borrado**, y la interfaz lo dice en una línea: copias de seguridad del directorio personal, instantáneas del sistema de archivos (por ejemplo, de Btrfs), copias que el usuario haya hecho y versiones anteriores del archivo del llavero guardadas por otras herramientas. Para el historial, eliminar la clave reduce el riesgo de esas copias siempre que la copia de la clave no haya sobrevivido en otro lado.

- Desinstalar el paquete no borra los datos del usuario; los ajustes explican dónde están.

## D10h: pausar privacidad

"Pausar privacidad" es la puerta del Core (principio 4 de la arquitectura). Al pulsarla:

1. Se detiene la captura de audio y de pantalla.
2. Se bloquean los envíos nuevos al proveedor y las escrituras nuevas en el historial.
3. Se cancelan las solicitudes en curso cuando el proveedor lo permite. Una respuesta que llegue después de la pausa (porque no se pudo cancelar o porque ya estaba en camino) **se descarta**: no se muestra, no entra en el contexto ni en el historial. Solo se cuenta en el uso (D10f), porque el proveedor la cobra. Para reconocerla también si llega **después de reanudar**, cada solicitud lleva el número de periodo de privacidad en que se hizo; pausar abre un periodo nuevo, y una respuesta de un periodo anterior se descarta siempre.
4. Se descarta el contexto volátil acumulado: transcripción en curso, resumen, contexto e historial breve de Quick Response.

Al reanudar, la sesión empieza con **contexto vacío**. Lo que ya estaba escrito en el historial antes de la pausa se queda (borrarlo es D10g); la pausa no borra datos persistentes.

## Degradación segura

| Situación | Comportamiento |
| --- | --- |
| No se puede escribir en un directorio de Ghost | La función afectada no persiste; Ghost sigue funcionando en memoria y lo indica. Nunca escribe en otra ubicación por su cuenta |
| Secret Service no disponible | Sin historial (D10c); las claves de API no se pueden leer, así que la IA no arranca (ADR-0002). Ocultar y mostrar siguen funcionando (principio 4) |
| Base de datos del historial corrupta | Se aparta con otro nombre dentro de `historial/` y se crea una nueva vacía con la misma clave; se avisa. No se intenta reparar sin permiso. La copia apartada sigue la retención del historial y se elimina con "borrar historial" |
| Disco lleno | Se detiene la escritura de historial y diagnóstico; el registro técnico sigue rotando |

## Relación con otras decisiones

- **D15 (ADR-0003):** las anulaciones manuales y el estado de visibilidad viven en memoria y no sobreviven a un reinicio de `ghostd`; lo que persiste son los ajustes. Al arrancar, rige el estado de primer arranque de ADR-0003 (A27).
- **D16 (ADR-0004):** la matriz es parte del programa (datos versionados), no un dato del usuario. El modo de diagnóstico es la forma prevista de reunir evidencia nueva para ella.
- **Arquitectura, sección 6:** la columna "Puede conservar" se ajusta a D10a.

## Pruebas de aceptación propuestas

| # | Contrato | Criterio verificable | Tipo |
| --- | --- | --- | --- |
| A38 | Predeterminados | Tras una sesión con transcripción, respuestas y una captura adjunta, con los ajustes de fábrica, los directorios de Ghost solo contienen configuración, registro técnico y uso. Ningún archivo contiene texto de la transcripción, de las respuestas ni bytes de imagen o audio | Vivo |
| A39 | Registro sin contenido | Buscar en el registro técnico y en el uso los títulos de ventana, frases dichas en la sesión y la clave de API de prueba: cero coincidencias. Con un proveedor simulado que devuelve un error cuyo mensaje repite el texto enviado, el registro solo contiene la clase, el código HTTP y el código del proveedor | Vivo y unitaria |
| A40 | Historial cifrado | Con el historial activo, ni la base ni sus archivos `-wal`/`-shm` contienen en claro ninguna frase de la sesión; con la clave borrada del llavero, Ghost no puede leerlo y no crea una clave nueva sobre la base existente | Vivo |
| A41 | Sin llavero | Con Secret Service detenido, el historial en disco no se puede activar y no aparece ningún archivo de historial; el historial "hasta cerrar la sesión" sí funciona, solo en memoria. Con el historial activo y el llavero bloqueado al iniciar, la sesión no escribe nada en `historial/` aunque el llavero se desbloquee durante ella; la sesión siguiente sí escribe | Vivo |
| A42 | Pausar privacidad | Lo dicho durante una pausa no aparece en el historial; tras reanudar, el contexto enviado en la siguiente solicitud no contiene nada anterior a la pausa; una respuesta simulada que llega después de pausar no se muestra ni se guarda, tampoco si se entrega después de reanudar | Vivo y unitaria |
| A43 | Diagnóstico | El archivo de diagnóstico no contiene títulos, HMAC, PID ni el nombre del usuario; se apaga solo a las 24 h o al cerrar la sesión; tras matar `ghostd` con el diagnóstico activo, al arrancar está apagado; los archivos de más de 7 días desaparecen en el arranque | Vivo |
| A44 | Retención | Con el historial a 7 días y el reloj del sistema simulado, las entradas más antiguas desaparecen en la siguiente limpieza y no quedan en el WAL tras el *checkpoint* | Unitaria |
| A45 | Borrado total y reintento | Tras "borrar todos los datos", los directorios de datos y estado de Ghost quedan vacíos (incluidos `-wal`, `-shm`, copias apartadas y el registro de borrados pendientes) y la clave del historial ya no está en el llavero. Casos: (a) con el registro de borrados pendientes sin permiso de escritura, el borrado informa que no se inició y la clave y los archivos siguen intactos; (b) matar `ghostd` entre el borrado de la clave y el de los archivos: al arrancar, la generación sigue registrada, se borran los archivos y solo entonces se retira; (c) con el llavero bloqueado: queda registrada; tras reiniciar `ghostd` y desbloquear, la clave desaparece; (d) en el caso (c), activar un historial nuevo antes del reintento: si el directorio anterior sigue, no se crea; si ya no existe, el nuevo recibe otro identificador; tras escribir una entrada en el historial nuevo, reiniciar `ghostd` y desbloquear el llavero, el reintento borra solo la clave anterior, el directorio `historial/` sigue existiendo y, al reabrir el historial nuevo, la entrada se lee con su clave; (e) matar `ghostd` después de eliminar el directorio y antes de escribir la marca: al arrancar, la generación sigue sin marca, Ghost comprueba que el directorio no existe, escribe la marca y solo entonces permite un historial nuevo | Vivo |
| A46 | Permisos | Con el directorio de datos en `0755`, Ghost no escribe en él y lo registra | Unitaria |
| A47 | Historial por perfil | Cambiar de un perfil sin historial a uno con nivel 2 pide confirmación; sin confirmar, no se escribe nada; cambiar al revés no pide confirmación | Unitaria |

## Decisiones incorporadas (segunda versión)

Respuestas de la revisión externa a las seis preguntas del primer borrador, ya reflejadas arriba:

| Pregunta | Decisión |
| --- | --- |
| 1. Niveles y retención | Apagado por defecto; al activarlo, nivel 1 y 7 días. Niveles 2 y 3 solo por elección explícita. "Hasta cerrar la sesión" queda en memoria |
| 2. Activación por perfil | Por perfil, mostrando el nivel efectivo antes de la sesión y pidiendo confirmación si un cambio de perfil aumenta lo que se guarda. Permiso aparte para enviar el historial al proveedor |
| 3. Post-its y guiones | Texto plano `0600` en el primer corte; un cifrado opcional futuro usaría una clave distinta de la del historial |
| 4. Diagnóstico | Cierre de sesión o 24 h, lo que ocurra antes; 7 días de retención; también tras un cierre inesperado |
| 5. Registro y uso | 5 × 1 MiB y 90 días, con lista de campos permitidos y sin mensajes de error crudos |
| 6. Pausa de privacidad | Detener captura, bloquear envíos y escrituras, cancelar solicitudes, descartar respuestas tardías y el contexto volátil; reanudar con contexto vacío |

## Preguntas abiertas

Ninguna de producto. Quedan para la implementación, sin cambiar lo decidido: la biblioteca de cifrado de SQLite y si el cifrado es por página o por registro.

## Cambios

- Incorporo las seis respuestas (tabla anterior) y las pruebas que se derivan: A39, A41, A42, A43 y A44 ampliadas; A47 nueva.
- Añado a D10c la tabla de fallos del llavero y la regla de no crear una clave nueva sobre una base existente.
- Reescribo D10g: orden del borrado (clave primero), directorio propio para el historial con sus archivos auxiliares y copias apartadas, borrado por retención con *checkpoint* y lo que el borrado no alcanza.
- Separo "pausar privacidad" en su propia sección (D10h).

Tercera versión:

- D10c: el historial en memoria funciona sin llavero; al desbloquear el llavero a mitad de sesión, el historial en disco se reanuda en la sesión siguiente. Cada clave lleva un identificador propio.
- D10g: el reintento de borrar la clave sobrevive a los reinicios, identifica la clave anterior y conserva la de un historial nuevo. A41 y A45 ampliadas.

Cuarta versión (relevo de Codex, 2026-12-19):

- D10g: el borrado se registra por generación **antes** de tocar la clave o los archivos; si no se puede registrar, no empieza; el registro se retira solo tras comprobar las dos ausencias; un historial nuevo exige que el directorio anterior ya no exista. A45 con interrupción entre clave y archivos.
- D10h y A42: periodo de privacidad en cada solicitud, para descartar también una respuesta tardía que llegue después de reanudar.

Quinta versión (relevo de Codex, 2026-12-19):

- D10g: el registro marca por generación cuándo se eliminaron sus archivos. Desde esa marca, el reintento solo borra la clave y nunca toca `historial/`, que un historial nuevo puede reutilizar. Un historial nuevo exige la marca en todas las generaciones pendientes. A45(d) reabre el historial nuevo y lee una entrada; A45(e), interrupción antes de escribir la marca.

Aprobación: el usuario aprueba la quinta versión como decisión documental el 2026-12-19. No autoriza implementar.
