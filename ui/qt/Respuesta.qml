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

    // Etiquetas de las fases de Técnico con los colores del diff: escribir en verde,
    // borrar o cambiar en rojo suave, la pausa en ámbar y la prueba en gris.
    function tonoEtiqueta(e) {
        if (e === "ESCRIBE") return "verde"
        if (e.startsWith("BORRA") || e === "CAMBIA") return "rojo"
        if (e === "PAUSA") return "ambar"
        return "gris"
    }
    component Etiqueta: Rectangle {
        property string nombre: ""
        readonly property string tono: raiz.tonoEtiqueta(nombre)
        visible: nombre.length > 0
        width: visible ? rotulo.implicitWidth + 12 : 0
        height: visible ? 18 : 0
        radius: 5
        color: tono === "verde" ? Qt.rgba(46/255, 160/255, 67/255, raiz.claro ? 0.16 : 0.26)
             : tono === "rojo" ? Qt.rgba(248/255, 81/255, 73/255, raiz.claro ? 0.14 : 0.24)
             : tono === "ambar" ? Qt.rgba(239/255, 159/255, 39/255, raiz.claro ? 0.18 : 0.24)
             : raiz.capa(0.10)
        Text {
            id: rotulo
            anchors.centerIn: parent
            text: parent.nombre
            textFormat: Text.PlainText
            font.pixelSize: 11; font.weight: Font.DemiBold; font.letterSpacing: 0.4
            font.family: "JetBrains Mono"
            color: parent.tono === "verde" ? (raiz.claro ? "#1a7f37" : "#7ee2a0")
                 : parent.tono === "rojo" ? (raiz.claro ? "#b42318" : "#ff9b94")
                 : parent.tono === "ambar" ? (raiz.claro ? "#8a5a00" : "#f5c46b")
                 : raiz.suave
        }
    }
    // En modo Técnico llegan ya troceados por fase (Formato::fases), con diff incluidos.
    property var bloquesFijos: null
    readonly property var bloques: bloquesFijos ? bloquesFijos : texto.length ? formato.bloques(texto, claro) : []

    Repeater {
        model: raiz.bloques
        delegate: Loader {
            required property var modelData
            width: raiz.width
            sourceComponent: modelData.tipo === "codigo" ? codigo : modelData.tipo === "diff" ? diferencias : prosa
            onLoaded: item.datos = modelData
        }
    }

    Component {
        id: prosa
        Column {
            property var datos: ({})
            width: parent ? parent.width : 0
            spacing: 6
            Etiqueta { nombre: parent.datos.etiqueta || "" }
            Text {
                width: parent.width
                text: parent.datos.html || ""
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
                Row {
                    x: 12; anchors.verticalCenter: parent.verticalCenter
                    spacing: 8
                    Etiqueta { nombre: caja.datos.etiqueta || ""; anchors.verticalCenter: parent.verticalCenter }
                    Text {
                        anchors.verticalCenter: parent.verticalCenter
                        text: caja.datos.lenguaje || "código"
                        textFormat: Text.PlainText
                        color: raiz.suave
                        font.pixelSize: 11; font.family: "JetBrains Mono"
                    }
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
                    // Sin ligaduras: «!=» y «==» se ven tal cual se teclean, no como ≠ o ═.
                    font.features: { "liga": 0, "calt": 0, "dlig": 0 }
                    font.pixelSize: 13
                    lineHeight: 1.18
                }
            }
        }
    }

    // Diff de una fase: «-» con tinte rojo suave, «+» con tinte verde suave. «Copiar» copia
    // el código resultante (sin las líneas borradas). Las líneas largas se desplazan dentro.
    Component {
        id: diferencias
        Rectangle {
            id: marco
            property var datos: ({})
            property bool copiado: false
            readonly property real anchoLinea: Math.max(vistaDiff.width, filasDiff.implicitWidth)
            width: parent ? parent.width : 0
            height: 32 + vistaDiff.height + 10
            radius: 10
            color: raiz.claro ? Qt.rgba(1, 1, 1, 0.62) : Qt.rgba(10/255, 12/255, 16/255, 0.55)
            border.color: raiz.capa(0.14)
            Row {
                x: 12; y: 0; height: 32
                spacing: 8
                Etiqueta { nombre: marco.datos.etiqueta || ""; anchors.verticalCenter: parent.verticalCenter }
                Text {
                    anchors.verticalCenter: parent.verticalCenter
                    text: marco.datos.lenguaje || "diff"
                    textFormat: Text.PlainText
                    color: raiz.suave
                    font.pixelSize: 11; font.family: "JetBrains Mono"
                }
            }
            Button {
                id: copiarDiff
                anchors.right: parent.right; anchors.rightMargin: 4
                y: 3
                implicitHeight: 26
                Accessible.name: "Copiar el código resultante"
                scale: down ? 0.97 : 1
                Behavior on scale { enabled: !raiz.reducirMovimiento; NumberAnimation { duration: 120; easing.type: Easing.OutQuint } }
                leftPadding: 10; rightPadding: 10
                background: Rectangle { radius: 7; color: copiarDiff.hovered ? raiz.capa(0.16) : raiz.capa(0.08); border.color: copiarDiff.visualFocus ? raiz.tinta : "transparent" }
                contentItem: Text {
                    text: marco.copiado ? "Copiado ✓" : "Copiar"
                    textFormat: Text.PlainText
                    color: raiz.tinta
                    font.pixelSize: 12; font.weight: Font.DemiBold
                    verticalAlignment: Text.AlignVCenter
                }
                onClicked: if (formato.copiar(marco.datos.crudo || "")) { marco.copiado = true; reinicioDiff.restart() }
                Timer { id: reinicioDiff; interval: 1200; onTriggered: marco.copiado = false }
            }
            Rectangle { y: 32; width: parent.width; height: 1; color: raiz.capa(0.10) }
            Flickable {
                id: vistaDiff
                x: 1; y: 37
                width: parent.width - 2
                height: filasDiff.height + (barraDiff.visible ? 10 : 0)
                contentWidth: marco.anchoLinea
                contentHeight: filasDiff.height
                flickableDirection: Flickable.HorizontalFlick
                boundsBehavior: Flickable.StopAtBounds
                clip: true
                ScrollBar.horizontal: ScrollBar { id: barraDiff; policy: vistaDiff.contentWidth > vistaDiff.width ? ScrollBar.AlwaysOn : ScrollBar.AlwaysOff }
                Column {
                    id: filasDiff
                    Repeater {
                        model: marco.datos.lineas || []
                        delegate: Rectangle {
                            required property var modelData
                            width: marco.anchoLinea
                            height: linea.implicitHeight + 2
                            color: modelData.signo === "+" ? Qt.rgba(46/255, 160/255, 67/255, raiz.claro ? 0.16 : 0.24)
                                 : modelData.signo === "-" ? Qt.rgba(248/255, 81/255, 73/255, raiz.claro ? 0.14 : 0.22) : "transparent"
                            Text {
                                id: linea
                                x: 10; y: 1
                                text: "<span style=\"color:" + (modelData.signo === "+" ? (raiz.claro ? "#1a7f37" : "#7ee2a0") : modelData.signo === "-" ? (raiz.claro ? "#b42318" : "#ff9b94") : raiz.suave)
                                      + "\">" + (modelData.signo === " " ? "&nbsp;" : modelData.signo) + "</span>&nbsp;&nbsp;" + modelData.html
                                textFormat: Text.RichText
                                wrapMode: Text.NoWrap
                                color: raiz.tinta
                                font.family: "JetBrains Mono"
                                font.weight: Font.Medium
                                // Sin ligaduras: «!=» y «==» se ven tal cual se teclean, no como ≠ o ═.
                                font.features: { "liga": 0, "calt": 0, "dlig": 0 }
                                font.pixelSize: 13
                                rightPadding: 12
                            }
                        }
                    }
                }
            }
        }
    }
}
