# ADR-0006: parche v3 de Hyprland, consulta de captura

- Estado: **aprobado como decisión documental** por el usuario el 2026-12-19, en su tercera versión. No autoriza escribir el parche, compilarlo, instalarlo ni cambiar el sistema; las pruebas A56–A62 siguen sin ejecutar.
- Fecha: 2026-12-19
- Versión: tercera. Incorpora dos revisiones externas del 2026-12-19: el valor del parche se fija con la primera carga exitosa de la configuración, la consulta no da títulos, y el vínculo por PID queda pendiente (ver "Cambios").
- Relacionada: ADR-0004 (D16a, R-A "Señal fiable propuesta", R-B), ADR-0003 (R-D15b, "Qué permite una asociación `temporal`"), `docs/pruebas/P0d.md`, `docs/arquitectura-v0.2.md` (2.1 Observer, campo `asociacion`; 2.2 Policy).

## Alcance

Una versión 3 del parche de P0d, **solo en Hyprland 0.57.2**, con dos objetivos:

1. **Estado efectivo del parche.** Que el compositor diga qué valor está usando, para que R-A pueda dar `activo` o `ausente`. Es el objetivo inmediato.
2. **Vínculo entre el nodo del portal y la sesión de captura.** Una señal que no dependa de la coincidencia en el tiempo, para que R-D15b pueda permitir `compatible`. **Queda pendiente:** el PID no basta (V3b), y una señal por flujo exige parchear xdph.

No cubre:

- Un parche de `xdg-desktop-portal-hyprland` (xdph). Queda como opción aparte (ver "Lo que esta propuesta no resuelve").
- Las grabaciones de R-B, que siguen siendo necesarias para `compatible` y se harían sobre el paquete v3.
- El redibujado del monitor: el v3 conserva sin cambios el comportamiento del v2.

## Lo que dice el código

Lectura de Hyprland 0.57.2 (`source-v0.57.2.tar.gz`, el mismo del RPM de P0d) y de xdph 1.5.0 (etiqueta `v1.5.0`), el 2026-12-19. Sin compilar ni ejecutar nada.

| Hecho | Dónde |
| --- | --- |
| Cada sesión de captura guarda el cliente Wayland que la pidió (`m_client`) | `src/managers/screenshare/ScreenshareManager.hpp`, `CScreenshareSession` |
| Todas las capturas pasan por esas sesiones: `wlr-screencopy` (el de `grim` y el de xdph para monitores), la exportación de ventanas de Hyprland y `ext-image-copy-capture` | `src/protocols/Screencopy.cpp`, `ToplevelExport.cpp`, `ImageCopyCapture.cpp` |
| Hyprland ya obtiene el PID de un cliente con `wl_client_get_credentials`, y su gestor de permisos de captura decide por cliente | `src/helpers/MiscFunctions.cpp` (`binaryNameForWlClient`), `ScreenshareManager.cpp`, `ScreenshareFrame.cpp` |
| El evento `screencastv2` solo lleva `estado,tipo,nombre`. No hay consulta de `hyprctl` que liste las sesiones | `ScreenshareSession.cpp`, `screenshareEvents` |
| `hyprctl` admite órdenes nuevas con `registerCommand` | `src/ipc/s1/S1.cpp`, `Commands.cpp` |
| Al terminar cada carga de la configuración, Hyprland emite `config.reloaded`, **también si falla**: `reload()` llama a `postConfigReload()` tras un error de sintaxis (dos rutas) y tras un error al ejecutar el Lua. Si la carga salió bien queda en `configVerifPassed()` (`m_lastConfigVerificationWasSuccessful`: sin error de ejecución y sin errores registrados) | `src/config/lua/ConfigManager.cpp` (`reload`, `postConfigReload`, `configVerifPassed`), `src/event/EventBus.hpp` |
| xdph crea el nodo (`xdph-streaming-…`, `media.class = Video/Source`) y conoce su id, pero no publica qué fuente captura ni a qué sesión pertenece | `src/portals/Screencopy.cpp`, `createStream` |
| xdph usa una sola conexión Wayland para todas sus sesiones | `src/core/PortalManager.cpp` (`wl_display_connect`) |
| El v2 lee `GHOST_NOSCREENSHARE_RERENDER` una sola vez, al primer monitor compartido (`static const bool ENABLED`) | `evidencia/P0d/ghost-p0d-v2.patch` |

Consecuencia: desde Hyprland, todas las capturas del portal tienen el mismo cliente (el proceso de xdph), y una captura de `grim` tiene otro. El PID distingue "del portal" de "no del portal", pero no separa dos transmisiones del portal entre sí.

## Propuesta

### V3a: consulta `hyprctl ghostcaptura`

Una orden nueva de `hyprctl` en la instancia que corre, con salida JSON (`-j`):

