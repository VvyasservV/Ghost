import QtQuick

// Aviso previo a cualquier envío a Google (IA4 del ADR-0008). Quien lo usa aporta los
// componentes de texto y botón de su vista. Si cambia el contenido, subir AVISO en Asistente.h.
Column {
    id: aviso
    required property Component texto
    required property Component boton
    signal aceptado()
    signal cerrado()
    signal retirado()
    spacing: 8
    Repeater {
        model: ["Antes de usar Gemini",
            "Google recibirá las preguntas y las plantillas que envíes. Solo si lo eliges, también el texto de tus fuentes activas (hasta 60 000 caracteres por consulta), la pantalla completa o el audio. Auto envía además la transcripción de lo que dijo el sistema en el minuto anterior a cada pregunta, aunque no fuera una pregunta. En Auto con audio se envían hasta 15 segundos del sistema por consulta, incluidas otras voces y notificaciones. No se añade el canal del micrófono. En el modo Rápido se envían de 1 a 4 capturas de la ventana activa por consulta; con Auto-pantalla encendido, se envían solas cada vez que esa ventana cambia y se queda quieta.",
            "Si el proyecto de tu clave no tiene facturación activa, Google usa el contenido para mejorar sus productos y pueden leerlo revisores. No envíes datos personales. Con facturación activa no lo usa para eso.",
            "En ambos casos conserva solicitudes y respuestas 55 días para detectar abusos.",
            "Ghost no puede comprobar la facturación. Revísala en AI Studio. Pide permiso antes de enviar la voz de otras personas."]
        Loader {
            required property string modelData
            required property int index
            width: aviso.width
            sourceComponent: aviso.texto
            onLoaded: {
                item.text = modelData
                if (index === 0) { item.font.pixelSize = 15; item.font.weight = Font.DemiBold }
            }
        }
    }
    Row {
        spacing: 8
        Loader {
            id: secundario
            sourceComponent: aviso.boton
            onLoaded: item.text = Qt.binding(() => gemini.confirmado ? "Retirar permiso" : "Cancelar")
            Connections {
                target: secundario.item
                function onClicked() {
                    if (gemini.confirmado) { gemini.confirmar(false); aviso.retirado() }
                    else aviso.cerrado()
                }
            }
        }
        Loader {
            id: principal
            sourceComponent: aviso.boton
            onLoaded: item.text = Qt.binding(() => gemini.confirmado ? "Cerrar" : "Aceptar y activar")
            Connections {
                target: principal.item
                function onClicked() {
                    if (gemini.confirmado) aviso.cerrado()
                    else { gemini.confirmar(true); aviso.aceptado() }
                }
            }
        }
    }
}
