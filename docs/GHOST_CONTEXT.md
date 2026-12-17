# GHOST: paquete completo de contexto para continuar en Claude Code

Fecha de consolidación: 2026-12-17 (hora de México: 2026-12-16, 21:30).
Autor de la investigación: Claude (hilo "Definir arquitectura de Ghost" del proyecto "Ghost").
Repositorio: https://github.com/VvyasservV/Ghost
Estado: **fase de investigación y arquitectura. No se ha escrito código. No se ha modificado la configuración del equipo.** La arquitectura NO está aprobada todavía.

Contenido:

0. Instrucciones para Claude Code (cómo continuar)
1. Instrucciones originales del usuario (literal)
2. Requisito revisado de exclusión de captura (literal)
3. Entorno real del equipo (diagnóstico de solo lectura)
4. Hallazgos nuevos: omitir a Ghost de la captura SIN recuadro negro
5. Documento de arquitectura v0.1 (con correcciones por el punto 4)
6. Fuentes consultadas
7. Anexo: especificación del usuario "Ghost_Claude_v3.md" (v4.0, literal)

---

## 0. Instrucciones para Claude Code

- Lee este archivo completo antes de actuar. Las secciones 1, 2 y 7 son palabras del usuario y mandan sobre todo lo demás.
- **No programes ni modifiques la configuración de Hyprland hasta que el usuario apruebe explícitamente la arquitectura.** Ese fue su pedido literal en dos ocasiones.
- Separa siempre: capacidad documentada / inferencia del código fuente / hipótesis por probar / imposible. No declares nada "probado" si no se ejecutó la prueba en su laptop.
- Límites éticos de la especificación: no ocultar procesos, no evadir proctoring ni supervisión, no simular autoría humana en el perfil Technical. La exclusión de captura solo afecta lo que se transmite a otros participantes.
- Primer paso sugerido cuando el usuario lo autorice: el experimento P0 (sección 4.6), que valida la promesa central de discreción.
- Idioma de trabajo con el usuario: español.
- Repositorio del proyecto: https://github.com/VvyasservV/Ghost (sugerencia: guardar este archivo como `docs/GHOST_CONTEXT.md` y crear las ADR en `docs/adr/`).

---

## 1. Instrucciones originales del usuario (2026-12-17 03:11 UTC, literal)

> Desarrollar Ghost, una aplicación de escritorio multiplataforma que funcione como copiloto inteligente para reuniones, presentaciones y tareas técnicas.
>
> Primera prioridad: conseguir una versión funcional en mi ASUS Zenbook 14 con Fedora Linux y Hyprland. Posteriormente ampliaremos la compatibilidad a Windows y macOS.
>
> Ghost debe integrar:
>
> * Interfaz flotante translúcida, compacta, siempre visible y que no bloquee la interacción con otras aplicaciones.
> * Captura de audio del sistema y micrófono.
> * Capturas de pantalla manuales y contextuales.
> * Integración con Gemini para generar respuestas de texto en streaming.
> * Modos de asistencia reactivo y proactivo.
> * Ghost Quick Response para preguntas espontáneas.
> * Technical Assistant para programación.
> * Post-its, teleprompter e historial de contexto.
>
> Plataformas iniciales: Zoom, Google Meet, Microsoft Teams y Discord.
>
> Un requisito importante es investigar cómo mantener Ghost visible localmente y excluirlo de las transmisiones de pantalla compatibles, incluyendo compartir escritorio completo, ventanas y pestañas. No asumir que esto es universalmente posible: validar las capacidades reales de Fedora, Wayland y Hyprland.
>
> Quiero desarrollar el proyecto paso a paso. Primero investigar y definir la arquitectura, comparar tecnologías y documentar decisiones. No comenzar a programar hasta aprobar la arquitectura.
>
> Busco análisis técnico riguroso, investigación basada en documentación oficial, identificación de limitaciones reales y críticas honestas. No inventar capacidades ni dar por implementadas funciones que todavía no se hayan probado.

Otros mensajes del usuario en el hilo: subió `Ghost_Claude_v3.md` (anexo, sección 7); dio permiso para diagnósticos en su laptop ("tienes permiso de todo"); aclaró Serpantinum (sección 3).

---

## 2. Requisito revisado de exclusión de captura (2026-12-17 03:27 UTC, literal)

> Hay un requisito de Ghost que debemos revisar antes de aprobar la arquitectura.
> No quiero que Ghost desaparezca de la transmisión dejando un recuadro negro. Tampoco quiero que los demás vean la ventana flotante.
> El comportamiento que busco es:
>
> * Ghost permanece visible para mí.
> * Puedo utilizarlo normalmente mientras comparto pantalla.
> * Si comparto el escritorio completo, la transmisión muestra el contenido que hay detrás de Ghost, como si la ventana flotante no estuviera ahí.
> * No debe aparecer Ghost ni un rectángulo negro en el área que estoy compartiendo.
> * Si comparto una ventana o pestaña, Ghost tampoco debe incorporarse accidentalmente al contenido transmitido.
>
> En tu propuesta mencionas `no_screen_share` de Hyprland 0.56.2, pero señalas que produce un recuadro negro. Eso no satisface el requisito.
> Antes de implementar nada, investiga si existe alguna solución técnicamente viable en Fedora + Wayland + Hyprland que permita mantener la ventana visible localmente y conservar el contenido subyacente en las capturas compatibles.
> Analiza específicamente las posibilidades y limitaciones de Hyprland, PipeWire, xdg-desktop-portal y los mecanismos de captura utilizados por Zoom, Google Meet, Microsoft Teams y Discord.
> Distingue entre:
>
> 1. Exclusión de una ventana.
> 2. Captura del escritorio sin una ventana superpuesta, conservando el contenido inferior.
> 3. Compartir una ventana o pestaña individual.
>
> No des por hecho que una API puede hacerlo. Consulta documentación oficial, identifica qué aplicaciones utilizan cada mecanismo y explica qué se puede demostrar experimentalmente.
> Quiero una conclusión honesta: si no existe una solución universal, especifica qué combinaciones sí podrían funcionar y cuáles no. No quiero que se presente un recuadro negro como si cumpliera nuestro objetivo.
> Todavía no programes ni modifiques mi configuración. Primero presenta los hallazgos y las alternativas.

Después pidió: "dame un .md de absolutamente todo incluyendo las instrucciones y los md que te di, mejor haré el proyecto en Claude Code". Este archivo es esa entrega.

---

## 3. Entorno real del equipo (diagnóstico de solo lectura, 2026-12-17)

| Elemento | Valor |
| --- | --- |
| Equipo | ASUS Zenbook 14 |
| SO | Fedora 45, kernel 7.3.4-300.fc45 |
| Sesión | Wayland, Hyprland, `WAYLAND_DISPLAY=wayland-1` |
| Hyprland | 0.56.2 (commit efb50993, build 2026-08-05), paquete `hyprland-0.56.2-4`. **Config en Lua**: `~/.config/hypr/hyprland.lua` + `config/{autostart,env,keybinds,monitors,variables,settings}.lua`, con `hl.window_rule` / `hl.layer_rule` |
| Monitor | eDP-1 1920×1200 @ 60 Hz, escala 1, sin VRR (un solo monitor) |
| CPU / GPU / RAM | AMD Ryzen AI 5 340, Radeon 840M (Krackan), 14 GiB RAM + 8 GiB swap |
| Audio | PipeWire 1.6.11 (pulse, alsa, jack), WirePlumber 0.5.19. Salida: `alsa_output.pci-0000_63_00.6.analog-stereo`; entrada: `alsa_input.pci-0000_63_00.6.analog-stereo`; 48 kHz estéreo float32 |
| Portales | xdg-desktop-portal 1.22.1, -hyprland (XDPH) 1.4.1, -gnome 51, -gtk 1.15.3. `~/.config/xdg-desktop-portal/portals.conf`: `default=hyprland;gtk`, `ScreenCast=hyprland`, `Screenshot=hyprland`, `FileChooser=ski` (no existe un portal "ski": probable errata; no se tocó). Sin `xdph.conf` |
| Toolkits presentes | Qt 6.11.2 + qt6-qtwayland, webkit2gtk4.1 2.54.2, webkitgtk6.0 2.54.2. **No instalados**: gtk-layer-shell, gtk4-layer-shell, layer-shell-qt, electron |
| Herramientas | grim 1.5.0, slurp 1.5.0, hyprpicker |
| Apps de reunión | Firefox nativo (no hay Chrome/Chromium). Flatpak: Zoom `us.zoom.Zoom` 7.2.5.6661, Discord `com.discordapp.Discord` 1.0.172 (sockets wayland;x11). Meet y Teams vía web |
| Reglas de captura actuales | Ninguna `no_screen_share`. Única layer_rule: blur para `quickshell|qs-dock` |
| Serpantinum | Rice de Hyprland de terceros (github.com/ilyamiro, repos `serpantinum` y `serpantinum-audio`). Barra/dock en Quickshell (`~/.local/share/serpantinum/src`; su "Update" sobrescribe esa carpeta: no tocar). `serpantinum-audio` v0.4.0 = ecualizador + visualizador; crea `serpantinum_sink` (inactivo, las apps suenan directo al sink de hardware). El visualizador captura el `.monitor` del sink por defecto con `stream.capture.sink`, el mismo método que usará Ghost. **Ghost no debe depender de nodos de Serpantinum** |

---
## 4. Hallazgos nuevos: omitir a Ghost de la captura sin recuadro negro

### 4.1 Conclusión corta

