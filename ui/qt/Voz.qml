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
    property string siguiente: ""
    property string idSiguiente: ""
    property bool usarAudio: false
    function ajustarAudio(si) {
        if (!si) {
            cancelar()
            gemini.descartarClip()
        }
        usarAudio = si
        if (activa) panel.voz.audioAuto(si)
    }
    onFuenteChanged: if (fuente === "micro" && usarAudio) ajustarAudio(false)
    onNubeChanged: if (nube && usarAudio) ajustarAudio(false)
    property bool verTranscripcion: false
    function hora() { return Qt.formatTime(new Date(), "HH:mm") }
    // Feed de lectura: preguntas, intervenciones propias y respuestas, en orden.
    function agregar(datos) {
        if (feed.count >= 40) feed.remove(0, 2)
        datos.visto = vista.panel ? vista.panel.reducirMovimiento : true
        feed.append(datos)
        flujo.seguir(feed.count - 1)
    }
    function preguntar(frase, auto = false, idAudio = "") {
        if (!activa || !visible || !frase.trim() || pendiente) return
        pendiente = gemini.consultar(frase,false,fuentes,false,"",auto, auto && usarAudio ? idAudio : "")
        if (pendiente) {
            agregar({tipo: "pregunta", texto: frase, hora: hora(), envio: "", ok: true, espera: false})
            agregar({tipo: "respuesta", texto: "", hora: "", envio: "", ok: true, espera: true})
        } else aviso="No se pudo iniciar la consulta."
    }
    function cerrarEspera(texto, envio, ok) {
        for (let i = feed.count - 1; i >= 0; --i) {
            const f = feed.get(i)
            if (f.tipo === "respuesta" && f.espera) {
                feed.set(i, {texto: texto, envio: envio, ok: ok, espera: false})
                flujo.seguir(i - 1)
                return
            }
        }
    }
    function cancelar(conservar = false) {
        if (!conservar) gemini.descartarClip()
        idSiguiente=""
        esperaAuto.stop()
        siguiente=""
        if (pendiente) {
            gemini.cancelar()
            cerrarEspera("Consulta cancelada.", "No se confirma ningún envío de contexto.", false)
        }
        pendiente=false
    }
    Timer {
        id: esperaAuto
        interval: 0
        onTriggered: {
            if (!vista.automatico || !vista.siguiente || vista.pendiente) return
            const turno=vista.siguiente
            const id= vista.idSiguiente
            vista.siguiente=""
            vista.idSiguiente=""
            vista.preguntar(turno,true,id)
        }
    }
    Component.onDestruction: {
        cancelar()
        if (vista.panel && vista.panel.voz && vista.usarAudio) vista.panel.voz.audioAuto(false)
    }
    Connections {
        target: gemini
        function onRespuesta(texto, envio, ok) {
            if (!vista.visible || !vista.activa || !vista.pendiente) return
            vista.pendiente=false
            vista.cerrarEspera(texto, envio, ok)
            if (vista.siguiente && vista.automatico) esperaAuto.restart()
        }
        // Hay una fuente activa nueva: el permiso de incluir fuentes se vuelve a pedir.
        function onFuentesCaducadas() { vista.fuentes = false }
    }
    readonly property bool activa: fase === "cargando" || fase === "escuchando"
    readonly property color tinta: panel ? panel.tinta : "white"
    readonly property color menta: panel && panel.claro ? "#005945" : "#a2f2d5"
    readonly property color velo: panel && panel.claro ? "#b8fffefa" : "#ac101719"
    spacing: 10
    function parar() {
        cancelar()
        usarAudio=false
        automatico=false
        fuentes=false
        nube=false
        avisoIA=false
        alAceptar=null
        fase = "lista"
        panel.voz.detener()
        turnos.clear()
        feed.clear()
        verTranscripcion = false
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
                if (seguir) { lista.forceLayout(); lista.positionViewAtEnd() }
                if (datos.canal === "micro") vista.agregar({tipo: "propio", texto: datos.texto, hora: vista.hora(), envio: "", ok: true, espera: false})
            }
            // vivo.py ya comprobó la pregunta y la pausa de 1.5 s.
            if (datos.tipo === "consulta" && vista.automatico) {
                const id = datos.idAudio || ""
                if (vista.pendiente || esperaAuto.running) {
                    vista.siguiente=datos.texto
                    vista.idSiguiente=id
                    if (!id) gemini.descartarClip()
                } else vista.preguntar(datos.texto,true,id)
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
                ambos:"Sistema y micrófono por separado. Usa audífonos para evitar el eco."})[vista.fuente] + (vista.nube ? " Cada turno se enviará a Google. Pide consentimiento. Puede consumir crédito." : (vista.usarAudio ? " Auto puede enviar clips a Google." : " La transcripción se realiza en este equipo."))
    }
    Row {
        width: parent.width
        spacing: 6
        Accion {
            visible: vista.fuente !== "micro"
            text: vista.automatico ? "Auto · Sí" : "Auto · No"
            elegida: vista.automatico
            onClicked: {
                if (vista.automatico) vista.ajustarAudio(false)
                vista.automatico=!vista.automatico
            }
        }
        Accion {
            text: vista.fuentes ? "Con fuentes ✓" : "Incluir fuentes"
            elegida: vista.fuentes
            onClicked: vista.fuentes=!vista.fuentes
        }
    }
    Accion {
        visible: vista.automatico && !vista.nube && vista.fuente !== "micro"
        text: vista.usarAudio ? "Audio del sistema · Sí" : "Enviar audio del sistema a Gemini"
        elegida: vista.usarAudio
        onClicked: {
            if (vista.usarAudio) vista.ajustarAudio(false)
            else vista.conGemini(() => {
                if (vista.automatico && !vista.nube && vista.fuente !== "micro")
                    vista.ajustarAudio(true)
            })
        }
    }
    Texto {
        width: parent.width; font.pixelSize: 12
        text: (vista.automatico && vista.fuente !== "micro" ? "Auto envía a Gemini preguntas detectadas en Sistema" : "Responder envía a Gemini el turno elegido") +
              " y tu plantilla" + (vista.fuentes ? ", con el texto de tus fuentes activas." : ".") + (vista.automatico && !vista.nube && vista.fuente !== "micro" ?
                  (vista.usarAudio ? " Se envían hasta 15 s por consulta, incluidas notificaciones. Si falla el audio se usa texto." :
                   " Solo texto. Para incluir clips de hasta 15 s, pide permiso a los participantes.") : "") + " Puede consumir crédito."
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
    ListModel { id: feed }
    // Transcripción en una línea; al tocarla se despliegan los últimos turnos.
    Rectangle {
        visible: vista.activa
        width: parent.width
        height: linea.height + 14
        radius: 10
        color: vista.panel ? vista.panel.capa(vista.verTranscripcion ? 0.12 : 0.07) : "transparent"
        Row {
            id: linea
            x: 11; y: 7
            width: parent.width - 22
            spacing: 8
            Texto {
                anchors.verticalCenter: parent.verticalCenter
                font.pixelSize: 11; font.weight: Font.DemiBold
                text: !turnos.count ? "" : (turnos.get(turnos.count-1).origen === "micro" ? "TÚ" : "SISTEMA")
                visible: turnos.count > 0
                color: vista.panel ? vista.panel.suave : vista.tinta
            }
            Texto {
                width: parent.width - 120
                anchors.verticalCenter: parent.verticalCenter
                wrapMode: Text.NoWrap
                elide: Text.ElideLeft
                text: turnos.count ? turnos.get(turnos.count-1).frase
                    : vista.fase==="cargando" ? "Cargando el modelo local…" : "Esperando voz…"
                opacity: turnos.count ? 1 : 0.7
            }
        }
        Texto {
            anchors.right: parent.right; anchors.rightMargin: 11
            anchors.verticalCenter: parent.verticalCenter
            font.pixelSize: 12
            visible: turnos.count > 0
            text: vista.verTranscripcion ? "Ocultar" : "Ver " + turnos.count
        }
        MouseArea {
            anchors.fill: parent
            enabled: turnos.count > 0
            onClicked: vista.verTranscripcion = !vista.verTranscripcion
        }
        Accessible.role: Accessible.Button
        Accessible.name: vista.verTranscripcion ? "Ocultar transcripción" : "Ver transcripción"
    }
    ListView {
        id: lista
        visible: vista.activa && vista.verTranscripcion
        width: parent.width; height: Math.min(contentHeight, 200); spacing: 6; clip: true
        model: turnos
        boundsBehavior: Flickable.StopAtBounds
        ScrollBar.vertical: ScrollBar {}
        delegate: Item {
            required property string origen
            required property string idioma
            required property string frase
            width: lista.width - 8
            height: Math.max(fila.height, responder.height) + 8
            Column {
                id: fila
                width: parent.width - responder.width - 8
                spacing: 2
                Texto {
                    font.pixelSize: 11; font.weight: Font.DemiBold
                    color: origen==="micro" ? vista.menta : (vista.panel ? vista.panel.suave : vista.tinta)
                    text: (origen==="micro" ? "TÚ" : "SISTEMA") + "  ·  " + idioma.toUpperCase() + (["es","en"].includes(idioma) ? "" : "  ·  Revisar idioma")
                }
                Texto { width: parent.width; font.pixelSize: 14; text: frase }
            }
            Accion {
                id: responder
                anchors.right: parent.right
                enabled: !vista.pendiente
                text: "Responder"
                Accessible.name: "Responder con Gemini a este turno"
                leftPadding: 12; rightPadding: 12
                onClicked: { const f=frase; vista.conGemini(() => vista.preguntar(f)) }
            }
        }
    }
    // Feed de lectura. Solo sigue al final si ya estabas ahí; si subiste a leer, avisa.
    Item {
        visible: vista.activa && feed.count > 0
        width: parent.width
        height: flujo.height
        ListView {
            id: flujo
            width: parent.width
            height: Math.min(contentHeight, vista.panel ? Math.max(180, vista.panel.altoMaximo - 330) : 360)
            clip: true
            spacing: 14
            model: feed
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            property bool nuevas: false
            readonly property bool alFinal: atYEnd || contentHeight <= height + 4
            onAtYEndChanged: if (atYEnd) nuevas = false
            // Lleva a la vista el principio del elemento i (la pregunta y el inicio de su respuesta).
            function seguir(i) {
                const estaba = alFinal || count <= 2
                Qt.callLater(function() {
                    if (estaba) { flujo.forceLayout(); flujo.positionViewAtIndex(Math.max(0, i), ListView.Beginning); flujo.nuevas = false }
                    else flujo.nuevas = true
                })
            }
            delegate: Item {
                id: elemento
                required property int index
                required property string tipo
                required property string texto
                required property string hora
                required property string envio
                required property bool ok
                required property bool espera
                required property bool visto
                width: flujo.width - 10
                height: contenido.height
                // Entrada única: aparece y sube 6 px en 180 ms. Sin movimiento si se pidió reducirlo.
                property real aparicion: visto ? 1 : 0
                opacity: aparicion
                transform: Translate { y: (1 - elemento.aparicion) * 6 }
                NumberAnimation on aparicion {
                    running: !elemento.visto
                    to: 1; duration: 180; easing.type: Easing.OutQuint
                    onFinished: feed.setProperty(elemento.index, "visto", true)
                }
                Column {
                    id: contenido
                    width: parent.width
                    spacing: 6
                    // Pregunta detectada o elegida.
                    Rectangle {
                        visible: elemento.tipo === "pregunta"
                        width: Math.min(parent.width, pregunta.implicitWidth + 22)
                        height: visible ? pregunta.height + 12 : 0
                        radius: 9
                        color: vista.panel ? vista.panel.capa(0.10) : "transparent"
                        Texto {
                            id: pregunta
                            x: 11; y: 6
                            width: Math.min(implicitWidth, contenido.width - 22)
                            font.pixelSize: 13
                            color: vista.menta
                            text: elemento.texto
                        }
                    }
                    // Lo que dijiste tú por el micrófono, a la derecha y más tenue.
                    Texto {
                        visible: elemento.tipo === "propio"
                        width: parent.width
                        horizontalAlignment: Text.AlignRight
                        font.pixelSize: 13
                        opacity: 0.72
                        text: "Tú · " + elemento.texto
                    }
                    Texto {
                        visible: elemento.tipo === "respuesta" && elemento.espera
                        font.pixelSize: 13
                        opacity: 0.75
                        text: "Consultando a Gemini…"
                    }
                    Loader {
                        width: parent.width
                        active: elemento.tipo === "respuesta" && !elemento.espera
                        visible: active
                        sourceComponent: Respuesta {
                            texto: elemento.texto
                            claro: vista.panel ? vista.panel.claro : false
                            reducirMovimiento: vista.panel ? vista.panel.reducirMovimiento : true
                        }
                    }
                    Texto {
                        visible: elemento.tipo === "respuesta" && !elemento.espera && elemento.envio.length > 0
                        width: parent.width
                        font.pixelSize: 11
                        opacity: 0.7
                        color: elemento.ok ? vista.tinta : (vista.panel ? vista.panel.avisoColor : vista.tinta)
                        text: elemento.envio
                    }
                }
            }
        }
        Button {
            id: avisoNuevas
            visible: flujo.nuevas
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: flujo.bottom; anchors.bottomMargin: 8
            implicitHeight: 30
            leftPadding: 14; rightPadding: 14
            hoverEnabled: true
            scale: down ? 0.97 : 1
            Behavior on scale { enabled: vista.panel && !vista.panel.reducirMovimiento; NumberAnimation { duration: 120; easing.type: Easing.OutQuint } }
            background: Rectangle {
                radius: 15
                color: vista.menta
                border.color: avisoNuevas.visualFocus ? vista.tinta : "transparent"
            }
            contentItem: Text {
                text: "Nueva respuesta ↓"
                textFormat: Text.PlainText
                color: vista.panel && vista.panel.claro ? "white" : "#092e24"
                font.pixelSize: 12; font.weight: Font.DemiBold
                verticalAlignment: Text.AlignVCenter
            }
            onClicked: { flujo.positionViewAtEnd(); flujo.nuevas = false }
        }
    }
    Accion {
        visible: vista.pendiente || vista.siguiente.length > 0
        width: parent.width
        text: vista.pendiente ? "Cancelar respuesta" : "Responder siguiente pregunta"
        onClicked: {
            const prox=vista.pendiente ? "" : vista.siguiente
            const id=vista.idSiguiente
            vista.cancelar(!!prox)
            if (prox) vista.preguntar(prox,true,id)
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
            if (vista.usarAudio && vista.automatico) vista.panel.voz.audioAuto(true)
        }
    }
    Texto {
        visible: vista.activa; width: parent.width; font.pixelSize: 12
        text: "Cerrar u ocultar detiene la sesión y borra el texto."
    }
}
