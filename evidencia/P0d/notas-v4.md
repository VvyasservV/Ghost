# P0d · Parche v4: cursor quieto sobre Ghost

El v4 es el v3 más un cambio: mientras el puntero está encima de una capa o ventana con `no_screen_share` que recibe entrada (Ghost), lo que se comparte dibuja el cursor quieto en la última posición que tuvo fuera de ella. En la pantalla local el cursor se mueve normal. Al salir de Ghost, el cursor compartido vuelve a seguir al puntero.

- Cubre los cuatro tipos de captura que dibujan el cursor en `ScreenshareFrame.cpp`: monitor redibujado (el camino del v3), región, ventana y escritorio. En la captura de una ventana, el cursor quieto solo sale si esa posición cae dentro de la ventana compartida.
- Con los clics atravesando Ghost (`Super+Alt+T`) el cursor compartido también queda quieto cuando Ghost corre como ventana flotante, que es lo habitual: el parche mira el recuadro de la ventana, no si recibe clics. Es lo que se quiere: el cursor no se mueve para los demás mientras esté sobre Ghost, en cualquier modo.
- `GHOST_CURSOR_QUIETO=0` en el entorno de Hyprland lo apaga y deja el comportamiento del v3 sin reinstalar.
- `hyprctl ghostcaptura` añade `"cursor":"congelado"` o `"libre"` dentro de `parche`. `ghostd` ignora el campo nuevo.
- La forma del cursor no se congela: es la que tenga en ese momento. Por eso Voz fija la flecha sobre su campo de texto, como ya hacía el resto del panel.

Estado: compilado e instalado el 2026-12-27 como `0.57.2-7.ghostp0d4`; `hyprctl ghostcaptura` responde `"redibujado":"activo","cursor":"congelado"`. Falta probarlo con un receptor externo, así que la matriz de compatibilidad no tiene filas para esta versión. `~/ghost-p0d-build/compilar-v4.sh` lo compila en un contenedor toolbox. SHA-256 del parche: `8fb7268257e221bf6b339d0bf63844dd98f2831aa5464207d0d46f82e574aa74`.
