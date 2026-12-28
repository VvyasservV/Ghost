import QtQuick
import QtQuick.Controls.Basic
import QtCore
import "Local.js" as Local

Column {
    id: chat
    required property var contexto
    required property var lectura
    function limpiarLectura() {
        if (lectura) lectura.cancelar()
        revision.active = false
    }
    onGestionChanged: if (gestion) limpiarLectura()
    Component.onDestruction: if (lectura) lectura.cancelar()
    property bool gestion: false
    property bool nube: false
    property bool fuentesIA: false
    // La misma preferencia que en Voz; activar fuentes nuevas no la apaga.
    Settings { category: "gemini"; property alias incluirFuentes: chat.fuentesIA }
    property bool avisoIA: false
    function desconectar() {
        if (historial.item) historial.item.cancelarIA()
        nube = false
        avisoIA = false
    }
    onActivaChanged: if (!activa) { desconectar(); limpiarLectura(); gestion=false; borrador=""; anchoTexto=0 }
    required property var estado
    required property bool reducirMovimiento
    // Alto máximo de la ventana; el hilo desplaza por dentro a partir de ahí.
    property real altoMaximo: 700
    signal solicitar(string orden)
    signal cerrar()
    signal pedirTeclado(Item campo)
    signal soltarTeclado()
    // El campo en el que se escribiría ahora mismo: la revisión, una nota abierta o la pregunta.
    function campoVisible() {
        if (revision.active) return revision.item.campo
        if (gestion) return gestor.item ? gestor.item.campoVisible() : null
        return historial.visible && historial.item ? historial.item.campo : null
    }
    readonly property bool activa: !!estado && estado.privacidad === "activa"
    property bool claro: false
    readonly property color tinta: claro ? "#1c1c1e" : "#f4f4f1"
    readonly property color suave: claro ? "#3a3a3c" : "#d4d4cf"
    readonly property color acento: claro ? "#1c1c1e" : "#ecece8"
    readonly property color avisoColor: claro ? "#8a6514" : "#e3cfa3"
    function capa(a) { return claro ? Qt.rgba(0, 0, 0, a) : Qt.rgba(1, 1, 1, a) }
    // Las mismas burbujas que Voz: la respuesta en burdeos (lo que vas a decir), tu mensaje en
    // gris. El tinte es el regulable del panel; en tema claro, al menos 0,55.
    property real tinte: 0.8
    // Burdeos, un poco más transparente que el tinte, para no tapar el editor; borde rosa suave.
    readonly property color burbujaRespuesta: claro ? Qt.rgba(0.975, 0.92, 0.93, Math.max(tinte * 0.9, 0.5))
                                                   : Qt.rgba(84/255, 24/255, 38/255, tinte * 0.85)
    readonly property color bordeRespuesta: claro ? Qt.rgba(122/255, 31/255, 51/255, 0.22) : Qt.rgba(240/255, 150/255, 166/255, 0.24)
    // Ancho que pide el chat: el del texto más largo (pregunta, respuesta o lo que se está
    // escribiendo) sin partir. El panel lo acota; si no cabe, el texto se parte y crece en alto.
    property real anchoTexto: 0
    property string borrador: ""
    readonly property real anchoDeseado: gestion || avisoIA || revision.active || lectura.ocupada ? 360 : Math.max(anchoTexto + 40, medidaEditor.advanceWidth + 130)
    TextMetrics { id: medidaEditor; font.pixelSize: 13; text: chat.borrador }
    TextMetrics { id: medidaMensaje; font.pixelSize: 14 }
    function medir(t) { medidaMensaje.text = t; anchoTexto = Math.max(anchoTexto, medidaMensaje.advanceWidth) }
    spacing: 12
    // Solo en la ventana de respaldo: en la capa, Escape lo toma antes PanelGhost para devolver el teclado.
    Keys.onEscapePressed: if (revision.active || lectura.ocupada) limpiarLectura(); else if (gestion) gestion=false; else cerrar()
    onVisibleChanged: if (!visible) {desconectar(); limpiarLectura(); focus=false; gestion=false}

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
            style: boton.primaria ? Text.Normal : Text.Outline
            font.weight: boton.sugerencia ? Font.Normal : Font.DemiBold
            horizontalAlignment: boton.sugerencia ? Text.AlignLeft : Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            color: !boton.enabled ? chat.capa(0.6) : boton.primaria ? (chat.claro ? "#f4f4f1" : "#141414") : boton.sugerencia ? chat.tinta : chat.acento
        }
        leftPadding: 10
        rightPadding: 10
    }

    Rectangle { width: parent.width; height: 1; color: chat.capa(0.15) }
    // Estado y modo en una fila: lo que ahorran los controles lo gana la lectura.
    Item {
        width: parent.width
        height: Math.max(opciones.height, pausa.height)
        Texto {
            visible: !chat.activa
            anchors.verticalCenter: parent.verticalCenter
            text: "Privacidad en pausa"
            color: chat.avisoColor
            font.pixelSize: 12
        }
        // Con textos largos o un panel estrecho, pasa a dos líneas en vez de encimarse.
        Flow {
            id: opciones
            visible: chat.activa
            width: parent.width - pausa.width - 6
            spacing: 6
            Accion {
                enabled: !(gestor.item && gestor.item.pendiente)
                text: chat.gestion ? "Volver al chat" : "Contexto · " + ["General","Técnico","Presentación"][chat.contexto.perfil] + " · " + chat.contexto.activas
                primaria: chat.gestion
                sugerencia: !chat.gestion
                onClicked: chat.gestion=!chat.gestion
            }
            Accion {
                visible: !chat.gestion && !revision.active
                text: chat.nube ? "Gemini ✓" : "Activar Gemini"
                primaria: chat.nube
                sugerencia: true
                onClicked: if (chat.nube) chat.desconectar(); else if (gemini.confirmado) chat.nube=true; else chat.avisoIA=!chat.avisoIA
            }
            Accion {
                visible: chat.nube && !chat.gestion && !revision.active
                text: chat.fuentesIA ? "Con fuentes ✓" : "Incluir fuentes"
                sugerencia: true
                onClicked: chat.fuentesIA=!chat.fuentesIA
            }
            Accion {
                visible: chat.nube && !chat.gestion && !revision.active
                text: "Datos"
                Accessible.name: "Qué datos recibe Google"
                sugerencia: true
                onClicked: chat.avisoIA=!chat.avisoIA
            }
        }
        Accion {
            id: pausa
            anchors.right: parent.right
            text: chat.activa ? "Pausar privacidad" : "Reanudar"
            enabled: !!chat.estado
            onClicked: chat.solicitar(chat.activa ? "pausar_privacidad" : "reanudar_privacidad")
        }
    }
    Texto {
        visible: !chat.activa
        width: parent.width
        text: "Chat y borrador borrados. Las fuentes guardadas siguen en el equipo y quedan desactivadas."
    }
    Loader {
        width: parent.width
        active: chat.avisoIA && chat.activa && !chat.gestion && !revision.active
        visible: active
        sourceComponent: AvisoGemini {
            texto: Component { Texto {} }
            boton: Component { Accion { sugerencia: true } }
            onAceptado: { chat.avisoIA=false; chat.nube=true }
            onCerrado: chat.avisoIA=false
            onRetirado: chat.desconectar()
        }
    }
    Texto {
        width: parent.width
        visible: chat.nube && !chat.gestion
        text: "Google recibirá la pregunta y tu plantilla" + (chat.fuentesIA ? " con el texto de tus fuentes activas." : ".") + " Puede consumir crédito."
        font.pixelSize: 12
    }
    Accion {
        visible: chat.visible && gemini.ocupado
        text: "Cancelar respuesta"
        onClicked: historial.item.cancelarIA()
    }
    Flow {
        width: parent.width
        visible: chat.activa && !chat.gestion && !revision.active
        spacing: 6
        Accion {
            visible: !chat.lectura.ocupada
            text: "Leer pantalla completa"
            primaria: true
            onClicked: chat.lectura.pantalla(chat.Screen.name)
        }
        Accion {
            id: leer
            visible: !chat.gestion && !revision.active
            text: chat.lectura.ocupada ? "Cancelar" : "Elegir área"
            sugerencia: true
            onClicked: { chat.soltarTeclado(); if (chat.lectura.ocupada) chat.limpiarLectura(); else chat.lectura.iniciar() }
        }
        Accion {
            visible: chat.nube && !chat.lectura.ocupada
            text: "Enviar pantalla completa a Gemini"
            sugerencia: true
            enabled: !gemini.ocupado
            onClicked: historial.item.enviar("Resuelve el ejercicio visible en la pantalla.",true,true,true)
        }
    }
    Texto {
        width: parent.width
        visible: chat.activa && text.length > 0
        text: chat.lectura.aviso
    }
    Connections {
        target: chat.lectura
        function onLeida(texto, pantalla) {
            if (!chat.visible || chat.gestion || !chat.activa) return
            revision.active = true
            revision.item.original = texto
            revision.item.propuesta = pantalla ? Local.enunciado(texto) : texto
            revision.item.contenido = revision.item.propuesta
        }
    }
    Loader {
        id: revision
        width: parent.width
        active: false
        visible: active
        sourceComponent: Column {
            property alias contenido: area.text
            readonly property Item campo: area
            property string original
            property string propuesta
            property string editada
            property bool todo: false
            id: lecturaEditada
            Accion {
                visible: lecturaEditada.original !== lecturaEditada.propuesta
                text: lecturaEditada.todo ? "Volver al enunciado" : "Enunciado sugerido · Ver todo"
                onClicked: {
                    if (!lecturaEditada.todo) lecturaEditada.editada = area.text
                    else lecturaEditada.original = area.text
                    lecturaEditada.todo = !lecturaEditada.todo
                    area.text = lecturaEditada.todo ? lecturaEditada.original : lecturaEditada.editada
                }
            }
            spacing: 8
            Texto {
                width: parent.width
                text: area.length > 8000 ? "Reduce el texto a 8000 caracteres." : "Revisa los símbolos y la sangría del ejercicio."
            }
            ScrollView {
                width: parent.width
                height: 168
                clip: true
                TextArea {
                    id: area
                    color: chat.tinta
                    font.family: "monospace"
                    font.pixelSize: 14
                    padding: 10
                    textFormat: TextEdit.PlainText
                    wrapMode: TextEdit.Wrap
                    selectByMouse: true
                    onReleased: chat.pedirTeclado(area)
                    background: Rectangle { color: chat.capa(0.10); radius: 10 }
                }
            }
            Row {
                spacing: 8
                Accion { text: "Descartar"; onClicked: chat.limpiarLectura() }
                Accion {
                    primaria: true
                    text: chat.nube ? "Resolver con Gemini" : "Usar ejercicio"
                    enabled: !gemini.ocupado && area.text.trim().length > 0 && area.length <= 8000 && chat.activa
                    onClicked: {
                        historial.item.enviar(area.text, true, true)
                        chat.limpiarLectura()
                    }
                }
            }
        }
    }
    Loader {
        width: parent.width
        active: chat.gestion && chat.activa
        visible: active
        sourceComponent: Component { Contexto { chat: gestor.chatRaiz } }
        id: gestor
        property var chatRaiz: chat
    }
    // Al pausar o perder el Core se destruye también el historial de deshacer del editor.
    Loader {
        width: parent.width
        id: historial
        active: chat.activa
        visible: active && !chat.gestion && !revision.active && !chat.lectura.ocupada
        sourceComponent: Component {
            Column {
                id: hilo
                spacing: 12
                readonly property Item campo: editor
                property bool esperando: false
                function terminarIA(texto, envio, ok) {
                    if (!esperando || !mensajes.count) return
                    esperando=false
                    mensajes.set(mensajes.count-1, {respuesta: texto, envio: envio || "", ok: ok !== false, ia: ok !== false})
                    lista.seguir(mensajes.count-1)
                }
                function cancelarIA() {
                    if (esperando) {
                        gemini.cancelar()
                        terminarIA("Consulta cancelada.", "No se confirma ningún envío de contexto.", false)
                    }
                }
                Connections {
                    target: gemini
                    function onRespuesta(texto, envio, ok) { if (chat.visible && chat.activa) hilo.terminarIA(texto, envio, ok) }
                    // Se conserva lo que llegó. Para seguir, basta con pedirlo: el turno va en el historial.
                    function onCortada(texto, envio, motivo) {
                        if (chat.visible && chat.activa) hilo.terminarIA(texto, envio + " Respuesta incompleta: " + motivo + ".", true)
                    }
                    function onParcial(texto) {
                        if (chat.visible && chat.activa && hilo.esperando && mensajes.count)
                            mensajes.set(mensajes.count-1, {respuesta: texto || "Consultando a Gemini…", ia: !!texto})
                    }
                }
                function enviar(pregunta, sugerencia, ejercicio, imagen) {
                    const texto = ejercicio ? pregunta : pregunta.trim()
                    if (!texto || !chat.activa || esperando || !chat.visible) return
                    const peticion = chat.contexto.preparar(texto, ejercicio ? 1 : -1)
                    let salida
                    if (chat.nube) {
                        const previos = []
                        for (let i = Math.max(0, mensajes.count - 4); i < mensajes.count; ++i)
                            if (mensajes.get(i).ia) previos.push({pregunta: mensajes.get(i).pregunta, respuesta: mensajes.get(i).respuesta, envio: mensajes.get(i).envio})
                        esperando = gemini.consultar(texto, !!ejercicio, chat.fuentesIA, !!imagen, imagen ? chat.Screen.name : "",
                                                     false, "", "", "", "", previos)
                        salida = esperando ? "Consultando a Gemini…" : "Consulta no iniciada. Revisa la privacidad y vuelve a intentar."
                    } else {
                        salida = ejercicio ? "Ejercicio local. Activa Gemini para resolverlo." : Local.respuesta(texto, chat.estado, peticion.referencias, chat.contexto.activas)
                    }
                    if (mensajes.count >= 12) mensajes.remove(0)
                    mensajes.append({ pregunta: texto, respuesta: salida, categoria: peticion.categoria, instrucciones: peticion.instrucciones,
                                      envio: "", ok: true, ia: false })
                    if (!sugerencia) editor.text = ""
                    lista.seguir(mensajes.count-1)
                }
                ListModel { id: mensajes }
                Connections {
                    target: chat.contexto
                    function onReinicio() { hilo.esperando=false; mensajes.clear(); editor.text=""; chat.anchoTexto=0 }
                }
                Column {
                    width: parent.width
                    visible: mensajes.count === 0
                    spacing: 6
                    Texto {
                        text: chat.nube ? "¿Qué quieres preguntar?" : chat.contexto.activas ? "Consulta tus fuentes" : "¿Qué quieres comprobar?"
                        color: chat.tinta
                        font.pixelSize: 19
                        font.weight: Font.DemiBold
                        bottomPadding: 6
                    }
                    Repeater {
                        model: chat.nube ? [] : chat.contexto.activas ? ["¿Cuál es mi perfil técnico?", "¿Qué proyectos tengo?", "¿Qué dice mi CV?"] : ["¿Estoy compartiendo pantalla?", "¿Está activo el parche?", "¿Qué puede detectar Ghost?"]
                        Accion {
                            required property string modelData
                            text: modelData
                            sugerencia: true
                            width: hilo.width
                            onClicked: hilo.enviar(text, true)
                        }
                    }
                }
                Item {
                    visible: lista.count > 0
                    width: parent.width
                    height: lista.height
                ListView {
                    id: lista
                    width: parent.width
                    height: Math.min(Math.max(contentHeight, 40), Math.max(340, chat.altoMaximo - (chat.nube ? 252 : 298)))
                    property bool nuevas: false
                    readonly property bool alFinal: atYEnd || contentHeight <= height + 4
                    onAtYEndChanged: if (atYEnd) nuevas = false
                    // Solo sigue la conversación si ya estabas al final; si subiste a leer, avisa.
                    function seguir(i) {
                        const estaba = alFinal || count <= 1
                        Qt.callLater(function() {
                            if (estaba) { lista.forceLayout(); lista.positionViewAtIndex(i, ListView.Beginning); lista.nuevas = false }
                            else lista.nuevas = true
                        })
                    }
                    clip: true
                    spacing: 18
                    model: mensajes
                    boundsBehavior: Flickable.StopAtBounds
                    ScrollBar.vertical: ScrollBar {}
                    delegate: Column {
                        required property string pregunta
                        required property string respuesta
                        required property string categoria
                        required property string instrucciones
                        required property string envio
                        required property bool ok
                        required property bool ia
                        property bool verRegla: false
                        id: intercambio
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
                        Accion {
                            width: parent.width
                            text: (intercambio.verRegla ? "Ocultar instrucciones" : "Plantilla · " + intercambio.categoria + "  ›")
                            sugerencia: true
                            onClicked: intercambio.verRegla=!intercambio.verRegla
                        }
                        Texto {
                            visible: intercambio.verRegla
                            text: intercambio.instrucciones
                            width: parent.width
                        }
                        Rectangle {
                            id: globoRespuesta
                            objectName: "globoRespuesta"
                            visible: intercambio.respuesta.length > 0
                            width: parent.width - 22
                            height: cuerpoRespuesta.height + 20
                            radius: 13
                            color: chat.burbujaRespuesta
                            border.color: chat.bordeRespuesta
                            Column {
                                id: cuerpoRespuesta
                                x: 12; y: 10
                                width: parent.width - 24
                                Texto {
                                    visible: !intercambio.ia
                                    text: respuesta
                                    width: parent.width
                                    color: chat.tinta
                                    lineHeight: 1.23
                                    font.pixelSize: 14
                                }
                                Loader {
                                    width: parent.width
                                    active: intercambio.ia
                                    visible: active
                                    sourceComponent: Respuesta {
                                        texto: intercambio.respuesta
                                        claro: chat.claro
                                        reducirMovimiento: chat.reducirMovimiento
                                        tamano: 14
                                    }
                                }
                            }
                        }
                        Texto {
                            visible: intercambio.envio.length > 0
                            width: parent.width
                            text: intercambio.envio
                            font.pixelSize: 11
                            opacity: 0.75
                            color: intercambio.ok ? chat.suave : chat.avisoColor
                        }
                    }
                }
                Button {
                    id: avisoNuevas
                    visible: lista.nuevas
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottom: lista.bottom; anchors.bottomMargin: 8
                    implicitHeight: 30
                    leftPadding: 14; rightPadding: 14
                    scale: down ? 0.97 : 1
                    Behavior on scale { enabled: !chat.reducirMovimiento; NumberAnimation { duration: 120; easing.type: Easing.OutQuint } }
                    background: Rectangle { radius: 15; color: chat.acento; border.color: avisoNuevas.visualFocus ? chat.tinta : "transparent" }
                    contentItem: Text {
                        text: "Nueva respuesta ↓"
                        textFormat: Text.PlainText
                        color: chat.claro ? "#f4f4f1" : "#141414"
                        font.pixelSize: 12; font.weight: Font.DemiBold
                        verticalAlignment: Text.AlignVCenter
                    }
                    onClicked: { lista.positionViewAtEnd(); lista.nuevas = false }
                }
                }
                Rectangle {
                    width: parent.width
                    height: 54; radius: 14
                    color: (chat.claro ? Qt.rgba(1, 1, 1, 0.35) : Qt.rgba(0, 0, 0, 0.2))
                    border.color: editor.activeFocus ? chat.acento : chat.capa(0.25)
                    TextField {
                        id: editor
                        onTextChanged: chat.borrador = text
                        x: 12; width: enviar.x - 20; height: parent.height
                        background: null
                        color: chat.tinta
                        placeholderTextColor: chat.capa(0.7)
                        placeholderText: chat.nube ? "Pregunta a Gemini…" : chat.contexto.activas ? "Pregunta sobre tus fuentes…" : "Pregunta sobre la captura…"
                        Accessible.name: "Pregunta local"
                        selectByMouse: true
                        maximumLength: 600
                        font.pixelSize: 13
                        leftPadding: 0; rightPadding: 0
                        selectionColor: chat.capa(0.4)
                        onAccepted: if (!inputMethodComposing) hilo.enviar(text)
                        onReleased: chat.pedirTeclado(editor)
                    }
                    Accion {
                        id: enviar
                        anchors.right: parent.right; anchors.rightMargin: 9
                        anchors.verticalCenter: parent.verticalCenter
                        primaria: true
                        enabled: !hilo.esperando && editor.text.trim().length > 0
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
                        text: "Chat en memoria de esta sesión"
                    }
                    Accion {
                        id: borrar
                        text: "Limpiar"
                        enabled: mensajes.count > 0 || editor.text.length > 0
                        onClicked: { hilo.cancelarIA(); mensajes.clear(); editor.text = ""; chat.anchoTexto = 0 }
                    }
                }
            }
        }
    }
}
