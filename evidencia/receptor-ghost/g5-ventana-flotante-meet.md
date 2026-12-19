# G5 · Ghost como ventana flotante, Meet en Firefox, pantalla completa (2026-12-19)

El usuario compartió la pantalla completa con Meet en Firefox y miró el resultado en un iPhone. Ghost seguía visible en el portátil como ventana flotante de clase `ghost-ui`, con la regla `ghost-ui-ventana` (`no_screen_share`) activa.

- Hyprland 0.57.2-6.ghostp0d3.fc45, sesión real, parche activo (`hyprctl ghostcaptura` daba `redibujado: activo`) y XDPH 1.5.0.
- **Ghost en el receptor:** no salió ni quieto ni mientras se movía, sin recuadro negro ni hueco.
- **Cursor ausente en el receptor.** En las dos primeras transmisiones del día el cursor no aparecía. El registro de XDPH muestra que esas sesiones, abiertas con el permiso recordado (`persist_mode`), no pidieron `cursor_mode`, y XDPH usa «oculto» por defecto. Se añadió `~/.config/hypr/xdph.conf` con `screencopy { cursor_mode = 2 }` y se reinició el portal. Desde entonces el cursor se ve. No quedó claro si en la primera sesión el cursor faltaba desde el inicio o desapareció al mover Ghost.
- **El cursor delataba a Ghost.** Al pasar por el panel, el receptor veía cambiar el cursor sobre una zona vacía:
  - con la manita de los botones y de la cabecera, porque el panel cambiaba la forma del cursor;
  - con las flechas de redimensionar en los bordes, por `general:hover_icon_on_border` de Hyprland;
  - con el cursor de agarrar al arrastrar, que pone el arrastre de Hyprland.

  Tras quitar las formas del panel, desactivar el icono de los bordes mientras Ghost se ve y sustituir el arrastre de Hyprland por uno propio, el usuario confirmó que en el iPhone el cursor ya no cambia y que Ghost sigue sin verse.

Observación manual sin grabación ni informe del recolector R-B. No acredita compatibilidad formal.

Sin transmisión, el usuario comprobó después que pulsar «Detalles» no quita el foco a la ventana en la que escribe y que Ghost sigue encima del navegador a pantalla completa.
