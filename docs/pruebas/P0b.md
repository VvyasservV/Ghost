# P0b: compartir el escritorio completo sin recuadro negro (Hyprland 0.57.2 + XDPH 1.5.0)

Estado: **investigación terminada, prueba pendiente de autorización.** No se instaló ni actualizó nada.

Pregunta: ¿puede el modo *workspace* de Hyprland 0.57.2 cumplir las cuatro condiciones de P0a cuando el usuario comparte "toda la pantalla"? Las condiciones son: Ghost no aparece, se ve lo que tiene detrás, no hay recuadro negro y en la pantalla local Ghost sigue visible.

Fuentes leídas: Hyprland en la etiqueta `v0.57.2`, XDPH en la etiqueta `v1.5.0` (commit `167adef`, "add workspace sharing support") y libwebrtc en `main` (`modules/desktop_capture/linux/wayland/screencast_portal.cc`). Fecha: 2026-12-17.

## 1. Qué cambia en 0.57.2 [Código]

| Tipo de sesión | Cómo trata a una superficie con `no_screen_share` | ¿Cumple? |
| --- | --- | --- |
| Monitor (`SHARE_MONITOR`) | Dibuja la pantalla y luego **pinta un rectángulo negro** encima de cada ventana o capa marcada (`ScreenshareFrame.cpp`, `renderMonitor`, "render black boxes for noscreenshare") | No. Es lo mismo que vimos en 0.56.2 |
| Región (`SHARE_REGION`) | Usa el mismo camino que monitor | No |
| Ventana (`SHARE_WINDOW`) | Dibuja solo esa ventana | Sí (confirmado en P0a, caso 4) |
| **Workspace (`SHARE_WORKSPACE`)** | Vuelve a renderizar la escena con `m_renderingCapture = true`. `renderWindow` y `renderLayer` **no dibujan** lo que tiene `noScreenShare` (`Renderer.cpp:616` y `:1020`, `Context.cpp:38`), así que aparece lo que está debajo | **Sí, según el código** |

En modo `WORKSPACE_WITH_SHELL` (el que pide XDPH: `CAPTURE_MODE_EVERYTHING`) la escena incluye el fondo, la barra y las capas overlay. Ghost es una capa overlay, así que se omite por la regla y no deja hueco.

Conclusión de código: **el modo workspace es el único camino sin plugin que puede cumplir el requisito.** Compartir el monitor seguirá dejando el recuadro negro también en 0.57.2.

## 2. Cómo se comporta la sesión `VIRTUAL` [Código]

- XDPH 1.5 añade una pestaña **"Workspaces"** al selector, junto a Monitors, Windows y Region.
- XDPH **ignora la opción `types`** que manda la aplicación (la registra como "unused option") y responde con `source_type = VIRTUAL (4)` para workspace y región (`Screencopy.cpp:246`). Anuncia `AvailableSourceTypes = VIRTUAL | MONITOR | WINDOW`.
- libwebrtc, que usan Firefox y Chromium (y por tanto Brave, Chrome y Discord/Electron), **guarda el `source_type` recibido y sigue adelante**: no rechaza un tipo que no pidió (`screencast_portal.cc`, `OnStartRequestResponseSignal`). Con eso, Meet en Firefox o en Brave debería recibir la transmisión.
- Hipótesis por probar: que la página web reciba un `displaySurface` raro ("monitor" por defecto) y que Meet lo trate como pantalla completa. No cambia lo que ven los demás.
- Zoom (Qt, código cerrado): sin información. Solo se sabe probando.

## 3. Diferencias de comportamiento frente a "compartir monitor" [Código, por confirmar en la prueba]

Compartir un workspace **no es lo mismo** que compartir el monitor. Ghost tendría que explicárselo al usuario:

