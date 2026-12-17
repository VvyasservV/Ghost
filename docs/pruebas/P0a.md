# P0a: `no_screen_share` en Hyprland 0.56.2 (sin actualizar)

Objetivo: medir el comportamiento de base antes de decidir la actualización a 0.57. En 0.56.2 **no se espera** omisión sin recuadro negro; esta prueba lo confirma o lo refuta y valida las piezas que Ghost usará igual (eventos IPC, compartir ventana).

Entorno: Hyprland 0.56.2 (COPR mineiro), XDPH 1.4.1, eDP-1 1920×1200.

## Parte 1: sin tocar la configuración (ejecutada 2026-12-16)

### Eventos IPC con `grim` [Ejecutado]

Escuché el socket2 de Hyprland mientras tomaba dos capturas con `grim` (monitor completo y región 300×200). Registro: `evidencia/P0a-eventos-grim.log`.

| Captura | Eventos recibidos | Duración entre inicio y fin |
| --- | --- | --- |
| `grim -o eDP-1` | `screencastv2>>1,monitor,eDP-1` … `screencastv2>>0,monitor,eDP-1` | ~72 ms |
| `grim -g "100,100 300x200"` | los mismos, **también con tipo `monitor`** | ~3 ms |

Conclusiones para el diseño:

- Una captura de pantalla dispara los mismos eventos que una transmisión. El indicador de protección de Ghost debe ignorar las sesiones que duran menos de ~1 s antes de cambiar de estado.
- Una captura de región se reporta como `monitor`. Ghost no puede distinguirlas por el evento.
- El tipo llega como texto (`monitor`), no como número.
- El evento no dice qué aplicación captura.

Por tanto, **los eventos de Hyprland por sí solos no bastan para distinguir una captura puntual de una transmisión real.** Hipótesis para resolverlo, que se comprobará en la parte 2: una transmisión por el portal crea un nodo de video de XDPH en PipeWire (visible con `pw-dump`), mientras que `grim` usa screencopy y no crea ningún nodo. Si se confirma, Ghost combinaría el evento `screencastv2` con la presencia de ese nodo. Si no, el indicador tendrá que admitir que no puede distinguirlas.

## Parte 2: reglas temporales en memoria (ejecutada 2026-12-17, autorizada)

### Qué se modifica

**Ningún archivo.** Las reglas se agregan solo en memoria con `hyprctl eval`, que existe en 0.56.2 para la configuración Lua. `~/.config/hypr/` no se toca. Las reglas desaparecen al ejecutar `hyprctl reload`, al reiniciar Hyprland o al cerrar sesión.

### Reglas

```bash
# Ventana de prueba: solo afecta a ventanas con clase "ghost-p0a"
hyprctl eval 'hl.window_rule({ name = "ghost-p0a-ventana", match = { class = "^ghost-p0a$" }, float = true, no_screen_share = true })'

# Capa de prueba: solo afecta a la capa del prototipo P1 C' (namespace "ghost-p1-qs")
hyprctl eval 'hl.layer_rule({ name = "ghost-p0a-capa", match = { namespace = "^ghost-p1-qs$" }, no_screen_share = true })'
```

Superficies de prueba:

```bash
kitty --class ghost-p0a        # ventana
qs -p prototipos/p1-ui/c-qml/quickshell/shell.qml   # capa overlay
```

### A qué afecta cada regla

