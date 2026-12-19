# ghost-ui · Qt Quick

Desde la raíz, `./ghost` compila el núcleo y la interfaz de desarrollo. Si el núcleo ya está en marcha, pide mostrar el panel. Para cambiar de interfaz hay que detener primero la ejecución previa. `GHOST_UI=quickshell ./ghost` elige el adaptador anterior.

## Fedora 45 x86_64

La compilación usa g++, pkg-config, flock y moc. Con Qt instalado se necesitan los paquetes de desarrollo de Qt 6 Base y Declarative y el complemento layer-shell-qt. Se comprueban las rutas de Fedora. No se instala software automáticamente.

Para trabajar con el SDK privado, reúne en una carpeta de confianza un RPM x86_64 firmado por paquete. Usa la misma versión para todos los paquetes Qt. En el laboratorio se usaron qt6-qtbase, qt6-qtbase-gui, qt6-qtbase-devel, qt6-qtdeclarative, qt6-qtdeclarative-devel y qt6-qtsvg 6.12.1, con layer-shell-qt 6.8.4. El script verifica las firmas y extrae archivos sin ejecutar scripts de instalación.

```bash
ui/qt/preparar-sdk.sh /ruta/a/los/rpm
ui/qt/compilar.sh
./ghost
```

El SDK reside en target/qt-sdk y el ejecutable en target/qt. Ambos son locales y no se versionan. Limpiar target también borra el SDK. Conservar los RPM para reconstruirlo. El adaptador ejecutar.sh limita las variables de bibliotecas a la interfaz. El SDK privado no recibe las actualizaciones de DNF del sistema.

## Comprobaciones

`cargo test --workspace --offline --locked` prueba Rust. Tras `cargo build --workspace --offline --locked`, `python3 pruebas/entorno_lento.py` usa sockets locales temporales y comandos simulados para retrasar la respuesta de Hyprland durante una reconexión. El panel de escritorio queda fuera de esa prueba.

## Chat local

En Qt, abre Chat y elige una consulta o escribe una pregunta sobre la captura, el parche o los límites de detección. Enter envía y Escape cierra el panel de conversación. Las respuestas se calculan con el estado disponible al preguntar. No hay proveedor de IA ni llamadas de red desde el chat.

La interfaz conserva hasta 12 intercambios en memoria. Cerrar el chat conserva el borrador. Limpiar vacía el hilo y el campo de texto. Pausar y borrar pide la pausa de privacidad a ghostd y descarta la conversación cuando se confirma. Reanudar empieza un hilo vacío. La interfaz temporal de Quickshell sigue sin chat.

Usa `GHOST_REDUCIR_MOVIMIENTO=1 ./ghost` al iniciar una sesión nueva para desactivar las animaciones de los controles.