- **No existe una solución universal.** No hay protocolo estándar de Wayland para "ventana privada" (petición abierta: wayland-protocols #95). Todo depende del compositor.
- **En Hyprland sí hay una vía técnicamente viable para el comportamiento que pides**, pero NO con Hyprland 0.56.2 tal como está:
  - **Compartir un *workspace*** (función nueva de Hyprland 0.57 + XDPH): según el código fuente, Hyprland vuelve a dibujar el workspace para la captura y **omite por completo** las ventanas y capas marcadas con `no_screen_share`, mostrando lo que hay detrás. Sin plugin. Requiere actualizar a 0.57.x.
  - **Compartir el monitor completo**: Hyprland stock copia la imagen del monitor y pinta **negro** encima (no cumple). Para cumplir hace falta un **plugin** que redibuje el fotograma de captura sin Ghost: `ostrobar-capture` (capas) o `noshare-cover` en modo `"transparent"` (ventanas y capas, requiere 0.57+), o el parche `hyprland-visibility-patch`. Todos son de terceros, no oficiales, y se recompilan en cada actualización de Hyprland.
  - **Compartir una ventana concreta**: Hyprland dibuja solo esa ventana; Ghost no entra por diseño (verificado en el código; falta prueba experimental).
  - **Compartir una pestaña**: la captura la hace el navegador con su propio contenido; Ghost no puede entrar. Pero Firefox (tu navegador) probablemente no ofrece compartir pestañas; Chromium sí. Por verificar.
- **Lo que nunca se puede garantizar**: capturas que leen la pantalla directamente por KMS/DRM (p. ej. `gpu-screen-recorder -w <monitor>`), apps en Xwayland con su propio método, cámaras o teléfonos apuntando a la pantalla, y otros compositores (GNOME, KDE) u otros sistemas.

### 4.2 Cómo captura cada app en tu equipo

| App | Vía de captura en Wayland | Consecuencia |
| --- | --- | --- |
| Google Meet (Firefox) | `getDisplayMedia` → portal ScreenCast → XDPH → Hyprland → PipeWire | Pasa por Hyprland: aplican las reglas y plugins |
| Microsoft Teams (web en Firefox; el cliente nativo de Linux se retiró en 2022, la PWA exige Edge/Chrome) | Igual que Meet | Igual que Meet |
| Zoom 7.2.5 (Flatpak) | Opción "Screen capture mode on Wayland": PipeWire/portal o modos propios; usuarios de Hyprland reportaron fallos en 6.x | Si usa portal: igual que Meet. Si corre en Xwayland: solo ve ventanas X11 (ni Ghost ni otras apps Wayland). Hay que comprobar qué modo usa |
| Discord 1.0.172 (Flatpak) | Desde enero de 2025 comparte por PipeWire/portal en Wayland (el Flatpak llegó después) | Si usa portal: igual que Meet. La wiki de Hyprland advierte que en Xwayland "cannot share an entire screen or a Wayland window" |

Todas las rutas compatibles terminan en el mismo código de Hyprland (`src/screenshare/ScreenshareFrame.cpp`), que distingue cuatro tipos de sesión: `SHARE_MONITOR`, `SHARE_REGION`, `SHARE_WINDOW` y `SHARE_WORKSPACE`. PipeWire solo transporta los fotogramas; no decide qué se ve. xdg-desktop-portal solo negocia permiso y fuente; tampoco decide qué se omite.

### 4.3 Lo que hace Hyprland por tipo de captura (código fuente, rama principal, commit 67d56b3 del 2026-12-16)

| Tipo de sesión | Qué hace el código | Resultado para Ghost marcado con `no_screen_share` | ¿Cumple tu requisito? |
| --- | --- | --- | --- |
| `SHARE_MONITOR` (pantalla completa) | `renderMonitor` copia la textura espejo del monitor y luego dibuja `CRectPassElement` con `Colors::BLACK` sobre cada capa y ventana marcada | Recuadro negro | **No**, salvo con plugin |
| `SHARE_REGION` (región) | Mismo camino que monitor | Recuadro negro | **No** (ni con `ostrobar-capture`, que deja las regiones como Hyprland) |
| `SHARE_WINDOW` (una ventana) | `renderWindow` dibuja solo esa ventana en un búfer propio | Ghost no aparece (es otra superficie) | **Sí, por diseño** (por probar) |
| `SHARE_WORKSPACE` (un workspace, nuevo en 0.57) | `renderWorkspace` redibuja el workspace con `m_renderingCapture = true`; `renderWindow` y `renderLayer` hacen `return` si `shouldRenderContent(noScreenShare)` es falso | Ghost **omitido**; se ve lo que hay detrás | **Sí, sin plugin** (por probar; requiere 0.57+) |

Además, Hyprland publica en su socket IPC los eventos `screencast` y `screencastv2` (`estado,tipo,nombre`) al iniciar y terminar cada sesión. Ghost puede saber si se está compartiendo y **de qué tipo**, y mostrar un indicador honesto ("compartiendo workspace: Ghost omitido" / "compartiendo monitor: Ghost visible como recuadro negro, ocultando…"). Verificado en el código: v0.56.2 ya emite `screencast` y `screencastv2`; `SHARE_WORKSPACE` y el redibujado que omite contenido marcado aparecen en v0.57.0 (no existen en v0.56.2).

### 4.4 Opciones para cumplir el requisito

| # | Opción | Pantalla completa | Ventana | Pestaña | Riesgos |
| --- | --- | --- | --- | --- | --- |
| A | Actualizar a Hyprland 0.57.x y **compartir workspace** en lugar de monitor | Cumple si eliges "workspace" en el selector de XDPH | Cumple | Depende del navegador | Hábito: si eliges "monitor" por error, vuelve el negro. Requiere actualizar Hyprland y XDPH. Ghost debe vivir en ese workspace/monitor como capa overlay (comprobar que una capa marcada no se dibuje en ese modo) |
| B | Plugin **`ostrobar-capture`** (MIT, 155 líneas C++, 2026-12-01): redibuja el fotograma de monitor sin las capas marcadas | Cumple para capas (Ghost como layer-shell). Las ventanas marcadas siguen en negro | Cumple | Depende del navegador | Usa la API nueva (`CRenderContext`, era 0.57); compilar contra los headers exactos de tu Hyprland y recompilar tras cada actualización; hookea una función interna (`CScreenshareFrame::renderMonitor`) y usa `#define private public`: frágil ante cambios internos. Costo: un fotograma extra por fotograma capturado, solo mientras hay captura |
| C | Plugin **`noshare-cover`** con `no_screen_share_cover = "transparent"` (GPL-3.0, Rust + C++, hyprpm) | Cumple para ventanas y capas | Cumple | Depende del navegador | El modo transparente exige Hyprland 0.57+ (en 0.56.2 hyprpm compila una versión fijada sin ese modo). Más grande y complejo; ~30 MB de búferes durante la captura. Permite listas `hide_from` / `show_to` por cliente (p. ej. ocultar solo al portal) |
| D | Parche **`hyprland-visibility-patch`** sobre el código de Hyprland | Cumple para ventanas (capas marcadas siguen en negro) | Cumple | Depende del navegador | Hay que compilar Hyprland tú mismo; abandona el paquete de Fedora. Repo de un solo commit (2026-10-27). No recomendado |
| E | PR oficial #16638 (omitir en vez de negro) | — | — | — | Cerrado sin fusionar el 2026-10-23. No disponible |
| F | Sin cambios en Hyprland: auto-ocultar Ghost al detectar `screencast` de tipo monitor | Ghost desaparece para ti también mientras compartes | — | — | No cumple "sigo usándolo mientras comparto". Útil solo como respaldo |
| G | Ghost en un segundo dispositivo (teléfono/tableta) | Cumple siempre | Cumple | Cumple | Cambia el producto; único método que funciona con cualquier app, compositor o sistema |

### 4.5 Recomendación

1. **Camino principal: A + C (o A + B)**. Actualizar a Hyprland 0.57.x; Ghost como capas layer-shell marcadas con `no_screen_share`; recomendar compartir workspace o ventana; y para quien comparta el monitor completo, plugin con omisión real (preferir `noshare-cover` en modo transparente si funciona en 0.57 en Fedora; `ostrobar-capture` como alternativa mínima y auditable).
2. Ghost escucha `screencastv2` y muestra el estado real de protección según el tipo de sesión y la presencia del plugin; si detecta una captura en la que no puede garantizar la omisión (p. ej. región, o monitor sin plugin), **lo dice** y ofrece ocultarse, en vez de fingir protección.
3. El recuadro negro **no se presenta nunca como cumplimiento** del requisito.

Críticas honestas a este camino:
- Dependes de código de terceros que se engancha a funciones internas de Hyprland. Cada actualización puede romperlo; la mitigación es fijar versiones y tener la prueba P0 automatizable.
- Fedora 45 trae Hyprland 0.56.2; 0.57 implica esperar al paquete, usar COPR o compilar. Además 0.57 eliminó la configuración `.conf` (ya usas Lua, así que no te afecta).
- Nada de esto existe en Windows/macOS: allí `WDA_EXCLUDEFROMCAPTURE` y `sharingType = .none` hacen su propio trabajo (en Windows, la ventana excluida no deja negro en las capturas compatibles; comprobar en su fase).
- Cualquier herramienta que lea la pantalla por KMS, o una cámara, verá a Ghost.

### 4.6 Experimento P0 (para demostrar, no suponer)

Sin escribir código de Ghost; requiere tu autorización porque toca la configuración de Hyprland.

1. Ventana de prueba (terminal con clase única) y una capa de prueba (por ejemplo, una capa de Quickshell con namespace propio), ambas con `no_screen_share = true`.
2. Matriz: {Meet en Firefox, Teams web en Firefox, Zoom Flatpak, Discord Flatpak} × {monitor, workspace (0.57), ventana, pestaña si existe, región} × {sin plugin, con `ostrobar-capture`, con `noshare-cover` transparente}.
3. Por celda registrar: versión de app, modo Wayland/Xwayland (`hyprctl clients` → `xwayland`), tipo de sesión (evento `screencastv2`), si Ghost aparece, si hay negro, si se ve el fondo correcto, si Ghost sigue visible e interactivo localmente, FPS/CPU.
4. Grabar la vista del receptor desde otro dispositivo o cuenta, no confiar en la vista previa local.
5. No extrapolar resultados de una app a otra.

---
## 5. Documento de arquitectura v0.1 (con correcciones)

Documento original en Claude Docs: https://claude.ai/artifact/BbNQgeSemZCLbkL1fzfpxM. Esta copia incluye las correcciones derivadas de la sección 4; donde difieren, manda esta copia.

### 5.1 Resumen y decisiones a aprobar

| # | Decisión propuesta | Confianza | Se valida con |
| --- | --- | --- | --- |
| 1 | Núcleo en Rust + interfaz Tauri v2 (React/TypeScript). Plan B: Qt/QML. Electron descartado para Linux | Media | P1 |
| 2 | Paneles como superficies layer-shell en la capa overlay, sin foco y con click-through conmutable | Media-alta | P1 |
| 3 | **(Corregida)** Exclusión de captura: capas marcadas con `no_screen_share` + Hyprland 0.57.x (compartir workspace omite a Ghost) + plugin de omisión real para compartir monitor (`noshare-cover` transparente u `ostrobar-capture`). El recuadro negro de Hyprland stock **no cumple** | Media (código leído, no probado) | P0 |
| 4 | Atajos como `bind` de Hyprland que llaman a `ghostctl`; `Super+Alt+H` / `Super+Alt+J` en vez de `Ctrl+Shift+H/J` (Firefox los usa para historial y consola) | Alta | Revisar `keybinds.lua` |
| 5 | Audio: dos flujos PipeWire (monitor del sink por defecto = "ellos", micrófono = "yo") | Alta | P2 |
| 6 | Gemini híbrido: `gemini-3.5-transcribe-live` para transcribir (salida texto) + Flash / Flash-Lite en streaming para responder. Live API conversacional descartada: solo devuelve audio | Media | P4 |
| 7 | Clave de Gemini de nivel de pago para audio de reuniones (el nivel gratuito usa el contenido para mejorar productos) | Alta | Política de datos |
| 8 | Coordinador de solicitudes único para Main y Quick Response desde la fase 2 | Alta | Fase 2 |
| 9 | **(Nueva)** Ghost escucha los eventos IPC `screencastv2` de Hyprland para conocer tipo de captura y mostrar estado de protección honesto | Media | P0 |

### 5.2 Overlay flotante, foco y atajos en Hyprland

Las ventanas de Ghost serán superficies layer-shell en la capa `overlay` con namespace propio (`ghost-main`, `ghost-quick`, `ghost-notes`, `ghost-prompter`). Es el mismo mecanismo que ya usa la barra de Quickshell en este equipo. Plan B: ventanas normales con reglas de Hyprland.

| Propiedad (independientes entre sí) | Plan A: layer-shell | Plan B: ventana + reglas | Estado |
| --- | --- | --- | --- |
| Siempre encima | Capa `overlay` | `float` + `pin` (pin se ignora sin float) | Documentado; probar con apps en pantalla completa |
| Sin robar foco | `keyboard_interactivity = none`; `on_demand` solo al escribir en post-its/teleprompter | `no_initial_focus` + `no_focus` | Documentado; probar cambio en caliente |
| Click-through | Región de entrada vacía; reactivar con modificador o atajo | Sin regla equivalente | Riesgo: discusión Hyprland #14136 (capas *exclusivas* con región vacía siguen tomando el puntero). Ghost no usará zona exclusiva; probar |
| Translucidez | Fondo transparente + `blur`/`ignore_alpha` por regla de capa | `opacity` | Documentado |
| Exclusión de captura | Ver sección 4 | Ver sección 4 | P0 |
| Posición / multimonitor | Ancla + márgenes por salida | `move`, `size`; las reglas emparejan con `initialClass`/`initialTitle` | Un solo monitor hoy; probar con externo |

Atajos: vía principal `bind` de Hyprland → `ghostctl hide|show` por socket local (funciona sin foco, independiente del toolkit). Vía portátil: portal GlobalShortcuts (XDPH lo implementa). Ocultar = desmapear superficies sin animación (`no_anim`), guardando estado; ocultar no pausa captura ("Pausar privacidad" es otra acción).

### 5.3 Captura de audio y de pantalla

| Tema | Decisión | Riesgo / pendiente |
| --- | --- | --- |
| Audio del sistema | Flujo de captura sobre el monitor del sink por defecto (`stream.capture.sink = true`), siguiendo el sink por defecto | Independiente de Serpantinum (su visualizador ya usa este método y funciona) |
| Micrófono | Opcional, desactivado por defecto, selector de fuente, indicador y pausa inmediata | — |
| Formato | float32 48 kHz estéreo → PCM s16 16 kHz mono para Gemini | Medir CPU en P2 |
| Eco | Sin auriculares el micrófono recoge la reunión: recomendar auriculares; evaluar módulo echo-cancel de PipeWire; deduplicar por similitud | Por probar |
| VAD | Detección de voz local antes de enviar | Menos costo y datos |
| Cambios de dispositivo / suspensión | Seguir cambios de default en WirePlumber y reconectar | Probar Bluetooth y suspensión |
| Permisos | App nativa abre flujos sin diálogo; Ghost muestra siempre qué captura | Si se distribuye como Flatpak necesita acceso a PipeWire |

Capturas de pantalla: portal Screenshot (estándar; ver si XDPH muestra diálogo), portal ScreenCast con token de restauración (permiso una vez; capturas contextuales repetidas), `grim` + `slurp` (simple, sin diálogo; geometría con `hyprctl activewindow`). Con Ghost marcado y captura por workspace o plugin, las capturas de Ghost no lo incluyen a él mismo. Imágenes redimensionadas/comprimidas, no guardadas por defecto.

### 5.4 Comparativa de frameworks (Fedora + Hyprland)

| Criterio | Tauri v2 + Rust | Electron | Python + PySide6 |
| --- | --- | --- | --- |
| Motor UI en Linux | WebKitGTK sobre GTK3 | Chromium | Qt nativo Wayland |
| Layer-shell | Posible vía `gtk-layer-shell` (GTK3) desde Rust; `tauri-plugin-widgets` lo usa opcionalmente. Hipótesis: WebKitGTK dentro de layer-shell funciona bien | No | Posible con `layer-shell-qt` (KDE); bindings Python propios (riesgo) |
| Siempre encima | layer-shell o reglas | Doc oficial: `setAlwaysOnTop` "Not supported on Wayland (Linux)" | layer-shell o reglas |
| Click-through | Región de entrada vacía; probar | `setIgnoreMouseEvents` funciona en X11 y Wayland según doc | `setMask`/región; probar |
| Exclusión de captura en Linux | Ninguna API propia (depende de Hyprland) | `setContentProtection` solo macOS/Windows | Ninguna |
| Windows/macOS futuro | `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)` y `NSWindow.sharingType = .none` desde Rust | Integrado | ctypes / PyObjC |
| Audio + Gemini | Crates `pipewire`, HTTP/WebSocket en el mismo núcleo | Módulo nativo o proceso aparte | GIL complica tiempo real |
| Consumo | Bajo | Alto | Medio |
| Riesgo principal | WebKitGTK en Wayland; plugins inmaduros | Sin layer-shell ni always-on-top en Wayland | Distribución y bindings |

Crítica: Linux es la plataforma más débil de Tauri; si P1 falla, plan B Qt/QML (C++ o Rust con cxx-qt). Nota: Quickshell (QML, ya instalado por Serpantinum) demuestra que Qt + layer-shell funciona en este equipo, pero no es multiplataforma.

### 5.5 Integración con Gemini (documentación consultada 2026-12-17; precios a reconfirmar)

| Pieza | Modelo | Hecho documentado | Consecuencia |
| --- | --- | --- | --- |
| Live API conversacional | `gemini-3.8-live` (recomendado), `gemini-3.1-flash-live-preview` (legacy) | "The native audio models only support AUDIO response modality"; texto solo vía `output_audio_transcription`; sesiones audio 15 min, audio+video 2 min; contexto 128k | Descartado como motor principal. Foro (2026-12-11): `responseModalities: ["TEXT"]` rechazado con código 1007 |
| Transcripción en vivo | `gemini-3.5-transcribe-live` | Salida solo texto; `interim_input_transcription` y `input_transcription`; PCM 16 bits 16 kHz mono en bloques ~100 ms; español `es-419`/`es-US`; sin diarización en vivo; sesiones hasta 10 min; vocabulario hasta 1.000 términos | Dos sesiones (sistema = ellos, micro = yo); rotar sesiones con solapamiento antes de 10 min |
| Generación | `gemini-3.5-flash-lite`, `gemini-3.8-flash` | Estables; streaming de texto; entrada multimodal | Flash-Lite clasifica eventos; Flash responde |

Precios de referencia vistos: `gemini-3.1-flash-live-preview` USD 3,00/1M audio entrada, USD 12,00/1M audio salida; `gemini-3.1-flash-lite` USD 0,25/1M entrada texto/imagen, USD 1,50/1M salida. La página no listaba aún 3.8-live ni 3.5-transcribe-live. Nivel gratuito: contenido "used to improve our products"; nivel de pago: no.

Flujo: (1) dos sesiones de transcripción → transcripción con marcas y hablante; (2) reactivo: atajo → prompt con ventana reciente + resumen + fragmentos de documentos + captura opcional → Flash streaming; (3) proactivo: turno final de "ellos" → filtro local → Flash-Lite JSON (tipo, dirigido al usuario, confianza, continuación vs independiente) → si supera umbral, Flash; (4) coordinador: prioridad manual > automática, cancelación de streams obsoletos, destino Main o Quick Response. Alternativa local a medir en P4: whisper.cpp / faster-whisper.

### 5.6 Arquitectura propuesta

Un proceso núcleo en Rust concentra captura, contexto, decisiones y conexión con Gemini; los paneles solo muestran y envían órdenes. Ocultar la interfaz nunca corta la sesión; Windows/macOS solo requieren adaptadores.

```mermaid
flowchart TB
  subgraph UI["Interfaz: Tauri + React (una superficie layer-shell por panel)"]
    MAIN[Ghost Main / Notch]
    QR[Quick Response]
    NOTES[Post-its]
    TP[Teleprompter]
    SET[Ajustes / Historial]
  end
  subgraph CORE["Núcleo Rust (un proceso)"]
    COORD[Coordinador de solicitudes<br/>prioridad manual > auto, cancelación]
    SESS[Sesión y contexto<br/>transcripción, resumen]
    EVT[Detección de eventos<br/>filtro local + Flash-Lite]
    HIST[Historial<br/>SQLite + llavero]
    VIS[Visibilidad + atajos<br/>ghostctl]
    PRIV[Controlador de privacidad]
    AUD[Procesamiento de audio<br/>16 kHz, VAD, eco]
    DOCS[Contexto documental]
    PROT[Estado de protección<br/>eventos screencastv2]
  end
  subgraph ADP["Adaptadores de plataforma (Hyprland primero)"]
    PW[PipeWire: monitor del sink + micrófono]
    SCR[Pantalla: portal / grim]
    WIN[Ventanas: layer-shell + reglas Hyprland]
    HYPR[IPC Hyprland: socket2]
  end
  GEM[(Gemini API<br/>transcribe-live WS + Flash HTTP stream)]
  UI <-->|IPC: órdenes y texto en streaming| COORD
  VIS --> WIN
  HYPR --> PROT --> VIS
  PW --> AUD --> SESS
  AUD -->|audio 16 kHz| GEM
  GEM -->|transcripción| SESS
  SESS --> EVT --> COORD
  DOCS --> SESS
  SCR --> COORD
  COORD -->|prompts| GEM
  GEM -->|texto streaming| COORD
  COORD --> MAIN
  COORD --> QR
  PRIV -.corta.-> PW
  PRIV -.corta.-> SCR
  PRIV -.corta.-> COORD
  SESS --> HIST
```

Flujo proactivo: audio PipeWire → 16 kHz + VAD → turno final "ellos" → filtro + Flash-Lite → coordinador (continuación → Main; independiente → Quick Response; baja confianza → nada) → prompt mínimo → Flash streaming → panel sin reemplazar lo que se lee. Privacidad puede cortar captura, envío y generaciones en cualquier momento.

Decisiones abiertas: UI y núcleo en el mismo proceso o separados (me inclino por separados con socket local para que un fallo de WebKitGTK no corte el audio); transcripción nube vs local (P4).

### 5.7 Plataformas, otros sistemas, riesgos, privacidad

- Ghost no se integra con ninguna plataforma: escucha audio del sistema y mira la pantalla.
- Windows: `WDA_EXCLUDEFROMCAPTURE`, WASAPI loopback. macOS: `sharingType = .none`, ScreenCaptureKit (verificar si SCK respeta `sharingType` en la versión actual).

| Riesgo | Impacto | Mitigación |
| --- | --- | --- |
| La omisión real depende de Hyprland 0.57 y/o plugins de terceros | Alto | P0; fijar versiones; indicador honesto; fallback de auto-ocultar |
| WebKitGTK falla en layer-shell/transparencia | Alto | P1; plan B Qt/QML |
| Falsos positivos del modo proactivo | Medio | Umbral conservador, límite de frecuencia, prioridad manual, P5 |
| Latencia total excesiva | Alto | Medir en P4; objetivo hipotético: primera palabra < 2 s tras la pregunta |
| Costo por hora | Medio | VAD, Flash-Lite, medir tokens en P4 |
| Cambios de Hyprland (sintaxis 0.53, Lua, API interna de plugins) | Medio | Adaptador aislado; versión mínima fijada |

Privacidad: consentimiento de grabación según país/organización (aviso al iniciar; responsabilidad legal del usuario). Sale del equipo: audio/transcripción y capturas autorizadas hacia Gemini. Se queda local: configuración, notas, guiones, historial opcional. Clave en Secret Service (gnome-keyring/oo7 presentes). Sin audio ni capturas en disco por defecto.

### 5.8 Prototipos y fases

| # | Pregunta | Cómo | Éxito |
| --- | --- | --- | --- |
| P0 | ¿Se puede omitir a Ghost sin negro con tus apps reales? | Sección 4.6 | Matriz completa con evidencia grabada |
| P1 | ¿Qué toolkit da overlay fiable? | Panel mínimo en Tauri + gtk-layer-shell y en Qt/QML + layer-shell-qt | Sin robo de foco, click-through, blur, RAM/CPU medidos |
| P2 | ¿Audio limpio de sistema y micro? | Dos flujos PipeWire a WAV 16 kHz; altavoz vs auriculares | Ambos flujos correctos; eco cuantificado; reconexión |
| P3 | ¿Captura de pantalla con menos fricción? | Portal Screenshot, ScreenCast con token, grim | Diálogos y latencia conocidos |
| P4 | ¿Latencia, calidad y costo de Gemini en español? | 2 sesiones transcribe-live + Flash streaming; comparar whisper local | Latencia punta a punta, costo/hora, calidad |
| P5 | ¿El proactivo acierta? | Flash-Lite sobre transcripciones grabadas con consentimiento | Precisión y falsos positivos medidos |

| Fase | Objetivo | Aceptación |
| --- | --- | --- |
| 1 | Base: Notch, post-its, teleprompter, ocultar/mostrar, persistencia, protección de captura | Ocultar < 100 ms sin diálogos; sin robo de foco; estado restaurado |
| 2 | Captura + IA reactiva | Respuesta manual con contexto reciente y captura opcional; pausar privacidad detiene todo envío |
| 3 | Proactivo | Cambio de modo sin reconectar; sin sugerencias repetidas/obsoletas en 30 min |
| 4 | Quick Response + contexto documental + matriz en 4 plataformas | Dos generaciones simultáneas sin pisarse; la manual gana |
| 5 | Perfil Technical + investigación con usuarios | Muestra y método documentados; sin cifras inventadas |
| 6 | Windows/macOS; luego Ghost Interview (solo donde se permita asistencia) | Cada función verificada por sistema |

Pendientes con el usuario: aprobar o cambiar decisiones 1–9; autorizar P0 (toca su config de Hyprland); decidir si actualiza a Hyprland 0.57.x; revisar atajos.

---

## 6. Fuentes consultadas

Hyprland y Wayland:
- Wiki de Hyprland (reglas de capa/ventana, screen sharing, XDPH): https://wiki.hypr.land/Configuring/Core/Rules/Layer-Rules/ , https://wiki.hypr.land/useful-utilities/screen-sharing/ , https://wiki.hypr.land/Hypr-Ecosystem/xdg-desktop-portal-hyprland/ , https://wiki.hypr.land/configuring/core/binds/globals/ (leídas desde el equipo del usuario el 2026-12-16; algunas URLs cambiaron a /configuring/core/rules/window-rules/ y /hypr-ecosystem/user/xdg-desktop-portal-hyprland/)
- Código fuente de Hyprland, rama principal, commit 67d56b3587535fb5b83f1c72a9c5652b314954bf (2026-12-16): `src/screenshare/ScreenshareFrame.cpp` (renderMonitor, renderWindow, renderWorkspace), `src/screenshare/ScreenshareSession.cpp` (eventos screencast/screencastv2), `src/render/Context.cpp` (shouldRenderContent), `src/render/Renderer.cpp` (renderWindow/renderLayer). https://github.com/hyprwm/Hyprland
- Hyprland 0.57 (workspace sharing, fin de .conf), 2026-10-28: https://linuxiac.com/hyprland-0.57-released-with-new-blur-effects-workspace-sharing/ , https://hypr.land/news/update57/
- PR #16638 (omitir en vez de negro), cerrado sin fusionar 2026-10-23: https://github.com/hyprwm/Hyprland/pull/16638
- Discusión #14136 (capas exclusivas y puntero): https://github.com/hyprwm/Hyprland/discussions/14136
- Plugin ostrobar-capture (MIT, 2026-12-01): https://github.com/ostropunk/ostrobar-capture
- Plugin noshare-cover (GPL-3.0, 2026-11-23; versión fijada para 0.56.x: commit 717ddef): https://github.com/MoonTiwzy/noshare-cover
- Parche hyprland-visibility-patch (2026-10-27): https://github.com/aasb13/hyprland-visibility-patch
- Artículo noscreenshare (negro, también en capturas locales): https://alchemmist.xyz/articles/hyrpland-noscreenshare/
- wayland-protocols #95 (ventanas privadas): https://gitlab.freedesktop.org/wayland/wayland-protocols/-/issues/95
- gtk4-layer-shell: https://github.com/wmww/gtk4-layer-shell ; layer-shell-qt: https://github.com/KDE/layer-shell-qt ; tauri-plugin-widgets: https://docs.rs/tauri-plugin-widgets

Apps:
- Electron BrowserWindow: https://electronjs.org/docs/api/browser-window
- Zoom en Hyprland: https://community.zoom.com/t5/Zoom-Meetings/Screen-share-on-Linux-NixOS-Hyprland-Wayland-is-broken/m-p/224512
- Discord en Wayland (2025-01-15): https://www.gamingonlinux.com/2025/01/Discord-screen-sharing-with-audio-on-linux-wayland-is-officially-here/
- Retiro de Teams para Linux: https://office365itpros.com/2022/09/19/teams-linux-client-retirement/

Gemini:
- https://ai.google.dev/gemini-api/docs/live-api/capabilities
- https://ai.google.dev/gemini-api/docs/live-api/live-transcribe
- https://ai.google.dev/gemini-api/docs/models
- https://ai.google.dev/gemini-api/docs/pricing
- https://discuss.ai.google.dev/t/title-gemini-3-8-live-gemini-4-live-docs-say-output-text-and-audio-but-the-live-api-rejects-text-is-a-text-only-response-possible/212432

Verificado en código fuente (tags v0.56.2 y v0.57.0): 0.56.2 emite `screencastv2` pero no tiene compartir workspace; 0.57.0 sí. Pendiente de verificar: si las capas en overlay se dibujan en el modo workspace; si Firefox ofrece compartir pestañas; en qué modo (portal/Xwayland) comparten Zoom y Discord Flatpak.

---

## 7. Anexo: especificación del usuario "Ghost_Claude_v3.md" (literal)

# GHOST
## Documento de visión, requisitos y prompt de arquitectura para Claude

**Versión:** 4.0  
**Fecha:** 16 de diciembre de 2026  
**Estado:** Definición de producto y arquitectura; todavía no autorizar implementación.

---

# Instrucciones para Claude

Actúa como arquitecto de software senior con experiencia en aplicaciones de escritorio multiplataforma, captura de audio y pantalla, interfaces nativas, sistemas multimodales en tiempo real y APIs de Gemini.

Necesito que analices y diseñes la arquitectura de **Ghost**, una aplicación de escritorio que funciona como copiloto contextual para reuniones, presentaciones y, en una futura expansión, entrevistas técnicas.

## Reglas de trabajo

1. **No escribas código ni generes archivos todavía.** Primero entrega el análisis de producto, la arquitectura y el plan de desarrollo.
2. Sé crítico y realista. No busco validación automática ni entusiasmo vacío.
3. Consulta documentación oficial y vigente de las tecnologías y APIs que recomiendes. Indica versiones, fecha de consulta y enlaces.
4. No inventes capacidades. Distingue claramente entre:
   - capacidades documentadas;
   - capacidades que dependen del sistema operativo, compositor o aplicación;
   - hipótesis que requieren un prototipo;
   - funciones que no pueden garantizarse.
5. No prometas invisibilidad absoluta. Explica con precisión qué tipos de captura pueden excluir una ventana y cuáles quedan fuera del control de Ghost.
6. No diseñes mecanismos para ocultar procesos del sistema operativo, evadir herramientas de supervisión, falsificar identidad de procesos o engañar sistemas de proctoring. Ghost puede ser discreto frente a participantes de reuniones y ofrecer asistencia en evaluaciones cuando esté permitida, pero debe respetar las reglas de cada evaluación y los controles del equipo.
7. Recomienda una arquitectura que permita comenzar con Ghost Meetings y ampliar después a Ghost Interview sin duplicar innecesariamente los módulos centrales.
8. Señala las decisiones que requieren validación mediante prototipos antes de comprometer el stack.
9. No empieces a programar hasta que yo apruebe explícitamente la arquitectura.

Entrega tu respuesta en este orden:

1. Interpretación del producto y propuesta de valor.
2. Alcance de Ghost Meetings y Ghost Interview.
3. Viabilidad técnica y limitaciones reales.
4. Principales riesgos y dificultades.
5. Comparación de Electron, Tauri y Python/PySide6.
6. Stack recomendado y justificación.
7. Protección de ventanas y capturas por sistema operativo.
8. Arquitectura general y diagrama Mermaid.
9. Flujo de audio, micrófono, pantalla y Gemini.
10. Diseño de los modos reactivo y proactivo.
11. Sistema de ocultamiento de emergencia y recuperación.
12. Arquitectura de módulos y estructura de carpetas.
13. Seguridad, privacidad y cumplimiento.
14. Roadmap por fases con objetivos, archivos/módulos, criterios de aceptación, riesgos y pruebas.
15. Diseño de Ghost Quick Response y concurrencia entre paneles.
16. Perfil Technical y estrategia de investigación con usuarios.
17. Decisiones pendientes y prototipos técnicos que deben realizarse primero.

---

# 1. Identidad y visión del producto

## Nombre

**Ghost**

## Concepto

Ghost es una aplicación de escritorio que se desarrollará primero para el entorno real del usuario y posteriormente se ampliará a otras plataformas. Funciona como un copiloto contextual para reuniones y presentaciones. Su interfaz es compacta, flotante y discreta. Ayuda al usuario a organizar ideas, consultar información, responder preguntas y seguir el hilo de una conversación sin tener que cambiar constantemente de ventana.

La aplicación debe sentirse como un espacio de trabajo auxiliar que permanece disponible para el usuario, pero que no estorba en su escritorio ni aparece en las capturas de pantalla compartidas cuando el sistema operativo ofrece mecanismos compatibles para excluirla.

Ghost tendrá dos escenarios de producto:

### Ghost Meetings — primera versión

Para reuniones, presentaciones y videollamadas en plataformas como:

- Zoom.
- Google Meet.
- Microsoft Teams.
- Discord.
- Otras plataformas de videoconferencia que utilicen los mecanismos de captura compatibles.

Funciones principales:

- Escuchar el audio de la reunión mediante fuentes autorizadas por el usuario.
- Usar el micrófono del usuario de forma opcional.
- Analizar capturas de pantalla o contenido visual bajo demanda.
- Mantener contexto de la conversación.
- Generar respuestas textuales mediante Gemini.
- Ofrecer asistencia reactiva o proactiva.
- Mostrar información en una interfaz flotante discreta.
- Incluir post-its y teleprompter.

### Ghost Interview — expansión futura

Un escenario orientado a preparación y asistencia en entrevistas técnicas, presentaciones profesionales y evaluaciones donde el uso de herramientas de apoyo esté permitido.

Posibles funciones:

- Preparación previa con descripción del puesto, temario, documentación y proyectos.
- Organización de ideas para explicar soluciones.
- Consulta contextual de documentación autorizada.
- Ayuda para estructurar respuestas y explicar conceptos.
- Seguimiento del contexto de una entrevista.
- Herramientas de notas y teleprompter cuando las reglas de la evaluación lo permitan.

**Límite del producto:** Ghost no debe incorporar funciones para engañar sistemas de proctoring, ocultar procesos del sistema operativo, evadir controles de supervisión, falsificar la identidad del programa o incumplir deliberadamente las reglas de una evaluación. La discreción visual frente a participantes de una reunión normal es distinta de evadir mecanismos de supervisión. Ghost debe informar de sus capacidades y limitaciones, y el usuario debe respetar las políticas de la organización o plataforma.

## Propuesta de valor

Ayudar al usuario a pensar y comunicarse mejor en tiempo real, con contexto de lo que se está diciendo y mostrando, reduciendo la carga de recordar datos, estructurar respuestas y consultar documentos durante una conversación.

---

# 2. Experiencia e interfaz

## Interfaz principal: Notch flotante

La interfaz principal será una pequeña ventana flotante inspirada en Dynamic Island / Notch:

- Compacta, translúcida y con glassmorphism moderado.
- Siempre visible para el usuario cuando esté activa.
- Expandible y contraíble.
- Movible y redimensionable cuando corresponda.
- Opacidad ajustable.
- Compatible con múltiples monitores.
- Always-on-top configurable.
- Diseño discreto y legible.
- Indicadores de estado de audio, micrófono, análisis y conexión.
- Selector visible de modo reactivo/proactivo.
- Área de respuestas sugeridas, optimizada para lectura rápida.
- No debe tapar contenido importante ni robar el foco de la aplicación en uso.

El diseño debe ser sobrio. Evitar colores saturados, animaciones excesivas y elementos que llamen innecesariamente la atención.

## Panel secundario: Ghost Quick Response

Ghost debe poder mostrar un segundo panel flotante e independiente del Notch principal. Su nombre funcional será **Ghost Quick Response**.

Objetivo: responder preguntas espontáneas que aparezcan durante una actividad, sin interrumpir ni reemplazar el trabajo que Ghost Main está realizando.

Ejemplo: mientras Ghost Main ayuda a analizar un ejercicio de programación, alguien pregunta «¿por qué elegiste un diccionario?». Quick Response debe mostrar una respuesta breve basada en la pregunta y en el contexto técnico que Ghost Main ya conoce.

Requisitos:
- Ventana/panel independiente, movible y con estado de visibilidad propio.
- Activación automática opcional cuando Event Detection identifique una pregunta dirigida al usuario o una pregunta relevante.
- Activación manual mediante botón o atajo.
- Respuestas breves, directas y fáciles de leer.
- Compartir el contexto de sesión y el contexto del ejercicio con Ghost Main, evitando volver a analizar documentos o código innecesariamente.
- Mantener separado el estado de la tarea principal y el de la pregunta espontánea.
- No reemplazar, borrar ni interrumpir silenciosamente la respuesta que se está mostrando en Ghost Main.
- Permitir cerrar la respuesta, mantenerla visible o consultar un historial breve.
- Configurar cierre automático opcional después de un intervalo o cuando la conversación cambie de tema.
- Evitar duplicados y preguntas que no estén dirigidas al usuario.
- Las solicitudes manuales de Quick Response deben tener prioridad sobre sugerencias automáticas.
- Debe poder utilizarse en Meetings, Presentation y Technical; en Interview solo en contextos donde la asistencia esté permitida.

Quick Response no debe ser una segunda sesión de Gemini completamente independiente por defecto. Evaluar un coordinador de solicitudes que reutilice contexto, gestione concurrencia y decida cuándo conviene una llamada separada al modelo.

## Otros módulos visuales

### Post-its

- Crear, editar y eliminar notas.
- Mover y cambiar tamaño.
- Ajustar transparencia.
- Colores discretos.
- Persistencia local.
- Ocultar todas rápidamente.
- Protección frente a capturas compatibles, sujeta a las limitaciones del sistema operativo.

Usos: nombres, cifras, conceptos, preguntas pendientes, recordatorios y puntos que el usuario no quiere olvidar.

### Teleprompter

- Editor para escribir o pegar un guion.
- Auto-scroll.
- Ajuste de velocidad y tamaño de fuente.
- Pausa y reanudación.
- Desplazamiento manual.
- Organización por secciones.
- Modo compacto.
- Transparencia ajustable.
- Atajos globales.
- Persistencia local.

### Historial y contexto

- Preguntas anteriores.
- Respuestas generadas.
- Fragmentos relevantes de conversación.
- Información importante detectada.
- Acceso opcional y controlado por el usuario.
- Posibilidad de borrar el historial.

---

# 3. Discreción visual, protección de capturas y límites

Este requisito es importante, pero debe definirse con precisión técnica.

## Objetivo

Cuando el usuario comparte su pantalla en una reunión, Ghost debe intentar que sus ventanas no aparezcan en la transmisión o captura, siempre que el sistema operativo y el método de captura ofrezcan un mecanismo documentado para ello.

La protección debe considerarse para:

- Notch principal.
- Post-its.
- Teleprompter.
- Paneles auxiliares.
- Ventanas de configuración que no deban aparecer durante una presentación.

## Diferenciar los mecanismos de captura

Analiza por separado:

1. Compartir una ventana concreta.
2. Compartir la pantalla completa.
3. Grabación local de la reunión.
4. Captura realizada por la aplicación de videoconferencia.
5. Captura o grabación mediante herramientas de terceros.
6. Captura mediante APIs del sistema operativo.
7. Captura mediante hardware externo o cámara.

No asumir que una protección funciona en todos estos escenarios.

## Investigación por sistema operativo

### Windows

Investigar:

- `SetWindowDisplayAffinity`.
- `WDA_EXCLUDEFROMCAPTURE`.
- Compatibilidad según versiones de Windows 10 y Windows 11.
- Restricciones de ventanas y procesos.
- Diferencias entre captura del escritorio, captura de ventanas y herramientas de terceros.
- Comportamiento con aplicaciones de videoconferencia.
- Posibles limitaciones con GPU, escritorios virtuales y múltiples monitores.

No afirmar que esta API impide cualquier captura. Explicar su alcance documentado.

### macOS

Investigar:

- `NSWindow.sharingType = .none`.
- ScreenCaptureKit.
- Permisos de grabación de pantalla.
- Diferencias entre captura de ventana y captura de pantalla.
- Compatibilidad con las versiones actuales de macOS.
- Comportamiento en aplicaciones de videoconferencia y grabadores externos.

No afirmar que `sharingType = .none` garantiza exclusión frente a todos los métodos de captura.

### Linux — prioridad inicial: Fedora + Hyprland

El primer entorno de implementación y validación será la laptop ASUS Zenbook 14 del usuario, con Fedora Linux y Hyprland. No comenzar el desarrollo suponiendo GNOME, KDE ni X11. Investigar y probar primero el entorno real.

Investigar: 

- Diferencias entre X11 y Wayland.
- Protocolos de captura y portales de escritorio.
- Limitaciones de los compositores.
- Diferencias entre GNOME, KDE, Hyprland y otros compositores.
- Reglas de ventanas de Hyprland: floating, pin, layer/stacking, focus, opacity, dimensiones y posicionamiento.
- Posibilidades reales de exclusión de ventanas en Wayland/Hyprland y en las rutas de captura usadas por los portales de escritorio.
- Integración con xdg-desktop-portal y el backend de portal disponible en Fedora/Hyprland.
- Captura de audio del sistema mediante PipeWire y selección de fuentes/sinks.
- Qué funciones no pueden garantizarse de forma multiplataforma.

## Límite explícito

Ghost no debe intentar ocultar su proceso del Administrador de tareas, Monitor de Actividad, monitores de procesos, antivirus o herramientas de seguridad. El proceso debe seguir siendo identificable por el sistema operativo.

La meta es la discreción de la interfaz y la exclusión de ventanas de capturas compatibles, no la invisibilidad del software ante el sistema o ante herramientas de supervisión.

---

# 4. Sistema de emergencia: ocultar y recuperar

Ghost debe incluir dos atajos globales configurables.

Los siguientes son valores iniciales sugeridos; Claude debe revisar conflictos con atajos del sistema y aplicaciones populares:

- **Ocultar todo:** `Ctrl + Shift + H`.
- **Mostrar nuevamente:** `Ctrl + Shift + J`.

En macOS, proponer combinaciones equivalentes que no entren en conflicto con atajos del sistema.

## Ocultar todo

Al activar el atajo:

1. Ocultar inmediatamente todas las ventanas de Ghost.
2. No mostrar cuadros de confirmación.
3. No mostrar notificaciones ni mensajes en pantalla.
4. No reproducir sonidos.
5. No ejecutar animaciones que retrasen el ocultamiento.
6. Conservar la posición y el estado de las ventanas para restaurarlos después.
7. No cerrar el proceso ni terminar automáticamente la sesión de Gemini.
8. Detener las actualizaciones visuales mientras la interfaz esté oculta.

El comando debe ser rápido y funcionar aunque Ghost no tenga el foco.

## Mostrar nuevamente

Al activar el segundo atajo:

1. Restaurar el Notch.
2. Restaurar post-its y teleprompter que estuvieran abiertos.
3. Recuperar posiciones, tamaños y opacidad.
4. Conservar el modo reactivo/proactivo seleccionado.
5. Mostrar la última respuesta disponible, si sigue siendo relevante.
6. Recuperar el estado de conexión o reconectar si se perdió.

No iniciar ventanas inesperadas ni robar el foco de la aplicación en uso.

## Separar visibilidad y captura

Ocultar la interfaz no equivale a detener la captura de audio ni el procesamiento. Deben ser controles independientes y claramente configurables.

Ghost debe ofrecer, como mínimo, dos acciones distintas:

### A. Ocultar interfaz

- Oculta todas las ventanas.
- Puede mantener la sesión de Gemini.
- Puede mantener la captura de audio si el usuario la configuró así.
- No debe mostrar indicadores sobre el escritorio mientras está oculta.
- El usuario debe conocer previamente qué procesos continúan activos.

### B. Pausar privacidad

Una acción independiente para detener la actividad sensible:

- Pausar captura de micrófono.
- Pausar captura de audio del sistema.
- Detener captura de pantalla.
- Cancelar generaciones en curso cuando corresponda.
- Suspender el envío de nuevos datos a Gemini.
- Mantener la aplicación lista para reanudar cuando el usuario lo decida.

Debe existir un indicador claro de estado en la interfaz cuando vuelva a mostrarse.

## Ocultamiento automático al compartir pantalla

Investigar si es posible detectar de forma confiable que comenzó una transmisión o captura compatible.

Si existe una señal fiable y documentada:

- Ofrecer ocultamiento automático configurable.
- Permitir elegir si la sesión de Gemini continúa o se pausa.
- Restaurar la interfaz al terminar la transmisión solo si el usuario habilita esa opción.

No depender exclusivamente de esta detección. Algunas aplicaciones y métodos de captura no notifican de manera fiable el inicio o fin de una transmisión. Los atajos globales siguen siendo obligatorios.

---

# 5. Motor de IA: Gemini

Gemini será el motor multimodal principal.

Investigar la API y los modelos vigentes al momento del análisis. Considerar:

- Gemini Multimodal Live API y WebSockets.
- Gemini API convencional con transcripción/audio y generación de texto.
- Arquitectura híbrida: audio en tiempo real, detección local de eventos y generación de respuesta bajo demanda.
- Modelos disponibles, límites, precios, latencia y capacidades actuales.
- Retención y tratamiento de datos según la documentación oficial.

## Entrada

Ghost podrá proporcionar a Gemini:

1. Audio del sistema: lo que dicen los demás participantes, cuando el sistema operativo y los permisos lo permitan.
2. Micrófono: lo que dice el usuario, opcional.
3. Capturas de pantalla: diapositivas, código, documentos, gráficas, PDFs y diagramas.
4. Contexto previo: documentos y notas seleccionados por el usuario.
5. Contexto acumulado de la conversación.

El usuario debe poder activar y desactivar cada fuente.

## Salida exclusivamente textual

Ghost debe mostrar respuestas en texto. No debe reproducir voz ni generar audio como salida del producto.

Investigar específicamente si el modelo/API elegidos permiten una modalidad de respuesta exclusivamente textual, por ejemplo `responseModalities: ["TEXT"]`, en la versión concreta utilizada.

No asumir que todos los modelos de Live API soportan esa configuración. Verificarlo en documentación oficial.

## Respuestas

- Breves.
- Naturales.
- Rápidas.
- Escaneables.
- Preferentemente bullets o frases clave.
- Con streaming cuando la API lo permita.
- Adaptadas al contexto de la conversación.
- Sin explicaciones largas salvo que el usuario las solicite.

## Contexto de reunión

Ghost debe conservar contexto suficiente para:

- Identificar preguntas dirigidas al usuario.
- Reconocer cambios de tema.
- Detectar solicitudes de explicación.
- Relacionar una pregunta con contenido mostrado en pantalla.
- Evitar respuestas descontextualizadas.
- Reconocer cuando una pregunta ya fue respondida.
- Mantener continuidad durante una reunión larga.

Investigar buffers, segmentación de audio, resúmenes incrementales, límites de contexto, reconexión, cancelación de generaciones y manejo de errores.

---

# 6. Dos modos de funcionamiento

La aplicación debe incluir ambos modos. El usuario puede elegir cuál usar y cambiar durante una reunión sin reiniciar la aplicación ni desconectar innecesariamente Gemini.

Ambos modos deben compartir la infraestructura de captura, sesión, contexto y comunicación con Gemini.

## Modo reactivo — On-demand

Ghost escucha y conserva contexto, pero no genera sugerencias continuamente.

Cuando el usuario pulsa un botón o atajo:

1. Se toma la situación actual de la conversación.
2. Se recupera el contexto relevante.
3. Se captura pantalla si corresponde y si el usuario lo permite.
4. Se envía la solicitud a Gemini.
5. Se muestra una respuesta textual.

Prioridades:

- Responder a solicitudes explícitas.
- Minimizar consumo y generación innecesaria.
- Dar control al usuario sobre cuándo recibir ayuda.

## Modo proactivo — Automatic Assistance

Ghost analiza el desarrollo de la conversación y genera sugerencias cuando detecta eventos relevantes.

Debe identificar, cuando sea posible:

- Preguntas dirigidas al usuario.
- Preguntas técnicas o inesperadas.
- Solicitudes de explicación.
- Cambios de tema relevantes.
- Peticiones de opinión o decisión.
- Oportunidades importantes para intervenir.

No debe enviar cada fragmento de audio a una generación completa. Debe existir una etapa de detección o clasificación de eventos antes de solicitar una respuesta elaborada a Gemini.

### Filtros obligatorios

- No responder conversaciones ajenas.
- No sugerir respuestas irrelevantes.
- No repetir sugerencias.
- No responder preguntas ya contestadas.
- Controlar la frecuencia de sugerencias.
- No interrumpir la lectura de una respuesta anterior.
- Evitar sugerencias por falsos positivos.
- Cancelar respuestas obsoletas.
- Dar prioridad a las solicitudes manuales.

## Preguntas espontáneas y Ghost Quick Response

El modo proactivo debe poder detectar preguntas que surjan mientras Ghost Main está ocupado con otra tarea. No todas las preguntas deben reemplazar la tarea principal.

Flujo esperado:
1. Event Detection identifica una pregunta posiblemente dirigida al usuario.
2. Clasifica si la pregunta es una continuación de la tarea principal o una pregunta independiente.
3. Si es independiente y relevante, crea una solicitud para Ghost Quick Response.
4. Session & Context Manager proporciona el contexto mínimo pertinente, incluyendo el ejercicio o tema actual cuando ayude.
5. Gemini genera una respuesta breve y textual.
6. Quick Response muestra la respuesta sin interrumpir Ghost Main.
7. El usuario puede mantenerla, cerrarla o consultar el historial.

Si la pregunta es una continuación del ejercicio principal, debe actualizarse Ghost Main en vez de abrir innecesariamente Quick Response. Si la detección no tiene confianza suficiente, esperar o solicitar activación manual en lugar de mostrar una respuesta especulativa.

## Selector en Notch

Debe existir un selector visible:

- Reactivo.
- Proactivo.

El cambio debe ser inmediato y no reiniciar la sesión.

## Priorización

Las solicitudes manuales tienen prioridad sobre las sugerencias automáticas.

Si el usuario solicita ayuda mientras se genera una sugerencia automática:

- Cancelar o suspender la generación automática si es posible.
- Procesar primero la solicitud manual.
- No reemplazar silenciosamente una respuesta que el usuario está leyendo.
- Evitar que respuestas antiguas aparezcan después de una pregunta nueva.

---

# 7. Captura y procesamiento de audio y pantalla

## Audio del sistema

Investigar mecanismos nativos por sistema operativo para capturar audio de salida del equipo, incluyendo:

- Permisos necesarios.
- Compatibilidad por versión.
- Restricciones de aplicaciones.
- Latencia.
- Dispositivos de entrada/salida.
- Cambios de dispositivo durante la reunión.

## Micrófono

- Opcional.
- Activación explícita.
- Selector de dispositivo.
- Indicador de estado.
- Posibilidad de pausar de inmediato.
- Evitar capturar audio cuando el usuario lo haya desactivado.

## Pantalla

La captura debe ser bajo demanda o periódica solo cuando sea realmente necesaria y esté habilitada.

Ejemplos:

- Una diapositiva que se está explicando.
- Un fragmento de código.
- Una gráfica.
- Un documento compartido.
- Una pregunta relacionada con contenido visual.

Evitar capturas continuas innecesarias.

Investigar APIs nativas y permisos en Windows, macOS y Linux. Diferenciar captura de pantalla completa, ventana y región.

## Procesamiento

Diseñar un pipeline eficiente que considere:

- Segmentación de audio.
- Detección de voz y silencios.
- Transcripción o comprensión multimodal.
- Resúmenes incrementales.
- Detección de eventos.
- Captura visual sincronizada cuando sea relevante.
- Envío de contexto mínimo necesario a Gemini.
- Cancelación y descarte de datos obsoletos.
- Reconexión y recuperación ante fallos.

---

# 8. Contexto previo a la reunión

El usuario podrá proporcionar información antes de comenzar:

- PDFs.
- Presentaciones.
- Documentación.
- Código y repositorios.
- Descripción de un proyecto.
- Preguntas frecuentes.
- Notas personales.
- Guiones y material de apoyo.

Requisitos:

- El usuario debe revisar qué documentos están cargados.
- Activar o desactivar cada fuente.
- Eliminar documentos.
- Ver qué contexto se está utilizando.
- No enviar documentos completos si basta con fragmentos relevantes.
- Considerar extracción local, indexación y recuperación semántica.
- Evaluar límites de tamaño y formatos.

Ghost debe distinguir entre contexto previo y contenido observado durante la reunión.

---

# 9. Stack tecnológico por evaluar

Comparar críticamente:

## Electron + React + TypeScript

Evaluar:

- Madurez y ecosistema.
- Gestión de ventanas.
- Transparencia y always-on-top.
- Atajos globales.
- Captura de audio y pantalla.
- Módulos nativos.
- Protección de capturas.
- Consumo de RAM/CPU.
- Distribución y actualizaciones.
- Seguridad del proceso principal y renderer.

## Tauri + React + TypeScript + Rust

Evaluar:

- Tamaño y consumo.
- Integración nativa.
- Plugins y APIs disponibles.
- Gestión de ventanas.
- Captura de audio y pantalla.
- Necesidad de desarrollar módulos Rust específicos.
- Diferencias entre Windows, macOS y Linux.
- Mantenimiento.

## Python + PySide6/PyQt

Evaluar:

- Velocidad de desarrollo.
- Capacidades de ventanas nativas.
- Transparencia y always-on-top.
- Captura de audio y pantalla.
- Integración con Gemini.
- Distribución.
- Consumo.
- Mantenimiento multiplataforma.

## Posibles arquitecturas híbridas

Considerar si conviene separar:

- Interfaz de usuario.
- Servicio de captura nativo.
- Motor de procesamiento.
- Cliente Gemini.
- Persistencia local.

No recomendar un stack únicamente por familiaridad o popularidad. Comparar qué opción permite implementar de forma más fiable las funciones críticas de Ghost.

---

# 10. Arquitectura modular propuesta

Diseñar una arquitectura modular. Como mínimo, analizar los siguientes módulos:

1. **Frontend / UI**
   - Notch.
   - Panel de respuestas.
   - Configuración.
   - Historial.
   - Post-its.
   - Teleprompter.

2. **Window Manager**
   - Crear y administrar ventanas.
   - Always-on-top.
   - Transparencia.
   - Movimiento y redimensionamiento.
   - Múltiples monitores.
   - Click-through cuando sea apropiado.

3. **Capture Protection**
   - Aplicar mecanismos nativos documentados de exclusión de capturas.
   - Detectar y reportar limitaciones.
   - No prometer protección universal.

4. **Visibility Controller**
   - Estado visible/oculto.
   - Ocultar todas las ventanas.
   - Restaurar estado anterior.
   - Ocultamiento automático opcional.
   - Integración con atajos globales.

5. **Emergency Hotkeys**
   - Atajo para ocultar.
   - Atajo para recuperar.
   - Personalización.
   - Prevención de conflictos.
   - Funcionamiento sin foco.

6. **Privacy Controller**
   - Pausar micrófono.
   - Pausar audio del sistema.
   - Detener captura de pantalla.
   - Cancelar generaciones.
   - Suspender envío de datos.

7. **System Audio Capture**
   - Captura de audio de salida.
   - Gestión de dispositivos.
   - Permisos y errores.

8. **Microphone Capture**
   - Captura opcional.
   - Selección de dispositivo.
   - Estado y pausa.

9. **Screen Capture**
   - Captura bajo demanda.
   - Selección de ventana, región o pantalla.
   - Permisos.

10. **Audio Processing**
    - Segmentación.
    - Detección de silencios.
    - Transcripción/comprensión.
    - Buffers.

11. **Event Detection**
    - Preguntas dirigidas al usuario.
    - Cambios de tema.
    - Solicitudes de explicación.
    - Relevancia.
    - Deduplicación.
    - Rate limiting.

12. **Session & Context Manager**
    - Contexto de reunión.
    - Resúmenes.
    - Historial.
    - Prioridades.
    - Cancelación de contexto obsoleto.

13. **Gemini Client**
    - Conexión.
    - WebSockets si corresponde.
    - Streaming textual.
    - Reconexión.
    - Manejo de errores.
    - Límites y consumo.

14. **Proactive Assistance**
    - Clasificación de eventos.
    - Decisión de cuándo generar.
    - Control de frecuencia.

15. **Reactive Assistance**
    - Solicitudes manuales.
    - Prioridad sobre generación automática.

16. **Document Context**
    - Importación.
    - Extracción.
    - Indexación.
    - Recuperación.

17. **Teleprompter**
    - Editor.
    - Auto-scroll.
    - Secciones.
    - Atajos.

18. **Sticky Notes**
    - CRUD.
    - Posiciones.
    - Persistencia.

19. **History & Storage**
    - Configuración.
    - Preferencias.
    - Historial opcional.
    - Retención y borrado.

20. **Platform Adapters**
    - Windows.
    - macOS.
    - Linux.

Claude puede reorganizar estos módulos si propone una separación más coherente.

---

# 11. Diagrama Mermaid requerido

Incluye un diagrama Mermaid de arquitectura que muestre, como mínimo:

- UI / Notch.
- Window Manager.
- Visibility Controller.
- Emergency Hotkeys.
- Privacy Controller.
- Captura de audio del sistema.
- Micrófono.
- Captura de pantalla.
- Procesamiento de audio.
- Detección de eventos.
- Session & Context Manager.
- Modo reactivo.
- Modo proactivo.
- Cliente Gemini.
- Contexto documental.
- Post-its.
- Teleprompter.
- Historial y persistencia.
- Adaptadores por sistema operativo.

El diagrama debe mostrar las dependencias y los flujos de datos, no solo una lista de cajas.

---

# 12. Seguridad y privacidad

Ghost manejará potencialmente audio de reuniones, micrófono, capturas de pantalla y documentos. La privacidad debe ser un requisito de arquitectura.

Considerar:

- Permisos explícitos.
- Indicadores visibles para el propio usuario cuando la interfaz esté activa.
- Control independiente de micrófono y audio del sistema.
- Cifrado en tránsito.
- API keys protegidas.
- Uso del almacenamiento seguro del sistema operativo.
- No guardar audio ni capturas permanentemente por defecto.
- Retención mínima.
- Eliminación del historial.
- Control de fuentes de contexto.
- Procesamiento local cuando sea viable.
- Manejo seguro de errores y logs.
- No registrar secretos ni contenido sensible innecesariamente.
- Documentar qué información se envía a Gemini.
- Respetar permisos del sistema operativo y reglas de las reuniones.
- No evadir mecanismos de seguridad o supervisión.

Explica qué información se procesa localmente y qué información sale del equipo.

---

# 13. Rendimiento y confiabilidad

Investigar y proponer estrategias para:

- Baja latencia.
- Uso controlado de tokens.
- Buffers de audio.
- Segmentación.
- Compresión y selección de imágenes.
- Capturas visuales bajo demanda.
- Cancelación de solicitudes obsoletas.
- Reconexión de WebSockets.
- Manejo de pérdida de conexión.
- Recuperación de sesión.
- Límites de contexto.
- Consumo de RAM y CPU.
- Uso de batería en laptops.
- Reuniones largas.
- Cambios de dispositivo de audio.
- Suspensión y reanudación del equipo.

La prioridad es que Ghost sea confiable durante una reunión real, no solo que funcione en una demostración corta.

---

# 14. Roadmap propuesto

Propón un roadmap por fases. Para cada fase incluye:

- Objetivo.
- Tecnologías.
- Funcionalidades.
- Módulos y archivos que se crearían.
- Criterios de aceptación verificables.
- Riesgos.
- Pruebas por sistema operativo.
- Dependencias de fases anteriores.

## Fase 1 — Base de escritorio e interfaz (Fedora + Hyprland primero)

- Crear el proyecto con una estrategia que permita adaptar la capa nativa por sistema operativo, pero implementar y validar primero en Fedora + Hyprland.
- Ventana translúcida.
- Notch.
- Always-on-top.
- Movimiento y redimensionamiento.
- Opacidad.
- Múltiples monitores.
- Click-through si es viable.
- Protección de capturas donde esté soportada.
- Atajos globales para ocultar y recuperar.
- Control de visibilidad.
- Post-its.
- Teleprompter.
- Persistencia local.
- Pruebas de captura en cada sistema operativo.

## Fase 2 — Captura e IA

- Captura de audio del sistema.
- Micrófono opcional.
- Captura de pantalla bajo demanda.
- Integración Gemini.
- Salida exclusivamente textual.
- Streaming de respuestas.
- Gestión de sesiones.
- Reconexión.
- Manejo de errores.
- Primer modo reactivo.

## Fase 3 — Modo proactivo

- Detección de preguntas.
- Detección de preguntas dirigidas al usuario.
- Clasificación de relevancia.
- Detección de eventos.
- Sugerencias automáticas.
- Deduplicación.
- Rate limiting.
- Priorización manual.
- Cambio de modo sin reiniciar.

## Fase 4 — Contexto y optimización

- Implementar Ghost Quick Response como panel secundario.
- Coordinar respuestas paralelas sin bloquear Ghost Main.
- Compartir contexto de forma eficiente entre paneles.
- Detección de preguntas espontáneas y clasificación entre pregunta independiente y continuación de tarea.
- Historial breve de Quick Response y cierre automático configurable.
- Carga de documentos previos.
- Recuperación de contexto.
- Historial opcional.
- Mejoras de UX.
- Atajos configurables.
- Múltiples monitores.
- Optimización de latencia y consumo.
- Pruebas con Zoom, Google Meet, Microsoft Teams y Discord en el entorno objetivo.
- Pruebas de ocultamiento y recuperación.
- Instaladores y distribución.
- Documentación de privacidad y limitaciones.

## Fase 5 — Perfil Technical y validación de preferencias

- Crear una primera versión del perfil Technical basada en la propuesta inicial del usuario.
- Investigar preferencias con usuarios potenciales antes de fijar el comportamiento predeterminado.
- Separar resultados por contexto: aprendizaje, trabajo, entrevistas de práctica y evaluaciones donde la asistencia esté permitida.
- Medir preferencias sobre pistas progresivas, solución completa, explicaciones, pruebas, depuración, nivel de detalle, lenguaje y formato.
- Agrupar patrones recurrentes y documentar tamaño de muestra, método y limitaciones.
- No presentar porcentajes ilustrativos como resultados reales.
- Mantener opciones personalizables cuando existan preferencias divididas.
- Permitir que el usuario cambie entre perfiles General, Technical y Presentation sin perder el contexto compartido.

## Fase 6 — Ghost Interview

Solo después de estabilizar Ghost Meetings:

- Flujos de preparación para entrevistas.
- Contexto de puesto y empresa proporcionado por el usuario.
- Documentación y proyectos de referencia.
- Asistencia para estructurar explicaciones.
- Modos de uso configurables según las reglas de la evaluación.
- Experiencias de práctica y simulación.
- Compatibilidad con entrevistas donde se permita asistencia externa.

No desarrollar evasión de proctoring ni ocultamiento frente a herramientas de supervisión.

---

# 15. Pruebas y criterios de aceptación que deben proponerse

Como mínimo, diseña pruebas para:

## Interfaz

- Mostrar y ocultar Notch.
- Transparencia y legibilidad.
- Always-on-top.
- Movimiento entre monitores.
- Recuperación de posiciones.
- Click-through, si se implementa.

## Ghost Quick Response

- Detectar una pregunta espontánea mientras Ghost Main está ocupado.
- Mostrarla en el panel secundario sin reemplazar la respuesta principal.
- Verificar que se utilice contexto pertinente del ejercicio o reunión.
- Evitar que una pregunta de seguimiento abra un panel duplicado.
- Probar preguntas manuales y automáticas.
- Probar dos generaciones concurrentes y verificar prioridad/cancelación.
- Verificar cierre automático y persistencia opcional en historial.

## Atajos de emergencia

- Ocultar todas las ventanas con el atajo.
- No mostrar diálogos ni notificaciones.
- Recuperar todas las ventanas con el segundo atajo.
- No perder la sesión de Gemini al ocultar.
- No robar el foco al recuperar.
- Comprobar conflictos con atajos del sistema.

## Capturas

- Compartir una ventana.
- Compartir pantalla completa.
- Grabar localmente.
- Probar distintas aplicaciones de videoconferencia.
- Probar APIs de captura compatibles.
- Documentar qué métodos no excluyen las ventanas.
- Verificar que la aplicación no prometa más protección de la que realmente ofrece.

## Perfil Technical

- Detectar correctamente lenguaje, editor y restricciones visibles.
- Avisar si el lenguaje del editor no coincide con el solicitado.
- Analizar enunciados recibidos como texto o imagen.
- Probar casos límite y complejidad.
- Entregar implementación en el lenguaje solicitado.
- Diferenciar código ejecutado de resultados razonados.
- Depurar errores reales a partir de capturas o texto.
- Respetar reglas de evaluaciones y no generar errores artificiales, pausas ni patrones de escritura destinados a simular autoría humana o evadir supervisión.

## Audio e IA

- Capturar audio autorizado.
- Pausar y reanudar.
- Cambiar dispositivos.
- Solicitar respuesta reactiva.
- Detectar una pregunta relevante en modo proactivo.
- Evitar duplicados.
- Priorizar una solicitud manual.
- Cancelar respuestas obsoletas.
- Recuperarse de desconexiones.

## Privacidad

- Verificar qué datos se envían a Gemini.
- Confirmar que no se guardan capturas/audio por defecto.
- Borrar historial.
- Pausar todas las fuentes.
- Confirmar que ocultar interfaz y pausar captura son acciones distintas.

## Sistemas operativos

Proponer una matriz de pruebas para Windows, macOS y Linux, indicando versiones mínimas y limitaciones conocidas.

---

# 16. Diseño del perfil Technical y validación con usuarios

Ghost debe incluir un perfil especializado para ejercicios técnicos de programación, algoritmos, estructuras de datos, SQL y depuración. La primera propuesta debe partir del flujo de trabajo planteado por el usuario, pero no debe asumirse que ese comportamiento será el definitivo para todos.

## Propuesta inicial del perfil Technical

Cuando se detecte una pregunta técnica o un ejercicio:

1. Recibir el enunciado como texto, fotografía o captura autorizada.
2. Detectar el lenguaje solicitado y, cuando sea visible, el lenguaje seleccionado en el editor.
3. Si el editor está en otro lenguaje (por ejemplo, `main.js` cuando el ejercicio exige Python 3), advertirlo al principio.
4. Ajustar la profundidad a la dificultad real del ejercicio.
5. Identificar entradas, salidas, restricciones y casos límite.
6. Proponer un enfoque y justificarlo brevemente.
7. Implementar usando las convenciones del lenguaje y el estilo solicitado.
8. Proponer o ejecutar pruebas cuando exista un entorno de ejecución autorizado y disponible.
9. Depurar errores reales y mostrar cambios precisos, preferentemente como `diff` cuando el usuario lo solicite.
10. Explicar complejidad temporal y espacial cuando sea relevante.

### Preferencias configurables que se deben investigar

- Pistas progresivas frente a solución completa.
- Explicación breve frente a explicación detallada.
- Código primero frente a análisis primero.
- Mostrar pseudocódigo o no.
- Incluir pruebas y casos límite.
- Mostrar depuración paso a paso.
- Formato de cambios: diff o bloque completo.
- Nivel de detalle y longitud de respuesta.
- Detección automática del lenguaje.
- Uso de nombres, convenciones y comentarios.
- Comandos rápidos como «Solución», «Pista», «Explica», «Optimiza», «Debug» y «Pruebas».

La propuesta original del usuario incluía fases variables según dificultad y etiquetas como `[PAUSA]`, `[ESCRIBE]`, `[TEST]` y `[BORRA / CAMBIA]`. Evaluar con usuarios si estas etiquetas realmente ayudan. No convertir pausas, fallos o errores en actuaciones artificiales para aparentar que una persona está escribiendo o para eludir grabación, proctoring o supervisión. La depuración debe corresponder a errores auténticos y los tiempos sugeridos, si se muestran, deben ser estimaciones útiles, no simulaciones de comportamiento.

## Investigación con posibles usuarios

Antes de fijar el prompt predeterminado:

1. Entrevistar o encuestar a posibles usuarios con experiencia y niveles distintos.
2. Preguntar por separado sobre aprendizaje, trabajo profesional, entrevistas de práctica y evaluaciones donde la asistencia esté permitida.
3. Preguntar qué esperan ver primero cuando reciben un ejercicio: pistas, enfoque, pseudocódigo, código, pruebas o explicación.
4. Preguntar cómo quieren recibir preguntas espontáneas mientras resuelven el ejercicio.
5. Registrar frecuencia de cada preferencia, tamaño y composición de muestra, método de reclutamiento y posibles sesgos.
6. Distinguir preferencias mayoritarias de necesidades minoritarias importantes.
7. No inventar resultados ni porcentajes. Las cifras de ejemplo deben marcarse como ilustrativas.
8. Definir un comportamiento predeterminado a partir de patrones observados y mantener ajustes individuales para preferencias divergentes.

El objetivo no es imponer un único estilo, sino crear un valor predeterminado basado en evidencia y adaptable a cada usuario.

# 17. Diseño de Ghost Quick Response

Ghost Quick Response es un panel secundario que funciona junto a Ghost Main. Debe poder responder preguntas espontáneas durante una tarea sin interrumpirla.

## Ejemplo de uso

Ghost Main está analizando un ejercicio de programación. Durante la sesión, alguien pregunta: «¿Por qué elegiste un diccionario en lugar de una lista?». Event Detection identifica la pregunta como independiente pero relacionada con el ejercicio. Quick Response utiliza el contexto del algoritmo que Ghost Main ya conoce y muestra una explicación breve, sin reemplazar ni cancelar el análisis principal.

## Reglas de clasificación

- **Continuación de la tarea:** actualizar Ghost Main.
- **Pregunta independiente dirigida al usuario:** mostrar Ghost Quick Response.
- **Pregunta no dirigida al usuario o conversación ajena:** no generar respuesta.
- **Confianza insuficiente:** esperar o dejar que el usuario active Quick Response manualmente.
- **Solicitud manual:** priorizarla frente a sugerencias automáticas.

## Requisitos de interfaz y coordinación

- Panel separado, movible, ocultable y con estado propio.
- Puede aparecer automáticamente o mediante atajo.
- No debe robar el foco ni interrumpir la escritura.
- No debe reemplazar silenciosamente contenido que el usuario está leyendo.
- Debe mostrar respuestas concisas y conservar opcionalmente un historial.
- Cierre automático configurable.
- Reutilizar contexto de sesión y del ejercicio para reducir latencia y costo.
- Gestionar solicitudes concurrentes, cancelación y respuestas obsoletas.
- Compartir el mismo controlador de privacidad, visibilidad y protección de capturas que el resto de las ventanas Ghost.
- Debe estar disponible en Meetings, Presentation y Technical; Ghost Interview solo cuando las reglas permitan asistencia.

## Arquitectura requerida

Añadir Ghost Quick Response al diagrama Mermaid, al flujo de eventos, al modelo de concurrencia y a los criterios de aceptación. Mostrar que Event Detection clasifica una pregunta como continuación de Ghost Main o solicitud independiente para Quick Response. Ambos paneles deben compartir Session & Context Manager y Gemini Client cuando resulte adecuado, pero mantener estados de generación y presentación independientes.

# 18. Decisiones pendientes

No des por decidido lo que todavía debe evaluarse. Presenta recomendaciones y explica sus consecuencias para:

1. Electron, Tauri o Python.
2. Modelo y API específica de Gemini.
3. Live API frente a arquitectura híbrida.
4. Captura de audio por sistema operativo.
5. Captura de pantalla y permisos.
6. Protección de ventanas por sistema operativo.
7. Estrategia de contexto y transcripción.
8. Detección local frente a detección mediante Gemini.
9. Persistencia local e historial.
10. Instaladores y actualizaciones.
11. Compatibilidad mínima de Windows, macOS y Linux.
12. Alcance inicial de Ghost Meetings.
13. Momento adecuado para comenzar Ghost Interview.

Para las decisiones críticas, propone prototipos pequeños que permitan comprobar la viabilidad antes de construir el producto completo.

---

# 18. Plataforma inicial confirmada: ASUS Zenbook 14 + Fedora + Hyprland

Esta es la prioridad concreta del proyecto. No diseñar la primera entrega como si todos los sistemas operativos tuvieran que estar listos simultáneamente. La arquitectura debe ser extensible, pero el primer producto funcional se construye y prueba en el equipo del usuario.

## Entorno conocido

- Equipo: ASUS Zenbook 14.
- Sistema: Fedora Linux.
- Compositor/gestor de ventanas: Hyprland.
- Sesión esperada: Wayland; confirmar mediante diagnóstico del equipo antes de fijar detalles.
- El usuario también mencionó «Serpantium» como parte de su entorno. No asumir qué componente es ni inventar su función; pedir el nombre exacto, repositorio o documentación si afecta a la integración.

Antes de elegir stack definitivo, solicitar y registrar información del entorno: versión de Fedora, versión de Hyprland, tipo de sesión, GPU/controlador, backend de xdg-desktop-portal activo, servidor de audio y versión de PipeWire. Se puede pedir al usuario ejecutar comandos de diagnóstico y compartir la salida.

## Requisitos de la primera versión funcional

1. Aplicación de escritorio ejecutable en Fedora.
2. Ventana principal compacta, translúcida, flotante y configurable.
3. Posicionamiento y tamaño controlables; permanecer encima de ventanas normales cuando Hyprland lo permita.
4. Interacción pasiva: la ventana no debe robar foco ni impedir escribir o hacer clic en la aplicación subyacente cuando el usuario active el modo click-through. Validar límites de Wayland y del toolkit elegido; no prometer click-through universal.
5. Atajos globales para ocultar y recuperar toda la interfaz, con conflictos configurables.
6. Post-its y teleprompter con persistencia local.
7. Captura de audio de salida del sistema mediante PipeWire, y micrófono opcional, con selección explícita de dispositivos/fuentes y controles visibles.
8. Capturas de pantalla manuales de pantalla, ventana o región mediante las interfaces permitidas en Wayland/portales. No asumir que una aplicación puede capturar silenciosamente cualquier ventana.
9. Integración con Gemini, respuestas solo de texto y streaming.
10. Modos reactivo y proactivo, conmutables durante una sesión sin reiniciar innecesariamente la conexión.
11. Quick Response como panel separado, coordinado con el panel principal.
12. Privacidad de captura: investigar y probar si es posible mantener Ghost visible localmente y excluirlo de las capturas/transmisiones de pantalla completa, ventana y pestaña en cada aplicación objetivo. Registrar resultados observados; no declarar soporte por inferencia.

## Pruebas de captura y compartición

Construir una matriz experimental para Fedora + Hyprland con Zoom, Google Meet, Microsoft Teams y Discord. Probar por separado:

- compartir una pestaña del navegador;
- compartir una ventana concreta;
- compartir el escritorio/pantalla completa;
- grabación local o función de grabación integrada cuando esté disponible;
- capturas de pantalla manuales del sistema y herramientas comunes.

Para cada prueba registrar: versión de la aplicación, método de compartición, portal/backend utilizado, si Ghost aparece, si la captura se congela o queda en negro, si Ghost sigue visible localmente y si la interacción continúa funcionando. No usar un resultado de una aplicación como prueba de otra.

La prioridad del requisito es: Ghost debe seguir siendo útil y visible localmente; la exclusión de captura se implementará mediante mecanismos documentados y compatibles, sin ocultar procesos, manipular la telemetría de otras aplicaciones ni interferir con mecanismos de seguridad. Si una ruta de captura no permite exclusión, informar al usuario de la limitación.

## Stack: criterio de decisión

Comparar Electron, Tauri y Python/PySide6 específicamente en Fedora + Hyprland/Wayland, no solo en términos multiplataforma generales. El prototipo inicial debe medir: transparencia real, always-on-top, foco, click-through, hotkeys globales, multi-monitor, consumo de RAM/CPU, captura de audio PipeWire, captura de pantalla mediante portal, distribución y mantenimiento. Elegir el stack después de estas pruebas.

---

# 19. Alcance de plataformas y orden de desarrollo

## Primera entrega funcional

El objetivo inicial es Ghost Meetings en Fedora + Hyprland. Las plataformas de reunión que deben probarse son:

- Zoom.
- Google Meet.
- Microsoft Teams.
- Discord.

Ghost debe funcionar como aplicación independiente, sin depender de una extensión específica de cada plataforma para sus capacidades centrales. La compatibilidad se basa inicialmente en audio del sistema, micrófono opcional, capturas visuales autorizadas y contexto compartido. Los adaptadores específicos solo se justifican cuando una API pública aporta una mejora real.

## Orden de expansión

1. Fedora + Hyprland: primera plataforma funcional y matriz de pruebas completa.
2. Validar las cuatro plataformas objetivo en ese entorno.
3. Estabilizar arquitectura, UX, privacidad y rendimiento.
4. Portar la capa nativa a Windows y macOS, verificando cada función por separado.
5. Ampliar perfiles y escenarios futuros después de estabilizar Ghost Meetings.

No diseñar integraciones específicas con plataformas de evaluación en esta etapa. Tampoco permitir que una hipótesis de compatibilidad con un entorno no probado retrase la primera versión funcional.

---

# 20. Requisito de ventana local y privacidad de compartición

La intención de UX es que Ghost sea una ventana flotante para el usuario: puede permanecer encima del contenido que está utilizando, pero debe ocupar poco espacio, permitir transparencia ajustable y ofrecer modo click-through para no bloquear el trabajo.

La intención de privacidad de pantalla es que Ghost no aparezca en lo que el usuario comparte con participantes de una reunión, incluso cuando comparte el escritorio completo, siempre que exista un mecanismo del sistema operativo y de la ruta de captura que permita conseguirlo. Esta intención es un objetivo de investigación y prueba, no una garantía asumida.

Distinguir siempre:

- **Transparencia visual:** cuánto se ve el contenido a través de la ventana.
- **Click-through:** si los eventos de puntero pasan a la ventana inferior.
- **Always-on-top:** orden visual de ventanas.
- **Exclusión de captura:** si una ruta de captura omite la ventana.

Son propiedades independientes. Que Ghost sea transparente, flotante o click-through no implica que quede excluido de una transmisión. La aplicación debe ofrecer una indicación honesta del estado de protección cuando pueda determinarlo, sin presentar una prueba parcial como garantía universal.

---

---

# 21. Criterio final

Quiero que diseñes Ghost como un producto real, no como una demostración técnica.

La prioridad es:

1. Primera versión funcional y fiable en Fedora + Hyprland sobre la ASUS Zenbook 14.
2. Experiencia de uso rápida y discreta en Zoom, Google Meet, Microsoft Teams y Discord.
3. Calidad y pertinencia de las sugerencias.
4. Privacidad, control del usuario y pruebas honestas de exclusión de capturas.
5. Compatibilidad multiplataforma progresiva y realista.
6. Arquitectura mantenible y ampliable.

Primero analiza, compara, cuestiona y recomienda. No escribas código todavía.

**Espera mi aprobación explícita de la arquitectura antes de pasar a la implementación.**

La propuesta de Quick Response y del perfil Technical debe evaluarse como parte de la arquitectura inicial, no agregarse como una ocurrencia aislada al final del desarrollo.
