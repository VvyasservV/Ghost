import QtQuick
import org.kde.layershell 1.0 as LayerShell

Window {
    id: ventana
    property var estado: null
    signal solicitud(string orden)
    visible: false
    width: 360
    height: panel.implicitHeight
    color: "transparent"
    flags: Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus
    LayerShell.Window.scope: "ghost-ui"
    LayerShell.Window.layer: LayerShell.Window.LayerOverlay
    LayerShell.Window.anchors: LayerShell.Window.AnchorTop | LayerShell.Window.AnchorRight
    LayerShell.Window.exclusionZone: -1
    LayerShell.Window.keyboardInteractivity: LayerShell.Window.KeyboardInteractivityNone
    PanelGhost {
        id: panel
        width: parent.width
        estado: ventana.estado
        onSolicitar: orden => ventana.solicitud(orden)
    }
}
