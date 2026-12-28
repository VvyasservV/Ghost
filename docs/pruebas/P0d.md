# P0d: compartir el monitor sin recuadro negro con un parche a Hyprland 0.57.2

Estado: **ejecutada el 2026-12-18 en laboratorio y en hardware real.** El sistema quedó migrado a Hyprland 0.57.2 con el parche, por autorización expresa del usuario. Esto no autoriza implementar Ghost.

Pregunta: ¿se puede compartir la pantalla completa (modo `monitor`) de forma que Ghost no aparezca, se vea lo que tiene detrás y no quede recuadro negro, mientras en la pantalla local Ghost sigue visible? Son las cuatro condiciones de P0a.

## 1. Por qué hace falta un parche [Código]

Al compartir un monitor, Hyprland (0.56.2 y 0.57.2, `src/managers/screenshare/ScreenshareFrame.cpp`, `renderMonitor`) copia la imagen ya compuesta de la pantalla y dibuja un rectángulo negro sobre cada superficie con `no_screen_share`. Lo que había detrás no está en esa imagen. Es el resultado `omitido_con_hueco` de R2, R4 y R6 (ADR-0004).

Hyprland 0.57.2 ya trae lo necesario para evitarlo: al compartir un workspace vuelve a dibujar la escena en modo captura (`CRenderContext::m_renderingCapture`), y en ese modo `shouldRenderContent` salta las ventanas y capas con `no_screen_share`. Hyprland 0.56.2 no tiene ese modo, así que el parche solo es viable sobre 0.57.

## 2. El parche

Un solo archivo, `src/managers/screenshare/ScreenshareFrame.cpp`, sobre la etiqueta `v0.57.2`.

- Solo actúa si el proceso de Hyprland tiene `GHOST_NOSCREENSHARE_RERENDER=1`. Sin la variable, Hyprland se comporta como el original.
- Con la variable, al compartir un **monitor**, en lugar de copiar la imagen compuesta vuelve a dibujar el monitor entero en modo captura (`renderAllClientsForWorkspace(…, eSceneMode::MONITOR)`) y luego el cursor, igual que la captura de workspace.
- Compartir una región o una ventana no cambia.

Versiones:

| Versión | Cambio | Archivo |
| --- | --- | --- |
| v1 | Redibujado en modo captura | `evidencia/P0d/ghost-p0d.patch` |
| v2 | Además prepara los recursos de escena (`sceneResources`) que usa el desenfoque, como la captura de workspace | `evidencia/P0d/ghost-p0d-v2.patch` |

La v1 producía una imagen entera desenfocada cuando una capa de pantalla completa tenía desenfoque (en este equipo, el dock de Serpantinum con `barra-dock-blur`). La v2 lo corrige.

Compilación: RPM del COPR `sdegler/hyprland` (0.57.2-4) con el parche añadido al spec, en un contenedor Toolbox de Fedora 45 que se borra al terminar. Sin errores ni avisos en el archivo modificado.

## 3. Laboratorio: sesión anidada [Ejecutado 2026-12-18]

Hyprland parcheado (v1) anidado en un contenedor Toolbox, con la configuración mínima de P0b (terminal `ghost-p0a` flotante con `no_screen_share`; sin panel de capa, porque el contenedor no tenía Quickshell). Meet en el Firefox del contenedor, receptor iPhone con la segunda cuenta.

| Prueba | Parche | Modo | Resultado en el receptor |
| --- | --- | --- | --- |
| L1 | Activado | `monitor` | `omitido_sin_hueco`: se ve lo que hay detrás |
| L2 (control) | Desactivado | `monitor` | Recuadro negro, como R2 |
| L3 | Activado | `window` | `omitido_sin_hueco`, como R1 |
| L4 | Activado | `monitor`, moviendo la terminal | Fluido; la terminal no asoma al moverla |

En todas, la terminal siguió visible en la pantalla local. La sesión del control terminó con un fallo de segmentación (código 139) al cerrarla; tenía el parche desactivado, así que no se atribuye al parche.

## 4. Migración del sistema [Ejecutado 2026-12-18, autorizado]

Autorización del usuario: «ya haz todo», sobre el plan de migración con respaldo y vuelta atrás.

| Paquete | Antes (COPR `mineiro`) | Después |
| --- | --- | --- |
| hyprland | 0.56.2-4 | 0.57.2-5.ghostp0d2 (compilado, con el parche v2) |
| xdg-desktop-portal-hyprland | 1.4.1-3 | 1.5.0-3 (`sdegler`) |
| hyprutils | 0.14.2-1 | 0.14.5-1 |
| aquamarine | 0.15.1-1 | 0.16.0-1 |
| hyprtoolkit, hyprgraphics, hyprcursor, hyprpicker, hyprland-guiutils | — | versiones de `sdegler` |
| hyprlang, hyprwire | 0.6.8-7, 0.3.1-7 | sin cambio (misma versión) |

