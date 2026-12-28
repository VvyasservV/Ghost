import QtQuick
import org.kde.layershell 1.0 as LayerShell

Window {
    id: ventana
    property var estado: null
    required property var contexto
    required property var lectura
    required property var voz
    required property bool reducirMovimiento
    required property var margen
    property var util: null
    property bool modoVentana: false
    title: "Ghost"
    // Posición libre: el usuario coloca el panel donde no desvíe la mirada.
    property real posX: -1
    property real posY: 12
    LayerShell.Window.margins: util && posX >= 0 ? util.margenes(Math.round(posX), Math.round(posY), 0, 0) : margen
    // Arriba: centrado bajo la cámara. Centro: tercio superior, a la altura de la mirada.
    function colocar(donde) {
        posX = donde === "esquina" ? Math.max(0, Screen.width - width - 12) : Math.max(0, (Screen.width - width) / 2)
        posY = donde === "centro" ? Math.max(0, Screen.height / 3 - height / 2) : 12
    }
    function mover(dx, dy) {
        if (posX < 0) posX = Math.max(0, Screen.width - width - 12)
        posX = Math.max(0, Math.min(Screen.width - width, posX + dx))
        posY = Math.max(0, Math.min(Screen.height - height, posY + dy))
    }
    signal solicitud(string orden)
    visible: false
    width: panel.anchoDeseado
    height: panel.implicitHeight
    color: "transparent"
    // Click-through: con «ghostctl atravesar» los clics pasan a la ventana de detrás.
    flags: Qt.FramelessWindowHint | (panel.atravesar ? Qt.WindowTransparentForInput : 0)
    function accion(nombre) { panel.accion(nombre) }
    LayerShell.Window.scope: "ghost-ui"
    LayerShell.Window.layer: LayerShell.Window.LayerOverlay
    LayerShell.Window.anchors: util && posX >= 0 ? (LayerShell.Window.AnchorTop | LayerShell.Window.AnchorLeft)
        : (LayerShell.Window.AnchorTop | LayerShell.Window.AnchorRight)
    LayerShell.Window.exclusionZone: -1
    LayerShell.Window.keyboardInteractivity: panel.chat && estado && estado.privacidad === "activa"
        ? LayerShell.Window.KeyboardInteractivityOnDemand : LayerShell.Window.KeyboardInteractivityNone
    onVisibleChanged: {
        panel.oculto = !visible
        if (!visible) { panel.chat = false; panel.atravesar = false }
    }
    PanelGhost {
        id: panel
        width: parent.width
        voz: ventana.voz
        contexto: ventana.contexto
        estado: ventana.estado
        reducirMovimiento: ventana.reducirMovimiento
        conversacion: Component {
            Conversacion {
                contexto: ventana.contexto
                lectura: ventana.lectura
                claro: panel.claro
                tinte: panel.opacidadLectura
                estado: ventana.estado
                reducirMovimiento: ventana.reducirMovimiento
                altoMaximo: panel.altoMaximo
                onSolicitar: orden => ventana.solicitud(orden)
                onCerrar: panel.chat = false
            }
        }
        onSolicitar: orden => ventana.solicitud(orden)
        onMover: (dx, dy) => ventana.mover(dx, dy)
        onColocar: donde => ventana.colocar(donde)
        moverPorSistema: ventana.modoVentana
        onArrastreInicio: if (ventana.modoVentana) ventana.startSystemMove()
    }
}
