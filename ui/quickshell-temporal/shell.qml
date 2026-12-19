// Alternativa temporal para comparar con Qt directo durante la migración de D9.
// Esta UI solo dibuja lo que le dice ghostd y ejecuta sus órdenes.
//
// Ejecución: qs -p ui/quickshell-temporal, o la lanza ghostd con --ui.
//
// Arranca oculta y solo se muestra cuando ghostd le manda la orden vigente: si se relanza
// mientras rige "ocultar", nunca aparece (arquitectura 2.3).
//
// El panel recibe estados y solicita acciones. El Core decide la visibilidad.
// No roba el foco del teclado (WlrKeyboardFocus.None).
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

ShellRoot {
    id: root
    property bool visible_: false
    property var estado: null
    property int ultimoIdAplicado: 0

    function recibir(linea) {
        let m
        try { m = JSON.parse(linea) } catch (e) { return }
        if (m.version !== 1) return
        if (m.tipo === "orden") {
            // Órdenes absolutas, de una en una, solo si su id supera al último aplicado.
            if (m.id <= root.ultimoIdAplicado && m.id !== 0) return
            root.visible_ = (m.visibilidad === "visible")
            root.ultimoIdAplicado = m.id
            sock.write(JSON.stringify({
                version: 1, orden: "orden_completada", id: m.id,
                visibilidad_real: root.visible_ ? "visible" : "oculta",
                ultimo_id_aplicado: root.ultimoIdAplicado
            }) + "\n")
            sock.flush()
        } else if (m.tipo === "estado") {
            root.estado = m
        }
    }

    Socket {
        id: sock
        path: Quickshell.env("XDG_RUNTIME_DIR") + "/ghost/ghostd.sock"
        connected: true
        onConnectedChanged: {
            if (connected) {
                write(JSON.stringify({ version: 1, orden: "suscribir", rol: "ui" }) + "\n")
                flush()
            } else {
                root.estado = null
                root.ultimoIdAplicado = 0
                root.visible_ = false
            }
        }
        parser: SplitParser { onRead: data => root.recibir(data) }
    }

    Timer {
        // Reconexión si ghostd se reinicia.
        interval: 2000; running: !sock.connected; repeat: true
        onTriggered: sock.connected = true
    }

    PanelWindow {
        id: panel
        visible: root.visible_
        anchors.top: true
        anchors.right: true
        margins.top: 12
        margins.right: 12
        implicitWidth: 360
        implicitHeight: tarjeta.implicitHeight
        exclusionMode: ExclusionMode.Ignore
        color: "transparent"
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.namespace: "ghost-ui"
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

        PanelGhost {
            id: tarjeta
            width: parent.width
            estado: root.estado
            onSolicitar: orden => {
                if (!sock.connected) return
                sock.write(JSON.stringify({ version: 1, orden: orden }) + "\n")
                sock.flush()
            }
        }
    }
}
