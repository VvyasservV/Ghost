import QtQuick
import QtCore

// Ghost no cambia la forma del cursor: el cursor sale en lo que se comparte, y una manita
// sobre un panel invisible para el receptor delataría que hay algo ahí.

Rectangle {
    id: panel
    required property var estado
    signal solicitar(string orden)
    property bool abierto: false
    property bool chat: false
    property bool audio: false
    // La ventana está oculta. Voz conserva las respuestas en memoria y deja de escuchar y de mirar.
    property bool oculto: false
    property var voz: null
    property var contexto: null
    // La tarjeta de bienvenida de Voz sale una sola vez.
    property bool bienvenidaVista: false
    // Tecla que llegó con Voz cerrada: Voz se abre y la atiende al cargar.
    property string accionPendiente: ""
    onPausadoChanged: if (pausado) audio = false
    onEstadoChanged: if (!estado) audio = false
    property bool reducirMovimiento: true
    property Component conversacion: null
    // Ancho que pide el panel: 388 px plegado; en Voz o Chat, el ancho de lectura elegido
    // (640–1040 px). Franja panorámica: Voz en sesión no pasa de ~320 px de alto y Chat
    // se acota al 55 % de la pantalla; más allá, desplazan las vistas por dentro.
    property int anchoLectura: 800
    // Voz en sesión se dibuja como HUD: sin cabecera ni fondo, solo su barra y sus burbujas.
    property bool hud: false
    readonly property bool hudVisible: hud && !abierto
    // Q&A cabe en ~320 px; Técnico necesita ~445 para el código y su pie. El ancho no cambia.
    property bool hudTecnico: false
    // Rápido: mini-HUD de ~380 × 130 px para gráficas, tablas y opción múltiple.
    property bool hudRapido: false
    readonly property int altoHud: hudRapido ? 130 : hudTecnico ? 445 : 320
    property bool arrastreExterno: false
    // Atajos globales. La opacidad y el click-through los resuelve el panel; el resto, Voz.
    property bool atravesar: false
    signal accionRecibida(string nombre)
    // Teclado bajo demanda (modo capa). Ghost no lo acepta salvo mientras se escribe en un campo:
    // así ni pasar el ratón ni pulsar un botón le quita el foco a la ventana en la que trabajas.
    // Quien tiene un campo llama a pedirTeclado(campo); si el campo deja de verse, se suelta solo.
    property Item campoActivo: null
    readonly property bool escribiendo: !!campoActivo && campoActivo.visible && !oculto && !moverPorSistema
                                        && !!estado && estado.privacidad === "activa"
    onEscribiendoChanged: if (!escribiendo) Qt.callLater(olvidarCampo); else salida.dentro = presencia.hovered
    function pedirTeclado(campo) {
        if (!campo || !campo.visible) return
        campo.forceActiveFocus()
        campoActivo = campo
    }
    function soltarTeclado() { campoActivo = null; salida.stop() }
    // El campo dejó de verse: que no vuelva a pedir el teclado solo si reaparece.
    function olvidarCampo() { if (!escribiendo) soltarTeclado() }
    Shortcut { sequence: "Escape"; enabled: panel.escribiendo; onActivated: panel.soltarTeclado() }
    // Sacar el ratón de Ghost devuelve el teclado, con un margen para los roces. Si Ghost se encogió
    // bajo el puntero, no cuenta como salir.
    Timer {
        id: salida
        property bool dentro: false
        property real cambioTamano: 0
        interval: 500
        onTriggered: if (!presencia.hovered) panel.soltarTeclado()
    }
    onWidthChanged: salida.cambioTamano = Date.now()
    onHeightChanged: salida.cambioTamano = Date.now()
    function ratonEncima(si) {
        if (si) { salida.stop(); salida.dentro = true; return }
        if (escribiendo && salida.dentro && Date.now() - salida.cambioTamano > 300) salida.restart()
        salida.dentro = false
    }
    function accion(nombre) {
        if (nombre === "mas_opaco" || nombre === "menos_opaco") {
            const paso = nombre === "mas_opaco" ? 0.05 : -0.05
            if (hudVisible) ajustarLectura(paso); else ajustarFondo(paso)
        } else if (nombre === "atravesar") atravesar = !atravesar
        else if (nombre === "posicion") colocar("siguiente")
        else if (nombre === "escribir" && escribiendo) soltarTeclado()
        else if (nombre === "escribir" && chat && cargaChat.item) pedirTeclado(cargaChat.item.campoVisible())
        else if (!audio && ["rapido_auto", "rapido_pausa", "rapido_sigue"].includes(nombre)) return
        else if (!audio && voz && !pausado && estado && estado.privacidad === "activa") {
            // Con Voz cerrada la tecla no se pierde: abre Voz y se atiende en cuanto carga.
            accionPendiente = nombre; chat = false; abierto = false; audio = true
        } else accionRecibida(nombre)
    }
    readonly property real anchoDeseado: audio && hudRapido && hudVisible ? 380
        : (chat && cargaChat.item) || audio ? anchoLectura : 388
    readonly property real altoMaximo: Math.round(Screen.height * 0.55)
    readonly property bool pausado: !!estado && estado.privacidad === "pausada"
    readonly property var obs: estado ? estado.observacion : null
    readonly property var valor: estado ? estado.valoracion : null
    readonly property string mensaje: valor ? valor.mensaje_id : ""
    readonly property bool reposo: mensaje === "sin_transmision_observable"
    readonly property string aviso: estado ? motivo(estado.visibilidad) : ""
    readonly property bool reactivar: !!(estado && estado.reactivar_disponible)
    // Tema: "auto" sigue el esquema de color del sistema; "claro" u "oscuro" lo fijan.
    property string tema: "auto"
    readonly property bool claro: tema === "claro" || (tema === "auto" && Qt.styleHints.colorScheme === Qt.ColorScheme.Light)
    readonly property color tinta: claro ? "#1c1c1e" : "#f4f4f1"
    readonly property color suave: claro ? "#3a3a3c" : "#d4d4cf"
    readonly property color lila: claro ? "#1c1c1e" : "#ecece8"
    readonly property color contorno: claro ? "#a6ffffff" : "#a6000000"
    readonly property color avisoColor: claro ? "#8a6514" : "#e3cfa3"
    // Superficies sobre el fondo: blanco en el tema oscuro, negro en el claro.
    function capa(a) { return claro ? Qt.rgba(0, 0, 0, a) : Qt.rgba(1, 1, 1, a) }
    // Tema y opacidad se conservan entre sesiones.
    Settings {
        category: "panel"
        property alias tema: panel.tema
        property alias opacidad: panel.opacidad
        property alias anchoHud: panel.anchoLectura
        property alias tinteBurbujas: panel.opacidadLectura
        property alias bienvenida: panel.bienvenidaVista
    }
    // Tinte de las burbujas de Voz, aparte del fondo: bajo sobre un editor oscuro, más alto
    // sobre una página clara. El texto lleva siempre un contorno fino para leerse encima.
    property real opacidadLectura: 0.5
    readonly property color contornoFuerte: claro ? "#ccffffff" : "#cc000000"
    function ajustarFondo(paso) { opacidad = Math.min(0.9, Math.max(0.1, Math.round((opacidad + paso) * 20) / 20)) }
    function ajustarLectura(paso) { opacidadLectura = Math.min(0.95, Math.max(0.1, Math.round((opacidadLectura + paso) * 20) / 20)) }
    // Fondo translúcido: lo de debajo debe verse (GHOST_CONTEXT, Notch flotante).
    property real opacidad: 0.32
    // «izquierda», «arriba» (centrado), «esquina» (arriba a la derecha), «centro» o «siguiente».
    signal colocar(string donde)
    signal arrastreInicio()
    // Variante de ventana flotante (respaldo): sin posiciones rápidas ni teclado bajo demanda.
    property bool moverPorSistema: false
    readonly property bool arrastrando: asa.pressed || arrastreExterno
    implicitHeight: cuerpo.height + (hudVisible ? 0 : 28)
    radius: 18
    // En HUD el fondo desaparece: se ve el editor y solo tiñen la barra y las burbujas.
    color: hudVisible ? "transparent" : claro ? Qt.rgba(0.97, 0.97, 0.96, opacidad) : Qt.rgba(0.06, 0.06, 0.07, opacidad)
    // Mientras el teclado está en Ghost, el borde lo dice.
    border.color: escribiendo ? (claro ? "#7a1f33" : "#f3b3bd") : hudVisible ? "transparent" : capa(0.18)

    function efecto() {
        if (!valor) return "Sin datos"
        const sufijo = valor.efecto_estimado ? " (estimado)" : ""
        switch (valor.efecto_visual) {
        case "omitido_sin_hueco": return "Sin Ghost ni hueco" + sufijo
        case "omitido_con_hueco": return "Hueco negro" + sufijo
        default: return "Sin verificar"
        }
    }
    function nivelColor(n) {
        switch (n) {
        case "compatible": return claro ? "#3d7a4c" : "#8fb89a"
        case "advertencia": return claro ? "#8a6514" : "#d1b47e"
        case "pausada": return claro ? "#3d5f85" : "#9db3cc"
        case "sin_transmision_detectada": return claro ? "#6b6b66" : "#a9a9a4"
        default: return claro ? "#9b3d35" : "#cf8f88"   // indeterminado o sin datos
        }
    }

    function texto(id) {
        // Textos por mensaje_id (la Policy no redacta textos).
        switch (id) {
        case "sin_transmision_observable": return "No detecto que compartas"
        case "transmision_sin_confirmar": return "Captura iniciada, sin confirmar"
        case "captura_sin_portal": return "Algo captura la pantalla"
        case "transmision_sin_evidencia": return "Compartiendo · Sin probar aquí"
        case "transmision_advertencia": return "Compartiendo · Efecto estimado"
        case "transmision_compatible": return "Compartiendo · Con evidencia"
        case "transmision_version_nueva": return "Compartiendo · Versión sin probar"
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
        return o.consumidores.map(c => {
            const app = ({"org.mozilla.firefox":"Firefox", "us.zoom.Zoom":"Zoom", "com.discordapp.Discord":"Discord"})[c.app_id_portal]
            const nombre = app || c.nombre || c.app_id_portal || "Aplicación desconocida"
            if (c.identificacion !== "identificada")
                return nombre + " · Identidad sin confirmar"
            const backend = ({"wayland":"Wayland", "xwayland":"XWayland"})[c.backend]
            return nombre + (c.version_app ? " " + c.version_app : "") + (backend ? " · " + backend : "")
        }).join("\n")
    }

    component Etiqueta: Text {
        color: panel.suave
        // Contorno tenue para leer sobre cualquier fondo.
        style: Text.Outline
        styleColor: panel.contorno
        font.pixelSize: 13
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
    }

    component Dato: Row {
        property string titulo
        property string valor
        width: parent.width
        spacing: 8
        Etiqueta { width: 160; text: parent.titulo }
        Etiqueta { width: parent.width - 168; text: parent.valor; color: panel.tinta; horizontalAlignment: Text.AlignRight }
    }

    component Boton: Rectangle {
        property string titulo
        signal pulsado()
        width: rotulo.implicitWidth + 16
        height: 32
        radius: 10
        activeFocusOnTab: true
        border.color: activeFocus ? panel.lila : "transparent"
        Keys.onSpacePressed: pulsado()
        Keys.onReturnPressed: pulsado()
        scale: raton.pressed ? 0.97 : 1
        Behavior on scale { enabled: !panel.reducirMovimiento; NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
        color: raton.pressed ? panel.capa(0.3) : raton.containsMouse ? panel.capa(0.2) : panel.claro ? "#92ffffff" : "#820b1113"
        Accessible.role: Accessible.Button
        Accessible.name: titulo
        Accessible.onPressAction: pulsado()
        Etiqueta {
            id: rotulo
            anchors.centerIn: parent
            text: parent.titulo
            color: panel.lila
            font.weight: Font.DemiBold
        }
        MouseArea {
            id: raton
            anchors.fill: parent
            hoverEnabled: true
            onClicked: parent.pulsado()
        }
    }

    Column {
        id: cuerpo
        x: panel.hudVisible ? 0 : 16; y: panel.hudVisible ? 0 : 14
        width: panel.width - 2 * x
        spacing: 12
        Item {
            visible: !panel.hud
            width: parent.width
            height: Math.max(42, resumen.height)
            // Arrastrar la cabecera mueve el panel adonde no desvíe la mirada.
            // La ventana lee la posición global del cursor mientras dura «arrastrando».
            MouseArea {
                id: asa
                anchors.fill: parent
                onPressed: panel.arrastreInicio()
            }
            // Rueda sobre la cabecera: opacidad del fondo en pasos de 5 %, sin abrir el menú.
            WheelHandler {
                target: null
                acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
                onWheel: e => { if (e.angleDelta.y !== 0) panel.ajustarFondo(e.angleDelta.y > 0 ? 0.05 : -0.05) }
            }
            Canvas {
                id: icono
                width: 30; height: 32
                Connections { target: panel; function onClaroChanged() { icono.requestPaint() } }
                anchors.verticalCenter: parent.verticalCenter
                onPaint: {
                    const c = getContext("2d")
                    c.fillStyle = panel.claro ? "#2a2a2a" : "#ecece8"
                    c.beginPath()
                    c.moveTo(3,28); c.lineTo(3,14)
                    c.bezierCurveTo(3,-2,27,-2,27,14)
                    c.lineTo(27,28); c.lineTo(21,24); c.lineTo(15,29)
                    c.lineTo(9,24); c.closePath(); c.fill()
                    c.fillStyle = panel.claro ? "#f4f4f1" : "#1a1a1a"
                    c.beginPath(); c.roundedRect(10,11,3,6,1.5,1.5); c.fill()
                    c.beginPath(); c.roundedRect(18,11,3,6,1.5,1.5); c.fill()
                }
            }
            Column {
                id: resumen
                x: 42
                width: parent.width - acciones.width - 50
                anchors.verticalCenter: parent.verticalCenter
                spacing: 3
                Etiqueta { text: "Ghost"; color: panel.tinta; font.pixelSize: 17; font.weight: Font.DemiBold }
                Row {
                    spacing: 7
                    Rectangle {
                        anchors.verticalCenter: parent.verticalCenter
                        width: 7; height: 7; radius: 4
                        color: panel.valor ? panel.nivelColor(panel.valor.nivel) : panel.suave
                    }
                    Etiqueta {
                        width: resumen.width - 14
                        font.pixelSize: 12
                        text: panel.valor ? panel.texto(panel.mensaje) : "Iniciando…"
                    }
                }
            }
            Row {
                id: acciones
                anchors.right: parent.right
                anchors.verticalCenter: parent.verticalCenter
                spacing: 4
                Boton {
                    visible: !!panel.voz && !panel.pausado && !panel.chat
                    titulo: panel.audio ? "Cerrar" : "Abrir"
                    onPulsado: { panel.chat = false; panel.abierto = false; panel.audio = !panel.audio }
                }
                Boton {
                    // El chat ya no es una sección aparte: se abre desde el menú de Voz.
                    visible: !!panel.conversacion && panel.chat
                    titulo: "Cerrar"
                    onPulsado: { panel.audio = false; panel.abierto = false; panel.chat = !panel.chat }
                }
                Boton {
                    titulo: panel.abierto ? "Menos" : "•••"
                    Accessible.name: panel.abierto ? "Cerrar ajustes" : "Ajustes de Ghost"
                    onPulsado: { panel.audio = false; panel.chat = false; panel.abierto = !panel.abierto }
                }
            }
        }
        Etiqueta {
            width: parent.width
            visible: !panel.abierto && !panel.hud && text.length > 0
            text: panel.valor && !panel.reposo && panel.valor.efecto_visual !== "desconocido" ? panel.efecto() : ""
        }
        Etiqueta {
            visible: text.length > 0
            width: parent.width
            color: panel.avisoColor
            text: panel.aviso
        }
        Row {
            visible: panel.reactivar
            spacing: 10
            Etiqueta { width: parent.width - 10 - activar.width; anchors.verticalCenter: parent.verticalCenter; text: "Ya no me oculto solo al compartir" }
            width: parent.width
            Boton { id: activar; titulo: "Reactivar"; onPulsado: panel.solicitar("reactivar") }
        }
        Row {
            visible: panel.pausado && !panel.chat
            width: parent.width
            spacing: 10
            Etiqueta { width: parent.width - 10 - reanudar.width; anchors.verticalCenter: parent.verticalCenter; text: "Privacidad en pausa"; color: panel.avisoColor }
            Boton { id: reanudar; titulo: "Reanudar"; onPulsado: panel.solicitar("reanudar_privacidad") }
        }
        Loader {
            width: parent.width
            active: panel.audio && !!panel.voz && !!panel.estado && panel.estado.privacidad === "activa"
            visible: active
            source: active ? "Voz.qml" : ""
            onLoaded: item.panel = panel
            onActiveChanged: if (!active && panel.voz) panel.voz.detener()
        }
        Loader {
            id: cargaChat
            width: parent.width
            active: !!panel.conversacion
            visible: panel.chat
            sourceComponent: panel.conversacion
        }
        Column {
            width: parent.width
            visible: panel.abierto
            spacing: 10
            Rectangle { width: parent.width; height: 1; color: panel.capa(0.15) }
            Dato {
                titulo: "Aplicación"
                valor: panel.obs ? panel.consumidor(panel.obs) : ""
                visible: valor.length > 0
            }
            Dato {
                titulo: "Se comparte"
                visible: !!(panel.obs && panel.obs.tipos.length)
                valor: visible ? panel.obs.tipos.map(t => ({monitor:"Pantalla", window:"Ventana", region:"Región", workspace:"Escritorio"})[t] || t).join(", ") : ""
            }
            Dato {
                titulo: "Lo que ven los demás"
                visible: !panel.reposo
                valor: panel.efecto()
            }
            Dato {
                titulo: "Protección de Hyprland"
                valor: panel.obs ? ({"activo":"Activa", "ausente":"Inactiva"})[panel.obs.entorno.parche_captura] || "Desconocida" : "Sin datos"
            }
            Row {
                width: parent.width
                spacing: 6
                Etiqueta {
                    width: parent.width - menos.width - mas.width - 12
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Opacidad del panel: " + Math.round(panel.opacidad * 100) + " %"
                }
                Boton { id: menos; titulo: "−"; Accessible.name: "Panel más transparente"; onPulsado: panel.ajustarFondo(-0.05) }
                Boton { id: mas; titulo: "+"; Accessible.name: "Panel más opaco"; onPulsado: panel.ajustarFondo(0.05) }
            }
            Row {
                width: parent.width
                spacing: 6
                Etiqueta {
                    width: parent.width - menosLectura.width - masLectura.width - 12
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Opacidad de las respuestas: " + Math.round(panel.opacidadLectura * 100) + " %"
                }
                Boton { id: menosLectura; titulo: "−"; Accessible.name: "Burbujas más transparentes"; onPulsado: panel.ajustarLectura(-0.05) }
                Boton { id: masLectura; titulo: "+"; Accessible.name: "Burbujas más opacas"; onPulsado: panel.ajustarLectura(0.05) }
            }
            Row {
                width: parent.width
                spacing: 6
                Etiqueta {
                    width: parent.width - estrecho.width - ancho.width - 12
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Ancho: " + panel.anchoLectura + " px"
                }
                Boton { id: estrecho; titulo: "−"; Accessible.name: "Estrechar lectura"; onPulsado: panel.anchoLectura = Math.max(640, panel.anchoLectura - 40) }
                Boton { id: ancho; titulo: "+"; Accessible.name: "Ensanchar lectura"; onPulsado: panel.anchoLectura = Math.min(1040, panel.anchoLectura + 40) }
            }
            Row {
                visible: !panel.moverPorSistema
                width: parent.width
                spacing: 6
                Etiqueta {
                    width: parent.width - izquierda.width - arriba.width - esquina.width - centro.width - 24
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Posición"
                }
                Boton { id: izquierda; titulo: "Izquierda"; Accessible.name: "Arriba a la izquierda"; onPulsado: panel.colocar("izquierda") }
                Boton { id: arriba; titulo: "Arriba"; Accessible.name: "Arriba en el centro"; onPulsado: panel.colocar("arriba") }
                Boton { id: esquina; titulo: "Derecha"; Accessible.name: "Arriba a la derecha"; onPulsado: panel.colocar("esquina") }
                Boton { id: centro; titulo: "Centro"; onPulsado: panel.colocar("centro") }
            }
            Row {
                width: parent.width
                spacing: 6
                Etiqueta {
                    width: parent.width - temaBoton.width - 6
                    anchors.verticalCenter: parent.verticalCenter
                    text: "Tema"
                }
                Boton {
                    id: temaBoton
                    titulo: ({auto: "Automático", oscuro: "Oscuro", claro: "Claro"})[panel.tema]
                    onPulsado: panel.tema = ({auto: "oscuro", oscuro: "claro", claro: "auto"})[panel.tema]
                }
            }
            Dato {
                titulo: "Ocultarse al compartir"
                valor: !panel.estado ? "Sin datos" : panel.estado.ajustes.activado ? "Activado" : "Desactivado"
            }
            Etiqueta {
                width: parent.width
                text: panel.reposo ? "Algunas capturas pueden pasar inadvertidas."
                    : "Ocultar el panel solo cambia lo que ves en tu pantalla."
            }
            Row {
                width: parent.width
                spacing: 10
                Etiqueta {
                    anchors.verticalCenter: parent.verticalCenter
                    width: parent.width - ocultar.width - 10
                    text: "Para volver, pulsa Copilot o abre Ghost"
                    font.pixelSize: 12
                }
                Boton { id: ocultar; titulo: "Ocultar"; onPulsado: panel.solicitar("ocultar") }
            }
        }
    }

    // Mientras se comparte, los demás ven el cursor quieto donde estaba antes de entrar en Ghost
    // (parche v4). La marca enseña ese sitio en el borde, para poder salir por ahí sin que salte.
    // Es aproximada: Ghost solo conoce el primer punto dentro de la ventana.
    readonly property bool compartiendo: mensaje !== "" && !reposo
    readonly property alias marcaEntrada: marca
    property real mostradoEn: 0
    readonly property bool enPantalla: Window.visibility !== Window.Hidden
    onEnPantallaChanged: if (enPantalla) mostradoEn = Date.now()
    onArrastrandoChanged: if (arrastrando) marca.puesta = false
    // Punto del borde por el que se entró: el más cercano si «a» está casi en él; si no (entrada
    // rápida), el que resulta de prolongar hacia atrás el movimiento de «a» a «b».
    function bordeEntrada(a, b, ancho, alto) {
        const lados = [[a.x, Qt.point(0, a.y)], [ancho - a.x, Qt.point(ancho, a.y)],
                       [a.y, Qt.point(a.x, 0)], [alto - a.y, Qt.point(a.x, alto)]].sort((m, n) => m[0] - n[0])
        const dx = b.x - a.x, dy = b.y - a.y
        if (lados[0][0] <= 12 || (!dx && !dy)) return lados[0][1]
        const tx = dx > 0 ? a.x / dx : dx < 0 ? (a.x - ancho) / dx : Infinity
        const ty = dy > 0 ? a.y / dy : dy < 0 ? (a.y - alto) / dy : Infinity
        const t = Math.min(tx, ty)
        return Qt.point(a.x - dx * t, a.y - dy * t)
    }
    HoverHandler {
        id: presencia
        property point primero
        property bool falta: false
        onHoveredChanged: {
            panel.ratonEncima(hovered)
            if (!hovered) { marca.puesta = false; falta = false; return }
            primero = point.position
            // Si Ghost apareció bajo el puntero, el cursor quedó quieto justo ahí.
            const aparecio = Date.now() - panel.mostradoEn < 500
            marca.punto = aparecio ? primero : panel.bordeEntrada(primero, primero, panel.width, panel.height)
            marca.puesta = true
            falta = !aparecio
        }
        onPointChanged: {
            const q = point.position
            if (!hovered || !falta || (q.x === primero.x && q.y === primero.y)) return
            falta = false
            marca.punto = panel.bordeEntrada(primero, q, panel.width, panel.height)
        }
    }
    Rectangle {
        id: marca
        property point punto
        property bool puesta: false
        visible: puesta && panel.compartiendo && !panel.atravesar
        z: 100
        width: 12; height: 12; radius: 6
        x: Math.max(0, Math.min(panel.width - width, punto.x - width / 2))
        y: Math.max(0, Math.min(panel.height - height, punto.y - height / 2))
        color: panel.claro ? "#b3263f" : "#f7a8b5"
        border.width: 2
        border.color: panel.contornoFuerte
    }
}
