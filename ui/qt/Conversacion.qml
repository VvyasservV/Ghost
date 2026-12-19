import QtQuick
import QtQuick.Controls.Basic
import "Local.js" as Local

Column {
    id: chat
    required property var estado
    required property bool reducirMovimiento
    signal solicitar(string orden)
    signal cerrar()
    readonly property bool activa: !!estado && estado.privacidad === "activa"
    property bool claro: false
    readonly property color tinta: claro ? "#1c1c1e" : "#f4f4f1"
    readonly property color suave: claro ? "#3a3a3c" : "#d4d4cf"
    readonly property color acento: claro ? "#1c1c1e" : "#ecece8"
    readonly property color avisoColor: claro ? "#8a6514" : "#e3cfa3"
    function capa(a) { return claro ? Qt.rgba(0, 0, 0, a) : Qt.rgba(1, 1, 1, a) }
    // Ancho que pide el chat: el del texto más largo (pregunta, respuesta o lo que se está
    // escribiendo) sin partir. El panel lo acota; si no cabe, el texto se parte y crece en alto.
    property real anchoTexto: 0
    readonly property real anchoDeseado: Math.max(anchoTexto + 40, medidaEditor.advanceWidth + 130)
    TextMetrics { id: medidaEditor; font.pixelSize: 13; text: editor.text }
    TextMetrics { id: medidaMensaje; font.pixelSize: 14 }
    function medir(t) { medidaMensaje.text = t; anchoTexto = Math.max(anchoTexto, medidaMensaje.advanceWidth) }
    spacing: 12
    Keys.onEscapePressed: cerrar()
    onVisibleChanged: if (!visible) focus = false

    component Texto: Text {
        font.pixelSize: 13
        color: chat.suave
        style: Text.Outline
        styleColor: (chat.claro ? "#66ffffff" : "#59000000")
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
    }
    component Accion: Button {
        id: boton
        property bool primaria: false
        property bool sugerencia: false
        implicitHeight: 34
        implicitWidth: contenido.implicitWidth + 20
        hoverEnabled: true
        scale: pressed ? 0.97 : 1
        Behavior on scale { enabled: !chat.reducirMovimiento; NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
        background: Rectangle {
            radius: 10
            color: !boton.enabled ? chat.capa(0.08) : boton.primaria ? (boton.hovered ? (chat.claro ? "#000000" : "#ffffff") : chat.acento)
                : boton.hovered ? chat.capa(0.18) : boton.sugerencia ? chat.capa(0.10) : "transparent"
            border.color: boton.visualFocus ? chat.acento : "transparent"
            Behavior on color { enabled: !chat.reducirMovimiento; ColorAnimation { duration: 120 } }
        }
        contentItem: Texto {
            id: contenido
            text: boton.text
            font.weight: boton.sugerencia ? Font.Normal : Font.DemiBold
            horizontalAlignment: boton.sugerencia ? Text.AlignLeft : Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            color: !boton.enabled ? chat.capa(0.6) : boton.primaria ? (chat.claro ? "#f4f4f1" : "#141414") : boton.sugerencia ? chat.tinta : chat.acento
        }
        leftPadding: 10
        rightPadding: 10
    }

    Rectangle { width: parent.width; height: 1; color: chat.capa(0.15) }
    Row {
        width: parent.width
        Texto {
            width: parent.width - pausa.width
            anchors.verticalCenter: parent.verticalCenter
            text: chat.activa ? "Chat local · Sin IA conectada" : "Privacidad en pausa"
            color: chat.activa ? chat.suave : chat.avisoColor
            font.pixelSize: 12
        }
        Accion {
            id: pausa
            text: chat.activa ? "Pausar y borrar" : "Reanudar"
            enabled: !!chat.estado
            onClicked: chat.solicitar(chat.activa ? "pausar_privacidad" : "reanudar_privacidad")
        }
    }
    Texto {
        visible: !chat.activa
        width: parent.width
        text: "Se borraron el chat y el borrador. Al reanudar empezarás una conversación vacía."
    }
    // Al pausar o perder el Core se destruye también el historial de deshacer del editor.
    Loader {
        width: parent.width
        active: chat.activa
        visible: active
        sourceComponent: Component {
            Column {
                id: hilo
                spacing: 12
                function enviar(pregunta, sugerencia) {
                    const texto = pregunta.trim()
                    if (!texto || !chat.activa) return
                    const respuesta = Local.respuesta(texto, chat.estado)
                    if (mensajes.count >= 12) mensajes.remove(0)
                    mensajes.append({ pregunta: texto, respuesta: respuesta })
                    if (!sugerencia) editor.text = ""
                    Qt.callLater(function() { if (lista) lista.positionViewAtEnd() })
                }
                ListModel { id: mensajes }
                Column {
                    width: parent.width
                    visible: mensajes.count === 0
                    spacing: 6
                    Texto {
                        text: "¿Qué quieres comprobar?"
                        color: chat.tinta
                        font.pixelSize: 19
                        font.weight: Font.DemiBold
                        bottomPadding: 6
                    }
                    Repeater {
                        model: ["¿Estoy compartiendo pantalla?", "¿Está activo el parche?", "¿Qué puede detectar Ghost?"]
                        Accion {
                            required property string modelData
                            text: modelData
                            sugerencia: true
                            width: hilo.width
                            onClicked: hilo.enviar(text, true)
                        }
                    }
                }
                ListView {
                    id: lista
                    visible: count > 0
                    width: parent.width
                    height: Math.min(Math.max(contentHeight, 40), 380)
                    clip: true
                    spacing: 18
                    model: mensajes
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar {}
                    delegate: Column {
                        required property string pregunta
                        required property string respuesta
                        width: lista.width - 8
                        spacing: 10
                        Component.onCompleted: { chat.medir(pregunta); chat.medir(respuesta) }
                        Rectangle {
                            anchors.right: parent.right
                            width: Math.min(parent.width - 22, preguntaTexto.implicitWidth + 24)
                            height: preguntaTexto.height + 16
                            radius: 13
                            color: chat.capa(0.16)
                            Texto {
                                id: preguntaTexto
                                x: 12; y: 8
                                width: parent.width - 24
                                text: pregunta
                                color: chat.tinta
                            }
                        }
                        Texto {
                            text: respuesta
                            width: parent.width
                            color: chat.tinta
                            lineHeight: 1.23
                            font.pixelSize: 14
                        }
                    }
                }
                Rectangle {
                    width: parent.width
                    height: 54; radius: 14
                    color: (chat.claro ? Qt.rgba(1, 1, 1, 0.35) : Qt.rgba(0, 0, 0, 0.2))
                    border.color: editor.activeFocus ? chat.acento : chat.capa(0.25)
                    TextField {
                        id: editor
                        x: 12; width: enviar.x - 20; height: parent.height
                        background: null
                        color: chat.tinta
                        placeholderTextColor: chat.capa(0.7)
                        placeholderText: "Pregunta sobre la captura…"
                        Accessible.name: "Pregunta local"
                        selectByMouse: true
                        maximumLength: 600
                        font.pixelSize: 13
                        leftPadding: 0; rightPadding: 0
                        selectionColor: chat.capa(0.4)
                        onAccepted: if (!inputMethodComposing) hilo.enviar(text)
                    }
                    Accion {
                        id: enviar
                        anchors.right: parent.right; anchors.rightMargin: 9
                        anchors.verticalCenter: parent.verticalCenter
                        primaria: true
                        enabled: editor.text.trim().length > 0
                        text: "Enviar"
                        onClicked: hilo.enviar(editor.text)
                    }
                }
                Row {
                    width: parent.width
                    Texto {
                        width: parent.width - borrar.width
                        anchors.verticalCenter: parent.verticalCenter
                        font.pixelSize: 12
                        text: "Solo en memoria de esta sesión"
                    }
                    Accion {
                        id: borrar
                        text: "Limpiar"
                        enabled: mensajes.count > 0 || editor.text.length > 0
                        onClicked: { mensajes.clear(); editor.text = ""; chat.anchoTexto = 0 }
                    }
                }
            }
        }
    }
}
