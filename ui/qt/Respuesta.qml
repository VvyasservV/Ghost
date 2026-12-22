import QtQuick
import QtQuick.Controls.Basic

// Respuesta de Gemini ya troceada por Formato (C++): texto enriquecido sin recursos
// externos y bloques de código con resaltado, desplazamiento horizontal y copia.
Column {
    id: raiz
    property string texto: ""
    property bool claro: false
    property bool reducirMovimiento: false
    property real tamano: 15
    // Sobre una superficie opaca el contorno sobra y emborrona el texto.
    property bool contorno: true
    property real interlineado: 1.22
    property color colorContorno: claro ? "#66ffffff" : "#59000000"
    readonly property color tinta: claro ? "#1c1c1e" : "#f4f4f1"
    readonly property color suave: claro ? "#3a3a3c" : "#d4d4cf"
    function capa(a) { return claro ? Qt.rgba(0, 0, 0, a) : Qt.rgba(1, 1, 1, a) }
    spacing: 10
    readonly property var bloques: texto.length ? formato.bloques(texto, claro) : []

    Repeater {
        model: raiz.bloques
        delegate: Loader {
            required property var modelData
            width: raiz.width
            sourceComponent: modelData.tipo === "codigo" ? codigo : prosa
            onLoaded: item.datos = modelData
        }
    }

    Component {
        id: prosa
        Text {
            property var datos: ({})
            width: parent ? parent.width : 0
            text: datos.html || ""
            textFormat: Text.RichText
            wrapMode: Text.Wrap
            color: raiz.tinta
            linkColor: raiz.tinta
            font.pixelSize: raiz.tamano
            lineHeight: raiz.interlineado
            // Contorno: se lee sobre lo que haya detrás del fondo translúcido.
            style: raiz.contorno ? Text.Outline : Text.Normal
            styleColor: raiz.colorContorno
        }
    }

    Component {
        id: codigo
        Rectangle {
            id: caja
            property var datos: ({})
            property bool copiado: false
            width: parent ? parent.width : 0
            height: cabecera.height + desliza.height + 8
            radius: 10
            // Modo HUD: tinte justo para leer el código sin tapar el editor de debajo.
            color: raiz.claro ? Qt.rgba(1, 1, 1, 0.62) : Qt.rgba(10/255, 12/255, 16/255, 0.55)
            border.color: raiz.capa(0.14)
            Item {
                id: cabecera
                width: parent.width; height: 32
                Text {
                    x: 12; anchors.verticalCenter: parent.verticalCenter
                    text: caja.datos.lenguaje || "código"
                    textFormat: Text.PlainText
                    color: raiz.suave
                    font.pixelSize: 11; font.family: "JetBrains Mono"
                }
                Button {
                    id: copiar
                    anchors.right: parent.right; anchors.rightMargin: 4
                    anchors.verticalCenter: parent.verticalCenter
                    implicitHeight: 26
                    hoverEnabled: true
                    Accessible.name: "Copiar código"
                    scale: down ? 0.97 : 1
                    Behavior on scale { enabled: !raiz.reducirMovimiento; NumberAnimation { duration: 120; easing.type: Easing.OutQuint } }
                    leftPadding: 10; rightPadding: 10
                    background: Rectangle {
                        radius: 7
                        color: copiar.hovered ? raiz.capa(0.16) : raiz.capa(0.08)
                        border.color: copiar.visualFocus ? raiz.tinta : "transparent"
                    }
                    contentItem: Text {
                        text: caja.copiado ? "Copiado ✓" : "Copiar"
                        textFormat: Text.PlainText
                        color: raiz.tinta
                        font.pixelSize: 12; font.weight: Font.DemiBold
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                    }
                    onClicked: if (formato.copiar(caja.datos.crudo || "")) { caja.copiado = true; reinicio.restart() }
                    Timer { id: reinicio; interval: 1200; onTriggered: caja.copiado = false }
                }
            }
            Rectangle { y: cabecera.height; width: parent.width; height: 1; color: raiz.capa(0.10) }
            // Las líneas largas no se parten ni desbordan: se desplazan dentro del bloque.
            Flickable {
                id: desliza
                x: 12; y: cabecera.height + 8
                width: parent.width - 24
                height: fuente.height + (barra.visible ? 10 : 0)
                contentWidth: Math.max(width, fuente.implicitWidth)
                contentHeight: fuente.height
                flickableDirection: Flickable.HorizontalFlick
                boundsBehavior: Flickable.StopAtBounds
                clip: true
                ScrollBar.horizontal: ScrollBar { id: barra; policy: desliza.contentWidth > desliza.width ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
                Text {
                    id: fuente
                    text: caja.datos.html || ""
                    textFormat: Text.RichText
                    wrapMode: Text.NoWrap
                    color: raiz.tinta
                    font.family: "JetBrains Mono"
                    font.weight: Font.Medium
                    font.pixelSize: 13
                    lineHeight: 1.18
                }
            }
        }
    }
}
