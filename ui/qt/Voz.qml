import QtQuick
import QtQuick.Controls.Basic
import QtCore

Column {
    id: vista
    property var panel
    property string fuente: "sistema"
    // "texto": sesión sin escuchar (escribir, leer la pantalla, ejercicios). Escuchar es opcional.
    property string fase: "texto"
    property string aviso: ""
    property bool nube: false
    property bool automatico: false
    property bool fuentes: false
    // «Incluir fuentes» se recuerda: activar o leer fuentes nuevas no lo apaga.
    // Lo que se envía depende de las fuentes activas en esta sesión (ADR-0005).
    Settings { category: "gemini"; property alias incluirFuentes: vista.fuentes }
    property bool pendiente: false
    // La consulta en curso la hizo Auto: apagarlo la cancela; una hecha a mano, no.
    property bool pendienteAuto: false
    property bool avisoIA: false
    // Lo que se quería hacer cuando faltaba aceptar el aviso.
    property var alAceptar: null
    function conGemini(accion) {
        if (gemini.confirmado) accion()
        else { alAceptar=accion; avisoIA=true }
    }
    // Auto envía cada pregunta detectada: como todo lo demás, espera a que se acepte el aviso.
    function alternarAuto() {
        if (automatico) { ajustarAudio(false); automatico = false }
        else conGemini(() => vista.automatico = true)
    }
    // Preguntas de Auto que llegan mientras Gemini responde otra. Salen en orden, una sola vez,
    // cada una con su texto, su contexto y su clip; el historial se completa al llegar su turno.
    readonly property int maxCola: 4
    property var colaAuto: []
    function encolarAuto(texto, id, contexto) {
        if (colaAuto.length >= maxCola) {
            if (id) gemini.descartarClip(id)
            aviso = "Hay " + maxCola + " preguntas esperando. Se omitió: «" + texto + "»"
            return
        }
        colaAuto = colaAuto.concat([{texto: texto, id: id, contexto: contexto}])
    }
    function vaciarCola() {
        for (const p of colaAuto) if (p.id) gemini.descartarClip(p.id)
        colaAuto = []
        esperaAuto.stop()
    }
    // Modo Rápido: un estado de la vista (no de cada turno). Captura la ventana activa,
    // la envía con las anexadas en cola y muestra solo el resultado y su comprobación.
    property bool rapido: false
    // En Rápido Auto no consulta: las preguntas que esperaban no salen tarde al volver.
    onRapidoChanged: if (rapido) vaciarCola()
    property bool autoPantalla: false
    property bool esperaRapida: false
    property string rapidoEstado: ""   // "", "analizando", "listo", "error"
    property string rapidoLinea1: ""
    property string rapidoLinea2: ""
    property string rapidoEnvio: ""
    property int rapidoLote: 0
    // El vigía de ghostd solo corre con Auto-pantalla, en Rápido, sin capturas en cola y sin consulta en curso.
    readonly property bool debeVigiar: activa && visible && rapido && autoPantalla && gemini.enCola === 0 && !pendiente
    onDebeVigiarChanged: gemini.vigiar(debeVigiar)
    // Auto-pantalla mira una sola ventana: la que estaba activa al encenderlo. ghostd avisa si pierde el foco.
    property string appVigilada: ""
    property bool vigiaPausado: false
    onAutoPantallaChanged: if (!autoPantalla) { reintentoSola.stop(); gemini.soltarVentana(); appVigilada = ""; vigiaPausado = false }
    function alternarPantalla() {
        if (autoPantalla) { autoPantalla = false; return }
        conGemini(() => {
            const app = gemini.fijarVentana()
            if (!app) {
                vista.rapidoEstado = "error"; vista.rapidoLinea2 = ""
                vista.rapidoLinea1 = "No encontré la ventana. Haz clic en ella y vuelve a intentarlo."
                return
            }
            vista.appVigilada = app
            vista.vigiaPausado = false
            vista.autoPantalla = true
        })
    }
    // El foco cambió justo al capturar: no se envió nada. Se intenta otra vez cuando la ventana vuelva.
    Timer {
        id: reintentoSola
        interval: 1000
        onTriggered: {
            if (!vista.debeVigiar) return
            if (vista.vigiaPausado) restart()
            else vista.rapidoResolver(false, true)
        }
    }
    function rapidoMostrar(texto) {
        const lineas = String(texto).split("\n")
        rapidoLinea1 = (lineas[0] || "").trim()
        rapidoLinea2 = lineas.slice(1).join(" ").trim()
    }
    function rapidoResolver(reusar, sola = false) {
        if (pendiente || !activa) return
        conGemini(() => {
            if (vista.pendiente) return
            const n = reusar ? 0 : Math.min(gemini.enCola + 1, 4)
            const e = gemini.resolver(vista.Screen.name, reusar, sola)
            if (e && sola) { reintentoSola.restart(); return }
            reintentoSola.stop()
            if (e) { vista.rapidoEstado = "error"; vista.rapidoLinea1 = e; vista.rapidoLinea2 = ""; return }
            vista.rapidoLote = n
            vista.pendiente = true
            vista.pendienteAuto = false
            vista.esperaRapida = true
            vista.rapidoEstado = "analizando"
            vista.rapidoLinea1 = ""; vista.rapidoLinea2 = ""; vista.rapidoEnvio = ""
        })
    }
    function rapidoAnexar() {
        if (!activa) return
        const e = gemini.anexar(vista.Screen.name)
        if (e) { rapidoEstado = "error"; rapidoLinea1 = e; rapidoLinea2 = "" }
    }
    property bool usarAudio: false
    function ajustarAudio(si) {
        if (!si) {
            if (pendienteAuto) cancelar(); else vaciarCola()
            gemini.descartarClip()
        }
        usarAudio = si
        if (escucha) panel.voz.audioAuto(si)
    }
    onFuenteChanged: if (fuente === "micro" && usarAudio) ajustarAudio(false)
    onNubeChanged: if (nube && usarAudio) ajustarAudio(false)
    property bool verTranscripcion: false
    function hora() { return Qt.formatTime(new Date(), "HH:mm") }
    // Feed de lectura: preguntas, intervenciones propias y respuestas, en orden.
    // Se ve una página cada vez: una pregunta con su respuesta. El panel mide lo que mide
    // la respuesta actual y «‹ 2 / 3 ›» lleva a las anteriores.
    property var inicios: []
    property int pagina: 0
    property bool nuevaSinVer: false
    readonly property bool enUltima: pagina >= inicios.length - 1
    function recalcularPaginas() {
        const r = []
        for (let i = 0; i < feed.count; ++i)
            if (i === 0 || (feed.get(i).tipo === "pregunta" && !feed.get(i).lateral)) r.push(i)
        inicios = r
        pagina = Math.max(0, Math.min(pagina, r.length - 1))
    }
    function irA(n) {
        pagina = Math.max(0, Math.min(n, inicios.length - 1))
        if (enUltima) nuevaSinVer = false
        preguntaAbierta = false
        lateralIndice = 1e6
        indiceFase = 0
        pausaRestante = -1
        actualizarModo()
    }
    // El feed tiene un tope. Sale primero lo dicho por el micrófono; luego, el turno más viejo; y si
    // solo queda el ejercicio en pantalla, su pregunta lateral más vieja: nunca su enunciado ni sus fases.
    function hacerSitio() {
        let i = -1, n = 1
        for (let k = 0; k < feed.count && i < 0; ++k) if (feed.get(k).tipo === "propio") i = k
        if (i < 0 && inicios.length > 1) { i = 0; n = inicios[1] }
        for (let k = 0; k < feed.count && i < 0; ++k) if (feed.get(k).lateral) { i = k; n = 2 }
        if (i < 0) return
        // Se sigue leyendo el mismo turno, aunque ahora esté en otra posición.
        let inicio = inicios.length ? inicios[pagina] : 0
        if (i < inicio) inicio = Math.max(0, inicio - n)
        feed.remove(i, n)
        recalcularPaginas()
        let p = 0
        while (p + 1 < inicios.length && inicios[p + 1] <= inicio) ++p
        pagina = p
    }
    function agregar(datos) {
        const seguia = enUltima
        if (feed.count >= 40) hacerSitio()
        datos.incompleta = ""
        datos.visto = vista.panel ? vista.panel.reducirMovimiento : true
        if (datos.lateral === undefined) datos.lateral = false
        if (datos.imagen === undefined) datos.imagen = false
        feed.append(datos)
        recalcularPaginas()
        // Una pregunta lateral se queda en el ejercicio: no cambia de turno ni de fase.
        if (datos.tipo === "pregunta" && datos.lateral) { lateralIndice = 1e6; lateralPlegada = false; actualizarModo() }
        // Solo una pregunta cambia de turno, y solo si ya estabas en el último; si lees otro, el
        // contador avisa. Lo que dices por el micrófono no mueve la fase ni la cuenta atrás.
        else if (datos.tipo === "pregunta" && seguia) irA(inicios.length - 1)
        else {
            if (datos.tipo === "pregunta") nuevaSinVer = true
            actualizarModo()
        }
    }
    // nueva: abre su propio turno aunque haya un ejercicio anclado (selector, «Abrir como ejercicio»).
    function preguntar(frase, auto = false, idAudio = "", modo = "", accion = "", imagen = false, contexto = [], nueva = false) {
        if (!activa || !visible || !frase.trim() || pendiente) return
        const r = indicePagina("respuesta")
        // Con un ejercicio Técnico en pantalla, lo que pregunten mientras programas se contesta
        // con ese ejercicio como contexto y sin quitarlo de la vista.
        // En una hoja de cálculo, «ahora solo los de Norte» pide otra fórmula: abre un paso nuevo desde ese.
        const sobreEjercicio = !nueva && !accion && !imagen && anclado
        if (sobreEjercicio && /^\W*Hoja:/.test(feed.get(r).texto) && formato.cambiaHoja(frase)) accion = "cambio"
        const lateral = sobreEjercicio && !accion
        const m = lateral ? "lateral" : accion === "cambio" ? "tecnico" : (modo || modoPara(frase))
        // Una tarea de Excel sin hoja a la vista empieza de cero.
        if (m === "tecnico" && !accion && !imagen && formato.pideHoja(frase)) accion = "hoja"
        const sobreAnterior = r >= 0 && (lateral || (accion && accion !== "hoja"))
        const anterior = lateral ? contextoEjercicio() : sobreAnterior ? feed.get(r).texto : ""
        const envioAnterior = sobreAnterior ? feed.get(r).envio : ""
        // «Fix error» recorta la última ventana usada (el editor), no la pantalla entera.
        pendiente = gemini.consultar(frase, m === "tecnico", fuentes, imagen, imagen ? "ventana:" + vista.Screen.name : "", auto,
                                     auto && usarAudio ? idAudio : "", m, accion, anterior, turnosPrevios(), envioAnterior, contexto)
        pendienteAuto = pendiente && auto
        if (pendiente) {
            const rotulo = ({fix: "Arreglar error", fases: "Más pasos", solucion: "Solución"})[accion]
            agregar({tipo: "pregunta", texto: rotulo ? rotulo + " · " + frase : frase, consulta: frase, modo: m, hora: hora(), envio: "", ok: true, espera: false, lateral: lateral, imagen: imagen && !accion})
            agregar({tipo: "respuesta", texto: "", consulta: frase, modo: m, hora: "", envio: "", ok: true, espera: true, lateral: lateral})
        } else aviso="No se pudo iniciar la consulta."
    }
    // Últimas parejas pregunta-respuesta terminadas, para las repreguntas («¿y esa parte?»).
    function turnosPrevios() {
        const pares = []
        let q = ""
        for (let i = 0; i < feed.count; ++i) {
            const f = feed.get(i)
            if (f.tipo === "pregunta") q = f.consulta
            else if (f.tipo === "respuesta" && q && !f.espera && f.ok && f.texto) { pares.push({pregunta: q, respuesta: f.texto, envio: f.envio}); q = "" }
        }
        return pares.slice(-4)
    }
    // El texto llega por trozos mientras Gemini escribe; la burbuja se rellena sin cerrar la espera.
    function rellenarEspera(texto) {
        for (let i = feed.count - 1; i >= 0; --i) {
            if (feed.get(i).tipo === "respuesta" && feed.get(i).espera) {
                feed.setProperty(i, "texto", texto)
                if (feed.get(i).lateral) recalcularLaterales(); else actualizarModo()
                return
            }
        }
    }
    function cerrarEspera(texto, envio, ok, incompleta = "") {
        const base = porContinuar
        porContinuar = null
        for (let i = feed.count - 1; i >= 0; --i) {
            const f = feed.get(i)
            if (f.tipo === "respuesta" && f.espera) {
                // Si «Continuar» falla o se cancela, vuelve lo que ya se podía leer.
                if (!ok && base) { aviso = texto; feed.set(i, {texto: base.texto, envio: base.envio, ok: true, espera: false, incompleta: base.incompleta}) }
                else feed.set(i, {texto: texto, envio: envio, ok: ok, espera: false, incompleta: incompleta})
                actualizarModo()
                return
            }
        }
    }
    // Retoma la respuesta cortada del turno visible en su misma burbuja.
    property var porContinuar: null
    // indice: una respuesta lateral; sin él, la del turno visible.
    function continuar(indice = -1) {
        const r = indice >= 0 ? indice : indicePagina("respuesta")
        const q = indice >= 0 && indice > 0 ? feed.get(indice - 1).consulta : preguntaActual()
        if (r < 0 || !q || pendiente || !activa || !feed.get(r).incompleta) return
        const f = feed.get(r), base = {texto: f.texto, envio: f.envio, incompleta: f.incompleta}, m = f.modo
        if (!fuentes && f.envio.startsWith("Contexto enviado")) { aviso = "Enciende «Fuentes» para continuar: esta respuesta usó tus documentos."; return }
        feed.set(r, {espera: true, incompleta: ""})
        pendiente = gemini.consultar(q, m === "tecnico", fuentes, false, "", false, "", m, "continuar", base.texto, turnosPrevios(), base.envio)
        pendienteAuto = false
        if (pendiente) porContinuar = base
        else { feed.set(r, {espera: false, incompleta: base.incompleta}); aviso = "No se pudo iniciar la consulta." }
        actualizarModo()
    }
    function cancelar(conservar = false) {
        if (!conservar) gemini.descartarClip()
        vaciarCola()
        if (pendiente) {
            gemini.cancelar()
            if (esperaRapida) { esperaRapida = false; rapidoEstado = "error"; rapidoLinea1 = "Consulta cancelada."; rapidoLinea2 = "" }
            else cerrarEspera("Consulta cancelada.", "No se confirma ningún envío de contexto.", false)
        }
        pendiente=false
        pendienteAuto=false
    }
    Timer {
        id: esperaAuto
        interval: 0
        onTriggered: {
            // Si una no puede salir, sigue la próxima: la cola nunca se queda atascada.
            while (vista.automatico && !vista.rapido && !vista.pendiente && vista.colaAuto.length) {
                const p = vista.colaAuto[0]
                vista.colaAuto = vista.colaAuto.slice(1)
                vista.preguntar(p.texto, true, p.id, "", "", false, p.contexto)
                if (!vista.pendiente && p.id) gemini.descartarClip(p.id)
            }
        }
    }
    // Con Auto en marcha, Gemini tiene un proceso preparado (clave leída y conexión abierta):
    // la primera palabra llega unos 250 ms antes. No envía nada hasta que hay consulta.
    readonly property bool calentar: automatico && escucha
    onCalentarChanged: gemini.calentar(calentar)
    Component.onDestruction: {
        cancelar()
        gemini.calentar(false)
        gemini.vigiar(false)
        gemini.limpiarRapido()
        if (vista.panel && vista.panel.voz && vista.usarAudio) vista.panel.voz.audioAuto(false)
        if (vista.panel) { vista.panel.hud = false; vista.panel.arrastreExterno = false }
    }
    Connections {
        target: gemini
        function onRespuesta(texto, envio, ok) {
            if (vista.esperaRapida) {
                vista.esperaRapida = false
                vista.pendiente = false
                vista.rapidoMostrar(texto)
                vista.rapidoEnvio = envio
                vista.rapidoEstado = ok ? "listo" : "error"
                return
            }
            if (!vista.visible || !vista.activa || !vista.pendiente) return
            vista.pendiente=false
            vista.cerrarEspera(texto, envio, ok)
            if (vista.colaAuto.length && vista.automatico) esperaAuto.restart()
        }
        function onCortada(texto, envio, motivo) {
            if (!vista.visible || !vista.activa || !vista.pendiente) return
            vista.pendiente = false
            vista.cerrarEspera(texto, envio, true, motivo)
            if (vista.colaAuto.length && vista.automatico) esperaAuto.restart()
        }
        function onParcial(texto) {
            if (vista.esperaRapida) { vista.rapidoMostrar(texto); return }
            if (vista.visible && vista.activa && vista.pendiente) vista.rellenarEspera(texto)
        }
    }
    // «sin_audio»: la captura falló, pero la sesión sigue. Las respuestas se quedan y se puede reiniciar.
    readonly property bool escucha: fase === "cargando" || fase === "escuchando"
    readonly property bool activa: escucha || fase === "sin_audio" || fase === "texto"
    readonly property color tinta: panel ? panel.tinta : "white"
    // Acento rojo suave y algo translúcido: acompaña al burdeos de las respuestas sin confundirse con él.
    readonly property color acento: panel && panel.claro ? "#e67a1f33" : "#e6f3b3bd"
    readonly property color velo: panel && panel.claro ? "#b8fffefa" : "#ac101719"
    // Superficie de lectura del feed: casi opaca para leer sobre cualquier fondo.
    // El resto del panel conserva la transparencia elegida.
    // HUD: el panel no tiene fondo; tiñen la barra y las burbujas, y el texto lleva contorno.
    readonly property real tinte: panel ? panel.opacidadLectura : 0.5
    readonly property bool claro: !!panel && panel.claro
    readonly property color burbuja: claro ? Qt.rgba(0.98, 0.98, 0.97, tinte) : Qt.rgba(14/255, 16/255, 20/255, tinte)
    // La pregunta, un punto más neutra que la respuesta.
    readonly property color burbujaPregunta: claro ? Qt.rgba(0.93, 0.93, 0.92, tinte * 0.9) : Qt.rgba(38/255, 41/255, 46/255, tinte * 0.9)
    readonly property color bordeBurbuja: claro ? Qt.rgba(0, 0, 0, 0.10) : Qt.rgba(1, 1, 1, 0.10)
    // Lo que vas a decir, en burdeos, como los mensajes propios de un chat; la pregunta se
    // queda gris. Usa el tinte regulable; en tema claro, al menos 0,55, porque un rosa
    // pálido más transparente no se distingue del gris.
    // Burdeos, un poco más transparente que el tinte, para no tapar el editor; borde rosa suave.
    readonly property color burbujaRespuesta: claro ? Qt.rgba(0.975, 0.92, 0.93, Math.max(tinte * 0.9, 0.5))
                                                   : Qt.rgba(84/255, 24/255, 38/255, tinte * 0.85)
    readonly property color bordeRespuesta: claro ? Qt.rgba(122/255, 31/255, 51/255, 0.22) : Qt.rgba(240/255, 150/255, 166/255, 0.24)
    // Rojo para lo que vas a elegir o decir fuera de una burbuja (el resultado de Rápido).
    readonly property color textoRespuesta: claro ? "#8c1d36" : "#f7a8b5"
    readonly property color contornoFuerte: panel ? panel.contornoFuerte : "transparent"
    readonly property int altoBarra: 34
    property bool verMenu: false
    // Dos interfaces: «qa» (burbujas en Z) y «tecnico» (fases con código y diff). Cada turno
    // guarda el modo con el que se pidió y la vista sigue al turno que se está leyendo.
    // modoFijo vacío = Ghost elige por la pregunta (Formato::tipoConsulta).
    property string modoFijo: ""
    property string modoActual: "qa"
    property var datosTecnicos: ({fases: [], lenguaje: ""})
    property int indiceFase: 0
    property string preguntaVisible: ""
    property string envioVisible: ""
    property bool esperaActual: false
    property string incompletaVisible: ""
    readonly property var faseActual: datosTecnicos.fases.length ? datosTecnicos.fases[Math.min(indiceFase, datosTecnicos.fases.length - 1)] : null
    property int pausaRestante: -1
    Timer { interval: 1000; repeat: true; running: vista.pausaRestante > 0; onTriggered: vista.pausaRestante -= 1 }
    // Al cambiar de fase (también con Super+Alt+→/←, que sirve con los clics atravesando), la franja
    // lateral se pliega y devuelve el espacio al código.
    onIndiceFaseChanged: { pausaRestante = -1; if (laterales.length) lateralPlegada = true }
    Binding { target: vista.panel; property: "hudTecnico"; value: vista.activa && !vista.rapido && vista.modoActual === "tecnico"; when: !!vista.panel }
    Binding { target: vista.panel; property: "hudRapido"; value: vista.activa && vista.rapido; when: !!vista.panel }
    function escapar(t) { return String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;") }
    function modoPara(frase) { return modoFijo || formato.tipoConsulta(frase) }
    function indicePagina(tipo) {
        if (!inicios.length) return -1
        const desde = inicios[pagina], hasta = pagina + 1 < inicios.length ? inicios[pagina + 1] : feed.count
        for (let i = desde; i < hasta; ++i) if (feed.get(i).tipo === tipo && !feed.get(i).lateral) return i
        return -1
    }
    // Ejercicio anclado: el último turno es Técnico con fases y lo estás viendo.
    readonly property bool anclado: activa && !rapido && enUltima && modoActual === "tecnico" && datosTecnicos.fases.length > 0
    function contextoEjercicio() {
        const r = indicePagina("respuesta"), f = faseActual
        if (r < 0 || !f) return ""
        return "Enunciado: " + preguntaActual() + "\nVoy en la fase " + f.numero + " de " + datosTecnicos.fases.length
               + (f.titulo ? " · " + f.titulo : "") + ".\n\nFases y código:\n" + feed.get(r).texto
    }
    // Preguntas laterales del turno visible: cada una con su respuesta, en orden.
    property var laterales: []
    property int lateralIndice: 0
    property bool lateralPlegada: false
    readonly property var lateralActual: laterales.length ? laterales[Math.min(lateralIndice, laterales.length - 1)] : null
    function recalcularLaterales() {
        const lista = []
        if (inicios.length) {
            const desde = inicios[pagina], hasta = pagina + 1 < inicios.length ? inicios[pagina + 1] : feed.count
            for (let i = desde; i < hasta; ++i) {
                const f = feed.get(i)
                if (!f.lateral) continue
                if (f.tipo === "pregunta") lista.push({pregunta: f.texto, hora: f.hora, indice: -1, texto: "", espera: true, ok: true, envio: "", incompleta: ""})
                else if (f.tipo === "respuesta" && lista.length)
                    Object.assign(lista[lista.length - 1], {indice: i, texto: f.texto, espera: f.espera, ok: f.ok, envio: f.envio, incompleta: f.incompleta})
            }
        }
        laterales = lista
        lateralIndice = Math.max(0, Math.min(lateralIndice, lista.length - 1))
    }
    // «Abrir como ejercicio»: la pregunta lateral pasa a su propio turno Técnico.
    function abrirComoEjercicio() {
        const l = lateralActual
        if (l && !pendiente) conGemini(() => preguntar(l.pregunta, false, "", "tecnico", "", false, [], true))
    }
    function preguntaActual() { const i = indicePagina("pregunta"); return i < 0 ? "" : feed.get(i).consulta }
    // Decide qué interfaz pinta el turno visible. Una respuesta técnica sin fases se lee en Q&A.
    function actualizarModo() {
        const r = indicePagina("respuesta"), q = indicePagina("pregunta")
        preguntaVisible = q < 0 ? "" : feed.get(q).hora + "  ·  " + feed.get(q).texto
        if (r < 0) { modoActual = "qa"; datosTecnicos = {fases: [], lenguaje: ""}; esperaActual = false; envioVisible = ""; incompletaVisible = ""; laterales = []; return }
        const d = feed.get(r)
        esperaActual = d.espera
        envioVisible = d.envio
        incompletaVisible = d.incompleta
        datosTecnicos = d.modo === "tecnico" && d.texto ? formato.fases(d.texto, claro) : {fases: [], lenguaje: ""}
        modoActual = d.modo === "tecnico" && (d.espera || datosTecnicos.fases.length) ? "tecnico" : "qa"
        recalcularLaterales()
    }
    // El selector fija el modo; si el turno visible está en el otro, se vuelve a pedir en este.
    function elegirModo(m) {
        modoFijo = m
        if (modoActual === m || pendiente) return
        const q = preguntaActual()
        // Un turno hecho con la pantalla se vuelve a leer: su texto solo no dice nada.
        if (q && feed.get(indicePagina("pregunta")).imagen) leerPantalla(m === "tecnico")
        else if (q) conGemini(() => preguntar(q, false, "", m, "", false, [], true))
    }
    // Atajos globales que llegan del panel (ghostctl → ghostd → interfaz).
    Connections {
        target: vista.panel || null
        function onAccionRecibida(nombre) {
            if (!vista.activa) { vista.avisar("Ghost no puede atender la tecla ahora."); return }
            if (nombre === "fase_siguiente" || nombre === "fase_anterior") {
                const d = nombre === "fase_siguiente" ? 1 : -1
                if (vista.modoActual === "tecnico" && vista.datosTecnicos.fases.length)
                    vista.indiceFase = Math.max(0, Math.min(vista.datosTecnicos.fases.length - 1, vista.indiceFase + d))
                else if (vista.inicios.length > 1) vista.irA(vista.pagina + d)
                else vista.avisar("Todavía no hay pasos. Abre un ejercicio con Super+Alt+R o «Leer ejercicio».")
            } else if (nombre === "fix") {
                if (vista.ocupado()) return
                if (vista.modoActual === "tecnico" && vista.preguntaActual()) vista.accionTecnica("fix")
                else vista.conGemini(() => vista.preguntar("Resuelve el ejercicio o el error que se ve en la pantalla.", false, "", "tecnico", "", true))
            } else if (nombre === "escribir") {
                vista.escribir()
            } else if (nombre === "portapapeles") {
                vista.pegarPortapapeles()
            } else if (nombre === "copiar") {
                vista.copiarActual()
            } else if (nombre === "solucion" || nombre === "fases") {
                if (vista.modoActual === "tecnico" && vista.preguntaActual()) vista.accionTecnica(nombre)
                else vista.avisar("Primero abre un ejercicio: Super+Alt+R lee la ventana o Super+Alt+V pega el enunciado.")
            } else if (nombre.startsWith("rapido_")) {
                // ghostctl rapido …: pasan a Rápido si no lo estaba. rapido_auto lo manda el vigía de ghostd.
                if (nombre === "rapido_auto") {
                    if (vista.debeVigiar) vista.rapidoResolver(false, true)
                    return
                }
                if (nombre === "rapido_pausa" || nombre === "rapido_sigue") {
                    vista.vigiaPausado = vista.autoPantalla && nombre === "rapido_pausa"
                    return
                }
                vista.rapido = true
                if (nombre === "rapido_anexar") vista.rapidoAnexar()
                else if (nombre === "rapido_resolver") vista.rapidoResolver(false)
                else if (nombre === "rapido_reanalizar") vista.rapidoResolver(true)
                else if (nombre === "rapido_limpiar") { gemini.limpiarRapido(); vista.rapidoEstado = ""; vista.rapidoLinea1 = ""; vista.rapidoLinea2 = "" }
            } else if (nombre === "capturar") {
                // La tecla lee un ejercicio, salvo que hayas fijado Q&A.
                vista.leerPantalla(vista.modoFijo !== "qa")
            }
        }
        function onOcultoChanged() { if (vista.panel.oculto) vista.alOcultar() }
    }
    // Copia sin tocar el ratón: en Técnico el código de la fase actual, en Q&A la respuesta.
    property string copiado: ""
    Timer { id: finCopiado; interval: 1400; onTriggered: vista.copiado = "" }
    function copiarActual() {
        let texto = "", rotulo = ""
        if (modoActual === "tecnico" && faseActual) {
            texto = (faseActual.bloques || []).filter(b => b.tipo !== "texto" && b.crudo).map(b => b.crudo).join("\n\n")
            rotulo = "Fase " + (Math.min(indiceFase, datosTecnicos.fases.length - 1) + 1) + " copiada"
        }
        if (!texto) {
            const r = indicePagina("respuesta")
            if (r >= 0 && !feed.get(r).espera) texto = feed.get(r).texto
            rotulo = "Respuesta copiada"
        }
        if (!texto) { avisar("No hay código que copiar todavía."); return }
        if (formato.copiar(texto)) { copiado = rotulo + " ✓"; finCopiado.restart() }
        else aviso = "No se pudo copiar al portapapeles."
    }
    function accionTecnica(a) {
        const q = preguntaActual()
        if (q && !pendiente) conGemini(() => preguntar(q, false, "", "tecnico", a, a === "fix"))
    }
    property bool preguntaAbierta: false
    // Escuchar se configura bajo la barra solo cuando se pide; ayuda y fuentes, igual.
    property bool configEscucha: false
    property bool verAyuda: false
    property bool verFuentes: false
    // Guías (bienvenida, ayuda, fuentes): opacas como la transcripción, para leerse sobre cualquier fondo.
    readonly property color superficie: Qt.rgba(burbuja.r, burbuja.g, burbuja.b, Math.max(tinte, 0.82))
    // Con turnos manda el turno; sin ellos, lo elegido en el selector.
    readonly property string modoVisible: feed.count > 0 ? modoActual : (modoFijo || "qa")
    // La respuesta en curso ya se pidió: se deja llegar. Las preguntas que esperaban no salen.
    function detenerEscucha() { vaciarCola(); panel.voz.detener(); fase = "texto"; aviso = "" }
    // Ocultar Ghost no borra la sesión: apaga todo lo que escucha o mira y suelta las capturas.
    function alOcultar() {
        vaciarCola()
        if (escucha) { detenerEscucha(); aviso = "Dejé de escuchar al ocultar Ghost. Tus respuestas siguen aquí." }
        autoPantalla = false
        gemini.limpiarRapido()
    }
    function alternarEscucha() {
        if (escucha || fase === "sin_audio") detenerEscucha()
        else alternarCapa("escucha")
    }
    // Menú, ayuda, fuentes y ajustes de escucha: se abre uno cada vez, para que Ghost no crezca.
    readonly property bool hayCapa: verMenu || verAyuda || verFuentes || configEscucha
    function alternarCapa(n) {
        const estaba = ({menu: verMenu, ayuda: verAyuda, fuentes: verFuentes, escucha: configEscucha})[n]
        verMenu = n === "menu" && !estaba
        verAyuda = n === "ayuda" && !estaba
        verFuentes = n === "fuentes" && !estaba
        configEscucha = n === "escucha" && !estaba
    }
    Shortcut { sequence: "Escape"; enabled: vista.visible && vista.hayCapa && !(vista.panel && vista.panel.escribiendo); onActivated: vista.alternarCapa("") }
    // Vuelve a pedir el turno visible cuando falló o se canceló; si era de la pantalla, la lee otra vez.
    function sePuedeReintentar() {
        const q = indicePagina("pregunta")
        return q >= 0 && !pendiente && feed.get(q).texto === feed.get(q).consulta
    }
    function reintentar() {
        if (!sePuedeReintentar()) return
        const f = feed.get(indicePagina("pregunta")), m = f.modo, texto = f.consulta
        if (f.imagen) leerPantalla(m === "tecnico")
        else conGemini(() => preguntar(texto, false, "", m, "", false, [], true))
    }
    // Pistas: con el ratón quieto sobre un botón, dice qué hace. Se dibujan dentro de Ghost: un globo de
    // Qt podría ser otra ventana, sin la regla que deja a Ghost fuera de lo que se comparte.
    property Item pistaDe: null
    property string pista: ""
    property bool verPista: false
    property real ultimaPista: 0
    function senalar(control, texto, dentro) {
        if (dentro && texto && texto !== control.text) {
            pistaDe = control; pista = texto
            if (!verPista && Date.now() - ultimaPista < 300) verPista = true
            else if (!verPista) retrasoPista.restart()
        } else if (pistaDe === control) {
            retrasoPista.stop()
            if (verPista) ultimaPista = Date.now()
            verPista = false; pistaDe = null
        }
    }
    Timer { id: retrasoPista; interval: 450; onTriggered: vista.verPista = !!vista.pistaDe }
    Timer { id: finAviso; interval: 6000; property string texto: ""; onTriggered: if (vista.aviso === texto) vista.aviso = "" }
    function avisar(t) { aviso = t; finAviso.texto = t; finAviso.restart() }
    function ocupado() {
        if (!pendiente) return false
        avisar("Espera a que termine la respuesta.")
        return true
    }
    function enviarEscrito(texto) {
        const t = texto.trim()
        if (!t || ocupado()) return false
        conGemini(() => preguntar(t.slice(0, 8000)))
        return true
    }
    // «Leer pantalla» recorta la última ventana que usaste (no Ghost). En Técnico abre un ejercicio nuevo.
    // La tarea suele decirse antes de abrir la hoja: en Técnico viaja con la captura. Nunca tu micrófono.
    function loDicho() {
        const desde = Date.now() - 120000, dicho = []
        for (let i = 0; i < turnos.count; ++i) {
            const t = turnos.get(i)
            if (t.origen !== "micro" && t.instante >= desde) dicho.push(t.frase)
        }
        return dicho
    }
    function leerPantalla(tec = modoVisible === "tecnico") {
        if (ocupado()) return
        conGemini(() => preguntar(tec ? "Lee el ejercicio de la ventana y resuélvelo por fases."
                                      : "Lee lo que se ve en la pantalla: explica el enunciado o el error y cómo resolverlo.",
                                  false, "", tec ? "tecnico" : "qa", "", true, tec ? loDicho() : [], true))
    }
    function pegarPortapapeles() {
        if (ocupado()) return
        const texto = formato.pegar()
        if (!texto) { avisar("El portapapeles no tiene texto. Copia el enunciado y vuelve a intentarlo."); return }
        const tec = modoVisible === "tecnico"
        conGemini(() => preguntar(texto.slice(0, 8000), false, "", tec ? "tecnico" : "", "", false, [], tec))
    }
    function empezarCon(i) {
        if (panel) panel.bienvenidaVista = true
        if (i === 0) alternarEscucha()
        else if (i === 1) elegirModo("tecnico")
        else rapido = true
    }
    // Super+Alt+W: al campo de la nota o regla abierta en Fuentes; si no, al de la pregunta.
    function escribir() {
        const enFuentes = marcoFuentes.visible && gestorFuentes.item ? gestorFuentes.item.campoVisible() : null
        if (enFuentes) { panel.pedirTeclado(enFuentes); return }
        rapido = false
        if (configEscucha || verAyuda) alternarCapa("")
        panel.pedirTeclado(campo)
    }
    // Tecla que abrió Voz: se atiende una vez cargada, por el mismo camino que las demás.
    function atenderPendiente() {
        if (!panel || !panel.accionPendiente) return
        const n = panel.accionPendiente
        panel.accionPendiente = ""
        panel.accionRecibida(n)
    }
    property real altoPregunta: 0
    onActivaChanged: { if (panel) panel.hud = activa; if (!activa) { verMenu = false; if (panel) panel.abierto = false } }
    onPanelChanged: if (panel) { panel.hud = activa; Qt.callLater(atenderPendiente) }
    readonly property color tenue: panel && panel.claro ? "#5c5c58" : "#a9aca6"
    spacing: 10
    // Abre la captura. También la reabre tras un fallo, sin tocar las respuestas.
    function arrancar() {
        if (escucha || !panel.estado || panel.estado.privacidad !== "activa") return
        aviso = ""
        fase = "cargando"
        panel.voz.iniciar(fuente, nube)
        // iniciar puede fallar al momento (la sesión anterior aún se está cerrando).
        if (escucha && usarAudio && automatico) panel.voz.audioAuto(true)
    }
    function parar() {
        cancelar()
        usarAudio=false
        automatico=false
        nube=false
        avisoIA=false
        alAceptar=null
        fase = "texto"
        configEscucha = false
        verAyuda = false
        verFuentes = false
        panel.voz.detener()
        turnos.clear()
        feed.clear()
        inicios = []
        pagina = 0
        nuevaSinVer = false
        indiceFase = 0
        actualizarModo()
        verTranscripcion = false
        aviso = ""
        autoPantalla = false
        gemini.limpiarRapido()
        rapidoEstado = ""; rapidoLinea1 = ""; rapidoLinea2 = ""; rapidoEnvio = ""
    }
    Connections {
        target: vista.panel ? vista.panel.voz : null
        function onEvento(datos) {
            if (!vista.escucha && vista.fase !== "sin_audio") return
            if (datos.tipo === "escuchando") vista.fase = datos.tipo
            if (datos.tipo === "turno") {
                const seguir = lista.atYEnd || turnos.count === 0
                if (turnos.count >= 30) turnos.remove(0)
                turnos.append({origen: datos.canal, idioma: datos.idioma, frase: datos.texto, instante: Date.now()})
                if (seguir) { lista.forceLayout(); lista.positionViewAtEnd() }
                if (datos.canal === "micro") vista.agregar({tipo: "propio", texto: datos.texto, consulta: "", modo: "qa", hora: vista.hora(), envio: "", ok: true, espera: false})
            }
            // vivo.py ya comprobó la pregunta y la pausa de 1.5 s.
            // En Rápido la voz sigue transcribiéndose, pero Auto no consulta: la vista es de la pantalla.
            if (datos.tipo === "consulta" && vista.automatico && !vista.rapido) {
                const id = datos.idAudio || ""
                if (vista.pendiente || esperaAuto.running || vista.colaAuto.length) vista.encolarAuto(datos.texto, id, datos.contexto || [])
                else vista.preguntar(datos.texto,true,id,"","",false,datos.contexto || [])
            }
            if (datos.tipo === "salida") vista.avisar("Cambió la salida de audio. Ya escucho la nueva.")
            if (datos.tipo === "retraso") vista.aviso = "Audio acumulado. Se omitió un turno."
            if (datos.tipo === "error") {
                // Perder el audio no borra lo ya contestado. Con la privacidad en pausa o sin ghostd,
                // sí: sin su permiso no se conserva nada.
                if (["pausa", "conexion"].includes(datos.motivo) || !(feed.count || turnos.count)) vista.parar()
                else vista.fase = "sin_audio"
                vista.aviso = ({fuente:"No llega audio. Comprueba la fuente seleccionada.",
                    salida:"Cambió la salida de audio y no pude seguirla. Vuelve a escuchar.",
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
        property bool contorno: true
        property color colorContorno: vista.panel ? vista.panel.contorno : "transparent"
        textFormat: Text.PlainText
        color: vista.tinta
        font.pixelSize: 13
        wrapMode: Text.Wrap
        style: contorno ? Text.Outline : Text.Normal
        styleColor: colorContorno
    }
    // Aviso al pie de una respuesta que se cortó, con el enlace para retomarla.
    component NotaIncompleta: Row {
        id: nota
        property string motivo
        property int indice: -1  // respuesta lateral; -1 = la del turno visible
        visible: motivo.length > 0
        spacing: 12
        Texto { colorContorno: vista.contornoFuerte; font.pixelSize: 13; color: vista.panel ? vista.panel.avisoColor : vista.tinta; text: "Respuesta incompleta: " + parent.motivo + "." }
        Texto {
            visible: !vista.pendiente
            colorContorno: vista.contornoFuerte
            font.pixelSize: 13; font.underline: true
            color: vista.acento
            text: "Continuar"
            MouseArea { anchors.fill: parent; anchors.margins: -8; onClicked: { const i = nota.indice; vista.conGemini(() => vista.continuar(i)) } }
            Accessible.role: Accessible.Button
            Accessible.name: "Continuar la respuesta incompleta"
        }
    }
    // Flecha del paginador: área de 28 px, respuesta al pulsar.
    component Paso: Button {
        id: paso
        property string simbolo
        property string nombre
        property int tamanoSimbolo: 18
        implicitWidth: 28; implicitHeight: 28
        Accessible.name: nombre
        hoverEnabled: true
        onHoveredChanged: vista.senalar(paso, nombre, hovered)
        onPressed: vista.senalar(paso, "", false)
        opacity: enabled ? 1 : 0.35
        scale: down ? 0.97 : 1
        Behavior on scale { enabled: vista.panel && !vista.panel.reducirMovimiento; NumberAnimation { duration: 120; easing.type: Easing.OutQuint } }
        background: Rectangle { radius: 14; color: paso.down ? vista.panel.capa(0.14) : (paso.hovered ? vista.panel.capa(0.08) : "transparent"); border.color: paso.visualFocus ? vista.tinta : "transparent" }
        contentItem: Text { text: paso.simbolo; textFormat: Text.PlainText; color: vista.tinta; style: Text.Outline; styleColor: vista.contornoFuerte; font.pixelSize: paso.tamanoSimbolo; horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter }
    }
    // Pastilla informativa de la barra (tiempo, lenguaje) o interactiva (temporizador).
    component Pastilla: Button {
        id: pastilla
        property bool interactiva: false
        property bool resaltada: false
        property bool mono: false
        anchors.verticalCenter: parent ? parent.verticalCenter : undefined
        implicitHeight: 22
        leftPadding: 8; rightPadding: 8
        focusPolicy: interactiva ? Qt.StrongFocus : Qt.NoFocus
        hoverEnabled: interactiva || Accessible.name.length > 0
        onHoveredChanged: vista.senalar(pastilla, Accessible.name, hovered)
        scale: interactiva && down ? 0.97 : 1
        Behavior on scale { enabled: vista.panel && !vista.panel.reducirMovimiento; NumberAnimation { duration: 120; easing.type: Easing.OutQuint } }
        background: Rectangle {
            radius: 11
            color: pastilla.resaltada ? vista.acento : pastilla.interactiva && pastilla.hovered ? vista.panel.capa(0.14) : vista.panel.capa(0.07)
            border.color: pastilla.visualFocus ? vista.tinta : vista.bordeBurbuja
        }
        contentItem: Text {
            text: pastilla.text
            textFormat: Text.PlainText
            color: pastilla.resaltada ? (vista.claro ? "white" : "#3d0f19") : vista.tinta
            style: pastilla.resaltada ? Text.Normal : Text.Outline
            styleColor: vista.contornoFuerte
            font.pixelSize: 11; font.weight: Font.DemiBold
            font.family: pastilla.mono ? "JetBrains Mono" : font.family
            font.features: { "tnum": 1 }
            verticalAlignment: Text.AlignVCenter
        }
    }
    // Interruptor mínimo de la barra del HUD (24 px de alto, 28 de área con el margen).
    component Chip: Button {
        id: chip
        property bool elegida: false
        implicitHeight: 24
        leftPadding: 10; rightPadding: 10
        Accessible.checkable: true
        Accessible.checked: elegida
        hoverEnabled: true
        onHoveredChanged: vista.senalar(chip, Accessible.name, hovered)
        onPressed: vista.senalar(chip, "", false)
        opacity: enabled ? 1 : 0.45
        scale: down ? 0.97 : 1
        Behavior on scale { enabled: vista.panel && !vista.panel.reducirMovimiento; NumberAnimation { duration: 120; easing.type: Easing.OutQuint } }
        background: Rectangle {
            radius: 12
            color: chip.elegida ? vista.acento : (chip.down ? vista.panel.capa(0.14) : vista.panel.capa(0.06))
            border.color: chip.visualFocus ? vista.tinta : (chip.elegida ? "transparent" : vista.bordeBurbuja)
        }
        contentItem: Text {
            text: chip.text + (chip.elegida ? " ✓" : "")
            textFormat: Text.PlainText
            color: chip.elegida ? (vista.claro ? "white" : "#3d0f19") : vista.tinta
            style: chip.elegida ? Text.Normal : Text.Outline
            styleColor: vista.contornoFuerte
            font.pixelSize: 12; font.weight: Font.DemiBold
            verticalAlignment: Text.AlignVCenter
        }
    }
    // Interruptor compacto de la fila de opciones; el estado se lee también en el texto.
    component Interruptor: Button {
        id: llave
        property bool elegida: false
        implicitHeight: 28
        leftPadding: 12; rightPadding: 12
        scale: down ? 0.97 : 1
        Behavior on scale { enabled: vista.panel && !vista.panel.reducirMovimiento; NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
        Accessible.checkable: true
        Accessible.checked: elegida
        hoverEnabled: true
        onHoveredChanged: vista.senalar(llave, Accessible.name, hovered)
        onPressed: vista.senalar(llave, "", false)
        background: Rectangle {
            radius: 14
            color: llave.elegida ? vista.acento : vista.velo
            border.color: llave.visualFocus || llave.hovered ? vista.tinta : llave.elegida ? "transparent" : vista.bordeBurbuja
        }
        contentItem: Text {
            text: llave.text + (llave.elegida ? " ✓" : "")
            textFormat: Text.PlainText
            color: llave.elegida ? (vista.panel && vista.panel.claro ? "white" : "#3d0f19") : vista.tinta
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            font.pixelSize: 12; font.weight: Font.DemiBold
        }
    }
    // Botón que borraría las respuestas: si las hay, pide un segundo toque.
    component AccionBorra: Accion {
        id: borra
        property string rotulo
        property bool seguro: false
        signal hecho()
        text: seguro ? "Se borran las respuestas. ¿Seguro?" : rotulo
        elegida: seguro
        leftPadding: 12; rightPadding: 12
        onVisibleChanged: seguro = false
        onClicked: {
            if (feed.count === 0 || seguro) { seguro = false; hecho(); return }
            seguro = true
            olvidar.restart()
        }
        Timer { id: olvidar; interval: 4000; onTriggered: borra.seguro = false }
    }
    component Accion: Button {
        id: boton
        property bool elegida: false
        implicitHeight: 34
        opacity: enabled ? 1 : 0.45
        hoverEnabled: true
        onHoveredChanged: vista.senalar(boton, Accessible.name, hovered)
        onPressed: vista.senalar(boton, "", false)
        scale: down ? 0.97 : 1
        Behavior on scale { enabled: vista.panel && !vista.panel.reducirMovimiento; NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
        background: Rectangle {
            radius: 10
            color: boton.elegida ? vista.acento : vista.velo
            border.color: boton.visualFocus || boton.hovered ? vista.tinta : boton.elegida ? "transparent" : vista.bordeBurbuja
        }
        contentItem: Text {
            text: boton.text
            color: boton.elegida ? (vista.panel && vista.panel.claro ? "white" : "#3d0f19") : vista.tinta
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            font.pixelSize: 13; font.weight: Font.DemiBold
        }
    }
    // Barra única del HUD (34 px): estado, Auto, Fuentes, transcripción en una línea,
    // páginas y •••. Arrastrarla mueve Ghost; la rueda encima cambia el tinte de las burbujas.
    Rectangle {
        id: barra
        z: 10
        visible: vista.activa
        width: parent.width
        height: vista.altoBarra
        radius: height / 2
        color: vista.burbuja
        border.color: vista.bordeBurbuja
        MouseArea {
            id: arrastre
            anchors.fill: parent
            onPressed: { vista.panel.arrastreExterno = true; vista.panel.arrastreInicio() }
            onReleased: vista.panel.arrastreExterno = false
            onCanceled: vista.panel.arrastreExterno = false
        }
        WheelHandler {
            target: null
            acceptedDevices: PointerDevice.Mouse | PointerDevice.TouchPad
            onWheel: e => { if (vista.panel && e.angleDelta.y !== 0) vista.panel.ajustarLectura(e.angleDelta.y > 0 ? 0.05 : -0.05) }
        }
        Row {
            id: izquierda
            x: vista.rapido ? 10 : 12
            anchors.verticalCenter: parent.verticalCenter
            spacing: vista.rapido ? 4 : 6
            Rectangle {
                anchors.verticalCenter: parent.verticalCenter
                width: 8; height: 8; radius: 4
                color: vista.rapido ? (vista.rapidoEstado === "listo" ? vista.acento : vista.rapidoEstado === "error" ? "#f58071" : vista.tenue)
                     : vista.fase === "escuchando" ? "#f58071" : vista.fase === "texto" ? vista.tenue : vista.panel.avisoColor
                Accessible.name: vista.rapido ? ({analizando: "Analizando", listo: "Respuesta lista", error: "Error"})[vista.rapidoEstado] || "Rápido en espera"
                               : ({cargando: "Preparando audio", sin_audio: "Audio detenido", texto: "Sin escuchar"})[vista.fase] || "Escuchando"
                // Late mientras analiza; fijo cuando la respuesta está lista.
                SequentialAnimation on opacity {
                    running: vista.rapido && vista.rapidoEstado === "analizando" && !(vista.panel && vista.panel.reducirMovimiento)
                    loops: Animation.Infinite
                    onRunningChanged: if (!running) parent.opacity = 1
                    NumberAnimation { to: 0.25; duration: 450; easing.type: Easing.InOutSine }
                    NumberAnimation { to: 1; duration: 450; easing.type: Easing.InOutSine }
                }
            }
            // Con el click-through activo Ghost no recibe clics: se avisa para no buscar botones.
            Pastilla {
                visible: !!vista.panel && vista.panel.atravesar
                resaltada: true
                text: vista.rapido ? "Clics pasan" : "Clics pasan · Super Alt T para volver"
                Accessible.name: "Los clics pasan a la ventana de detrás; vuelve con Super+Alt+T"
            }
            Pastilla {
                visible: vista.copiado.length > 0
                resaltada: true
                text: vista.copiado
            }
            // Selector de interfaz. Marca la del turno visible; tocar la otra la fija y vuelve
            // a pedir ese turno en ese modo. «Elegir solo» (en •••) devuelve la decisión a Ghost.
            Rectangle {
                id: selector
                anchors.verticalCenter: parent.verticalCenter
                width: filaModos.width + 4; height: 26; radius: 13
                color: vista.panel ? vista.panel.capa(0.06) : "transparent"
                border.color: vista.bordeBurbuja
                Row {
                    id: filaModos
                    x: 2; anchors.verticalCenter: parent.verticalCenter
                    Repeater {
                        model: [["qa", "Q&A", "Preguntas: qué decir cuando te preguntan algo"],
                                ["tecnico", "Técnico", "Ejercicios de programación, con el código paso a paso"],
                                ["rapido", "Rápido", "Gráficas, tablas y tests: la respuesta en dos líneas"]]
                        delegate: Button {
                            id: segmento
                            required property var modelData
                            readonly property string simboloModo: modelData[0]
                            readonly property bool activo: vista.rapido ? modelData[0] === "rapido" : vista.modoVisible === modelData[0]
                            implicitHeight: 22
                            leftPadding: 9; rightPadding: 9
                            Accessible.name: modelData[2] + (vista.modoFijo === modelData[0] ? ". Lo fijaste tú; en ••• puedes dejar que elija Ghost" : "")
                            hoverEnabled: true
                            onHoveredChanged: vista.senalar(segmento, Accessible.name, hovered)
                            onPressed: vista.senalar(segmento, "", false)
                            Accessible.checkable: true
                            Accessible.checked: activo
                            enabled: !vista.pendiente || activo
                            background: Rectangle {
                                radius: 11
                                color: segmento.activo ? vista.acento : (segmento.down ? vista.panel.capa(0.14) : "transparent")
                                border.color: segmento.visualFocus ? vista.tinta : "transparent"
                            }
                            contentItem: Text {
                                text: segmento.modelData[1] + (vista.modoFijo === segmento.modelData[0] ? " •" : "")
                                textFormat: Text.PlainText
                                color: segmento.activo ? (vista.claro ? "white" : "#3d0f19") : vista.tinta
                                style: segmento.activo ? Text.Normal : Text.Outline
                                styleColor: vista.contornoFuerte
                                font.pixelSize: 12; font.weight: Font.DemiBold
                                verticalAlignment: Text.AlignVCenter
                            }
                            onClicked: {
                                // Elegir un modo ya es empezar: la bienvenida deja paso a la guía de ese modo.
                                vista.panel.bienvenidaVista = true
                                if (modelData[0] === "rapido") { vista.rapido = true; return }
                                vista.rapido = false
                                vista.elegirModo(modelData[0])
                            }
                        }
                    }
                }
            }
            Chip {
                visible: vista.rapido
                // «Auto-pantalla», abreviado para caber en los 380 px del mini-HUD. Encendido, dice qué
                // app vigila; atenuado, está en pausa porque esa ventana no tiene el foco.
                text: !vista.autoPantalla ? "Pantalla" : vista.appVigilada.length > 8 ? vista.appVigilada.slice(0, 7) + "…" : vista.appVigilada
                opacity: vista.vigiaPausado ? 0.55 : 1
                Accessible.name: "Resolver sola cada vez que cambie la ventana que estás usando"
                                 + (vista.autoPantalla ? ". Vigila " + vista.appVigilada + (vista.vigiaPausado ? ", en pausa" : "") : "")
                elegida: vista.autoPantalla
                onClicked: vista.alternarPantalla()
            }
            Pastilla {
                visible: vista.rapido && gemini.enCola > 0
                resaltada: true
                text: "📎 " + gemini.enCola
                Accessible.name: gemini.enCola + (gemini.enCola === 1 ? " captura anexada" : " capturas anexadas")
            }
            Chip {
                visible: vista.fuente !== "micro" && !vista.rapido && vista.escucha
                text: "Auto"
                Accessible.name: vista.automatico ? "Ghost contesta en cuanto oye una pregunta. Toca para que espere a que lo pidas"
                                                  : "Que Ghost conteste en cuanto oiga una pregunta, sin pedírselo"
                elegida: vista.automatico
                onClicked: vista.alternarAuto()
            }
        }
        // Transcripción en vivo, una línea; al tocarla se despliegan los turnos.
        Item {
            id: enVivo
            visible: !vista.rapido
            anchors.left: izquierda.right; anchors.leftMargin: 10
            anchors.right: derecha.left; anchors.rightMargin: 8
            height: parent.height
            clip: true
            // En Técnico, el hueco de la transcripción lo ocupan las fases: «Fase n/m ‹ ›»,
            // tiempo sugerido, temporizador de la pausa y lenguaje.
            Row {
                visible: vista.modoActual === "tecnico" && !!vista.faseActual
                anchors.verticalCenter: parent.verticalCenter
                spacing: 6
                Row {
                    anchors.verticalCenter: parent.verticalCenter
                    Texto {
                        anchors.verticalCenter: parent.verticalCenter
                        colorContorno: vista.contornoFuerte
                        font.pixelSize: 12; font.weight: Font.DemiBold
                        font.features: { "tnum": 1 }
                        wrapMode: Text.NoWrap
                        text: "Fase " + (Math.min(vista.indiceFase, vista.datosTecnicos.fases.length - 1) + 1) + "/" + vista.datosTecnicos.fases.length
                    }
                    Paso { simbolo: "‹"; nombre: "Fase anterior"; enabled: vista.indiceFase > 0; onClicked: vista.indiceFase -= 1 }
                    Paso { simbolo: "›"; nombre: "Fase siguiente"; enabled: vista.indiceFase < vista.datosTecnicos.fases.length - 1; onClicked: vista.indiceFase += 1 }
                }
                Pastilla { visible: !!vista.faseActual && vista.faseActual.tiempo.length > 0; text: vista.faseActual ? vista.faseActual.tiempo : "" }
                // Pausa sugerida: un toque inicia la cuenta atrás, sin sonido; otro la reinicia.
                Pastilla {
                    visible: !!vista.faseActual && vista.faseActual.pausa > 0
                    interactiva: true
                    resaltada: vista.pausaRestante === 0
                    text: !vista.faseActual ? "" : vista.pausaRestante < 0 ? "▶ " + vista.faseActual.pausa + " s"
                        : vista.pausaRestante === 0 ? "Listo ✓"
                        : Math.floor(vista.pausaRestante / 60) + ":" + String(vista.pausaRestante % 60).padStart(2, "0")
                    Accessible.name: "Temporizador de la pausa"
                    onClicked: vista.pausaRestante = vista.pausaRestante < 0 ? vista.faseActual.pausa : -1
                }
                Pastilla { visible: vista.datosTecnicos.lenguaje.length > 0; text: vista.datosTecnicos.lenguaje; mono: true }
            }
            Texto {
                visible: vista.modoActual !== "tecnico"
                anchors.left: parent.left; anchors.right: parent.right
                anchors.leftMargin: desplegar.visible ? 16 : 0
                anchors.verticalCenter: parent.verticalCenter
                colorContorno: vista.contornoFuerte
                font.pixelSize: 12
                wrapMode: Text.NoWrap
                elide: Text.ElideLeft
                opacity: turnos.count ? 0.92 : 0.7
                text: vista.fase === "texto" ? "Sin escuchar · escribe abajo o pulsa Escuchar" : vista.fase === "sin_audio" ? "Audio detenido" : turnos.count ? ((turnos.get(turnos.count-1).origen === "micro" ? "TÚ  " : "REUNIÓN  ") + turnos.get(turnos.count-1).frase)
                    : vista.fase === "cargando" ? "Cargando el modelo local…" : "Esperando voz…"
            }
            // La flecha dice que la línea se despliega.
            Texto {
                id: desplegar
                visible: turnos.count > 0 && vista.modoActual !== "tecnico"
                anchors.verticalCenter: parent.verticalCenter
                colorContorno: vista.contornoFuerte
                font.pixelSize: 12
                text: vista.verTranscripcion ? "▴" : "▾"
            }
            MouseArea {
                id: zonaVivo
                property string text
                anchors.fill: parent
                hoverEnabled: true
                onContainsMouseChanged: vista.senalar(zonaVivo, vista.verTranscripcion ? "Ocultar lo que se ha dicho" : "Ver lo que se ha dicho y responder a cualquier frase", containsMouse)
                enabled: turnos.count > 0 && vista.modoActual !== "tecnico"
                onClicked: vista.verTranscripcion = !vista.verTranscripcion
            }
            Accessible.role: Accessible.Button
            Accessible.name: vista.verTranscripcion ? "Ocultar transcripción" : "Ver transcripción"
        }
        Row {
            id: derecha
            anchors.right: parent.right; anchors.rightMargin: 4
            anchors.verticalCenter: parent.verticalCenter
            spacing: 0
            Row {
                visible: vista.inicios.length > 1 && !vista.rapido
                anchors.verticalCenter: parent.verticalCenter
                Paso { simbolo: "‹"; nombre: "Turno anterior"; enabled: vista.pagina > 0; onClicked: vista.irA(vista.pagina - 1) }
                Button {
                    id: contador
                    implicitHeight: 28
                    leftPadding: 4; rightPadding: 4
                    Accessible.name: "Ir al último turno"
                    background: Rectangle { radius: 14; color: contador.down ? vista.panel.capa(0.12) : "transparent"; border.color: contador.visualFocus ? vista.tinta : "transparent" }
                    contentItem: Text {
                        textFormat: Text.PlainText
                        text: (vista.pagina + 1) + " / " + vista.inicios.length + (vista.nuevaSinVer ? " •" : "")
                        color: vista.nuevaSinVer ? vista.acento : vista.tinta
                        style: Text.Outline; styleColor: vista.contornoFuerte
                        font.pixelSize: 12; font.weight: Font.DemiBold
                        font.features: { "tnum": 1 }
                        verticalAlignment: Text.AlignVCenter
                    }
                    onClicked: vista.irA(vista.inicios.length - 1)
                }
                Paso { simbolo: "›"; nombre: "Turno siguiente"; enabled: !vista.enUltima; onClicked: vista.irA(vista.pagina + 1) }
            }
            Chip {
                visible: !vista.rapido
                anchors.verticalCenter: parent.verticalCenter
                text: vista.escucha ? "● Escuchando" : vista.fase === "sin_audio" ? "Audio detenido" : "Escuchar"
                elegida: vista.escucha || vista.configEscucha
                Accessible.name: vista.escucha || vista.fase === "sin_audio" ? "Dejar de escuchar la reunión" : "Escuchar la reunión"
                onClicked: vista.alternarEscucha()
            }
            Paso {
                simbolo: "?"
                tamanoSimbolo: 14
                nombre: vista.verAyuda ? "Cerrar la ayuda" : "Ayuda: teclas y trucos con el ratón"
                onClicked: vista.alternarCapa("ayuda")
            }
            Paso {
                simbolo: "•••"
                tamanoSimbolo: 13
                implicitWidth: 36
                nombre: vista.verMenu ? "Cerrar el menú" : "Más: ajustes, chat, ocultar y borrar"
                onClicked: vista.alternarCapa("menu")
            }
        }
        // La pista flota sobre lo demás sin cambiar el alto de Ghost. Cuelga de la barra porque la
        // columna ni coloca ni dibuja lo que no ocupa sitio.
        Rectangle {
            id: globoPista
            z: 50
            visible: vista.verPista && !!vista.pistaDe && vista.pistaDe.visible
            readonly property point p: visible ? vista.pistaDe.mapToItem(barra, 0, 0) : Qt.point(0, 0)
            readonly property real debajo: visible ? p.y + vista.pistaDe.height + 5 : 0
            width: Math.min(textoPista.implicitWidth, Math.min(340, vista.width - 24)) + 20
            height: textoPista.height + 12
            x: visible ? Math.max(0, Math.min(vista.width - width, p.x + vista.pistaDe.width / 2 - width / 2)) : 0
            y: debajo + height <= vista.height ? debajo : Math.max(0, p.y - height - 5)
            radius: 8
            color: vista.claro ? "#f7fafaf8" : "#f70c0e12"
            border.color: vista.bordeBurbuja
            Texto {
                id: textoPista
                x: 10; y: 6
                width: globoPista.width - 20
                contorno: false
                font.pixelSize: 12
                text: vista.pista
            }
        }
    }
    // Menú de Voz: lo que antes ocupaba sitio fijo (avisos, Audio, Detener) vive aquí.
    Rectangle {
        id: menuVoz
        visible: vista.activa && vista.verMenu
        width: parent.width
        height: opciones.height + 20
        radius: 14
        color: vista.burbuja
        border.color: vista.bordeBurbuja
        Column {
            id: opciones
            x: 12; y: 10
            width: parent.width - 24
            spacing: 8
            Interruptor {
                text: "Elegir Q&A o Técnico según la pregunta"
                Accessible.name: "Elegir el modo automáticamente según la pregunta"
                elegida: vista.modoFijo === ""
                onClicked: vista.modoFijo = vista.modoFijo ? "" : vista.modoActual
            }
            Interruptor {
                visible: vista.automatico && !vista.nube && vista.fuente !== "micro"
                text: "Enviar también el audio de cada pregunta"
                Accessible.name: "Enviar a Gemini el audio del sistema de cada pregunta"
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
                width: parent.width
                colorContorno: vista.contornoFuerte
                font.pixelSize: 12
                color: vista.tenue
                text: (vista.nube ? "Cada frase que se oye se envía a Google. " : "") +
                      (vista.automatico && vista.fuente !== "micro" ? "A Gemini van cada pregunta que se oye y lo dicho en el minuto anterior" : "A Gemini van solo las preguntas que haces y las frases que eliges") +
                      (vista.fuentes ? ", con el texto de tus fuentes activas." : ".") +
                      (vista.usarAudio ? " También hasta 15 s de audio por pregunta." : "") +
                      " Al ocultar Ghost deja de escuchar y guarda tus respuestas; al volver al inicio se borran."
            }
            Flow {
                width: parent.width
                spacing: 6
                Accion {
                    text: vista.panel && vista.panel.abierto ? "Cerrar ajustes" : "Ajustes de Ghost"
                    leftPadding: 12; rightPadding: 12
                    onClicked: vista.panel.abierto = !vista.panel.abierto
                }
                Accion {
                    text: "Ocultar Ghost"
                    Accessible.name: "Ocultar Ghost sin perder las respuestas. Vuelve con la tecla Copilot"
                    leftPadding: 12; rightPadding: 12
                    onClicked: { vista.verMenu = false; vista.panel.solicitar("ocultar") }
                }
                AccionBorra { rotulo: "Borrar respuestas"; onHecho: vista.parar() }
                AccionBorra {
                    visible: !!vista.panel && !!vista.panel.conversacion
                    rotulo: "Chat y área de pantalla"
                    onHecho: { vista.panel.audio = false; vista.panel.chat = true }
                }
                AccionBorra { rotulo: "Volver al inicio"; onHecho: vista.panel.audio = false }
            }
        }
    }
    Rectangle { visible: vista.configEscucha && !vista.escucha; width: parent.width; height: 1; color: vista.panel ? vista.panel.capa(.2) : "transparent" }
    Row {
        visible: vista.configEscucha && !vista.escucha
        width: parent.width
        spacing: 8
        Rectangle {
            width: 8; height: 8; radius: 4; anchors.verticalCenter: parent.verticalCenter
            color: vista.acento
        }
        Texto {
            width: parent.width-16
            font.pixelSize: 15; font.weight: Font.DemiBold
            text: "Escuchar la reunión"
        }
    }
    component Eleccion: Row {
        id: eleccion
        property string titulo
        property var opciones: []   // [texto, valor, explicación]
        property var valor
        signal elegido(var v)
        width: vista.width
        spacing: 6
        Texto { width: 168; anchors.verticalCenter: parent.verticalCenter; text: eleccion.titulo }
        Repeater {
            model: eleccion.opciones
            Accion {
                required property var modelData
                width: (eleccion.width - 168 - 6 * eleccion.opciones.length) / eleccion.opciones.length
                text: modelData[0]
                elegida: eleccion.valor === modelData[1]
                Accessible.name: modelData[2]
                onClicked: eleccion.elegido(modelData[1])
            }
        }
    }
    Eleccion {
        visible: vista.configEscucha && !vista.escucha
        titulo: "¿A quién escucho?"
        valor: vista.fuente
        opciones: [["A los demás", "sistema", "Todo lo que suena en este equipo: la reunión y también las notificaciones"],
                   ["A mí", "micro", "Solo tu micrófono"], ["A todos", "ambos", "La reunión y tu micrófono, por separado"]]
        onElegido: v => vista.fuente = v
    }
    Eleccion {
        visible: vista.configEscucha && !vista.escucha && vista.fuente !== "micro"
        titulo: "Si alguien pregunta…"
        valor: vista.automatico
        opciones: [["Respondo si me lo pides", false, "Tocas una frase de la reunión y pulsas «Responder»"],
                   ["Respondo solo", true, "Auto: Ghost contesta en cuanto oye una pregunta"]]
        onElegido: v => { if (v !== vista.automatico) vista.alternarAuto() }
    }
    Eleccion {
        visible: vista.configEscucha && !vista.escucha
        titulo: "¿Quién lo pasa a texto?"
        valor: vista.nube
        opciones: [["Este equipo", false, "La voz no sale de tu equipo"], ["Gemini, por internet", true, "Cada frase se envía a Google"]]
        onElegido: v => { if (v) vista.conGemini(() => { vista.nube = true }); else vista.nube = false }
    }
    Row {
        visible: vista.configEscucha && !vista.escucha
        width: parent.width
        spacing: 6
        Interruptor {
            text: "Usar mis fuentes"
            Accessible.name: "Responder con el texto de tus documentos y notas activos"
            elegida: vista.fuentes
            onClicked: vista.fuentes=!vista.fuentes
        }
        Interruptor {
            visible: vista.automatico && !vista.nube && vista.fuente !== "micro"
            text: "Enviar también el audio"
            Accessible.name: "Gemini oye la pregunta además de leerla: entiende mejor si el texto salió mal"
            elegida: vista.usarAudio
            onClicked: {
                if (vista.usarAudio) vista.ajustarAudio(false)
                else vista.conGemini(() => {
                    if (vista.automatico && !vista.nube && vista.fuente !== "micro")
                        vista.ajustarAudio(true)
                })
            }
        }
    }
    // Las explicaciones solo antes de empezar; durante la sesión manda el feed.
    Texto {
        visible: vista.configEscucha && !vista.escucha
        width: parent.width; font.pixelSize: 12
        color: vista.tenue
        text: ({sistema: "Oigo todo lo que suena en el equipo, también las notificaciones.",
                micro: "Oigo solo tu micrófono.",
                ambos: "Oigo el equipo y tu micrófono por separado. Usa audífonos para evitar el eco."})[vista.fuente]
              + (vista.nube ? " Cada frase se envía a Google: pide permiso a los demás." : " La voz se pasa a texto en este equipo.")
              + (vista.automatico && vista.fuente !== "micro" ? " A Gemini van cada pregunta, lo dicho en el minuto anterior y tu plantilla" : " A Gemini van solo las frases que elijas y tu plantilla")
              + (vista.fuentes ? ", con el texto de tus fuentes activas." : ".")
              + (vista.usarAudio ? " También hasta 15 s de audio por pregunta, con las notificaciones que suenen: pide permiso. Si el audio falla, se usa el texto." : "")
              + " Puede consumir crédito. Al ocultar Ghost deja de escuchar."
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
    // El gestor de fuentes (el del chat) necesita estos datos del contenedor.
    QtObject {
        id: puente
        readonly property var contexto: vista.panel ? vista.panel.contexto : null
        readonly property bool claro: vista.claro
        readonly property color tinta: vista.tinta
        readonly property color suave: vista.panel ? vista.panel.suave : "#d4d4cf"
        readonly property bool reducirMovimiento: vista.panel ? vista.panel.reducirMovimiento : true
        readonly property bool activa: !!vista.panel && !!vista.panel.estado && vista.panel.estado.privacidad === "activa"
        function capa(a) { return vista.panel ? vista.panel.capa(a) : Qt.rgba(1, 1, 1, a) }
        function pedirTeclado(c) { if (vista.panel) vista.panel.pedirTeclado(c) }
        function soltarTeclado() { if (vista.panel) vista.panel.soltarTeclado() }
    }
    // Ayuda «?»: todas las teclas, agrupadas por lo que haces.
    Rectangle {
        id: ayuda
        visible: vista.activa && vista.verAyuda
        width: parent.width
        height: columnaAyuda.height + 24
        radius: 14
        color: vista.superficie
        border.color: vista.bordeBurbuja
        Column {
            id: columnaAyuda
            x: 16; y: 12
            width: parent.width - 32
            spacing: 8
            Item {
                width: parent.width; height: 28
                Texto { text: "Teclas de Ghost"; anchors.verticalCenter: parent.verticalCenter; font.pixelSize: 15; font.weight: Font.Bold }
                Row {
                    anchors.right: parent.right
                    spacing: 4
                    Chip { anchors.verticalCenter: parent.verticalCenter; text: "Ver la bienvenida"; onClicked: { vista.alternarCapa(""); vista.rapido = false; vista.panel.bienvenidaVista = false } visible: feed.count === 0 }
                    Paso { simbolo: "×"; nombre: "Cerrar la ayuda (Esc)"; onClicked: vista.alternarCapa("ayuda") }
                }
            }
            Texto { width: parent.width; font.pixelSize: 12; color: vista.tenue; text: "Funcionan desde cualquier programa mientras Ghost esté abierto, aunque no lo veas." }
            Flow {
                width: parent.width
                spacing: vista.width < 600 ? 8 : 24
                Repeater {
                    model: [
                        [["Siempre", ""], ["Copilot", "Mostrar u ocultar Ghost"], ["Super Alt ↑ ↓", "Más o menos transparente"], ["Super Alt T", "Que los clics pasen detrás"], ["Super Alt W", "Escribir en Ghost; Esc para volver"], ["Super Alt P", "Cambiar Ghost de sitio"],
                         ["Gráficas y tests", ""], ["Super Alt Q", "Resolver lo que hay en pantalla"], ["Super Alt A", "Guardar esta pantalla para después"],
                         ["Con el ratón", ""], ["Arrastrar la barra", "Mover Ghost"], ["Rueda en la barra", "Más o menos transparente"]],
                        [["Ejercicios", ""], ["Super Alt R", "Leer la ventana del ejercicio"], ["Super Alt V", "Preguntar lo que copiaste"], ["Super Alt ← →", "Paso anterior o siguiente"],
                         ["Super Alt C", "Copiar el código del paso"], ["Super Alt E", "Arreglar un error"], ["Super Alt D", "Partir en más pasos"], ["Super Alt S", "Ver la solución completa"]]
                    ]
                    delegate: Column {
                        id: grupo
                        required property var modelData
                        width: vista.width < 600 ? columnaAyuda.width : (columnaAyuda.width - 24) / 2
                        spacing: 3
                        Repeater {
                            model: grupo.modelData
                            delegate: Item {
                                required property var modelData
                                readonly property bool titulo: modelData[1] === ""
                                width: grupo.width
                                height: titulo ? 24 : 21
                                Texto {
                                    visible: parent.titulo
                                    anchors.bottom: parent.bottom
                                    text: parent.modelData[0].toUpperCase()
                                    font.pixelSize: 11; font.weight: Font.DemiBold; font.letterSpacing: 0.6
                                    color: vista.acento
                                }
                                Texto {
                                    visible: !parent.titulo
                                    anchors.verticalCenter: parent.verticalCenter
                                    width: parent.width - teclas.width - 8
                                    elide: Text.ElideRight; wrapMode: Text.NoWrap
                                    text: parent.modelData[1]
                                }
                                Texto {
                                    id: teclas
                                    visible: !parent.titulo
                                    anchors.right: parent.right
                                    anchors.verticalCenter: parent.verticalCenter
                                    wrapMode: Text.NoWrap
                                    text: parent.modelData[0]
                                    font.family: "JetBrains Mono"; font.pixelSize: 11
                                    color: vista.tenue
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    // Fuentes: el mismo gestor que tenía el chat, aquí mismo, sin perder la sesión.
    Rectangle {
        id: marcoFuentes
        visible: vista.activa && vista.verFuentes && !vista.verAyuda
        width: parent.width
        height: Math.min(gestorFuentes.alto + 24, 430)
        radius: 14
        color: vista.superficie
        border.color: vista.bordeBurbuja
        Loader {
            id: gestorFuentes
            active: marcoFuentes.visible && !!puente.contexto
            x: 12; y: 12
            width: parent.width - 24
            height: parent.height - 24
            readonly property real alto: item ? item.contentHeight : 120
            sourceComponent: ScrollView {
                clip: true
                contentWidth: availableWidth
                function campoVisible() { return gestor.campoVisible() }
                Contexto { id: gestor; width: parent ? parent.width : 0; chat: puente }
            }
        }
    }
    // Sin turnos, una guía en vez de un hueco: la bienvenida una vez; luego, en Técnico,
    // cómo darle el ejercicio, y en Q&A una pista corta.
    Rectangle {
        id: vacio
        visible: vista.activa && feed.count === 0 && !vista.rapido && !vista.configEscucha && !vista.verAyuda && !vista.verFuentes
        width: parent.width
        height: contenidoVacio.height + 28
        radius: 14
        color: vista.superficie
        border.color: vista.bordeBurbuja
        readonly property bool primeraVez: !!vista.panel && !vista.panel.bienvenidaVista
        Column {
            id: contenidoVacio
            x: 16; y: 14
            width: parent.width - 32
            spacing: 12
            Column {
                visible: vacio.primeraVez
                width: parent.width
                spacing: 12
                Column {
                    width: parent.width
                    spacing: 4
                    Texto { text: "Hola. ¿Qué quieres hacer?"; font.pixelSize: 19; font.weight: Font.Bold }
                    Texto { width: parent.width; color: vista.tenue; text: "Empieza por cualquiera; las tres usan esta misma ventana." }
                }
                Row {
                    width: parent.width
                    spacing: 10
                    Repeater {
                        model: [["Escuchar la reunión", "Oye la pregunta y te sugiere qué decir, en el idioma en que te hablan.", "Botón Escuchar"],
                                ["Resolver un ejercicio", "Lee el enunciado de tu pantalla y te da el código por pasos.", "Super Alt R"],
                                ["Una gráfica o un test", "Te da la opción correcta y la cuenta en dos líneas.", "Super Alt Q"]]
                        delegate: Button {
                            id: camino
                            required property var modelData
                            required property int index
                            width: (contenidoVacio.width - 20) / 3
                            padding: 14
                            Accessible.name: modelData[0]
                            scale: down ? 0.98 : 1
                            Behavior on scale { enabled: !(vista.panel && vista.panel.reducirMovimiento); NumberAnimation { duration: 120; easing.type: Easing.OutCubic } }
                            background: Rectangle {
                                radius: 12
                                color: camino.hovered ? vista.panel.capa(0.10) : vista.panel.capa(0.05)
                                border.color: camino.visualFocus ? vista.tinta : vista.bordeBurbuja
                            }
                            contentItem: Column {
                                spacing: 6
                                Texto { width: parent.width; text: camino.modelData[0]; font.pixelSize: 15; font.weight: Font.DemiBold }
                                Texto { width: parent.width; text: camino.modelData[1]; font.pixelSize: 12; color: vista.tenue }
                                Texto { text: camino.modelData[2]; font.family: "JetBrains Mono"; font.pixelSize: 11; color: vista.acento }
                            }
                            onClicked: vista.empezarCon(index)
                        }
                    }
                }
                Item {
                    width: parent.width
                    height: entendido.height
                    Texto {
                        anchors.left: parent.left; anchors.right: entendido.left; anchors.rightMargin: 12
                        anchors.verticalCenter: parent.verticalCenter
                        font.pixelSize: 12; color: vista.tenue
                        text: "¿Olvidaste una tecla? Toca ? en la barra. Este mensaje sale solo la primera vez."
                    }
                    Accion { id: entendido; anchors.right: parent.right; leftPadding: 14; rightPadding: 14; text: "Entendido"; onClicked: vista.panel.bienvenidaVista = true }
                }
            }
            Column {
                visible: !vacio.primeraVez && vista.modoVisible === "tecnico"
                width: parent.width
                spacing: 10
                Texto { text: "Dale a Ghost el ejercicio"; font.pixelSize: 17; font.weight: Font.Bold }
                Texto { width: parent.width; color: vista.tenue; text: "Haz clic en la ventana del ejercicio y vuelve aquí para leerla, o copia el enunciado y pégalo. No hace falta escuchar la reunión." }
                Row {
                    spacing: 8
                    Accion { elegida: true; leftPadding: 14; rightPadding: 14; text: "Leer la ventana del ejercicio · Super Alt R"; onClicked: vista.leerPantalla() }
                    Accion { leftPadding: 14; rightPadding: 14; text: "Pegar lo copiado · Super Alt V"; onClicked: vista.pegarPortapapeles() }
                }
            }
            Texto {
                visible: !vacio.primeraVez && vista.modoVisible !== "tecnico"
                width: parent.width
                color: vista.tenue
                text: !vista.escucha ? "Escribe una pregunta abajo, pulsa «Leer pantalla» o «Escuchar» para la reunión."
                    : vista.fuente === "micro" ? "Te escucho a ti. Toca lo que has dicho, en la barra, para pedir una respuesta."
                    : vista.automatico ? "Escuchando. Cuando alguien pregunte, la respuesta sale aquí."
                    : "Escuchando, pero solo respondo si me lo pides: toca la frase en la barra y pulsa «Responder»."
            }
            Accion {
                visible: !vacio.primeraVez && vista.modoVisible !== "tecnico" && vista.escucha && !vista.automatico && vista.fuente !== "micro"
                leftPadding: 14; rightPadding: 14
                text: "Responder solo cuando pregunten"
                onClicked: vista.alternarAuto()
            }
        }
    }
    ListModel { id: turnos }
    ListModel { id: feed }
    // La transcripción lleva la superficie de las burbujas, con un mínimo de opacidad: son varias
    // líneas seguidas, y sobre un documento claro el tinte normal no basta para leerlas.
    Rectangle {
        id: fondoLista
        visible: vista.activa && vista.verTranscripcion && !vista.rapido
        width: parent.width; height: lista.height + 16
        radius: 14
        color: Qt.rgba(vista.burbuja.r, vista.burbuja.g, vista.burbuja.b, Math.max(vista.tinte, 0.82))
        border.color: vista.bordeBurbuja
        ListView {
            id: lista
            x: 12; y: 8
            width: parent.width - 18; height: Math.min(contentHeight, 132); spacing: 6; clip: true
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
                        color: vista.panel ? vista.panel.suave : vista.tinta
                        text: (origen==="micro" ? "TÚ" : "REUNIÓN") + "  ·  " + idioma.toUpperCase() + (["es","en"].includes(idioma) ? "" : "  ·  Revisar idioma")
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
    }
    // Turno actual en «Z»: la pregunta arriba a la izquierda (60 %) y la respuesta abajo a la
    // derecha (85 %). Solo se ve un turno; «‹ n / m ›» en la barra lleva a los anteriores.
    Item {
        id: turno
        visible: vista.activa && feed.count > 0 && vista.modoActual !== "tecnico" && !vista.rapido
        width: parent.width
        height: columnaTurno.height
        Column {
            id: columnaTurno
            width: parent.width
            spacing: 8
            Repeater {
                model: feed
                delegate: Item {
                    id: elemento
                    required property int index
                    required property string tipo
                    required property string texto
                    required property string hora
                    required property string envio
                    required property bool ok
                    required property bool espera
                    required property string incompleta
                    required property bool visto
                    // «?? 0»: al recortar el feed, «inicios» se acorta un instante antes de ajustar la página.
                    readonly property int desde: vista.inicios.length ? (vista.inicios[vista.pagina] ?? 0) : 0
                    readonly property int hasta: vista.pagina + 1 < vista.inicios.length ? vista.inicios[vista.pagina + 1] : feed.count
                    visible: index >= desde && index < hasta
                    width: columnaTurno.width
                    height: visible ? (tipo === "pregunta" ? globoPregunta.height : tipo === "propio" ? propio.height : globoRespuesta.height) : 0
                    onHeightChanged: if (visible && tipo === "pregunta") vista.altoPregunta = height
                    onVisibleChanged: if (visible && tipo === "pregunta") vista.altoPregunta = height
                    // Entrada única: aparece y sube 6 px en 180 ms. Sin movimiento si se pidió reducirlo.
                    property real aparicion: visto ? 1 : 0
                    opacity: aparicion
                    transform: Translate { y: (1 - elemento.aparicion) * 6 }
                    NumberAnimation on aparicion {
                        running: !elemento.visto
                        to: 1; duration: 180; easing.type: Easing.OutQuint
                        onFinished: feed.setProperty(elemento.index, "visto", true)
                    }
                    // Pregunta: burbuja compacta, dos líneas; al tocarla se ve entera.
                    Rectangle {
                        id: globoPregunta
                        visible: elemento.tipo === "pregunta"
                        readonly property real maximo: Math.round(elemento.width * 0.6)
                        width: Math.min(maximo, textoPregunta.implicitWidth + 24)
                        height: textoPregunta.height + 16
                        radius: 12
                        color: vista.burbujaPregunta
                        border.color: vista.bordeBurbuja
                        Texto {
                            id: textoPregunta
                            x: 12; y: 8
                            width: globoPregunta.maximo - 24
                            colorContorno: vista.contornoFuerte
                            font.pixelSize: 13
                            maximumLineCount: vista.preguntaAbierta ? 12 : 2
                            elide: Text.ElideRight
                            text: elemento.hora + "  ·  " + elemento.texto
                        }
                        MouseArea { anchors.fill: parent; onClicked: vista.preguntaAbierta = !vista.preguntaAbierta }
                        Accessible.role: Accessible.Button
                        Accessible.name: vista.preguntaAbierta ? "Plegar la pregunta" : "Ver la pregunta entera"
                    }
                    // Lo que dijiste tú por el micrófono: a la derecha, sin burbuja.
                    Texto {
                        id: propio
                        visible: elemento.tipo === "propio"
                        colorContorno: vista.contornoFuerte
                        width: parent.width
                        horizontalAlignment: Text.AlignRight
                        font.pixelSize: 13
                        opacity: 0.8
                        text: "Tú · " + elemento.texto
                    }
                    // Respuesta: burbuja ancha a la derecha. Si no cabe en la franja, se
                    // desplaza solo por dentro; la línea de contexto queda siempre al pie.
                    Rectangle {
                        id: globoRespuesta
                        visible: elemento.tipo === "respuesta"
                        readonly property real ancho: Math.round(elemento.width * 0.85)
                        readonly property real limite: Math.max(110, (vista.panel ? vista.panel.altoHud : 320) - vista.altoBarra - vista.altoPregunta - 28
                                                         - (fondoLista.visible ? fondoLista.height + 10 : 0) - (menuVoz.visible ? menuVoz.height + 10 : 0))
                        anchors.right: parent.right
                        width: ancho
                        height: desliza.height + pie.alto + 20
                        radius: 14
                        color: vista.burbujaRespuesta
                        border.color: vista.bordeRespuesta
                        Flickable {
                            id: desliza
                            x: 14; y: 10
                            width: parent.width - 20
                            height: Math.min(cuerpoRespuesta.height, globoRespuesta.limite - pie.alto - 20)
                            contentHeight: cuerpoRespuesta.height
                            boundsBehavior: Flickable.StopAtBounds
                            clip: true
                            ScrollBar.vertical: ScrollBar { policy: desliza.contentHeight > desliza.height ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff }
                            Column {
                                id: cuerpoRespuesta
                                width: desliza.width - 10
                                spacing: 6
                                Row {
                                    visible: elemento.espera
                                    spacing: 12
                                    Texto { colorContorno: vista.contornoFuerte; font.pixelSize: 13; opacity: 0.85; text: elemento.texto ? "Escribiendo…" : "Consultando a Gemini…" }
                                    Texto {
                                        colorContorno: vista.contornoFuerte
                                        font.pixelSize: 13; font.underline: true
                                        color: vista.acento
                                        text: "Cancelar"
                                        MouseArea { anchors.fill: parent; anchors.margins: -8; onClicked: vista.cancelar() }
                                        Accessible.role: Accessible.Button
                                        Accessible.name: "Cancelar respuesta"
                                    }
                                }
                                Loader {
                                    width: parent.width
                                    active: elemento.tipo === "respuesta" && (!elemento.espera || elemento.texto.length > 0)
                                    visible: active
                                    sourceComponent: Respuesta {
                                        texto: elemento.texto
                                        claro: vista.claro
                                        reducirMovimiento: vista.panel ? vista.panel.reducirMovimiento : true
                                        tamano: 15
                                        interlineado: 1.32
                                        contorno: true
                                        colorContorno: vista.contornoFuerte
                                    }
                                }
                                NotaIncompleta { motivo: elemento.incompleta }
                            }
                        }
                        // Pie, siempre visible: qué contexto llevó la respuesta y qué hacer con ella.
                        Item {
                            id: pie
                            x: 14
                            anchors.bottom: parent.bottom; anchors.bottomMargin: 6
                            width: parent.width - 20
                            height: 24
                            readonly property bool hayPie: !elemento.espera && elemento.texto.length > 0
                            readonly property real alto: hayPie ? height : 0
                            visible: hayPie
                            Texto {
                                anchors.left: parent.left; anchors.right: accionesPie.left; anchors.rightMargin: 8
                                anchors.verticalCenter: parent.verticalCenter
                                colorContorno: vista.contornoFuerte
                                font.pixelSize: 11
                                wrapMode: Text.NoWrap
                                elide: Text.ElideRight
                                color: elemento.ok ? vista.acento : (vista.panel ? vista.panel.avisoColor : vista.tinta)
                                text: elemento.envio
                            }
                            Row {
                                id: accionesPie
                                anchors.right: parent.right
                                anchors.verticalCenter: parent.verticalCenter
                                Chip {
                                    visible: elemento.ok
                                    text: vista.copiado ? "Copiada ✓" : "Copiar"
                                    Accessible.name: "Copiar la respuesta (Super+Alt+C)"
                                    onClicked: vista.copiarActual()
                                }
                                Chip {
                                    visible: !elemento.ok && !vista.pendiente && vista.sePuedeReintentar()
                                    text: "Reintentar"
                                    Accessible.name: "Volver a pedir esta respuesta"
                                    onClicked: vista.reintentar()
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    // Modo Técnico: la fase activa ocupa el centro (código y diff) y abajo quedan la prueba
    // y tres acciones que reutilizan el ejercicio actual. Alto máximo ~400 px.
    // Cuerpo de Rápido: el resultado exacto en grande y, debajo, la cuenta o la regla que lo comprueba.
    Rectangle {
        id: cuerpoRapido
        visible: vista.activa && vista.rapido
        width: parent.width
        height: 86
        radius: 14
        color: vista.burbuja
        border.color: vista.bordeBurbuja
        readonly property bool analizando: vista.rapidoEstado === "analizando"
        Row {
            id: accionesRapidas
            anchors.right: parent.right; anchors.rightMargin: 8
            y: 8
            spacing: 4
            Chip {
                visible: gemini.hayLote && !vista.pendiente
                text: "Revisar"
                Accessible.name: "Volver a resolverlo con más calma, con un modelo más capaz"
                onClicked: vista.rapidoResolver(true)
            }
            Chip {
                visible: !vista.pendiente
                text: gemini.enCola ? "Resolver " + Math.min(gemini.enCola + 1, 4) : "Resolver"
                Accessible.name: "Capturar la ventana activa y resolver" + (gemini.enCola ? " junto con las anexadas" : "")
                onClicked: vista.rapidoResolver(false)
            }
            Chip {
                visible: vista.pendiente
                text: "Cancelar"
                Accessible.name: "Cancelar el análisis"
                onClicked: vista.cancelar()
            }
        }
        Texto {
            id: lineaRapida
            x: 14; y: 10
            width: accionesRapidas.x - x - 8
            font.pixelSize: 19; font.weight: Font.Bold
            font.features: { "tnum": 1 }
            wrapMode: Text.NoWrap
            elide: Text.ElideRight
            colorContorno: vista.contornoFuerte
            color: vista.rapidoEstado === "error" && vista.panel ? vista.panel.avisoColor
                 : vista.rapidoLinea1 ? vista.textoRespuesta : vista.tinta
            opacity: vista.rapidoLinea1 ? 1 : 0.72
            text: vista.rapidoLinea1 || (cuerpoRapido.analizando
                ? (vista.rapidoLote > 0 ? "Analizando " + vista.rapidoLote + (vista.rapidoLote === 1 ? " captura…" : " capturas…") : "Re-analizando…")
                : "Listo para resolver")
        }
        Texto {
            x: 14
            anchors.top: lineaRapida.bottom; anchors.topMargin: 4
            width: parent.width - 28
            font.pixelSize: 12
            color: vista.tenue
            maximumLineCount: 2
            elide: Text.ElideRight
            text: vista.rapidoLinea2 || (vista.rapidoLinea1 ? "" : cuerpoRapido.analizando ? "Leyendo la ventana que estabas usando…"
                : gemini.enCola ? "Pantallas guardadas. Resolver las envía junto con la ventana actual."
                : vista.vigiaPausado ? "En pausa: vuelve a " + vista.appVigilada + " para seguir."
                : vista.autoPantalla ? "Vigilando solo la ventana de " + vista.appVigilada + "."
                : "Haz clic en la gráfica o el test y pulsa Resolver, o usa Super+Alt+Q.")
        }
    }
    Column {
        id: tecnico
        visible: vista.activa && feed.count > 0 && vista.modoActual === "tecnico" && !vista.rapido
        width: parent.width
        spacing: 8
        // Preguntas laterales: lo que te preguntan mientras programas. Va encima de la fase sin
        // quitarla; la pregunta en gris y lo que vas a decir en burdeos, como en Q&A.
        Rectangle {
            id: franjaLateral
            readonly property var l: vista.lateralActual
            readonly property real alto: visible ? height + parent.spacing : 0
            visible: !!l
            width: parent.width
            height: vista.lateralPlegada ? 28 : cabeceraLateral.height + cuerpoLateral.height + pieLateral.alto + 22
            radius: vista.lateralPlegada ? 14 : 12
            color: vista.burbujaRespuesta
            border.color: vista.bordeRespuesta
            Row {
                id: cabeceraLateral
                x: 12; y: vista.lateralPlegada ? 3 : 8
                width: parent.width - 20
                height: 22
                spacing: 6
                Texto {
                    width: parent.width - controlesLateral.width - 6
                    anchors.verticalCenter: parent.verticalCenter
                    colorContorno: vista.contornoFuerte
                    font.pixelSize: 12
                    color: vista.tenue
                    wrapMode: Text.NoWrap
                    elide: Text.ElideRight
                    text: !franjaLateral.l ? "" : (vista.lateralPlegada ? vista.laterales.length + (vista.laterales.length === 1 ? " pregunta" : " preguntas") + "  ·  " : franjaLateral.l.hora + "  ·  ") + franjaLateral.l.pregunta
                    MouseArea {
                        anchors.fill: parent
                        enabled: vista.lateralPlegada
                        onClicked: vista.lateralPlegada = false
                    }
                }
                Row {
                    id: controlesLateral
                    anchors.verticalCenter: parent.verticalCenter
                    spacing: 2
                    Paso { visible: !vista.lateralPlegada && vista.laterales.length > 1; simbolo: "‹"; nombre: "Pregunta lateral anterior"; tamanoSimbolo: 15; implicitWidth: 22; implicitHeight: 22; enabled: vista.lateralIndice > 0; onClicked: vista.lateralIndice -= 1 }
                    Texto {
                        visible: !vista.lateralPlegada && vista.laterales.length > 1
                        anchors.verticalCenter: parent.verticalCenter
                        colorContorno: vista.contornoFuerte
                        font.pixelSize: 12
                        text: (vista.lateralIndice + 1) + " / " + vista.laterales.length
                    }
                    Paso { visible: !vista.lateralPlegada && vista.laterales.length > 1; simbolo: "›"; nombre: "Pregunta lateral siguiente"; tamanoSimbolo: 15; implicitWidth: 22; implicitHeight: 22; enabled: vista.lateralIndice < vista.laterales.length - 1; onClicked: vista.lateralIndice += 1 }
                    Pastilla {
                        visible: !vista.lateralPlegada && !!franjaLateral.l && !franjaLateral.l.espera
                        interactiva: true
                        enabled: !vista.pendiente
                        text: "Abrir como ejercicio"
                        Accessible.name: "Abrir esta pregunta como un ejercicio nuevo"
                        onClicked: vista.abrirComoEjercicio()
                    }
                    Paso {
                        simbolo: vista.lateralPlegada ? "▾" : "×"
                        nombre: vista.lateralPlegada ? "Ver las preguntas laterales" : "Plegar las preguntas laterales"
                        tamanoSimbolo: 14; implicitWidth: 22; implicitHeight: 22
                        onClicked: vista.lateralPlegada = !vista.lateralPlegada
                    }
                }
            }
            Flickable {
                id: cuerpoLateral
                visible: !vista.lateralPlegada
                x: 12; y: cabeceraLateral.y + cabeceraLateral.height + 4
                width: parent.width - 18
                // Unas cuatro líneas; si la respuesta es más larga, se desplaza por dentro.
                height: visible ? Math.min(contenidoLateral.height, 82) : 0
                contentHeight: contenidoLateral.height
                boundsBehavior: Flickable.StopAtBounds
                clip: true
                ScrollBar.vertical: ScrollBar { policy: cuerpoLateral.contentHeight > cuerpoLateral.height ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff }
                Column {
                    id: contenidoLateral
                    width: cuerpoLateral.width - 10
                    spacing: 4
                    Row {
                        visible: !!franjaLateral.l && franjaLateral.l.espera
                        spacing: 12
                        Texto { colorContorno: vista.contornoFuerte; font.pixelSize: 13; opacity: 0.85; text: franjaLateral.l && franjaLateral.l.texto ? "Escribiendo…" : "Consultando a Gemini…" }
                        Texto {
                            colorContorno: vista.contornoFuerte
                            font.pixelSize: 13; font.underline: true
                            color: vista.acento
                            text: "Cancelar"
                            MouseArea { anchors.fill: parent; anchors.margins: -8; onClicked: vista.cancelar() }
                            Accessible.role: Accessible.Button
                            Accessible.name: "Cancelar respuesta"
                        }
                    }
                    Respuesta {
                        visible: !!franjaLateral.l && franjaLateral.l.texto.length > 0
                        width: parent.width
                        texto: franjaLateral.l ? franjaLateral.l.texto : ""
                        claro: vista.claro
                        reducirMovimiento: vista.panel ? vista.panel.reducirMovimiento : true
                        tamano: 14
                        interlineado: 1.3
                        contorno: true
                        colorContorno: vista.contornoFuerte
                    }
                    NotaIncompleta {
                        motivo: franjaLateral.l && !franjaLateral.l.espera ? franjaLateral.l.incompleta : ""
                        indice: franjaLateral.l ? franjaLateral.l.indice : -1
                    }
                }
            }
            Texto {
                id: pieLateral
                visible: !vista.lateralPlegada && hayPie
                x: 12
                anchors.bottom: parent.bottom; anchors.bottomMargin: 7
                width: parent.width - 24
                readonly property bool hayPie: !!franjaLateral.l && !franjaLateral.l.espera && franjaLateral.l.envio.length > 0
                readonly property real alto: !vista.lateralPlegada && hayPie ? implicitHeight + 2 : 0
                colorContorno: vista.contornoFuerte
                font.pixelSize: 11
                wrapMode: Text.NoWrap
                elide: Text.ElideRight
                color: franjaLateral.l && franjaLateral.l.ok ? vista.acento : (vista.panel ? vista.panel.avisoColor : vista.tinta)
                text: franjaLateral.l ? franjaLateral.l.envio : ""
            }
        }
        Rectangle {
            id: hojaTecnica
            width: parent.width
            height: cabeceraFase.height + codigoFase.height + 26 + pieFase.alto
            radius: 14
            color: vista.burbuja
            border.color: vista.bordeBurbuja
            Text {
                id: cabeceraFase
                x: 14; y: 10
                width: parent.width - 28
                textFormat: Text.StyledText
                wrapMode: Text.NoWrap
                elide: Text.ElideRight
                color: vista.tinta
                style: Text.Outline; styleColor: vista.contornoFuerte
                font.pixelSize: 13
                text: (vista.faseActual ? "<b>Fase " + vista.faseActual.numero + (vista.faseActual.titulo ? " · " + vista.escapar(vista.faseActual.titulo) : "") + "</b>&nbsp;&nbsp;&nbsp;" : "")
                      + "<font color=\"" + vista.tenue + "\">" + vista.escapar(vista.preguntaVisible) + "</font>"
            }
            Flickable {
                id: codigoFase
                x: 14; y: cabeceraFase.y + cabeceraFase.height + 8
                width: parent.width - 20
                readonly property real limite: (vista.panel ? vista.panel.altoHud : 400) - vista.altoBarra - 34 - 16 - cabeceraFase.height - 30 - pieFase.alto
                                               - (menuVoz.visible ? menuVoz.height + 10 : 0) - franjaLateral.alto
                height: Math.max(80, Math.min(cuerpoFase.height, limite))
                contentHeight: cuerpoFase.height
                boundsBehavior: Flickable.StopAtBounds
                clip: true
                ScrollBar.vertical: ScrollBar { policy: codigoFase.contentHeight > codigoFase.height ? ScrollBar.AsNeeded : ScrollBar.AlwaysOff }
                Column {
                    id: cuerpoFase
                    width: codigoFase.width - 10
                    spacing: 6
                    Row {
                        visible: vista.esperaActual
                        spacing: 12
                        Texto { colorContorno: vista.contornoFuerte; font.pixelSize: 13; opacity: 0.85; text: vista.faseActual ? "Escribiendo…" : "Preparando las fases…" }
                        Texto {
                            colorContorno: vista.contornoFuerte
                            font.pixelSize: 13; font.underline: true
                            color: vista.acento
                            text: "Cancelar"
                            MouseArea { anchors.fill: parent; anchors.margins: -8; onClicked: vista.cancelar() }
                            Accessible.role: Accessible.Button
                            Accessible.name: "Cancelar respuesta"
                        }
                    }
                    Respuesta {
                        visible: !!vista.faseActual
                        width: parent.width
                        bloquesFijos: vista.faseActual ? vista.faseActual.bloques : []
                        claro: vista.claro
                        reducirMovimiento: vista.panel ? vista.panel.reducirMovimiento : true
                        tamano: 14
                        interlineado: 1.3
                        contorno: true
                        colorContorno: vista.contornoFuerte
                    }
                    NotaIncompleta { motivo: vista.esperaActual ? "" : vista.incompletaVisible }
                }
            }
            // Fuera del desplazamiento, para que no compita con la última línea de código.
            Texto {
                id: pieFase
                x: 14
                anchors.bottom: parent.bottom; anchors.bottomMargin: 8
                width: parent.width - 28
                readonly property bool hayPie: !vista.esperaActual && vista.envioVisible.length > 0
                readonly property real alto: hayPie ? implicitHeight + 4 : 0
                visible: hayPie
                colorContorno: vista.contornoFuerte
                font.pixelSize: 11
                wrapMode: Text.NoWrap
                elide: Text.ElideRight
                color: vista.acento
                text: vista.envioVisible
            }
        }
        // Barra inferior: la prueba de la fase y las acciones rápidas sobre este ejercicio.
        Rectangle {
            visible: !vista.esperaActual
            width: parent.width
            height: 34
            radius: 17
            color: vista.burbuja
            border.color: vista.bordeBurbuja
            Texto {
                x: 14
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width - accionesTec.width - 28
                colorContorno: vista.contornoFuerte
                font.pixelSize: 12
                wrapMode: Text.NoWrap
                elide: Text.ElideRight
                text: vista.faseActual && vista.faseActual.test ? "TEST  " + vista.faseActual.test : "Sin prueba en esta fase"
                opacity: vista.faseActual && vista.faseActual.test ? 1 : 0.7
            }
            Row {
                id: accionesTec
                anchors.right: parent.right; anchors.rightMargin: 5
                anchors.verticalCenter: parent.verticalCenter
                spacing: 4
                Chip { text: "Arreglar error"; Accessible.name: "Enviar la ventana con el error y pedir solo la corrección (Super+Alt+E)"; enabled: !vista.pendiente; onClicked: vista.accionTecnica("fix") }
                Chip { text: "Más pasos"; Accessible.name: "Partir el ejercicio en más pasos (Super+Alt+D)"; enabled: !vista.pendiente; onClicked: vista.accionTecnica("fases") }
                Chip { text: "Solución"; Accessible.name: "Pedir solo la solución final (Super+Alt+S)"; enabled: !vista.pendiente; onClicked: vista.accionTecnica("solucion") }
            }
        }
    }
    Accion {
        visible: (vista.pendiente && !vista.activa) || (!vista.pendiente && vista.colaAuto.length > 0)
        width: parent.width
        text: vista.pendiente ? "Cancelar respuesta" : "Responder siguiente pregunta"
        onClicked: {
            if (vista.pendiente) { vista.cancelar(); return }
            const p = vista.colaAuto[0]
            vista.colaAuto = vista.colaAuto.slice(1)
            vista.preguntar(p.texto, true, p.id, "", "", false, p.contexto)
            if (!vista.pendiente && p.id) gemini.descartarClip(p.id)
        }
    }
    Texto { width: parent.width; visible: text.length>0; text: vista.aviso; color: vista.panel ? vista.panel.avisoColor : "white" }
    Accion {
        visible: vista.fase === "sin_audio"
        width: parent.width
        text: "Reiniciar audio"
        onClicked: vista.arrancar()
    }
    Accion {
        visible: vista.configEscucha && !vista.escucha
        width: parent.width
        elegida: true
        text: "Empezar a escuchar"
        onClicked: { vista.configEscucha = false; vista.arrancar() }
    }
    // Fila de entrada, siempre a mano: fuentes, escribir o pegar, leer la pantalla y enviar.
    Item {
        id: entrada
        visible: vista.activa && !vista.rapido && !vista.configEscucha && !vista.verAyuda
        width: parent.width
        height: 38
        Chip {
            id: chipFuentes
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            readonly property int activas: vista.panel && vista.panel.contexto ? vista.panel.contexto.activas : 0
            text: !activas ? "Sin fuentes" : vista.fuentes ? "Fuentes · " + activas : "Fuentes apagadas"
            elegida: vista.fuentes && activas > 0
            Accessible.name: !activas ? "Añade tu CV, notas o un PDF para que responda con tus datos" : vista.fuentes ? "Se envían tus " + activas + " fuentes activas; tocar para no enviarlas" : "No se envían tus fuentes; tocar para enviarlas"
            // Sin ninguna fuente, encender o apagar no sirve de nada: lleva a añadirlas.
            onClicked: activas ? vista.fuentes = !vista.fuentes : vista.alternarCapa("fuentes")
        }
        Paso {
            id: gestionar
            anchors.left: chipFuentes.right; anchors.leftMargin: 2
            anchors.verticalCenter: parent.verticalCenter
            simbolo: vista.verFuentes ? "×" : "+"
            tamanoSimbolo: 16
            nombre: vista.verFuentes ? "Cerrar la gestión de fuentes" : "Añadir o quitar fuentes (PDF y notas)"
            onClicked: vista.alternarCapa("fuentes")
        }
        TextField {
            id: campo
            anchors.left: gestionar.right; anchors.leftMargin: 6
            anchors.right: botonLeer.left; anchors.rightMargin: 6
            anchors.verticalCenter: parent.verticalCenter
            height: 34
            placeholderText: vista.anclado ? "Pregunta algo sobre este ejercicio…" : "Escribe o pega una pregunta…"
            color: vista.tinta
            placeholderTextColor: vista.tenue
            selectByMouse: true
            font.pixelSize: 14
            leftPadding: 10; rightPadding: 10
            Accessible.name: "Pregunta para Gemini"
            background: Rectangle {
                radius: 10
                color: Qt.rgba(vista.burbuja.r, vista.burbuja.g, vista.burbuja.b, Math.max(vista.tinte, 0.7))
                border.color: campo.activeFocus ? vista.acento : vista.bordeBurbuja
            }
            onAccepted: if (vista.enviarEscrito(text)) text = ""
            onReleased: vista.panel.pedirTeclado(campo)
            // Ghost no cambia la forma del cursor (ver PanelGhost): la barra de texto saldría en lo compartido.
            HoverHandler { cursorShape: Qt.ArrowCursor }
        }
        Accion {
            id: botonLeer
            anchors.right: botonEnviar.left; anchors.rightMargin: 6
            anchors.verticalCenter: parent.verticalCenter
            leftPadding: 12; rightPadding: 12
            text: vista.modoVisible === "tecnico" ? "Leer ejercicio" : "Leer pantalla"
            Accessible.name: "Leer la última ventana que usaste (Super+Alt+R)"
            onClicked: vista.leerPantalla()
        }
        Accion {
            id: botonEnviar
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            leftPadding: 12; rightPadding: 12
            text: "Enviar"
            enabled: elegida
            elegida: campo.text.trim().length > 0
            onClicked: if (vista.enviarEscrito(campo.text)) campo.text = ""
        }
    }
}
