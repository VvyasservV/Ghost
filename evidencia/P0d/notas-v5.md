# P0d · Parche v5: forma del cursor quieta sobre Ghost

El v4 dejaba quieta la posición del cursor compartido mientras el puntero estaba sobre Ghost, pero no su forma. Con los clics atravesando Ghost (`Super+Alt+T`), la ventana de detrás sigue eligiendo el cursor, y quien veía la pantalla compartida notaba cómo cambiaba a mano o a barra de texto sin moverse. El usuario lo vio el 2026-12-28 con un receptor.

El v5 es el v4 más un cambio: mientras el puntero está fuera de Ghost, cada captura recuerda también la imagen del cursor. Dentro de Ghost se dibuja la recordada. En la pantalla local el cursor cambia y se mueve normal.

- Cubre las mismas capturas que el v4: monitor redibujado, región, ventana y escritorio.
- Si el cursor estaba oculto al entrar en Ghost, sigue oculto en lo compartido hasta salir.
- Un programa que dibuja su propio cursor suele repintar siempre la misma superficie, y Hyprland reescribía la misma textura, así que la imagen recordada cambiaba con ella. En el v5, cada cursor nuevo de memoria compartida (`wl_shm`) estrena textura (`Compositor.cpp`).
- Sin cubrir: un programa que dibuje su cursor en la GPU (dmabuf) y reutilice el mismo búfer aún podría cambiar la imagen recordada.
- Como en el v4, si se empieza a compartir por primera vez con el puntero ya sobre Ghost, no hay nada que recordar y el cursor se ve normal hasta que salga.
- `GHOST_CURSOR_QUIETO=0` en el entorno de Hyprland apaga las dos cosas, posición y forma.

## Prueba

`prueba-cursor/prueba.py [ruta de Hyprland]` arranca Hyprland dentro de un weston sin pantalla, con una ventana que cambia el cursor por zonas y una capa `ghost-ui` sin región de entrada, y compara capturas de `grim -c`. Prueba el cursor del tema y el dibujado por el programa, al compartir monitor, región y ventana. No cubre la captura de escritorio.

| Versión | Resultado (2026-12-28) |
| --- | --- |
| `0.57.2-7.ghostp0d4` | 24 de 37 comprobaciones fallan, todas de forma o cursor oculto |
| `0.57.2-8.ghostp0d5`, el binario del paquete | 37 de 37 pasan |

Estado: compilado el 2026-12-28 como `0.57.2-8.ghostp0d5`, e instalado el mismo día. El usuario lo probó en su sesión, compartiendo pantalla, y confirmó que funciona. La matriz de compatibilidad no tiene filas para esta versión. `~/ghost-p0d-build/compilar-v5.sh` lo compila en un contenedor toolbox, con dos hilos por defecto: con más, la memoria del equipo no alcanza. SHA-256 del parche: `5ecfc66124231b0d3840263cf8dd3fe4ace06d60144ac0766c45824aa3b0a8db`.