```json
{
  "version": 1,
  "parche": { "redibujado": "activo" },
  "sesiones": [
    { "id": 7, "tipo": "monitor", "monitor": "eDP-1", "compartiendo": true }
  ]
}
```

- `parche.redibujado`: el valor que usa el redibujado del monitor: `activo`, `inactivo` o `sin_fijar`.
- `sesiones`: las sesiones de captura vivas. `id` es un identificador opaco que la instancia asigna al crear la sesión y que no cambia mientras vive; no es un puntero ni se reutiliza dentro de la instancia. `tipo` es el del evento `screencastv2`. `monitor` es el nombre del monitor (en `monitor`, `region` y `workspace`). **No hay títulos de ventana.** `compartiendo` es el estado que produce el evento.
- La orden vive en el socket de esa instancia, así que la respuesta es de la instancia observada, que es lo que exige R-A.

**Cuándo se fija el valor del parche.** El v2 lo fija al primer monitor compartido. El v3 lo fija **al completar la primera carga exitosa de la configuración**: la primera emisión de `config.reloaded` en la que `configVerifPassed()` es verdadero. Una emisión tras una carga fallida no cuenta, porque `hl.env` puede no haberse aplicado.

- Hasta esa carga exitosa, el compositor usa el camino original de captura (con recuadro negro) y la consulta responde `sin_fijar`.
- Si la configuración inicial falla y después una recarga corregida termina bien, el valor se fija en esa recarga.
- Una vez fijado, no cambia aunque se recargue la configuración, como en el v2.
- La consulta **solo lee** el valor; no lo fija.
- Un error no fatal (por ejemplo, una opción desconocida) también hace que la carga cuente como fallida. Es conservador: con una configuración con errores, el parche no se activa y R-A da `desconocido` hasta que se corrija.

**Ghost vuelve a consultar.** Con `sin_fijar`, Ghost da `desconocido` y repite la consulta en cada evento `configreloaded` de socket2, además de al detectar `instancia_nueva`. Así, si consultó antes de la carga exitosa, recoge el valor en cuanto queda fijado.

**Con R-A:**

| Señal | Valor del parche |
| --- | --- |
| Consulta con `redibujado: activo` | `activo` |
| Consulta con `redibujado: inactivo` | `ausente` |
| Consulta con `sin_fijar`, consulta que falla, o v2 (la orden no existe) | `desconocido` |
| Sin consulta, con un binario original verificado (paquete sin *release* `ghostp0d`, identidad de archivo y suma de verificación) | `ausente`, como ya establece R-A |
| Sin consulta y cualquier otro caso, incluida una verificación inconcluyente | `desconocido` |


### V3b: vínculo por PID (pendiente)

La primera versión proponía vincular una sesión con el nodo del portal si el PID del cliente de la sesión coincidía con el del dueño del nodo, con un solo nodo y una sola sesión del portal en ese momento. **No sirve como señal de vínculo**, por esta secuencia:

1. La transmisión A está terminando. Ghost lee `pw-dump` y ve su último nodo, todavía vivo: un solo nodo del portal.
2. A termina y empieza la transmisión B. Ghost consulta Hyprland y ve la sesión de B: una sola sesión del portal.
3. Las dos lecturas muestran un único candidato y el mismo PID (el de xdph, que sirve a las dos), aunque correspondan a transmisiones distintas.

El PID identifica el proceso de xdph, no el flujo. Leer las dos fuentes nunca es atómico, así que ninguna comprobación de "uno y uno" lo evita.

Por eso:

- La consulta **no publica el PID** de los clientes en esta versión: no se usaría para nada y es un dato más que proteger.
- El Observer **no publica `asociacion = vinculada`**. Sigue con `temporal` o `incierta`.
- Publicar `vinculada` exige **una señal por flujo**: algo que aparezca a la vez en el nodo de PipeWire y en la sesión de Hyprland y que identifique esa transmisión concreta. Hoy solo xdph conoce los dos lados (crea el nodo y pide la captura). Eso pasa por parchear xdph (ver "Lo que esta propuesta no resuelve").
- La clasificación del Observer no cambia: no se usa el PID para pasar antes a `captura_sin_portal` (se mantiene la regla actual de D15).

### V3c: Policy

Sin cambios. Mientras falte el vínculo por flujo, la asociación queda en `temporal` y el nivel en como mucho `advertencia` (R-D15b, opción B). Con el v3, R-A puede dar `activo`, lo que hace aplicables las filas nuevas del paquete v3, pero sin pasar de `advertencia`.

### V3d: paquete y vuelta atrás

