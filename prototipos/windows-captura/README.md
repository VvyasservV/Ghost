# Prueba de exclusión de captura en Windows 11

Una ventana transparente que pide a Windows quedar fuera de las capturas con `SetWindowDisplayAffinity(WDA_EXCLUDEFROMCAPTURE)`. Sirve para saber, antes de portar nada, si Ghost podría ocultarse en Meet, Zoom y Discord. No instala nada, no usa la red y no guarda imágenes.

## Cómo se usa

1. Copia `probar.bat` y `prueba.ps1` a la misma carpeta en Windows 11.
2. Pon algo claro detrás, como una página blanca, y abre `probar.bat` con doble clic. La ventana empieza oculta en las capturas. Se arrastra desde cualquier zona sin botones.
3. Pulsa «Comprobar en este equipo»: debe decir que la captura no la ve. Pulsa «Dejar que se vea» y comprueba otra vez: ahora debe decir que sí. Si no cambia, esta comprobación no vale.
4. Vuelve a «Ocultar», entra en una llamada y mírala desde otro equipo o el celular.

`probar.bat` permite ejecutar este script solo en esa ventana de PowerShell; no cambia la configuración de Windows.

## Resultados

Anota lo que se ve en el otro equipo: nada, un hueco negro o la ventana.

| Aplicación | Pantalla completa | Solo una ventana |
|---|---|---|
| Meet (navegador) | | |
| Zoom | | |
| Discord | | |

La ventana usa WPF y Ghost usa Qt. Si sale bien, hay que repetirlo con una ventana de Qt antes de darlo por resuelto.
