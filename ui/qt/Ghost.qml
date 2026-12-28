import QtQuick
import QtCore
import org.kde.layershell 1.0 as LayerShell

// Ghost como capa layer-shell (por defecto). Una capa sin teclado no recibe el foco ni al pasar el
// ratón ni al pulsarla, que es lo que se quiere de un HUD. GhostVentana.qml es el respaldo.
Window {
    id: ventana
    property var estado: null
    required property var contexto
    required property var lectura
    required property var voz
    required property bool reducirMovimiento
    property var util: null
    property bool modoVentana: false
    signal solicitud(string orden)
    title: "Ghost"
    visible: false
    width: panel.anchoDeseado
    height: panel.implicitHeight
    color: "transparent"
    // Click-through: con «ghostctl atravesar» los clics pasan a la ventana de detrás.
    flags: Qt.FramelessWindowHint | (panel.atravesar ? Qt.WindowTransparentForInput : 0)
    function accion(nombre) { panel.accion(nombre) }
    LayerShell.Window.scope: "ghost-ui"
    LayerShell.Window.layer: LayerShell.Window.LayerOverlay
    LayerShell.Window.anchors: LayerShell.Window.AnchorTop | LayerShell.Window.AnchorLeft
    LayerShell.Window.exclusionZone: -1
    // Exclusive y no OnDemand: Hyprland no da el foco al pasar a OnDemand, espera a que el ratón se
    // mueva sobre la capa. Con Exclusive lo da al momento, y al volver a None lo devuelve sin mover
    // el cursor.
    LayerShell.Window.keyboardInteractivity: panel.escribiendo
        ? LayerShell.Window.KeyboardInteractivityExclusive : LayerShell.Window.KeyboardInteractivityNone
    onVisibleChanged: {
        panel.oculto = !visible
        if (!visible) { panel.chat = false; panel.atravesar = false; arrastre.activo = false }
    }

    // Posición. «lugar» es una posición rápida, que se recalcula si Ghost cambia de ancho; vacío,
    // manda x, y (donde se soltó al arrastrar). Compartida con la ventana flotante.
    Settings {
        id: posicion
        category: "ventana"
        property int x: -1
        property int y: -1
        property string lugar: ""
    }
    readonly property string lugar: posicion.lugar || (posicion.x < 0 ? "esquina" : "")
    readonly property real quiereX: arrastre.activo ? arrastre.x : lugar === "esquina" ? Screen.width - width - 12
        : lugar === "izquierda" ? 12 : lugar ? (Screen.width - width) / 2 : posicion.x
    readonly property real quiereY: arrastre.activo ? arrastre.y : lugar === "centro" ? Screen.height * 0.2
        : lugar ? 12 : posicion.y
    // Siempre entera dentro de la pantalla, también cuando crece.
    readonly property int posX: Math.round(Math.max(0, Math.min(Screen.width - width, quiereX)))
    readonly property int posY: Math.round(Math.max(0, Math.min(Screen.height - height, quiereY)))
    LayerShell.Window.margins: util.margenes(posX, posY, 0, 0)
    // layer-shell-qt envía los márgenes sin hacer commit, y Hyprland los guarda hasta el siguiente.
    // Mover Ghost no cambia nada de lo que dibuja, así que hay que pedir el fotograma.
    onPosXChanged: update()
    onPosYChanged: update()
    function colocar(donde) {
        const orden = ["esquina", "centro", "izquierda", "arriba"]
        posicion.lugar = donde === "siguiente" ? orden[(orden.indexOf(lugar) + 1) % orden.length] : donde
    }

    // Arrastre con la posición global del cursor. Las coordenadas del ratón dentro de Ghost no sirven:
    // se mueven con él y el desplazamiento se suma dos veces, que es por lo que iba a saltos.
    QtObject {
        id: arrastre
        property bool activo: false
        property real dx: 0
        property real dy: 0
        property real x: 0
        property real y: 0
        function empezar() {
            const c = ventana.util.cursor()
            if (c.length !== 2) return
            dx = c[0] - ventana.posX; dy = c[1] - ventana.posY
            x = ventana.posX; y = ventana.posY
            activo = true
        }
        function seguir() {
            const c = ventana.util.cursor()
            if (c.length === 2) { x = c[0] - dx; y = c[1] - dy }
        }
        function soltar() {
            const px = ventana.posX, py = ventana.posY
            // Un clic en la barra sin mover nada no cambia la posición rápida.
            if (px !== Math.round(inicioX) || py !== Math.round(inicioY)) { posicion.x = px; posicion.y = py; posicion.lugar = "" }
            activo = false
        }
        property real inicioX: 0
        property real inicioY: 0
        onActivoChanged: if (activo) { inicioX = x; inicioY = y }
    }
    Timer {
        interval: 16; repeat: true
        running: arrastre.activo
        onTriggered: arrastre.seguir()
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
                onPedirTeclado: campo => panel.pedirTeclado(campo)
                onSoltarTeclado: panel.soltarTeclado()
            }
        }
        onSolicitar: orden => ventana.solicitud(orden)
        onColocar: donde => ventana.colocar(donde)
        onArrastreInicio: arrastre.empezar()
        onArrastrandoChanged: if (!arrastrando && arrastre.activo) { arrastre.seguir(); arrastre.soltar() }
    }
}
