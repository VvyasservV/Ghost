# Migración del panel · 19 de diciembre de 2026

- Fedora 45, Hyprland 0.57.2-6.ghostp0d3.fc45, XDPH 1.5.0. Qt 6.12.1 y layer-shell-qt 6.8.4 privados. Se verificaron los siete RPM. El escritorio conserva Qt 6.11.
- Sesión real, sin transmisión. El lanzador creó una capa ghost-ui de 360 × 73 asociada al ejecutable target/qt/ghost-ui. Tras ocultar quedaron cero capas. La segunda invocación de ./ghost restauró una sola y conservó la ventana activa. Hyprland y PipeWire conectados, parche activo.
- Sesión anidada, PipeWire aislado. Se probaron Detalles, Ocultar, mostrar, relanzamiento visible y oculto, caída del núcleo y nueva suscripción con contador reiniciado. Se verificó la ventana activa en cada paso. Los muestreos no descartan destellos entre consultas.
- Exclusión en sesión anidada con el panel Qt y fondo verde. Un punto interior de la captura devolvió RGB (26, 35, 34) sin la regla y (0, 255, 0) con ghost-ui-captura. La capa local se mantuvo presente. No se guardaron imágenes. Queda repetir en un receptor real. G2–G4 corresponden al panel anterior.
- Quickshell de respaldo en sesión anidada, con datos de prueba. El panel abrió detalles y envió la orden ocultar.
- Pasaron 82 pruebas de Rust. En pruebas/entorno_lento.py se aceptó ocultar en 3,2 ms con la consulta aún retenida. Se aceptó mostrar tras la reconexión y el resultado final fue el de la segunda conexión. El tiempo es una muestra de IPC, no la latencia visual de D11.