| Regla | Coincide con | Qué hace | No afecta a |
| --- | --- | --- | --- |
| `ghost-p0a-ventana` | Ventanas con clase exactamente `ghost-p0a` (solo la terminal que se abre con `kitty --class ghost-p0a`) | Flotante + `no_screen_share` | Ninguna otra ventana, kitty incluida si se abre con su clase normal (`kitty`) |
| `ghost-p0a-capa` | Capas con namespace exactamente `ghost-p1-qs` (solo el prototipo P1 C') | `no_screen_share` | La barra y el dock de Serpantinum (`quickshell`, `qs-dock`) ni ninguna otra capa |

### Cómo se verifica que se aplicó

- Ventana: `hyprctl getprop class:^ghost-p0a$ no_screen_share` debe devolver verdadero. `getprop` admite esta propiedad en 0.56.2 [Código].
- Capa: no hay `getprop` para capas. Se verifica por su efecto en el caso 1 de la matriz: `grim` debe mostrar un recuadro negro sobre el panel.

### Reversión, regla por regla

Orden: **primero cerrar las superficies de prueba** (la terminal `ghost-p0a` y el proceso `qs` del prototipo), luego desactivar las reglas. Así ninguna ventana se queda con la propiedad aplicada.

```bash
hyprctl eval 'hl.window_rule({ name = "ghost-p0a-ventana", enabled = false })'
hyprctl eval 'hl.layer_rule({ name = "ghost-p0a-capa", enabled = false })'
```

Fundamento [Código, `LuaBindingsConfigRules.cpp`]: si el `name` ya existe, Hyprland toma esa misma regla y llama a `setEnabled(false)`. No crea otra regla ni toca las demás. La regla desactivada queda en memoria hasta el próximo reinicio de Hyprland, pero sin efecto.

### Por qué no usar `hyprctl reload` [Ejecutado, búsqueda en tu sistema]

`reload` vacía todas las reglas (`clearAllRules`) y vuelve a ejecutar tus archivos de configuración. Eso **borraría también estado dinámico que ya tienes**:

- Serpantinum cambia la configuración de monitores con `hyprctl eval` (`Compositor.qml`, líneas 440–465).
- `~/.local/bin/escritorio-terminal` agrega en tiempo de ejecución un `hl.workspace_rule` y opciones de `master`.

Por eso `reload` queda solo como último recurso, y te lo consultaría antes. Tu `autostart.lua` usa `hl.on("hyprland.start", …)`, que no se repite al recargar (no verificado en ejecución).

### Criterios de éxito (por caso)

El requisito solo se cumple si, **vista desde el dispositivo receptor**, se dan las cuatro condiciones:

1. Ghost no aparece en la transmisión.
2. El contenido que está detrás de Ghost sí aparece.
3. No hay recuadro negro ni hueco.
4. En la pantalla local Ghost se sigue viendo y se puede usar.

En 0.56.2 se espera que el caso de monitor completo falle la condición 3 (recuadro negro). Si así ocurre, se registra como fallo, no como cumplimiento parcial.

### Matriz

| # | Caso | Herramienta | Qué se registra |
| --- | --- | --- | --- |
| 1 | `grim` de monitor con ventana y capa marcadas | `grim` | Recuadro negro sí/no, por superficie |
| 2 | Captura con Serpantinum (tecla Print) | `serpantinum screenshot` | Igual |
| 3 | Compartir monitor en Meet (Firefox) | portal → XDPH | Vista del receptor desde otro dispositivo |
| 4 | Compartir **ventana** (otra, no la marcada) en Meet | portal → XDPH | Ghost aparece sí/no |
| 5 | Compartir pestaña en Brave | interno del navegador | Ghost aparece sí/no |
| 6 | Repetir 3–4 con Zoom y Discord (Flatpak) | según el modo de cada app | Modo Wayland/Xwayland (`hyprctl clients`) |
| 7 | Grabación con gpu-screen-recorder (KMS) | `gpu-screen-recorder -w screen` | Ghost aparece sí/no |
| 8 | Eventos `screencastv2` en 3–7 | socket2 | Tipo y duración |
| 9 | Nodos de video en PipeWire durante 1 y 3 | `pw-dump` | Si existe un nodo de XDPH en la transmisión y no en `grim` |

Los casos 3–6 necesitan una segunda cuenta o dispositivo que reciba la transmisión. La vista previa local no cuenta como evidencia.

### Evidencia

Las capturas y grabaciones van a `evidencia/local/P0a/` (no versionado). Cada celda de la matriz anota en este archivo: fecha, versión de la app, resultado y nombre del archivo de evidencia.

## Resultados de la parte 2 [Ejecutado 2026-12-17]

Hyprland 0.56.2, XDPH 1.4.1. Superficies de prueba: terminal `kitty --class ghost-p0a` (ventana) y panel Quickshell `ghost-p1-qs` (capa overlay). Receptor: iPhone en Meet con otra cuenta. Registro continuo de eventos y nodos de video: `prototipos/p0a/registrar.sh`.

Aplicación: las dos llamadas a `hyprctl eval` devolvieron `ok`, sin errores de configuración. `getprop` de la ventana devolvió `true`.

| # | Caso | Receptor | Local | Veredicto |
| --- | --- | --- | --- | --- |
| 1 | `grim -o eDP-1` | Ventana y capa: 100 % negro puro; zona de control sin marcar: 0 % | — | Recuadro negro (esperado) |
| 3 | Meet en Firefox (Wayland nativo), monitor eDP-1 | Dos recuadros negros, en el lugar de la terminal y del panel | Ghost visible y normal | **Falla** la condición 3 |
| 4 | Meet en Firefox, ventana "WhatsApp Web" con la terminal flotando encima y el panel overlay sobre su franja superior | Se ve WhatsApp completo, incluido lo que estaba debajo de Ghost; sin Ghost ni recuadros | Ghost visible encima de WhatsApp | **Cumple** las 4 condiciones |
| 9 | Nodos de PipeWire | Transmisión (3 y 4): aparece `Video/Source xdg-desktop-portal-hyprland` y un `Stream/Input/Video firefox`. `grim`: emite `screencastv2>>1` y `>>0` en 85 ms, sin ningún nodo nuevo; `grim` no enlaza libpipewire | — | Distingue captura de transmisión |

No ejecutados en esta sesión: 2 (Serpantinum), 5 (pestaña en Brave), 6 (Zoom y Discord), 7 (gpu-screen-recorder KMS).

Evidencia: `evidencia/P0a-caso1-grim.txt`, `evidencia/P0a-parte2-{pasos,eventos,pipewire}.log`; capturas del receptor y de `grim` en `evidencia/local/P0a/` (no versionadas porque muestran conversaciones privadas).

### Reversión verificada

1. Cerré la terminal de prueba (por PID) y el proceso `qs` del prototipo.
2. Desactivé cada regla por su nombre con `enabled = false`: ambas `ok`.
3. Abrí otra terminal con la clase `ghost-p0a`: `getprop … no_screen_share` devolvió `false`. La regla ya no se aplica.
4. Sin `hyprctl reload`; la configuración de monitores de Serpantinum siguió igual.

Nota: `hyprctl dispatch closewindow …` no funciona con la configuración en Lua (pide `hl.dispatch(...)`); no causó cambios.

### Conclusiones

1. **Compartir ventana: el requisito se cumple en 0.56.2** con Meet en Firefox. Falta repetirlo con Zoom, Discord y Chromium.
2. **Compartir monitor completo: el requisito no se cumple en 0.56.2.** Hyprland tapa a Ghost con un recuadro negro. Es el caso más común en reuniones, así que sigue abierto. En 0.57.2 compartir el monitor sigue dibujando el recuadro; la única vía sin plugin es compartir el workspace ([P0b](P0b.md)).
3. **Ghost puede distinguir una transmisión de una captura puntual** combinando el evento `screencastv2` con la presencia de un nodo `Video/Source` de `xdg-desktop-portal-hyprland` en PipeWire. Limitación: el nodo no dice qué app está transmitiendo, y una grabación local por el portal (por ejemplo OBS) también lo crea.

## Parte 3: compatibilidad de "compartir ventana" (preparada, sin ejecutar)

Objetivo: comprobar si el resultado del caso 4 se mantiene en otras apps. Mismo entorno (0.56.2), mismas reglas temporales, mismo registrador y la misma reversión de la parte 2. No cambia ninguna configuración permanente.

| # | App | Versión instalada | Cómo se comparte | Antes de empezar |
| --- | --- | --- | --- | --- |
| 5 | Meet en **Brave** | 158.1.100.59 (Chromium) | Compartir → *Ventana* (portal) y, aparte, *Pestaña* (captura interna del navegador, sin portal) | `hyprctl clients -j` para anotar si Brave corre en Wayland o en Xwayland |
| 6a | **Zoom** Flatpak | 7.2.5.6661 | Reunión propia → Compartir → ventana | Tiene permisos para Wayland y X11: el modo real se ve en `hyprctl clients` |
| 6b | **Discord** Flatpak | 1.0.172 (Electron) | Llamada con la segunda cuenta → Compartir pantalla → ventana | Igual |
| 6c | Repetir 3 (monitor completo) en Brave, Zoom y Discord | | | Se espera recuadro negro; se registra igualmente |

Procedimiento por app:

1. Abro las superficies de prueba (terminal `ghost-p0a` y panel `ghost-p1-qs`) y aplico las dos reglas con `hyprctl eval`, como en la parte 2.
2. Pongo la terminal flotando **encima** de la ventana que se va a compartir, en el workspace que tengas a la vista.
3. Tú compartes desde la app y el receptor (iPhone) toma una captura.
4. Anoto: modo Wayland/Xwayland, evento `screencastv2` (tipo y nombre), nodo de PipeWire y lo que se ve en el receptor.
5. Al terminar, la reversión regla por regla de la parte 2.

Casos que conviene interpretar con cuidado:

- **Xwayland.** Si una app corre en Xwayland y comparte sin el portal (captura X11), solo ve ventanas X11. Ghost no aparecería, pero tampoco las ventanas Wayland. Ese resultado no prueba la regla; se registra como "no aplica".
- **Pestaña de Brave.** La captura de pestaña la hace el navegador desde su propio renderizado, sin pasar por Hyprland. Ghost no puede aparecer por construcción. Sirve como control, no como prueba de la regla.
- Necesita: tu participación, el iPhone y la segunda cuenta en Zoom y Discord.
