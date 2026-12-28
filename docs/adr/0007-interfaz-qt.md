# ADR-0007 · Interfaz de Ghost con Qt y QML (D9)

Aprobada por el usuario el 19 de diciembre de 2026.

## Decisión

Ghost usa Qt Quick y QML. En Fedora con Hyprland, un proceso independiente en C++ conecta el panel con ghostd por QLocalSocket y crea una capa Wayland mediante layer-shell-qt. El núcleo Rust mantiene la autoridad sobre la visibilidad y la evaluación de capturas. La elección de C++ para este adaptador es un detalle de la implementación inicial.

El lanzador usa Qt por defecto. Quickshell queda como alternativa explícita durante la transición. Ambos usan el mismo PanelGhost.qml. La interfaz arranca oculta, espera la orden vigente y vuelve a ocultarse si se desconecta. En cada conexión reinicia la secuencia de órdenes y se suscribe de nuevo. La capa conserva el nombre ghost-ui y no pide foco de teclado.

## Fundamento y límites

La [comparación P1](../pruebas/P1.md) permitió reutilizar el panel con el protocolo real sin depender de Quickshell. GTK4 consumió menos memoria en esa muestra. La prueba de Tauri quedó inconclusa. El SDK de Qt se mantiene separado del entorno de escritorio cuando las versiones no coinciden.

La aprobación cubre D9. No establece garantías de latencia, compatibilidad de captura ni soporte para escribir en el panel. El acuse de visibilidad refleja el estado de Qt, no la presentación del primer fotograma. El paso de clics queda deshabilitado hasta resolver el primer clic con el puntero inmóvil. La [prueba de migración](../../evidencia/migracion-qt.md) distingue la sesión real de las pruebas aisladas.

## Nota del 19 de diciembre de 2026: ventana flotante en lugar de capa

El usuario pidió que Ghost se moviera como sus ventanas flotantes. Una capa de layer-shell no la puede mover el usuario: el arrastre se simulaba cambiando márgenes y avanzaba a saltos. Desde esta nota, `ghost-ui` es por defecto una ventana flotante normal de clase `ghost-ui` (`GhostVentana.qml`). La capa sigue disponible creando `$XDG_RUNTIME_DIR/ghost/ui-capa`.

Lo que cambia:

- **Reglas de Hyprland.** La ventana depende de una regla permanente en la configuración del usuario: flotante, fijada en todos los escritorios, sin foco inicial, sin decoración, sin sombra, sin borde, sin desenfoque y `no_screen_share`. Sin esa regla aparecería en mosaico y saldría en lo que se comparte.
- **Arrastre propio.** El arrastre de Hyprland (`startSystemMove`) pone el cursor de agarrar, que sale en la transmisión. Ghost lee el cursor del socket de órdenes de Hyprland y mueve la ventana él mismo; el cursor sigue siendo la flecha.
- **Cursor neutro.** El panel no cambia la forma del cursor. Mientras Ghost se ve, desactiva `general:hover_icon_on_border` para que Hyprland no muestre flechas de redimensionar en sus bordes, y lo devuelve a su valor al ocultarse o cerrarse.
- **Tamaño y posición.** La ventana fija su tamaño mínimo y máximo al del contenido: 360 px plegada y hasta 600 px de ancho con el chat. Ghost guarda la posición, el tema y la opacidad en `$XDG_CONFIG_HOME/ghost/ui.conf`, que es la configuración prevista en el ADR-0005, y devuelve la ventana dentro de la pantalla si queda fuera.
- **Aspecto.** Fondo translúcido sin desenfoque y opacidad ajustable, con temas claro, oscuro y automático.

La exclusión de la captura con la ventana flotante quedó probada en vivo ([G5](../../evidencia/receptor-ghost/g5-ventana-flotante-meet.md)). El usuario comprobó además que pulsar el panel no quita el foco a la ventana en la que escribe y que Ghost sigue encima de una aplicación a pantalla completa. La nota cambia la forma de la superficie, no la decisión de usar Qt y QML.

## Nota del 27 de diciembre de 2026: vuelta a la capa

Con `follow_mouse`, la ventana flotante le quitaba el foco a la ventana de trabajo al pasar el ratón o al pulsarla, en contra de lo que decía la nota anterior. El usuario pidió volver a la capa. Desde esta nota `Ghost.qml` es la interfaz por defecto, y la ventana queda como respaldo creando `$XDG_RUNTIME_DIR/ghost/ui-ventana`. El archivo `ui-capa` ya no se usa.

- **Teclado.** La capa no lo acepta (`None`) salvo mientras se escribe en un campo, cuando pasa a `Exclusive`. Se descartó `OnDemand` porque Hyprland 0.57.2 no da el foco al activarlo.
- **Arrastre.** Los saltos venían de sumar coordenadas relativas al propio panel. Ahora sigue la posición global del cursor, como la ventana, y pide un fotograma en cada paso, porque `layer-shell-qt` envía los márgenes sin commit y Hyprland no los aplica hasta el siguiente.
- **Posición.** Hay cuatro posiciones rápidas (arriba a la izquierda, arriba en el centro, arriba a la derecha y centro), y Ghost recuerda la última posición y no se sale de la pantalla.
- **Captura.** Depende de la regla de capa `no_screen_share` para el nombre `ghost-ui`. En el código de Hyprland recibe el mismo trato que la ventana. El usuario comprobó el 28 de diciembre que Ghost no sale al compartir la pantalla.
