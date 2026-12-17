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

## Parte 2: requiere autorización (pendiente)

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

## Resultados de la parte 2

Pendiente.
