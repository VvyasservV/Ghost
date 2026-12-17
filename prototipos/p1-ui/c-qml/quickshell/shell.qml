// P1 variante C' (proxy): Qt/QML + layer-shell mediante Quickshell, ya instalado.
// No es un camino de producto (Quickshell no es multiplataforma); sirve para
// medir hoy el comportamiento de Qt + layer-shell en Hyprland sin instalar nada.
// Ejecución:   qs -p prototipos/p1-ui/c-qml/quickshell
// Control:     qs -p prototipos/p1-ui/c-qml/quickshell ipc call p1 clickThrough
//              qs -p prototipos/p1-ui/c-qml/quickshell ipc call p1 teclado
// Prototipo desechable: no es código de Ghost.
import QtQuick
import QtQuick.Controls
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

ShellRoot {
    PanelWindow {
        id: panel
        property bool clickThrough: false
        property bool teclado: false
        property Region vacia: Region {}

        anchors.top: true
        margins.top: 12
        implicitWidth: 360
        implicitHeight: 140
        exclusionMode: ExclusionMode.Ignore
        color: "transparent"
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.namespace: "ghost-p1-qs"
        WlrLayershell.keyboardFocus: teclado ? WlrKeyboardFocus.OnDemand : WlrKeyboardFocus.None
        mask: clickThrough ? vacia : null

        Rectangle {
            anchors.fill: parent
            radius: 14
            color: Qt.rgba(20/255, 20/255, 24/255, 0.55)
            border.color: Qt.rgba(1, 1, 1, 0.08)
            Column {
                anchors.fill: parent; anchors.margins: 14; spacing: 6
                Text { text: "P1 · C' · Quickshell (Qt + layer-shell)"; color: "#eee"; font.bold: true }
                Text { id: reloj; color: "#eee"; text: "--:--:--" }
                TextField { width: parent.width; placeholderText: "Prueba de teclado (ipc teclado)" }
            }
        }
        Timer {
            interval: 500; running: true; repeat: true
            onTriggered: reloj.text = Qt.formatTime(new Date(), "HH:mm:ss")
        }
    }

    IpcHandler {
        target: "p1"
        function clickThrough(): void {
            panel.clickThrough = !panel.clickThrough
            console.log("[p1-qs] click-through=" + panel.clickThrough)
        }
        function teclado(): void {
            panel.teclado = !panel.teclado
            console.log("[p1-qs] teclado on_demand=" + panel.teclado)
        }
    }
}
