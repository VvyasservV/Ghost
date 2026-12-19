// ghost-ui temporal. Quickshell no es el toolkit de producto: D9 sigue pendiente de P1.
// Esta UI solo dibuja lo que le dice ghostd y ejecuta sus órdenes.
//
// Ejecución: qs -p ui/quickshell-temporal, o la lanza ghostd con --ui.
//
// Arranca oculta y solo se muestra cuando ghostd le manda la orden vigente: si se relanza
// mientras rige "ocultar", nunca aparece (arquitectura 2.3).
//
// Muestra una superficie de prueba sin contenido sensible y el indicador de captura.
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

    function nivelColor(n) {
        switch (n) {
        case "compatible": return "#3fb950"
        case "advertencia": return "#d29922"
        case "pausada": return "#58a6ff"
        case "sin_transmision_detectada": return "#8b949e"
        default: return "#f85149"   // indeterminado o sin datos
        }
    }

    function texto(id) {
        // Textos por mensaje_id (la Policy no redacta textos).
        switch (id) {
        case "sin_transmision_observable": return "Sin capturas observadas (puede haber capturas que Ghost no ve)"
        case "transmision_sin_confirmar": return "Captura iniciada, sin confirmar"
        case "captura_sin_portal": return "Captura sin portal: herramienta desconocida"
        case "transmision_sin_evidencia": return "Compartiendo: sin evidencia para esta combinación"
        case "transmision_advertencia": return "Compartiendo: efecto estimado, sin verificar"
        case "transmision_compatible": return "Compartiendo: combinación con evidencia"
        case "transmision_version_nueva": return "Compartiendo: versión nueva, sin probar"
        case "transmision_pausada": return "Transmisión en pausa"
        default: return "Estado desconocido"
        }
    }

    function hora(t) {
        if (!t) return ""
        const d = new Date(t * 1000)
        return ("0" + d.getHours()).slice(-2) + ":" + ("0" + d.getMinutes()).slice(-2)
    }

    // "Motivo al volver a mostrarse" (ADR-0003). Solo mientras Ghost está visible.
    function motivo(v) {
        if (!v || !v.motivo) return ""
        const h = hora(v.motivo_desde)
        switch (v.motivo) {
        case "restaurada_e1": return "Me oculté 2 s a las " + h + " por una captura breve sin portal."
        case "restaurada_e2": return "Me oculté a las " + h + " al empezar una captura. Vuelvo: no hay pruebas de que deje mi hueco."
        case "restaurada_e2_sin_portal": return "Me oculté a las " + h + " al empezar una captura. Vuelvo: es una grabación sin portal."
        case "restaurada_al_terminar": return "Me oculté durante una captura y vuelvo porque terminó (" + h + ")."
        default: return ""
        }
    }

    function consumidor(o) {
        if (!o || !o.consumidores || !o.consumidores.length) return ""
        return o.consumidores.map(c => (c.app_id_portal || c.nombre || "app") + " · " + c.identificacion
            + (c.version_app ? " " + c.version_app : "") + (c.backend ? " · " + c.backend : "")
            + (c.motivo ? " (" + c.motivo + ")" : "")).join("; ")
    }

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
        implicitWidth: 380
        implicitHeight: 168
        exclusionMode: ExclusionMode.Ignore
        color: "transparent"
        WlrLayershell.layer: WlrLayer.Overlay
        WlrLayershell.namespace: "ghost-ui"
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None

        Rectangle {
            anchors.fill: parent
            radius: 14
            color: Qt.rgba(20/255, 20/255, 24/255, 0.72)
            border.color: Qt.rgba(1, 1, 1, 0.08)

            Column {
                anchors.fill: parent; anchors.margins: 14; spacing: 6
                Text { text: "Ghost · superficie de prueba"; color: "#eee"; font.bold: true }
                Row {
                    spacing: 8
                    Rectangle {
                        width: 10; height: 10; radius: 5; anchors.verticalCenter: parent.verticalCenter
                        color: root.estado ? root.nivelColor(root.estado.valoracion ? root.estado.valoracion.nivel : "") : "#f85149"
                    }
                    Text {
                        color: "#ddd"; width: 330; elide: Text.ElideRight
                        text: !sock.connected ? "ghostd no responde"
                            : (root.estado && root.estado.valoracion ? root.texto(root.estado.valoracion.mensaje_id) : "Iniciando…")
                    }
                }
                Text {
                    color: "#aaa"; font.pixelSize: 11; width: 350; elide: Text.ElideRight
                    visible: !!(root.estado && root.estado.observacion)
                    text: root.estado && root.estado.observacion
                        ? "Captura: " + root.estado.observacion.estado
                          + (root.estado.observacion.tipos.length ? " (" + root.estado.observacion.tipos.join(", ") + ")" : "")
                          + " · efecto: " + (root.estado.valoracion ? root.estado.valoracion.efecto_visual : "desconocido")
                          + (root.estado.valoracion && root.estado.valoracion.efecto_estimado ? " (estimado)" : "")
                        : ""
                }
                Text {
                    color: "#aaa"; font.pixelSize: 11; width: 350; elide: Text.ElideRight
                    visible: text !== ""
                    text: root.estado ? root.consumidor(root.estado.observacion) : ""
                }
                Text {
                    color: "#d29922"; font.pixelSize: 11; width: 350; wrapMode: Text.WordWrap
                    visible: text !== ""
                    text: root.estado && root.estado.reactivar_disponible
                        ? "La actividad de captura no puede determinarse por completo. Reactivar el auto-ocultado: ghostctl reactivar"
                        : (root.estado ? root.motivo(root.estado.visibilidad) : "")
                }
                Text {
                    color: "#777"; font.pixelSize: 10
                    text: "Ocultar no excluye de la captura · ghostctl ocultar | mostrar"
                }
            }
        }
    }
}