1. **Cambio de workspace.** La sesión queda ligada al workspace elegido. Si el usuario cambia al workspace 2, los demás **siguen viendo el workspace 1**, que se renderiza aparte (`renderWorkspace` solo exige que el workspace esté en ese monitor, no que esté activo). Puede ser una ventaja de privacidad o una fuente de confusión.
2. **Apps del workspace oculto.** Mientras no está a la vista, sus apps podrían dejar de repintar y la imagen congelarse. `m_blockSurfaceFeedback` solo bloquea la *presentation feedback*; no se sabe si siguen recibiendo *frame callbacks*. [Hipótesis]
3. **Special workspace / scratchpad.** Si se abre un special workspace encima, los demás **no lo ven** (no pertenece al workspace compartido). Solo se ven las ventanas flotantes *pinned* del mismo monitor (`SceneSelection.cpp`, `OUTPUT_GLOBAL`).
4. **Varios monitores.** Cada workspace pertenece a un monitor y la captura tiene su tamaño. Si el workspace se mueve a otro monitor, la sesión lo sigue. Compartir los dos monitores a la vez no es posible.
5. **Bloqueo de pantalla.** Con la sesión bloqueada, la captura no renderiza nada.
6. **El cursor** solo se dibuja si el workspace compartido está activo.

## 4. Paquetes: cómo se actualizaría y cómo se volvería atrás [Ejecutado: consultas de solo lectura]

### Lo que hay hoy

| Paquete | Instalado (COPR `mineiro/hyprland`) | Disponible en `mineiro` | Disponible en COPR `sdegler/hyprland` (Fedora 45) |
| --- | --- | --- | --- |
| hyprland | 0.56.2-4 | 0.56.2-4 | **0.57.2-4** |
| xdg-desktop-portal-hyprland | 1.4.1-3 | 1.4.1-3 | **1.5.0-3** |
| hyprutils | 0.14.2-1 | igual | 0.14.5-1 |
| aquamarine | 0.15.1-1 | igual | 0.16.0-1 |
| hyprtoolkit | 0.6.0-3 | igual | 0.8.0-1 |
| hyprgraphics | 0.5.1-7 | igual | 0.8.0-1 |
| hyprlang | 0.6.8-7 | igual | 0.6.8-4 (*release* menor) |
| hyprwire | 0.3.1-7 | igual | 0.3.1-4 (*release* menor) |

- `mineiro` (tu COPR actual) **todavía no publica 0.57.2.** Su último build de Hyprland es del 2026-10-04.
- `sdegler` sí la publica (build del 2026-12-05). Es otro mantenedor, y su Hyprland exige `hyprutils >= 0.14.3`.
- `libhyprutils` la usan hyprland, xdph, hyprlang, aquamarine, hyprgraphics, hyprwire, hyprpicker, hyprtoolkit y hyprland-guiutils. Habría que **migrar toda la familia de un COPR al otro**, no un paquete suelto. Como algunos *release* de `sdegler` son menores que los de `mineiro`, dnf no los reemplazaría solo: haría falta desactivar `mineiro` y usar `distro-sync` o `--allowerasing`.
- El repo de un COPR normalmente solo ofrece la versión más reciente (aquí `dnf list --showduplicates` muestra una sola versión por paquete). **Cuando `mineiro` publique algo nuevo, la 0.56.2-4 dejará de poder descargarse.** Por eso, la vuelta atrás depende de guardar antes los RPM actuales.

### Plan de actualización (solo si se aprueba después de la prueba aislada)

1. Respaldo: `~/.config/hypr` en git o tar; lista exacta de versiones (`rpm -qa 'hypr*' aquamarine xdg-desktop-portal-hyprland`); **descargar los RPM actuales** con `dnf download` a una carpeta propia.
2. Comprobar antes que tu configuración Lua carga en 0.57.2 con `Hyprland --verify-config -c <copia>` (dentro del contenedor, ver sección 5).
3. Cambio: `dnf copr disable mineiro/hyprland`, `dnf copr enable sdegler/hyprland`, `dnf distro-sync` limitado a esos paquetes. Anotar el ID de la transacción (`dnf history`).
4. Verificar: Hyprland arranca, Serpantinum funciona (barra, `hyprctl eval` de monitores, `escritorio-terminal`), XDPH 1.5 muestra la pestaña Workspaces.

### Vuelta atrás

- Primera opción: `dnf history undo <ID>`, solo si los RPM viejos siguen disponibles.
- Segura: reactivar `mineiro`, desactivar `sdegler` e instalar los RPM guardados con `dnf downgrade ./respaldo/*.rpm` (o `install --allowerasing`).
- Si Hyprland no arranca: entrar por una TTY (Ctrl+Alt+F3) y hacer lo mismo desde ahí.

Riesgos: Serpantinum y Quickshell dependen del IPC de Hyprland (`hyprctl eval`, eventos), que puede cambiar entre 0.56 y 0.57; además, mezclar mantenedores puede dar conflictos de ABI.

