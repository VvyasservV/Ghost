# G2 · Meet en Firefox, pantalla completa con el parche v3

El usuario informó desde el iPhone que veía la pantalla normal, sin Ghost ni hueco (opción A). La interfaz local confirmó que Ghost seguía visible y Hyprland mantenía la capa ghost-ui. El auto-ocultado estaba desactivado y la regla de exclusión era temporal.

Durante la transmisión, dos consultas de ghostcaptura, antes y después de leer ghostctl, mostraron el parche activo y una sola sesión de monitor en eDP-1 con el mismo identificador y compartiendo en true.

- Sesión real de Hyprland 0.57.2-6.ghostp0d3.fc45 con XDPH 1.5.0.
- Firefox 160.0 identificado en Wayland.
- Observer en transmitiendo, tipo monitor, confianza completa y asociación temporal.
- Policy en advertencia por falta de fila para esta combinación. Efecto visual desconocido para la matriz.

Observación manual de un inicio. Sin grabación ni informe del recolector R-B. No acredita compatibilidad ni establece un vínculo entre el nodo y la sesión.

## Fin de la transmisión

Al retirarse el nodo del portal, ghostd publicó terminada y después sin_transmision. Ghost siguió visible con la UI conectada. En la consulta posterior Hyprland conservaba el identificador 1 de eDP-1 con compartiendo en false. La presencia de esa entrada por sí sola no indica transmisión activa. El registro contiene varios ciclos de actividad, sin evidencia independiente del receptor para cada ciclo.
