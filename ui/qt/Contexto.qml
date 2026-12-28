import QtQuick
import QtQuick.Controls.Basic
import QtQuick.Dialogs

Column {
    id: raiz
    required property var chat
    readonly property var ctx: chat.contexto
    readonly property color fondo: chat.claro ? "#bafafbf9" : "#b311181b"
    readonly property color acento: chat.claro ? "#e67a1f33" : "#e6f3b3bd"
    readonly property var tipos: ["Perfil técnico", "Proyectos", "Cualidades", "Experiencia", "GitHub", "LinkedIn", "Nota"]
    property bool edicion: false
    property bool reglas: false
    property bool restaurando: false
    property string original: ""
    readonly property bool pendiente: reglas && instruccion.text !== original
    function cargarRegla() {
        restaurando=false
        original=ctx.regla(selector.currentIndex)
        instruccion.text=original
        zona.ScrollBar.vertical.position=0
    }
    property string editando: ""
    property string confirmar: ""
    spacing: 9

    component Rotulo: Text {
        font.pixelSize: 13
        color: raiz.chat.tinta
        wrapMode: Text.Wrap
        textFormat: Text.PlainText
        style: Text.Outline
        styleColor: raiz.chat.claro ? "#99ffffff" : "#99000000"
    }
    component Selector: ComboBox {
        id: combo
        implicitHeight: 35
        opacity: enabled ? 1 : .72
        background: Rectangle { radius: 9; color: raiz.fondo; border.color: combo.visualFocus ? raiz.acento : raiz.chat.capa(.2) }
        contentItem: Text {
            text: combo.displayText; color: raiz.chat.tinta; font.pixelSize: 13; leftPadding: 6
            verticalAlignment: Text.AlignVCenter
        }
        indicator: Text { text: "⌄"; color: raiz.acento; x: combo.width-28; y: 4; font.pixelSize: 17 }
    }
    component Boton: Button {
        id: b
        property bool marcado: false
        implicitWidth: contentItem.implicitWidth + 20
        implicitHeight: 33
        opacity: enabled ? 1 : .55
        scale: down ? .97 : 1
        Behavior on scale { enabled: !raiz.chat.reducirMovimiento; NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
        background: Rectangle {
            radius: 9
            color: b.marcado ? raiz.acento : raiz.fondo
            border.color: b.visualFocus || b.hovered ? raiz.acento : "transparent"
        }
        contentItem: Text {
            text: b.text
            textFormat: Text.PlainText
            font.pixelSize: 13; font.weight: Font.DemiBold
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            color: b.marcado ? (raiz.chat.claro ? "white" : "#3d0f19") : raiz.chat.tinta
        }
    }
    FileDialog {
        id: archivo
        title: "Añadir PDF a Contexto"
        nameFilters: ["PDF (*.pdf *.PDF)"]
        onAccepted: if (raiz.chat.activa && raiz.visible) raiz.ctx.pdf(selectedFile)
    }
    function editar(f) {
        confirmar = ""
        editando = f ? f.id : ""
        edicion = true
        categoria.currentIndex = f ? Math.max(0, tipos.indexOf(f.tipo)) : 0
        titulo.text = f ? f.titulo : ""
        nota.text = f ? f.valor : ""
        raiz.chat.pedirTeclado(titulo)
    }
    function campoVisible() { return edicion ? titulo : reglas ? instruccion : null }
    function salir() {
        titulo.text = ""
        nota.text = ""
        edicion = false
        editando = ""
    }
    Row {
        width: parent.width
        Rotulo {
            width: parent.width - contador.width; text: raiz.edicion ? "Nota de perfil" : "Tus fuentes"
            font.pixelSize: 19; font.weight: Font.DemiBold
        }
        Rotulo {
            id: contador; anchors.verticalCenter: parent.verticalCenter
            color: raiz.acento
            visible: !raiz.reglas
            text: raiz.ctx.activas + " de " + raiz.ctx.fuentes.length + " activas"
        }
    }
    Boton {
        width: parent.width
        visible: !raiz.edicion && !raiz.reglas && raiz.ctx.fuentes.length > 1
        enabled: !raiz.ctx.ocupado
        readonly property bool todas: raiz.ctx.activas === raiz.ctx.fuentes.length
        text: raiz.ctx.ocupado ? "Leyendo fuentes…" : todas ? "Desactivar todas" : "Activar todas"
        Accessible.name: todas ? "Desactivar todas las fuentes" : "Activar todas las fuentes de este perfil"
        onClicked: { raiz.confirmar=""; raiz.ctx.todas(!todas) }
    }
    Row {
        width: parent.width; spacing: 5; visible: !raiz.edicion
        Repeater {
            model: ["General","Técnico","Presentación"]
            Boton {
                text: modelData; width: (raiz.width-10)/3
                marcado: index===raiz.ctx.perfil
                enabled: !raiz.ctx.ocupado && !raiz.pendiente
                onClicked: { raiz.confirmar=""; raiz.ctx.elegir(index); if(raiz.reglas) raiz.cargarRegla() }
            }
        }
    }
    Row {
        width: parent.width; spacing: 6; visible: !raiz.edicion
        Boton {
            width: (raiz.width-6)/2; text: "Fuentes"
            marcado: !raiz.reglas; enabled: !raiz.pendiente
            onClicked: raiz.reglas=false
        }
        Boton {
            width: (raiz.width-6)/2; text: "Cómo responder"
            marcado: raiz.reglas; enabled: !raiz.ctx.ocupado
            onClicked: if(!raiz.reglas) { raiz.reglas=true; raiz.cargarRegla() }
        }
    }
    Column {
        width: parent.width; visible: raiz.reglas; spacing: 7
        Selector {
            id: selector; width: parent.width
            model: raiz.ctx.tipos; currentIndex: 1
            enabled: !raiz.pendiente
            Accessible.name: "Tipo de pregunta"
            onActivated: raiz.cargarRegla()
        }
        ScrollView {
            id: zona; width: parent.width; height: 143; clip: true
            TextArea {
                id: instruccion
                padding: 10; rightPadding: 15; font.pixelSize: 14
                selectByMouse: true; wrapMode: TextEdit.Wrap
                textFormat: TextEdit.PlainText
                Accessible.name: "Instrucciones de respuesta"
                color: raiz.chat.tinta
                background: Rectangle {radius: 10; color: raiz.fondo; border.color: instruccion.activeFocus ? raiz.acento : "transparent"}
                onTextChanged: raiz.restaurando=false
                onReleased: raiz.chat.pedirTeclado(instruccion)
            }
        }
        Row {
            spacing: 5
            Boton {
                text: raiz.restaurando ? "¿Restaurar?" : "Restaurar"
                onClicked: {
                    if(!raiz.restaurando) {raiz.restaurando=true;return}
                    if(raiz.ctx.guardarRegla(selector.currentIndex,"",true))raiz.cargarRegla()
                }
            }
            Boton { text: "Deshacer"; enabled: raiz.pendiente || raiz.restaurando; onClicked: raiz.cargarRegla() }
            Boton {
                text: "Guardar"; marcado: true
                enabled: raiz.pendiente && instruccion.text.trim().length>0 && instruccion.length<=16000
                onClicked: if(raiz.ctx.guardarRegla(selector.currentIndex,instruccion.text,false))raiz.cargarRegla()
            }
        }
        Rotulo {
            width: parent.width; font.pixelSize: 12
            text: instruccion.length>16000 ? "Máximo de 16 000 caracteres." : raiz.pendiente ? "Cambios sin guardar. Guarda o deshaz antes de cambiar de perfil." : "Ghost selecciona la plantilla según la pregunta. Gemini recibe la plantilla cuando le haces una consulta."
        }
    }
    Column {
        width: parent.width; spacing: 8; visible: !raiz.edicion && !raiz.reglas
        Rectangle {
            width: parent.width; height: 88; radius: 12
            color: soltar.containsDrag ? raiz.chat.capa(.3) : raiz.fondo
            visible: !raiz.ctx.fuentes.length
            Column {
                anchors.centerIn: parent; width: parent.width-20; spacing: 5
                Rotulo { text: "Añade tu CV o una nota"; font.weight: Font.DemiBold; width: parent.width; horizontalAlignment: Text.AlignHCenter }
                Rotulo { text: "Arrastra un PDF o escribe sobre tus proyectos, experiencia y enlaces."; width: parent.width; horizontalAlignment: Text.AlignHCenter }
            }
        }
        ListView {
            width: parent.width; height: Math.min(130,count*58)
            visible: count>0; clip: true; spacing: 4
            model: raiz.ctx.fuentes
            boundsBehavior: Flickable.StopAtBounds
            ScrollBar.vertical: ScrollBar {}
            delegate: Rectangle {
                required property var modelData
                id: ficha
                width: ListView.view.width-7; height: 54
                color: raiz.fondo; radius: 10
                Row {
                    anchors.verticalCenter: parent.verticalCenter
                    x: 6; spacing: 5
                    Boton {
                        text: ficha.modelData.activa ? "Sí" : "No"
                        Accessible.name: "Usar " + ficha.modelData.titulo
                        marcado: ficha.modelData.activa
                        enabled: !raiz.ctx.ocupado
                        width: 41; onClicked: raiz.ctx.alternar(ficha.modelData.id)
                    }
                    Column {
                        width: ficha.width - 68 - editarNota.width - quitar.width
                        spacing: 2
                        Rotulo {
                            width: parent.width; font.weight: Font.DemiBold
                            wrapMode: Text.NoWrap; elide: Text.ElideMiddle; text: ficha.modelData.titulo
                        }
                        Rotulo { text: ficha.modelData.tipo; color: raiz.chat.suave; font.pixelSize: 11 }
                    }
                    Boton {
                        id: editarNota; visible: ficha.modelData.tipo!=="PDF"
                        width: visible ? 53 : 0; text: "Editar"; enabled: !raiz.ctx.ocupado
                        onClicked: raiz.editar(ficha.modelData)
                    }
                    Boton {
                        id: quitar
                        text: raiz.confirmar===ficha.modelData.id ? "¿Borrar?" : "Quitar"
                        enabled: !raiz.ctx.ocupado
                        onClicked: {
                            const clave=ficha.modelData.id
                            if(raiz.confirmar===clave){ raiz.confirmar=""; raiz.ctx.quitar(clave) }
                            else raiz.confirmar=clave
                        }
                    }
                }
            }
        }
        Row {
            width: parent.width; spacing: 6
            Boton { width: (raiz.width-6)/2; text: "+ PDF"; enabled: !raiz.ctx.ocupado; onClicked: { raiz.chat.soltarTeclado(); archivo.open() } }
            Boton { width: (raiz.width-6)/2; text: "+ Nota o enlace"; marcado: true; enabled: !raiz.ctx.ocupado; onClicked: raiz.editar(null) }
        }
        Rotulo {
            width: parent.width; font.pixelSize: 12
            text: "Solo en tu equipo. Se guardan las notas y las rutas de los PDF. Pausar desactiva las fuentes."
        }
    }
    Column {
        width: parent.width; spacing: 7; visible: raiz.edicion
        Selector { id: categoria; width: parent.width; model: raiz.tipos; Accessible.name: "Tipo de nota" }
        TextField {
            id: titulo; width: parent.width; height: 36
            placeholderText: "Título opcional"; maximumLength: 90; color: raiz.chat.tinta
            placeholderTextColor: raiz.chat.suave; selectByMouse: true
            onReleased: raiz.chat.pedirTeclado(titulo)
            background: Rectangle { radius: 9; color: raiz.fondo; border.color: titulo.activeFocus ? raiz.acento : "transparent" }
        }
        ScrollView {
            width: parent.width; height: 118; clip: true
            TextArea {
                id: nota; padding: 10; selectByMouse: true
                textFormat: TextEdit.PlainText; wrapMode: TextEdit.Wrap
                placeholderText: [4,5].includes(categoria.currentIndex) ? "Pega el enlace y resume tu perfil. Ghost no visita la URL." : "Qué hiciste, con qué herramientas y qué resultado obtuviste…"
                color: raiz.chat.tinta; placeholderTextColor: raiz.chat.suave
                onReleased: raiz.chat.pedirTeclado(nota)
                background: Rectangle { radius: 9; color: raiz.fondo; border.color: nota.activeFocus ? raiz.acento : "transparent" }
            }
        }
        Rotulo { width: parent.width; font.pixelSize: 12; text: nota.length>16000 ? "Máximo de 16 000 caracteres." : "Se guarda en texto plano en este equipo." }
        Row {
            spacing: 6; width: parent.width
            Boton { text: "Cancelar"; onClicked: raiz.salir() }
            Boton {
                text: "Guardar y activar"; marcado: true
                enabled: nota.text.trim().length>0 && nota.length<=16000
                onClicked: if(raiz.ctx.nota(raiz.editando,categoria.currentText,titulo.text,nota.text)) raiz.salir()
            }
        }
    }
    Rotulo { visible: text.length>0 && !raiz.edicion && (!raiz.reglas || /plantilla|instrucciones|archivo|no se pudo/i.test(text)); width: parent.width; text: raiz.ctx.aviso; font.pixelSize: 12 }
    Item {
        width: 0; height: 0
        DropArea {
            id: soltar
            width: raiz.width; height: raiz.height; y: -parent.y
            enabled: !raiz.edicion && !raiz.reglas && !raiz.ctx.ocupado
            onDropped: evento => {
                if(evento.hasUrls && evento.urls.length===1){raiz.ctx.pdf(evento.urls[0]);evento.acceptProposedAction()}
            }
        }
    }
}