## 5. Prueba sin tocar el sistema principal (propuesta)

**Laboratorio en Toolbox:** Hyprland 0.57.2 *anidado*, corriendo como una ventana dentro de tu sesión actual.

1. `toolbox create ghost-p0b --distro fedora --release 45`: descarga la imagen base (unos cientos de MB) a `~/.local/share/containers`.
2. Dentro del contenedor: `dnf copr enable sdegler/hyprland` e instalar `hyprland xdg-desktop-portal-hyprland xdg-desktop-portal kitty firefox`. **Solo dentro del contenedor.**
3. Validar tu configuración: `Hyprland --verify-config -c` sobre una copia de `~/.config/hypr`. Solo lee y dice si 0.57.2 acepta tu Lua.
4. Arrancar `Hyprland -c prototipos/p0b/hyprland-p0b.lua` (configuración mínima propia, sin tocar la tuya) dentro de `dbus-run-session`, con `XDG_CONFIG_HOME`, `XDG_STATE_HOME`, `XDG_CACHE_HOME` y `XDG_DATA_HOME` apuntando a una carpeta temporal. Así ni Hyprland, ni el portal, ni Firefox escriben en tu `$HOME` real ni hablan con el portal de tu sesión.
5. En la sesión anidada: terminal de prueba con `no_screen_share`, capa de prueba, Meet en Firefox → *Compartir* → pestaña **Workspaces** → ver en el iPhone. Repetir los casos de la sección 3 (cambiar de workspace, special workspace).
6. Limpieza: salir de la sesión anidada, `toolbox rm -f ghost-p0b`, `podman rmi` de la imagen y borrar la carpeta temporal. Durante la prueba, XDPH del contenedor crea nodos de video en tu PipeWire, que desaparecen al cerrarlo.

Qué demuestra y qué no:

| Sí demuestra | No demuestra |
| --- | --- |
| Que el modo workspace oculta a Ghost sin recuadro negro, visto desde otro dispositivo | El comportamiento con el backend DRM real (la sesión anidada usa el backend Wayland) |
| Que Meet en Firefox acepta `VIRTUAL` | Zoom y Discord Flatpak (necesitan el portal de la sesión real) |
| Los efectos de cambiar de workspace, special workspace y congelado | Compatibilidad de Serpantinum con 0.57 (sí se puede validar su configuración Lua con `--verify-config`) |
| Si tu `hyprland.lua` carga en 0.57.2 | Rendimiento real |

## 6. Recomendación

1. **Hacer primero el laboratorio en Toolbox.** Es reversible por completo y responde la pregunta principal (las cuatro condiciones con el escritorio entero) sin tocar Fedora.
2. Si pasa, **esperar unas semanas a que `mineiro` publique 0.57.x** antes de actualizar el sistema real, o migrar a `sdegler` con el plan de la sección 4. La primera opción es más segura porque no mezcla mantenedores.
3. No invertir en un plugin propio mientras el modo workspace sea viable.
4. Diseño de Ghost: al detectar una transmisión, distinguir entre ventana y workspace (cumplen el requisito) y monitor o región (recuadro negro). En el último caso, avisar al usuario de que verán un recuadro y sugerir compartir el workspace. El evento `screencastv2` ya trae el tipo: en 0.57.2 puede ser `monitor`, `window`, `region` o `workspace` (`ScreenshareManager.hpp:284-286`) [Código], así que Ghost puede saber si la sesión activa lo oculta limpiamente o con recuadro. Prototipo del detector: [P0c](P0c.md).

## 7. Laboratorio montado [Ejecutado 2026-12-17, autorizado]