- COPR `mineiro/hyprland` desactivado y `sdegler/hyprland` activado.
- `hyprland` bloqueado con `dnf versionlock`: no recibe actualizaciones hasta quitar el bloqueo.
- Activación: `hl.env("GHOST_NOSCREENSHARE_RERENDER", "1")` en `~/.config/hypr/config/env.lua`. `hl.env` hace `setenv` en el proceso del compositor (`LuaBindingsConfigRules.cpp`), y el parche lee la variable la primera vez que se comparte.
- La configuración del usuario pasa `Hyprland --verify-config` con el binario parcheado ("config ok"), con v1 y con v2.
- Respaldo fuera del repositorio, en `~/ghost-respaldo-hypr/`: configuración (`config-hypr.tgz`), lista de versiones y los 11 RPM anteriores, más los scripts `migrar.sh`, `actualizar-v2.sh` y `volver.sh`.

Vuelta atrás: `bash ~/ghost-respaldo-hypr/volver.sh` quita el bloqueo, vuelve a `mineiro`, instala los RPM guardados y quita la línea de `env.lua`. Si Hyprland no arranca, se ejecuta desde la sesión GNOME de SDDM o desde una TTY. Para solo desactivar el parche basta con quitar la línea de `env.lua` y reiniciar la sesión.

## 5. Hardware real [Ejecutado 2026-12-18]

Sesión real (`hyprctl status`: `backend: drm`), Meet en Firefox, receptor iPhone. Superficies: terminal `ghost-p0a` y panel de capa `ghost-p1-qs`, con reglas `no_screen_share` temporales aplicadas con `hyprctl eval` y desactivadas al terminar.

| Prueba | Parche | Modo | Resultado |
| --- | --- | --- | --- |
| H1 | v1 | `monitor` | Con el dock desenfocado: imagen entera desenfocada. Con `barra-dock-blur` desactivada: nítida, sin terminal ni panel y sin hueco |
| H2 | v1 | `window` | Mismo retraso que al compartir el monitor |
| H3 | v1 | `monitor` y `window` | Al deslizar un manhwa, la imagen avanza a saltos en los dos modos |
| H4 | v2 | `monitor`, dock desenfocado | **Nítida, sin Ghost y sin hueco** |

En todas, la terminal y el panel siguieron visibles en la pantalla local.

El retraso y los pocos fotogramas por segundo aparecen también al compartir una ventana, que no pasa por el código del parche. Se atribuyen a Meet (codificación, red y su preferencia por nitidez sobre fluidez al compartir pantalla), no a Hyprland. No se midieron en milisegundos.

## 6. Conclusión

**Con Hyprland 0.57.2 y el parche v2, compartir la pantalla completa cumple las cuatro condiciones de P0a en este equipo, con Meet en Firefox y receptor independiente.** Es la primera combinación comprobada en hardware real en la que compartir el monitor no deja recuadro negro.

## 7. Limitaciones

- Solo se probó Meet en Firefox. Zoom y Discord con el parche están sin probar.
- No se midió el coste de GPU ni de batería del doble dibujado mientras se comparte.
- El parche no es de Hyprland: hay que adaptarlo y recompilarlo en cada versión nueva. Mientras tanto, el bloqueo deja el sistema en 0.57.2.
- Las capturas de pantalla (`grim` y similares) pasan por el mismo camino y también excluyen las superficies con `no_screen_share`.
- Las reglas `no_screen_share` de la prueba eran temporales. Ghost necesitará las suyas, en la configuración o en la propia app.
- Las filas R1–R6 del ADR-0004 son de Hyprland 0.56.2 + XDPH 1.4.1. Por D16a, no se aplican al sistema actual, que necesita sus propias filas.

## 8. Evidencia

- `evidencia/P0d/resultados.txt`: L1–L4 y H1–H4, con lo que informó el usuario.
- `evidencia/P0d/ghost-p0d.patch` y `ghost-p0d-v2.patch`.
- `evidencia/P0d/ghost-p0d-v3.patch` (RPM 0.57.2-6.ghostp0d3, ADR-0006) y [`notas-v3.md`](../../evidencia/P0d/notas-v3.md): dos correcciones que el v3 añade fuera del ADR (sesiones de región en píxeles escalados y fin de las sesiones cuando su cliente se desconecta), y por qué el parche conserva un comentario que dice «v2».
- `evidencia/P0d/ghost-p0d-v4.patch` y [`notas-v4.md`](../../evidencia/P0d/notas-v4.md): el v3 más el cursor quieto en lo compartido mientras el puntero está sobre Ghost. Compilado e instalado (RPM 0.57.2-7.ghostp0d4); falta probarlo con un receptor.
- `evidencia/P0d/ghost-p0d-v5.patch` y [`notas-v5.md`](../../evidencia/P0d/notas-v5.md): el v4 más la forma del cursor quieta. Compilado e instalado (RPM 0.57.2-8.ghostp0d5). Pasa la prueba anidada de `evidencia/P0d/prueba-cursor/`, y el usuario confirmó que funciona en su sesión.
