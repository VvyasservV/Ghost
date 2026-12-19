# P1-C · Panel conectado a ghostd mediante Qt

Prototipo aislado para evaluar D9. Reutiliza PanelGhost.qml sin instalar Quickshell. El ejecutable y ambos ficheros QML deben permanecer juntos. Compilar desde la raíz del repositorio en un entorno con g++, pkg-config, moc, Qt Quick, Qt Network y el complemento QML de layer-shell-qt.

```sh
prototipos/p1-ui/c-qml/directo/compilar.sh
```

El script crea build/ junto a las fuentes o acepta un directorio de salida. Volver a compilar tras modificar el panel. En una sesión de pruebas con socket privado y sin otro ghostd, usar el binario como argumento de --ui.

```sh
target/debug/ghostd --ui prototipos/p1-ui/c-qml/directo/build/ghost-ui-qt
```

El proceso arranca oculto y respeta la orden de ghostd. Pierde la visibilidad cuando pierde la conexión. La confirmación se basa en la propiedad visible de Qt. Se comprobó aparte la presencia de la capa en Hyprland. El acuse no garantiza la presentación de un fotograma. La interfaz no toma foco de teclado.

La prueba se realizó con Qt 6.12.1 y layer-shell-qt 6.8.4 en laboratorio. El escritorio tiene otra versión de Qt. El lanzador habitual ya usa la implementación de ui/qt.
