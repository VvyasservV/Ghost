# G3 · Zoom, pantalla completa con el parche v3

El usuario informó que en el iPhone veía la pantalla normal, sin Ghost ni hueco (opción A). La interfaz local confirmó que Ghost seguía visible y Hyprland mantenía la capa ghost-ui. Se mantuvo la regla temporal de exclusión y el auto-ocultado desactivado.

- Hyprland 0.57.2-6.ghostp0d3.fc45, sesión real, parche activo y XDPH 1.5.0.
- Ghost identificó us.zoom.Zoom 7.2.5.6661 en XWayland.
- Observer en transmitiendo, tipo monitor, confianza completa y asociación temporal.
- Policy en advertencia por falta de fila para esta combinación.

Las dos consultas a Hyprland que rodearon la lectura de ghostctl mostraron eDP-1 con id 1 y compartiendo en true. Ese mismo id ya figuraba en G2 con Firefox y permaneció con compartiendo en false al terminar G2. El id por sí solo no distingue ambas transmisiones.

Observación manual sin grabación ni informe del recolector R-B. No acredita compatibilidad formal.
