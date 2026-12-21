import QtQuick
import QtQuick.Controls.Basic

Column {
    id: vista
    property var panel
    property string fuente: "sistema"
    property string fase: "lista"
    property string aviso: ""
    property bool nube: false
    property bool automatico: false
    property bool fuentes: false
    property bool pendiente: false
    property bool avisoIA: false
    // Lo que se quería hacer cuando faltaba aceptar el aviso.
    property var alAceptar: null
    function conGemini(accion) {
        if (gemini.confirmado) accion()
        else { alAceptar=accion; avisoIA=true }
    }
    property string respuestaIA: ""
    property string preguntaIA: ""
    property string siguiente: ""
    function preguntar(frase) {
        if (!activa || !visible || !frase.trim() || pendiente) return
        pendiente = gemini.consultar(frase,false,fuentes,false,"")
        if (pendiente) {
            preguntaIA=frase
            respuestaIA="Consultando a Gemini…"
        } else aviso="No se pudo iniciar la consulta."
    }
    function cancelar() {
        esperaAuto.stop()
        siguiente=""
        if (pendiente) gemini.cancelar()
        pendiente=false
        respuestaIA=""
        preguntaIA=""
    }
    Timer {
        id: esperaAuto
        interval: 3500
        onTriggered: {
            if (!vista.automatico || !vista.siguiente || vista.pendiente) return
            const turno=vista.siguiente
            vista.siguiente=""
            vista.preguntar(turno)
        }
    }
    Component.onDestruction: cancelar()
    Connections {
        target: gemini
        function onRespuesta(texto) {
            if (!vista.visible || !vista.activa || !vista.pendiente) return
            vista.pendiente=false
            vista.respuestaIA=texto
            respuestaScroll.contentY=0
            if (vista.siguiente && vista.automatico) esperaAuto.restart()
        }
    }
    readonly property bool activa: fase === "cargando" || fase === "escuchando"
    readonly property color tinta: panel ? panel.tinta : "white"
    readonly property color menta: panel && panel.claro ? "#005945" : "#a2f2d5"
    readonly property color velo: panel && panel.claro ? "#b8fffefa" : "#ac101719"
    spacing: 10
    function parar() {
        cancelar()
        automatico=false
        fuentes=false
        nube=false
        avisoIA=false
        alAceptar=null
        fase = "lista"
        panel.voz.detener()
        turnos.clear()
        aviso = ""
    }
    Connections {
        target: vista.panel ? vista.panel.voz : null
        function onEvento(datos) {
            if (!vista.activa) return
            if (datos.tipo === "escuchando") vista.fase = datos.tipo
            if (datos.tipo === "turno") {
                const seguir = lista.atYEnd || turnos.count === 0
                if (turnos.count >= 30) turnos.remove(0)
                turnos.append({origen: datos.canal, idioma: datos.idioma, frase: datos.texto})
                if (vista.automatico && datos.canal === "sistema" &&
                    /[¿?]|^(qué|cómo|por qué|dónde|cuál|cuéntame|explica|describe|what|why|how|can you|tell me|explain)\b/i.test(datos.texto.trim())) {
                    if (vista.pendiente || esperaAuto.running) vista.siguiente=datos.texto
                    else vista.preguntar(datos.texto)
                }
                if (seguir) { lista.forceLayout(); lista.positionViewAtEnd() }
            }
            if (datos.tipo === "retraso") vista.aviso = "Audio acumulado. Se omitió un turno."
            if (datos.tipo === "error") {
                vista.parar()
                vista.aviso = ({fuente:"No llega audio. Comprueba la fuente seleccionada.",
                    clave:"Falta la clave de Gemini o el llavero está bloqueado.",
                    gemini:"Gemini no pudo transcribir. Revisa la conexión y la cuota o elige Local.",
                    aviso:"Acepta antes el aviso de Gemini.",
                    version:"Reinicia Ghost para actualizar el núcleo.",
                    cerrando:"Espera a que cierre la sesión anterior.",
                    pausa:"Privacidad en pausa.", conexion:"Se perdió la conexión con Ghost."})[datos.motivo]
                    || "No se pudo iniciar la transcripción. Revisa el motor local."
            }
        }
    }
    component Texto: Text {
        textFormat: Text.PlainText
        color: vista.tinta
        font.pixelSize: 13
        wrapMode: Text.Wrap
        style: Text.Outline
        styleColor: vista.panel ? vista.panel.contorno : "transparent"
    }
    component Accion: Button {
        id: boton
        property bool elegida: false
        implicitHeight: 34
        scale: down ? 0.97 : 1
        Behavior on scale { enabled: vista.panel && !vista.panel.reducirMovimiento; NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
        background: Rectangle {
            radius: 10
            color: boton.elegida ? vista.menta : vista.velo
            border.color: boton.visualFocus || boton.hovered ? vista.tinta : "transparent"
        }
        contentItem: Text {
            text: boton.text
            color: boton.elegida ? (vista.panel && vista.panel.claro ? "white" : "#092e24") : vista.tinta
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            font.pixelSize: 13; font.weight: Font.DemiBold
        }
    }
    Rectangle { width: parent.width; height: 1; color: vista.panel ? vista.panel.capa(.2) : "transparent" }
    Row {
        width: parent.width
        spacing: 8
        Rectangle {
            width: 8; height: 8; radius: 4; anchors.verticalCenter: parent.verticalCenter
            color: vista.activa ? "#f58071" : vista.menta
        }
        Texto {
            width: parent.width-16
            font.pixelSize: 15; font.weight: Font.DemiBold
            text: vista.fase==="cargando" ? "Preparando audio…" : vista.activa ?
                (vista.nube ? "Gemini · " : "Local · ") + ({sistema:"Sistema",micro:"Micrófono",ambos:"Ambos canales"})[vista.fuente] : (vista.nube ? "Transcripción · Gemini" : "Transcripción local")
        }
    }
    Row {
        visible: !vista.activa
        width: parent.width
        spacing: 5
        Repeater {
            model: ["Sistema","Micrófono","Ambos"]
            Accion {
                property string canal: ["sistema","micro","ambos"][index]
                width: (vista.width-10)/3
                text: modelData
                elegida: vista.fuente===canal
                onClicked: vista.fuente=canal
            }
        }
    }
    Row {
        width: parent.width
        visible: !vista.activa
        spacing: 5
        Accion { width: (vista.width-5)/2; text: "Audio local"; elegida: !vista.nube; onClicked: vista.nube=false }
        Accion { width: (vista.width-5)/2; text: "Audio a Gemini"; elegida: vista.nube; onClicked: vista.conGemini(() => { vista.nube=true }) }
    }
    Texto {
        width: parent.width
        visible: !vista.activa
        text: ({sistema:"Se transcribirá todo el sonido del sistema, incluidas las notificaciones.",
                micro:"Se transcribirá el micrófono predeterminado.",
                ambos:"Sistema y micrófono por separado. Usa audífonos para evitar el eco."})[vista.fuente] + (vista.nube ? " Cada turno se enviará a Google. Pide consentimiento. Puede consumir crédito." : " El audio queda en este equipo.")
    }
    Row {
        width: parent.width
        spacing: 6
        Accion {
            visible: vista.fuente !== "micro"
            text: vista.automatico ? "Auto · Sí" : "Auto · No"
            elegida: vista.automatico
            onClicked: vista.automatico ? (vista.automatico=false, vista.siguiente="") : vista.conGemini(() => { vista.automatico=true; vista.siguiente="" })
        }
        Accion {
            text: vista.fuentes ? "Con fuentes ✓" : "Incluir fuentes"
            elegida: vista.fuentes
            onClicked: vista.fuentes=!vista.fuentes
        }
    }
    Texto {
        width: parent.width; font.pixelSize: 12
        text: (vista.automatico && vista.fuente !== "micro" ? "Auto envía a Gemini preguntas detectadas en Sistema" : "Responder envía a Gemini el turno elegido") +
              " y tu plantilla" + (vista.fuentes ? ", con extractos de fuentes activas." : ".") + " Puede consumir crédito."
    }
    Loader {
        width: parent.width
        active: vista.avisoIA
        visible: active
        sourceComponent: AvisoGemini {
            texto: Component { Texto {} }
            boton: Component { Accion { leftPadding: 12; rightPadding: 12 } }
            onAceptado: { const f=vista.alAceptar; vista.alAceptar=null; vista.avisoIA=false; if (f) f() }
            onCerrado: { vista.alAceptar=null; vista.avisoIA=false }
        }
    }
    ListModel { id: turnos }
    ListView {
        id: lista
        visible: vista.activa
        width: parent.width; height: vista.respuestaIA.length ? 126 : 180; spacing: 7; clip: true
        model: turnos
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        Texto {
            anchors.centerIn: parent; visible: !turnos.count
            text: vista.fase==="cargando" ? "Cargando el modelo local…" : "Esperando voz…"
        }
        delegate: Rectangle {
            width: lista.width-8; height: contenido.height+16; radius: 10
            color: vista.velo
            Column {
                id: contenido
                x: 11; y: 8; width: parent.width-22; spacing: 4
                Texto {
                    font.pixelSize: 11; font.weight: Font.DemiBold
                    color: origen==="micro" ? vista.menta : vista.tinta
                    text: (origen==="micro" ? "MICRÓFONO" : "SISTEMA") + "  ·  " + idioma.toUpperCase() + (["es","en"].includes(idioma) ? "" : "  ·  Revisar idioma")
                }
                Texto { width: parent.width; font.pixelSize: 15; text: frase }
                Accion {
                    width: parent.width
                    enabled: !vista.pendiente
                    text: "Responder con Gemini"
                    onClicked: { const f=frase; vista.conGemini(() => vista.preguntar(f)) }
                }
            }
        }
    }
    Flickable {
        id: respuestaScroll
        visible: vista.respuestaIA.length > 0
        width: parent.width; height: Math.min(184, salida.height)
        clip: true
        contentHeight: salida.height
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        Column {
            id: salida; width: parent.width-10; spacing: 6
            Texto { width: parent.width; color: vista.menta; text: vista.preguntaIA }
            Texto { width: parent.width; font.pixelSize: 15; text: vista.respuestaIA }
        }
    }
    Accion {
        visible: vista.respuestaIA.length > 0
        width: parent.width
        text: vista.pendiente ? "Cancelar respuesta" : vista.siguiente.length ? "Responder siguiente pregunta" : "Cerrar respuesta"
        onClicked: {
            const prox=vista.pendiente ? "" : vista.siguiente
            vista.cancelar()
            if (prox) vista.preguntar(prox)
        }
    }
    Texto { width: parent.width; visible: text.length>0; text: vista.aviso; color: vista.panel ? vista.panel.avisoColor : "white" }
    Accion {
        width: parent.width
        elegida: !vista.activa
        text: vista.activa ? "Detener y borrar" : "Iniciar transcripción"
        onClicked: {
            if (vista.activa) { vista.parar(); return }
            if (!vista.panel.estado || vista.panel.estado.privacidad!=="activa") return
            vista.aviso=""
            vista.fase="cargando"
            vista.panel.voz.iniciar(vista.fuente,vista.nube)
        }
    }
    Texto {
        visible: vista.activa; width: parent.width; font.pixelSize: 12
        text: "Cerrar u ocultar detiene la sesión y borra el texto."
    }
}