- *Release* nuevo: `0.57.2-6.ghostp0d3`, compilado como el v2 (RPM del COPR con el parche, en un contenedor Toolbox que se borra al terminar).
- Se sustituye el bloqueo de versión de `0.57.2-5.ghostp0d2` por el nuevo.
- Vuelta atrás: reinstalar el RPM del v2, que sigue en `~/ghost-p0d-build/rpmbuild/RPMS/`, y restaurar su bloqueo. Hace falta reiniciar la sesión en los dos sentidos.
- Por R-A, las filas de `0.57.2-5.ghostp0d2` no se aplican al v3. Hacen falta filas nuevas para `0.57.2-6.ghostp0d3`, con su propia evidencia de R-B.

## Lo que esta propuesta no resuelve

- **El vínculo nodo–sesión.** Hace falta una señal por flujo (V3b). Una forma sería que xdph pidiera a Hyprland la captura con un identificador propio del flujo y publicara ese mismo identificador en las propiedades del nodo. Eso exige parchear xdph y Hyprland a la vez: un segundo paquete modificado, con su bloqueo de versión, su vuelta atrás y una dimensión más en la matriz (la versión de xdph ya es obligatoria en D16a). Se aplaza: el objetivo inmediato es R-A, y sin ese parche la valoración sigue limitada a `advertencia`.
- **Capturas que no pasan por Hyprland.** Siguen fuera de la cobertura (A26).
- **Otros compositores.** El v3 es específico de este Hyprland.

## Privacidad

- La consulta no da títulos de ventana ni PID de clientes. Las sesiones se siguen por un identificador opaco de la instancia.
- Lo que da (tipo, monitor y estado de cada sesión, y el valor del parche) ya se podía deducir de los eventos de `screencastv2`.

## Decisiones (aprobadas el 2026-12-19)

Las cuatro posturas de la revisión externa, aprobadas por el usuario con el ADR.

1. **Forma de la consulta:** orden JSON de `hyprctl` que solo lee el valor; el compositor lo fija al completar la primera carga exitosa y devuelve `sin_fijar` hasta entonces.
2. **Clasificación anticipada por PID:** no. Se mantiene la regla actual de D15.
3. **Títulos:** se omiten. Las sesiones se siguen por un identificador opaco, estable durante su vida y propio de la instancia.
4. **Parche de xdph:** se aplaza. Mientras falte el vínculo por flujo, la valoración queda en como mucho `advertencia`.

## Pruebas de aceptación propuestas

| Prueba | Qué comprueba |
| --- | --- |
| A56 | Con la variable, la consulta da `redibujado: activo`; sin ella, `inactivo`. Recargar la configuración después no cambia la respuesta. Consultar antes de compartir nada no fija ni cambia el valor. Arranque con una configuración que falla: la consulta da `sin_fijar`, compartir un monitor deja el recuadro negro, y una recarga corregida fija el valor, que Ghost recoge al recibir `configreloaded` |
| A57 | Sin la orden: un Hyprland original con binario verificado da `ausente` (R-A); el v2, o una verificación inconcluyente, da `desconocido` |
| A58 | Meet en Firefox, `monitor`: la consulta lista la sesión con su `id` estable mientras dura, y la asociación queda `temporal` |
| A59 | La secuencia de V3b (último nodo de la transmisión A en `pw-dump`, luego la sesión de B en Hyprland) nunca produce `vinculada` |
| A60 | Dos transmisiones del portal a la vez: la asociación queda `temporal` o `incierta`, nunca `vinculada` |
| A61 | La salida de la consulta no contiene títulos de ventana ni PID, y los `id` no se repiten dentro de la instancia |
| A62 | Repetir L1 y H4 en el v3: el redibujado del monitor sigue igual que en el v2 |

Además, la evidencia de R-B (dos inicios por app con grabación) en el paquete v3. Sin vínculo por flujo, esas filas siguen sin poder dar `compatible`.

## Cambios

Tercera versión, por la segunda revisión externa del 2026-12-19:

- El valor se fija con la primera carga **exitosa** (`configVerifPassed()`), porque `config.reloaded` también se emite tras una carga fallida. Hasta entonces, camino original y `sin_fijar`.
- Ghost repite la consulta en cada `configreloaded` mientras tenga `sin_fijar`.
- A56 añade el arranque con configuración fallida y la recarga corregida.

Segunda versión, por la revisión externa del 2026-12-19:

- El valor del parche se fija al terminar la carga inicial de la configuración (`config.reloaded`), no en la primera consulta. La consulta solo lee y responde `sin_fijar` hasta entonces.
- La consulta no da títulos de ventana ni PID. Las sesiones llevan un identificador opaco y estable de la instancia.
- El vínculo por PID queda pendiente: la secuencia de V3b muestra que no identifica el flujo. `vinculada` exige una señal por flujo. La Policy no cambia.
- A57 recoge el `ausente` de R-A para un binario original verificado. A59 es ahora la secuencia de V3b; A61 comprueba la privacidad de la salida.

## Qué no autoriza

Esta propuesta no autoriza escribir el parche, compilarlo, instalarlo ni cambiar el bloqueo de versión. Cada uno de esos pasos necesita autorización expresa.
