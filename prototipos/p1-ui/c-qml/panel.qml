// P1 variante C: Qt 6 / QML + layer-shell-qt (paquete de KDE).
// Ejecución (requiere layer-shell-qt instalado):
//   QT_WAYLAND_SHELL_INTEGRATION=layer-shell QML_XHR_ALLOW_FILE_READ=1 qml-qt6 panel.qml
// Control: ctl.txt junto a este archivo, con "clickthrough=0|1" y "teclado=0|1".
// (QML puro no recibe señales Unix; en Ghost lo haría el núcleo por socket.)
// Prototipo desechable: no es código de Ghost.
import QtQuick
import QtQuick.Window
import QtQuick.Controls
import org.kde.layershell 1.0 as LayerShell

Window {
    id: w
    width: 360; height: 140
    color: "transparent"
    visible: true
    property bool clickThrough: false
    property bool teclado: false

    LayerShell.Window.scope: "ghost-p1-c"
    LayerShell.Window.layer: LayerShell.Window.LayerOverlay
    LayerShell.Window.anchors: LayerShell.Window.AnchorTop
    LayerShell.Window.exclusionZone: -1
    LayerShell.Window.keyboardInteractivity: teclado ? LayerShell.Window.KeyboardInteractivityOnDemand
                                                     : LayerShell.Window.KeyboardInteractivityNone

    // Click-through: QtWayland traduce WindowTransparentForInput a una región de entrada vacía.
    flags: clickThrough ? (Qt.FramelessWindowHint | Qt.WindowTransparentForInput) : Qt.FramelessWindowHint

    Rectangle {
        anchors.fill: parent
        radius: 14
        color: Qt.rgba(20/255, 20/255, 24/255, 0.55)
        border.color: Qt.rgba(1, 1, 1, 0.08)
        Column {
            anchors.fill: parent; anchors.margins: 14; spacing: 6
            Text { text: "P1 · C · QML + layer-shell-qt"; color: "#eee"; font.bold: true }
            Text { id: reloj; color: "#eee"; text: "--:--:--" }
            TextField { width: parent.width; placeholderText: "Prueba de teclado (teclado=1)" }
        }
    }

    function leerControl() {
        const x = new XMLHttpRequest()
        x.open("GET", Qt.resolvedUrl("ctl.txt"), false)
        try { x.send() } catch (e) { return }
        const t = x.responseText || ""
        const ct = /clickthrough=1/.test(t)
        const kb = /teclado=1/.test(t)
        if (ct !== clickThrough) { clickThrough = ct; console.log("[p1-c] click-through=" + ct) }
        if (kb !== teclado) { teclado = kb; console.log("[p1-c] teclado on_demand=" + kb) }
    }

    Timer {
        interval: 500; running: true; repeat: true
        onTriggered: { reloj.text = Qt.formatTime(new Date(), "HH:mm:ss"); w.leerControl() }
    }
}
