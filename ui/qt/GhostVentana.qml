import QtQuick
import QtCore

// Respaldo: ventana flotante normal, sin layer-shell (se activa con $XDG_RUNTIME_DIR/ghost/ui-ventana).
// Hyprland la trata como a cualquier ventana, así que pulsarla le da el foco (reglas de la clase
// ghost-ui). No usa LayerShell.Window: con solo tocar sus
// propiedades, layer-shell-qt convierte la ventana en capa.
Window {
    id: ventana
    property var estado: null
    required property var contexto
    required property var lectura
    required property var voz
    required property bool reducirMovimiento
    property var util: null
    property bool modoVentana: true
    signal solicitud(string orden)
    title: "Ghost"
    visible: false
    width: panel.anchoDeseado
    height: panel.implicitHeight
    // Hyprland no sigue el tamaño que pide una ventana flotante ya mapeada; fijar el
    // mínimo y el máximo (xdg_toplevel set_min_size/set_max_size) le obliga a ajustarla
    // al contenido al abrir Detalles o el chat.
    minimumWidth: panel.anchoDeseado
    maximumWidth: panel.anchoDeseado
    minimumHeight: panel.implicitHeight
    maximumHeight: panel.implicitHeight
    color: "transparent"
    // Click-through: con «ghostctl atravesar» los clics pasan a la ventana de detrás.
    flags: Qt.FramelessWindowHint | (panel.atravesar ? Qt.WindowTransparentForInput : 0)
    function accion(nombre) { panel.accion(nombre) }
    onVisibleChanged: {
        if (util) util.iconoBordes(!visible)
        panel.oculto = !visible
        if (!visible) { panel.chat = false; panel.atravesar = false; return }
        if (posicion.x >= 0 && util) colocarGuardada.restart()
    }
    QtObject {
        id: arrastre
        property real dx: 0
        property real dy: 0
        property bool activo: false
        function empezar() {
            if (!ventana.util) return
            const c = ventana.util.cursor(), p = ventana.util.posicionVentana()
            if (c.length !== 2 || p.length !== 2) return
            dx = c[0] - p[0]; dy = c[1] - p[1]; activo = true
        }
    }
    Timer {
        interval: 16; repeat: true
        running: arrastre.activo
        onTriggered: {
            if (!panel.arrastrando) { arrastre.activo = false; return }
            const c = ventana.util.cursor()
            if (c.length !== 2) return
            ventana.util.moverVentana(Math.round(Math.max(0, Math.min(Screen.width - ventana.width, c[0] - arrastre.dx))),
                                      Math.round(Math.max(0, Math.min(Screen.height - ventana.height, c[1] - arrastre.dy))))
        }
    }
    // La posición se conserva entre sesiones. Hyprland mueve la ventana; Ghost la consulta
    // cada pocos segundos y la guarda si cambió.
    Settings {
        id: posicion
        category: "ventana"
        property int x: -1
        property int y: -1
    }
    Timer {
        id: colocarGuardada; interval: 150
        onTriggered: ventana.util.moverVentana(Math.max(0, Math.min(Screen.width - ventana.width, posicion.x)),
                                               Math.max(0, Math.min(Screen.height - ventana.height, posicion.y)))
    }
    Timer {
        interval: 1000; repeat: true
        running: ventana.visible && !!ventana.util
        onTriggered: {
            const p = ventana.util.posicionVentana()
            if (p.length !== 2) return
            // Si quedó fuera de la pantalla (aunque sea en parte), se devuelve dentro.
            const x = Math.max(0, Math.min(Screen.width - ventana.width, p[0]))
            const y = Math.max(0, Math.min(Screen.height - ventana.height, p[1]))
            if (x !== p[0] || y !== p[1]) ventana.util.moverVentana(x, y)
            if (x !== posicion.x || y !== posicion.y) { posicion.x = x; posicion.y = y }
        }
    }
    PanelGhost {
        id: panel
        width: parent.width
        voz: ventana.voz
        contexto: ventana.contexto
        estado: ventana.estado
        reducirMovimiento: ventana.reducirMovimiento
        moverPorSistema: true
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
        // Arrastre propio: el de Hyprland (startSystemMove) pone el cursor de agarrar, que
        // saldría en lo que se comparte. Aquí el cursor sigue siendo la flecha.
        onArrastreInicio: arrastre.empezar()
    }
}