- Contenedor `ghost-p0b` (imagen `fedora-toolbox:45`, **2,28 GB descomprimida**, no 0,4 GB como estimé: ese era el tamaño de la descarga). Dentro, y solo dentro: COPR `sdegler/hyprland`, hyprland 0.57.2-4, xdg-desktop-portal-hyprland 1.5.0-3, xdg-desktop-portal 1.22.1, hyprutils 0.14.5, aquamarine 0.16.0, hyprtoolkit 0.8.0, firefox 162.0, kitty 0.51.1 y `dbus-daemon` (faltaba `dbus-run-session`).
- Host sin cambios: hyprland 0.56.2-4, XDPH 1.4.1-3, hyprutils 0.14.2-1 y solo el COPR `mineiro`.
- **Tu configuración (`~/.config/hypr`, copia) pasa `Hyprland --verify-config` en 0.57.2: "config ok".** La validación intentó abrir el socket2 de tu sesión porque heredó la firma. Falló sin tocarlo y el IPC de tu sesión siguió funcionando. El lanzador ya quita esa variable.
- Sesión anidada: `prototipos/p0b/lanzar.sh` + `prototipos/p0b/hyprland-p0b.lua`, con D-Bus propio y entorno de activación apuntando a `wayland-2`. Así el portal captura la sesión anidada y no la tuya. Hyprland no exporta variables a systemd al ir anidado (`Compositor.cpp:797`); además lo desactivo con `HYPRLAND_NO_SD_VARS=1`.
- Registro: `evidencia/P0b/` (mismo `registrar.sh` de P0a, apuntando a la instancia anidada).

## 8. Resultados [Ejecutado 2026-12-17, laboratorio anidado]

Meet en Firefox 162 (dentro del contenedor), receptor iPhone con la segunda cuenta. Superficies: terminal `ghost-p0a` (905,335, 420×260) y panel `ghost-p1-qs` (774,12, 360×140) sobre un monitor virtual de 1908×1148.

| Caso | Receptor | Local | Veredicto |
| --- | --- | --- | --- |
| Compartir **workspace 3** (pestaña Workspaces de XDPH 1.5) | En la zona de la terminal se ve el contenido de Meet que tiene debajo (0,6 % de píxeles casi negros, del propio contenido); en la del panel, la barra de pestañas de Firefox (0 %). Ghost no aparece | Ghost visible | **Cumple las 4 condiciones** |
| Cambiar al workspace 2 (vacío) durante la transmisión | Imagen **congelada** en el último fotograma del workspace 3; se recupera al volver | — | Confirma la hipótesis: los demás no ven el otro workspace, pero la presentación se congela sin aviso |
| Abrir special workspace con una terminal "SPECIAL WORKSPACE" encima | **No se ve**: sigue Meet normal | La terminal se ve encima | Confirmado: lo que se abre en un special workspace queda fuera de la transmisión |

Eventos: la sesión se anuncia como `screencastv2>>1,workspace,3` (el tipo `workspace` llega en el evento, como decía el código). Hyprland emite `>>0` cada vez que la captura se pausa (al cambiar de workspace, o en el laboratorio cuando la ventana anidada queda tapada) y `>>1` al reanudarla, mientras el nodo `xdg-desktop-portal-hyprland` sigue vivo en PipeWire. **Para Ghost: el evento indica actividad, no el fin de la sesión; el nodo de PipeWire es la señal fiable de que la transmisión sigue.**

Firefox/libwebrtc aceptó la sesión `VIRTUAL` sin problemas.

Evidencia: `evidencia/P0b-laboratorio.log`, `evidencia/P0b/` (eventos y nodos), captura del receptor en `evidencia/local/` (no versionada).

### Limitaciones

- Sesión anidada (backend Wayland), no el hardware real con DRM.
- Solo Meet en Firefox. Brave, Zoom y Discord siguen sin probar en modo workspace.
- La sesión anidada solo transmite mientras su ventana se ve en el escritorio real; en el sistema real eso no aplica.
- El cursor y el rendimiento no se evaluaron.

### Conclusión

**El requisito principal de Ghost se puede cumplir en Hyprland 0.57.2 + XDPH 1.5.0, siempre que el usuario comparta un workspace y no el monitor.** El precio es aceptar dos comportamientos distintos a los de compartir el monitor: la imagen se congela si cambias de workspace y lo que abras en un special workspace no se ve. Ghost tendría que detectar el tipo de sesión, avisar si es `monitor` o `region` (recuadro negro) y avisar también si la sesión de workspace queda congelada.

### Limpieza [Ejecutado 2026-12-17]

Borré el contenedor `ghost-p0b`, la imagen `fedora-toolbox:45`, el perfil temporal de Firefox (con la sesión de Google), los XDG temporales y la copia de `~/.config/hypr`. Comprobación: `toolbox list` sin `ghost-p0b`; en `podman images` solo quedan las imágenes que ya tenías antes; host en hyprland 0.56.2-4, XDPH 1.4.1-3 y solo el COPR `mineiro`. Para repetir el laboratorio basta con la sección 7.
