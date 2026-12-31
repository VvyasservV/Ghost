// Prueba de Voz.qml sin pantalla ni red: Gemini, la voz y el panel son simulados;
// Formato es el real. Recorre Q&A, Técnico, los atajos y el modo Rápido.
#include "Formato.h"
#include <QColor>
#include <QElapsedTimer>
#include <QGuiApplication>
#include <QJsonArray>
#include <QQmlComponent>
#include <QQmlContext>
#include <QQmlEngine>
#include <QQmlExpression>
#include <QQuickItem>
#include <QMouseEvent>
#include <QQuickWindow>
#include <iostream>

class GeminiFalso : public QObject {
  Q_OBJECT
  Q_PROPERTY(bool confirmado READ confirmado NOTIFY cambio)
  Q_PROPERTY(bool ocupado READ ocupado NOTIFY cambio)
  Q_PROPERTY(int enCola READ enCola NOTIFY cambio)
  Q_PROPERTY(bool hayLote READ hayLote NOTIFY cambio)
public:
  QList<QVariantList> consultas;
  QList<bool> vigias, resueltas;
  QString errorResolver;
  int cola = 0;
  bool lote = false;
  bool aceptado = true;
  bool confirmado() const { return aceptado; }
  bool ocupado() const { return false; }
  int enCola() const { return cola; }
  bool hayLote() const { return lote; }
  Q_INVOKABLE bool consultar(QString pregunta, bool tecnica, bool fuentes, bool imagen, QString monitor, bool automatica,
                             QString idAudio, QString modo, QString accion, QString anterior, QVariantList historial, QString envioAnterior, QStringList contexto = {}) {
    consultas.append({pregunta, tecnica, fuentes, imagen, monitor, automatica, idAudio, modo, accion, anterior, historial, envioAnterior, contexto});
    return true;
  }
  Q_INVOKABLE void cancelar() {}
  QStringList descartados;  // "" = todos
  Q_INVOKABLE void descartarClip(QString id = {}) { descartados.append(id); }
  Q_INVOKABLE void vigiar(bool a) { vigias.append(a); }
  QList<bool> calientes;
  Q_INVOKABLE void calentar(bool a) { calientes.append(a); }
  Q_INVOKABLE QString anexar(QString) {
    if (cola >= 4) return "La cola ya tiene 4 capturas. Resuelve o límpiala.";
    ++cola;
    emit cambio();
    return {};
  }
  QString ventana = "Firefox";
  QList<bool> solas;
  int sueltas = 0;
  Q_INVOKABLE QString fijarVentana() { return ventana; }
  Q_INVOKABLE void soltarVentana() { ++sueltas; }
  Q_INVOKABLE QString resolver(QString, bool reusar = false, bool sola = false) {
    solas.append(sola);
    if (!errorResolver.isEmpty()) return errorResolver;
    resueltas.append(reusar);
    cola = 0;
    lote = true;
    emit cambio();
    return {};
  }
  Q_INVOKABLE void limpiarRapido() { cola = 0; lote = false; emit cambio(); }
signals:
  void cambio();
  void respuesta(QString texto, QString envio, bool ok);
  void cortada(QString texto, QString envio, QString motivo);
  void parcial(QString texto);
};

class VozFalsa : public QObject {
  Q_OBJECT
public:
  int inicios = 0;
  int detenidas = 0;
  Q_INVOKABLE void iniciar(const QString &, bool) { ++inicios; }
  Q_INVOKABLE void detener() { ++detenidas; }
  Q_INVOKABLE void audioAuto(bool) {}
signals:
  void evento(QVariantMap datos);
};

static int fallos = 0;
static QStringList errores;

static void verificar(bool c, const std::string &t) {
  fallos += !c;
  std::cout << (c ? "  ok    " : "  FALLA ") << t << "\n";
}

static void avisos(QtMsgType tipo, const QMessageLogContext &, const QString &m) {
  if (tipo >= QtWarningMsg && (m.contains(".qml") || m.contains("Error"))) errores << m;
}

static void esperar(int ms = 30) {
  QElapsedTimer t;
  t.start();
  while (t.elapsed() < ms) QCoreApplication::processEvents(QEventLoop::AllEvents, 10);
}

// El control visible cuya propiedad «nombre» vale «valor».
static QQuickItem *boton(QQuickItem *raiz, const char *nombre, const QString &valor) {
  if (!raiz->isVisible()) return nullptr;
  if (raiz->property(nombre).toString() == valor && raiz->inherits("QQuickAbstractButton")) return raiz;
  for (auto *hijo : raiz->childItems())
    if (auto *b = boton(hijo, nombre, valor)) return b;
  return nullptr;
}
// Busca un elemento visible cuya propiedad «text» sea exactamente esa.
static bool hayTexto(QQuickItem *raiz, const QString &texto) {
  if (!raiz) return false;
  if (raiz->isVisible() && raiz->property("text").toString() == texto) return true;
  for (auto *hijo : raiz->childItems())
    if (hayTexto(hijo, texto)) return true;
  return false;
}

// El primer elemento visible con ese texto, para comprobar dónde está.
static QQuickItem *buscar(QQuickItem *raiz, const QString &texto) {
  if (!raiz || !raiz->isVisible()) return nullptr;
  if (raiz->property("text").toString() == texto) return raiz;
  for (auto *hijo : raiz->childItems())
    if (auto *x = buscar(hijo, texto)) return x;
  return nullptr;
}

static bool dentroDe(QQuickItem *i, const char *clase) {
  for (; i; i = i->parentItem())
    if (i->inherits(clase)) return true;
  return false;
}

int main(int argc, char **argv) {
  if (argc < 2) {
    std::cerr << "uso: feed <carpeta ui/qt>\n";
    return 2;
  }
  qputenv("QT_QPA_PLATFORM", "offscreen");
  qInstallMessageHandler(avisos);
  QGuiApplication app(argc, argv);
  QCoreApplication::setOrganizationName("ghost");
  QCoreApplication::setApplicationName("prueba-feed");
  QQmlEngine motor;
  GeminiFalso gemini;
  VozFalsa voz;
  Formato formato;
  motor.rootContext()->setContextProperty("gemini", &gemini);
  motor.rootContext()->setContextProperty("formato", &formato);
  motor.rootContext()->setContextProperty("vozFalsa", &voz);
  QQmlComponent componente(&motor);
  componente.setData(QByteArray(R"(
    import QtQuick
    import "file://)") + QByteArray(argv[1]) + R"("
    Item {
      width: 800; height: 600
      property alias vista: v
      property alias panel: p
      QtObject {
        id: p
        property var voz: vozFalsa
        property bool claro: false
        property bool reducirMovimiento: true
        property color avisoColor: "orange"
        property bool arrastreExterno: false
        property bool abierto: false
        property bool hud: false
        property var estado: ({privacidad: "activa"})
        property bool hudTecnico: false
        property bool hudRapido: false
        property real altoHud: hudRapido ? 130 : hudTecnico ? 445 : 320
        property color tinta: "white"
        property color suave: "#aaaaaa"
        property real opacidadLectura: 0.55
        property bool moverPorSistema: false
        property bool contornoFuerte: false
        property color contorno: "#cc000000"
        property bool atravesar: false
        property var contexto: null
        // Gestor de fuentes mínimo para cargar Contexto.qml dentro de Voz.
        property var contextoFalso: ({fuentes: [], tipos: ["Nota"], perfil: 0, activas: 2, aviso: "", ocupado: false,
                                      regla: function(i) { return "" }, elegir: function(i) {}, alternar: function(i) {},
                                      todas: function(b) {}, quitar: function(i) {}, nota: function() {}, pdf: function(u) {},
                                      guardarRegla: function() {}})
        property var conversacion: null
        property bool bienvenidaVista: false
        property string accionPendiente: ""
        property bool audio: true
        property bool oculto: false
        property bool chat: false
        signal accionRecibida(string nombre)
        function capa(a) { return Qt.rgba(1, 1, 1, a) }
        function mover(x, y) {}
        function arrastreInicio() {}
        function ajustarLectura(d) {}
      }
      Voz { id: v; panel: p; width: 800 }
    })", QUrl::fromLocalFile(QString(argv[1]) + "/prueba-feed.qml"));
  QObject *raiz = componente.create();
  if (!raiz) {
    std::cerr << componente.errorString().toStdString();
    return 1;
  }
  auto *vista = raiz->property("vista").value<QObject *>();
  auto *panel = raiz->property("panel").value<QObject *>();
  // Los id de Voz.qml (feed, turnos…) viven en el contexto de sus hijos, no en el de la raíz.
  QQmlContext *ctx = qmlContext(qobject_cast<QQuickItem *>(vista)->childItems().value(0));
  const auto eval = [&](const QString &js) {
    QQmlExpression e(ctx, vista, js);
    const auto r = e.evaluate();
    if (e.hasError()) errores << e.error().toString();
    return r;
  };
  const auto accion = [&](const char *nombre) {
    QMetaObject::invokeMethod(panel, "accionRecibida", Q_ARG(QString, nombre));
    esperar();
  };
  const auto evento = [&](QVariantMap d) {
    emit voz.evento(d);
    esperar();
  };

  std::cout << "Carga\n";
  verificar(componente.isReady() && vista, "Voz.qml se carga con el panel, Gemini y la voz simulados");
  gemini.aceptado = false;
  eval("vista.alternarAuto()");
  verificar(!vista->property("automatico").toBool() && vista->property("avisoIA").toBool(),
            "sin aceptar el aviso, Auto no se enciende y lo muestra");
  gemini.aceptado = true;
  emit gemini.cambio();
  eval("vista.avisoIA = false; vista.alAceptar(); vista.alAceptar = null");
  verificar(vista->property("automatico").toBool(), "al aceptarlo, Auto queda encendido");
  vista->setProperty("fase", "escuchando");
  vista->setProperty("fuentes", true);
  esperar();
  verificar(panel->property("hud").toBool(), "al escuchar, el panel pasa a la franja HUD");
  verificar(!gemini.calientes.isEmpty() && gemini.calientes.last(), "con Auto y la sesión en marcha, Gemini prepara su reserva");
  verificar(eval("Qt.colorEqual(burbujaRespuesta, burbujaPregunta)").toBool() == false,
            "la burbuja de lo que vas a decir tiene otro color que la de la pregunta");

  std::cout << "Q&A\n";
  evento({{"tipo", "turno"}, {"canal", "sistema"}, {"idioma", "en"}, {"texto", "Why did you choose that major?"}});
  verificar(eval("turnos.count").toInt() == 1, "el turno entra en la transcripción");
  evento({{"tipo", "consulta"}, {"texto", "Why did you choose that major?"}, {"contexto", QVariantList{"You study at a big school."}}});
  verificar(gemini.consultas.size() == 1 && gemini.consultas[0][7] == "qa" && gemini.consultas[0][5].toBool(),
            "Auto consulta en Q&A al detectar la pregunta");
  verificar(gemini.consultas[0][12].toStringList() == QStringList{"You study at a big school."}, "con lo que se dijo antes de la pregunta");
  verificar(eval("feed.count").toInt() == 2 && vista->property("pendiente").toBool(), "el feed muestra la pregunta y la espera");
  emit gemini.parcial("I chose");
  esperar();
  verificar(eval("feed.get(1).texto").toString() == "I chose" && eval("feed.get(1).espera").toBool(),
            "el texto llega por trozos sin cerrar la espera");
  const QString conCv = "Contexto enviado: 1 fuente · 9 caracteres.";
  emit gemini.respuesta("I chose computer engineering.", conCv, true);
  esperar();
  verificar(!vista->property("pendiente").toBool() && !eval("feed.get(1).espera").toBool() &&
                eval("feed.get(1).envio").toString() == conCv,
            "la respuesta cierra la espera con la línea de contexto");

  std::cout << "Técnico\n";
  eval("vista.preguntar('Write a function that reverses a linked list')");
  esperar();
  verificar(gemini.consultas.size() == 2 && gemini.consultas[1][7] == "tecnico", "una pregunta de código va a Técnico");
  const auto historial = gemini.consultas.value(1).value(10).toList();
  verificar(historial.size() == 1 && historial[0].toMap()["envio"].toString() == conCv,
            "los turnos previos viajan con su línea de contexto (Asistente decide si se filtran)");
  verificar(panel->property("hudTecnico").toBool(), "el panel pasa a la altura de Técnico");
  emit gemini.respuesta("### Fase 1 · Recorrer\n[ESCRIBE]\n```python\nprev = None\n```\n"
                        "### Fase 2 · Invertir\n[TEST] [1, 2] devuelve [2, 1]\n",
                        "Sin fuentes: «Incluir fuentes» está apagado (0 activas).", true);
  esperar();
  verificar(eval("datosTecnicos.fases.length").toInt() == 2, "la respuesta se parte en dos fases");
  accion("fase_siguiente");
  verificar(eval("indiceFase").toInt() == 1, "el atajo «fase siguiente» avanza de fase");
  accion("fase_anterior");
  verificar(eval("indiceFase").toInt() == 0, "el atajo «fase anterior» retrocede");
  auto *pieTecnico = buscar(qobject_cast<QQuickItem *>(raiz), "Sin fuentes: «Incluir fuentes» está apagado (0 activas).");
  verificar(pieTecnico && !dentroDe(pieTecnico, "QQuickFlickable"), "el pie de contexto queda fuera del desplazamiento del código");
  accion("fase_siguiente");
  eval("vista.pausaRestante = 20");
  evento({{"tipo", "turno"}, {"canal", "micro"}, {"idioma", "es"}, {"texto", "Primero guardo el siguiente nodo"}});
  verificar(eval("indiceFase").toInt() == 1 && eval("pausaRestante").toInt() == 20 &&
                eval("feed.get(feed.count-1).tipo").toString() == "propio",
            "hablar por el micrófono no cambia de fase ni para la cuenta atrás");
  accion("fase_anterior");
  accion("solucion");
  verificar(gemini.consultas.size() == 3 && gemini.consultas[2][8] == "solucion" &&
                gemini.consultas[2][9].toString().contains("Fase 1") && gemini.consultas[2][11].toString().startsWith("Sin fuentes"),
            "«Solución» reenvía el ejercicio anterior");
  emit gemini.respuesta("```python\ndef reverse(h): ...\n```", "", true);
  esperar();

  std::cout << "Ejercicio anclado\n";
  auto *raizItem = qobject_cast<QQuickItem *>(raiz);
  const QString sinFuentes = "Sin fuentes: «Incluir fuentes» está apagado (0 activas).";
  eval("vista.preguntar('Write a function that checks if a string is a palindrome')");
  esperar();
  emit gemini.respuesta("### Fase 1 · Limpiar\n[ESCRIBE]\n```python\ns = s.lower()\n```\n"
                        "### Fase 2 · Comparar\n[ESCRIBE]\n```python\nreturn s == s[::-1]\n```\n[TEST] 'Ana' devuelve True\n",
                        sinFuentes, true);
  esperar();
  accion("fase_siguiente");
  const int paginas = eval("inicios.length").toInt();
  verificar(eval("anclado").toBool() && eval("indiceFase").toInt() == 1, "con un ejercicio Técnico en pantalla, queda anclado");
  eval("vista.preguntar('What are you doing right now?')");
  esperar();
  const auto lateral = gemini.consultas.last();
  verificar(lateral[7] == "lateral" && lateral[9].toString().contains("Enunciado: Write a function that checks") &&
                lateral[9].toString().contains("Voy en la fase 2 de 2 · Comparar") && lateral[9].toString().contains("s[::-1]") &&
                lateral[11].toString() == sinFuentes && lateral[2].toBool() == vista->property("fuentes").toBool(),
            "lo que preguntan mientras programas viaja con el enunciado, la fase actual, el código y el estado de «Fuentes»");
  verificar(eval("modoActual").toString() == "tecnico" && eval("indiceFase").toInt() == 1 && eval("inicios.length").toInt() == paginas &&
                panel->property("hudTecnico").toBool() && eval("datosTecnicos.fases.length").toInt() == 2,
            "no cambia de vista, de fase ni de turno");
  verificar(eval("laterales.length").toInt() == 1 && eval("lateralActual.espera").toBool() && hayTexto(raizItem, "Consultando a Gemini…"),
            "la franja muestra la pregunta mientras espera");
  emit gemini.parcial("I'm comparing");
  esperar();
  verificar(eval("lateralActual.texto").toString() == "I'm comparing" && eval("datosTecnicos.fases.length").toInt() == 2,
            "la respuesta llega por trozos en la franja sin tocar las fases");
  emit gemini.respuesta("I'm comparing the string with its reverse.", sinFuentes + " Con el ejercicio en curso.", true);
  esperar(60);
  verificar(eval("lateralActual.texto").toString() == "I'm comparing the string with its reverse." && !eval("lateralActual.espera").toBool() &&
                hayTexto(raizItem, sinFuentes + " Con el ejercicio en curso."),
            "y se queda con su línea de contexto");
  const bool autoAntes = vista->property("automatico").toBool();
  vista->setProperty("automatico", true);
  evento({{"tipo", "consulta"}, {"texto", "By the way, where are you from?"}});
  esperar();
  verificar(gemini.consultas.last()[7] == "lateral" && gemini.consultas.last()[5].toBool() &&
                gemini.consultas.last()[10].toList().last().toMap()["respuesta"] == "I'm comparing the string with its reverse.",
            "otra seguida, aunque no tenga que ver, también es lateral y conoce la anterior");
  emit gemini.cortada("Born in", sinFuentes, "se cortó la conexión");
  esperar(60);
  verificar(eval("laterales.length").toInt() == 2 && eval("lateralIndice").toInt() == 1 && eval("lateralActual.incompleta").toString().length() > 0 &&
                hayTexto(raizItem, "2 / 2"),
            "las preguntas se apilan con su propio contador");
  eval("vista.continuar(vista.lateralActual.indice)");
  esperar();
  verificar(gemini.consultas.last()[8] == "continuar" && gemini.consultas.last()[7] == "lateral" && gemini.consultas.last()[9] == "Born in" &&
                gemini.consultas.last()[0] == "By the way, where are you from?",
            "«Continuar» retoma la respuesta lateral cortada");
  emit gemini.respuesta("Born in Mexico.", sinFuentes, true);
  esperar();
  verificar(eval("laterales.length").toInt() == 2 && eval("lateralActual.texto").toString() == "Born in Mexico.",
            "y la completa en su sitio");
  eval("vista.lateralIndice = 0");
  verificar(eval("lateralActual.pregunta").toString().startsWith("What are you doing"), "el contador lleva a la anterior");
  accion("fase_anterior");
  esperar(60);
  verificar(eval("lateralPlegada").toBool() && eval("indiceFase").toInt() == 0 && hayTexto(raizItem, "2 preguntas  ·  What are you doing right now?") &&
                eval("franjaLateral.height").toInt() <= 28,
            "cambiar de fase con el atajo pliega la franja en una línea");
  vista->setProperty("fuentes", !vista->property("fuentes").toBool());
  eval("vista.preguntar('Tell me about your last project')");
  esperar();
  verificar(gemini.consultas.last()[7] == "lateral" && gemini.consultas.last()[2].toBool() == vista->property("fuentes").toBool() &&
                !eval("lateralPlegada").toBool(),
            "una lateral sigue el interruptor «Fuentes» y vuelve a desplegar la franja");
  emit gemini.respuesta("It was a scheduling app.", sinFuentes, true);
  esperar();
  vista->setProperty("fuentes", !vista->property("fuentes").toBool());
  vista->setProperty("lateralPlegada", false);
  eval("vista.lateralIndice = 1");
  eval("vista.abrirComoEjercicio()");
  esperar();
  verificar(gemini.consultas.last()[7] == "tecnico" && gemini.consultas.last()[0] == "By the way, where are you from?" &&
                eval("inicios.length").toInt() == paginas + 1,
            "«Abrir como ejercicio» la pasa a un turno Técnico propio");
  emit gemini.respuesta("A plain answer.", sinFuentes, true);
  esperar();
  verificar(!eval("anclado").toBool() && eval("laterales.length").toInt() == 0, "ese turno ya no muestra las laterales del anterior");
  vista->setProperty("automatico", autoAntes);

  auto *item = qobject_cast<QQuickItem *>(raiz);
  // FEED_CAPTURAS=<carpeta> guarda capturas de los pasos de la vista unificada, sobre un fondo de editor.
  const QString carpetaCapturas = qEnvironmentVariable("FEED_CAPTURAS");
  QQuickWindow *ventanaCapturas = nullptr;
  if (!carpetaCapturas.isEmpty()) {
    ventanaCapturas = new QQuickWindow;
    ventanaCapturas->resize(860, 720);
    ventanaCapturas->setColor(QColor("#1e1f22"));
    item->setParentItem(ventanaCapturas->contentItem());
    item->setPosition(QPointF(30, 24));
    ventanaCapturas->show();
  }
  const auto capturar = [&](const QString &nombre) {
    if (!ventanaCapturas) return;
    esperar(80);
    ventanaCapturas->grabWindow().save(carpetaCapturas + "/" + nombre + ".png");
  };
  vista->setProperty("verTranscripcion", true);
  esperar(60);
  auto *turno = buscar(item, "Primero guardo el siguiente nodo");
  auto *fondo = turno;
  while (fondo && !fondo->inherits("QQuickRectangle")) fondo = fondo->parentItem();
  const auto tono = fondo ? fondo->property("color").value<QColor>() : QColor(), burbuja = vista->property("burbuja").value<QColor>();
  verificar(tono.rgb() == burbuja.rgb() && tono.alphaF() > 0.8 && burbuja.alphaF() < 0.6,
            "la transcripción desplegada lleva el color de las burbujas, más opaco para leerse sobre fondos claros");
  vista->setProperty("verTranscripcion", false);
  esperar();

  std::cout << "Respuestas cortadas\n";
  eval("vista.preguntar('Why REST?')");
  esperar();
  emit gemini.parcial("REST uses reso");
  emit gemini.cortada("REST uses reso", conCv, "se cortó la conexión");
  esperar();
  verificar(eval("feed.get(feed.count-1).texto").toString() == "REST uses reso" && !vista->property("pendiente").toBool(),
            "una respuesta cortada conserva lo que ya se leía");
  verificar(hayTexto(item, "Respuesta incompleta: se cortó la conexión.") && hayTexto(item, "Continuar"),
            "avisa que está incompleta y ofrece continuar");
  vista->setProperty("fuentes", false);
  const int sinPedir = gemini.consultas.size();
  eval("vista.continuar()");
  verificar(gemini.consultas.size() == sinPedir && vista->property("aviso").toString().contains("Fuentes") && hayTexto(item, "Continuar"),
            "con las fuentes apagadas, no continúa una respuesta hecha con ellas y dice por qué");
  vista->setProperty("fuentes", true);
  vista->setProperty("aviso", "");
  const int antesDeSeguir = gemini.consultas.size(), entradas = eval("feed.count").toInt();
  eval("vista.continuar()");
  esperar();
  verificar(gemini.consultas.size() == antesDeSeguir + 1 && gemini.consultas.last()[8] == "continuar" &&
                gemini.consultas.last()[9] == "REST uses reso" && gemini.consultas.last()[0] == "Why REST?",
            "«Continuar» envía la misma pregunta con lo ya visto");
  verificar(eval("feed.get(feed.count-1).texto").toString() == "REST uses reso", "y no borra el texto mientras espera");
  emit gemini.respuesta("Gemini agotó el tiempo de espera.", "", false);
  esperar();
  verificar(eval("feed.get(feed.count-1).texto").toString() == "REST uses reso" && hayTexto(item, "Continuar") &&
                eval("feed.get(feed.count-1).envio").toString() == conCv,
            "si continuar falla, vuelve la respuesta de antes");
  eval("vista.continuar()");
  esperar();
  emit gemini.respuesta("REST uses resources.", conCv, true);
  esperar();
  verificar(eval("feed.get(feed.count-1).texto").toString() == "REST uses resources." && !hayTexto(item, "Continuar") &&
                eval("feed.count").toInt() == entradas,
            "al completarse, se queda en la misma burbuja y sin aviso");

  std::cout << "Preguntas en espera\n";
  evento({{"tipo", "consulta"}, {"texto", "Why TCP?"}});
  const int enCurso = gemini.consultas.size();
  evento({{"tipo", "consulta"}, {"texto", "And why UDP?"}, {"contexto", QVariantList{"We stream live video."}}});
  verificar(gemini.consultas.size() == enCurso && eval("colaAuto.length").toInt() == 1 && eval("colaAuto[0].texto").toString() == "And why UDP?",
            "una pregunta que llega durante otra espera su turno");
  emit gemini.respuesta("TCP is reliable.", "", true);
  esperar();
  verificar(gemini.consultas.size() == enCurso + 1 && gemini.consultas.last()[0] == "And why UDP?" &&
                gemini.consultas.last()[12].toStringList() == QStringList{"We stream live video."},
            "y sale con su propio contexto");
  emit gemini.respuesta("UDP is faster.", "", true);
  esperar();

  std::cout << "Cola de Auto\n";
  vista->setProperty("usarAudio", true);
  const int base = gemini.consultas.size();
  // Lote 4: tres preguntas a 0, 200 y 400 ms con la primera respuesta todavía en curso.
  evento({{"tipo", "consulta"}, {"texto", "What is a queue?"}, {"idAudio", "1"}, {"contexto", QVariantList{"c1"}}});
  esperar(200);
  evento({{"tipo", "consulta"}, {"texto", "And a stack?"}, {"idAudio", "2"}, {"contexto", QVariantList{"c2"}}});
  esperar(200);
  evento({{"tipo", "consulta"}, {"texto", "Which is faster?"}, {"idAudio", "3"}, {"contexto", QVariantList{"c3"}}});
  verificar(gemini.consultas.size() == base + 1 && eval("colaAuto.length").toInt() == 2,
            "con una respuesta en curso, las dos siguientes esperan en la cola");
  emit gemini.respuesta("A queue is FIFO.", "", true);
  esperar();
  emit gemini.respuesta("A stack is LIFO.", "", true);
  esperar();
  emit gemini.respuesta("Both are O(1).", "", true);
  esperar();
  QStringList orden, ids, contextos;
  for (int i = base; i < gemini.consultas.size(); ++i) {
    orden << gemini.consultas[i][0].toString();
    ids << gemini.consultas[i][6].toString();
    contextos << gemini.consultas[i][12].toStringList().join("");
  }
  verificar(orden == QStringList{"What is a queue?", "And a stack?", "Which is faster?"},
            "se atienden 1, 2 y 3, en orden y una sola vez");
  verificar(ids == QStringList{"1", "2", "3"} && contextos == QStringList{"c1", "c2", "c3"}, "cada una con su audio y su contexto");
  const auto previos = gemini.consultas[base + 2][10].toList();
  verificar(!previos.isEmpty() && previos.last().toMap()["respuesta"] == "A stack is LIFO.",
            "y el historial incluye la respuesta que acaba de terminar");
  verificar(eval("colaAuto.length").toInt() == 0, "la cola queda vacía");

  const int antesError = gemini.consultas.size();
  evento({{"tipo", "consulta"}, {"texto", "Q1?"}, {"idAudio", "11"}});
  evento({{"tipo", "consulta"}, {"texto", "Q2?"}, {"idAudio", "12"}});
  emit gemini.respuesta("Gemini no respondió.", "", false);
  esperar();
  verificar(gemini.consultas.size() == antesError + 2 && gemini.consultas.last()[0] == "Q2?",
            "si el proveedor falla, la siguiente pregunta sale igual");
  emit gemini.respuesta("ok", "", true);
  esperar();

  evento({{"tipo", "consulta"}, {"texto", "Busy?"}, {"idAudio", "20"}});
  for (int i = 1; i <= 5; ++i)
    evento({{"tipo", "consulta"}, {"texto", QString("P%1?").arg(i)}, {"idAudio", QString::number(20 + i)}});
  verificar(eval("colaAuto.length").toInt() == 4 && vista->property("aviso").toString().contains("Se omitió") &&
                vista->property("aviso").toString().contains("P5?") && gemini.descartados.contains("25"),
            "con la cola llena avisa, omite la nueva y suelta su audio");
  gemini.descartados.clear();
  const int antesCancelar = gemini.consultas.size();
  eval("vista.cancelar()");
  verificar(eval("colaAuto.length").toInt() == 0 && gemini.descartados.contains("21") && gemini.descartados.contains("24"),
            "cancelar vacía la cola y suelta sus clips");
  emit gemini.respuesta("tarde", "", true);
  esperar();
  verificar(gemini.consultas.size() == antesCancelar, "y no sale nada tarde");
  vista->setProperty("aviso", "");

  evento({{"tipo", "consulta"}, {"texto", "R1?"}, {"idAudio", "31"}});
  evento({{"tipo", "consulta"}, {"texto", "R2?"}, {"idAudio", "32"}});
  vista->setProperty("rapido", true);
  verificar(eval("colaAuto.length").toInt() == 0, "pasar a Rápido vacía la cola");
  vista->setProperty("rapido", false);
  eval("vista.cancelar()");
  const int antesRapido = gemini.consultas.size();
  emit gemini.respuesta("ok", "", true);
  esperar();
  verificar(gemini.consultas.size() == antesRapido, "y al volver no sale ninguna pregunta vieja");

  evento({{"tipo", "consulta"}, {"texto", "S1?"}, {"idAudio", "41"}});
  evento({{"tipo", "consulta"}, {"texto", "S2?"}, {"idAudio", "42"}});
  const int antesAudio = gemini.consultas.size();
  eval("vista.ajustarAudio(false)");
  emit gemini.respuesta("ok", "", true);
  esperar();
  verificar(eval("colaAuto.length").toInt() == 0 && gemini.consultas.size() == antesAudio,
            "apagar el audio también vacía la cola sin envíos tardíos");
  vista->setProperty("usarAudio", false);

  std::cout << "Rápido\n";
  for (int i = 0; i < 4; ++i) accion("rapido_anexar");
  verificar(vista->property("rapido").toBool() && panel->property("hudRapido").toBool(),
            "anexar pasa a Rápido y a la franja pequeña");
  verificar(gemini.enCola() == 4, "la cola llega a 4");
  verificar(hayTexto(qobject_cast<QQuickItem *>(raiz), "Resolver 4"), "con la cola llena el botón dice «Resolver 4»");
  accion("rapido_resolver");
  verificar(gemini.resueltas.size() == 1 && vista->property("rapidoLote").toInt() == 4 &&
                vista->property("esperaRapida").toBool(),
            "resolver envía el lote de 4");
  emit gemini.parcial("B) 15.6%");
  esperar();
  verificar(vista->property("rapidoLinea1").toString() == "B) 15.6%", "la primera línea aparece mientras llega");
  verificar(eval("Qt.colorEqual(lineaRapida.color, textoRespuesta)").toBool(), "el resultado de Rápido va en rojo, como lo que vas a decir");
  emit gemini.respuesta("B) 15.6%\n(624 - 540) / 540 = 15.6 %", "Rápido · 4 capturas · sin fuentes.", true);
  esperar();
  verificar(vista->property("rapidoLinea2").toString().startsWith("(624") && vista->property("rapidoEstado") == "listo" &&
                !vista->property("pendiente").toBool(),
            "resultado y comprobación en dos líneas, estado listo");

  std::cout << "Auto-pantalla\n";
  gemini.vigias.clear();
  vista->setProperty("rapidoEstado", "");
  vista->setProperty("rapidoLinea1", "");
  vista->setProperty("rapidoLinea2", "");
  gemini.ventana.clear();
  eval("vista.alternarPantalla()");
  esperar();
  verificar(!vista->property("autoPantalla").toBool() && vista->property("rapidoEstado") == "error",
            "sin una ventana que fijar, «Pantalla» no se enciende y lo dice");
  vista->setProperty("rapidoLinea1", "");
  gemini.ventana = "Firefox";
  eval("vista.alternarPantalla()");
  esperar();
  verificar(hayTexto(item, "Firefox ✓") && hayTexto(item, "Vigilando solo la ventana de Firefox."),
            "la barra dice qué app se vigila");
  accion("rapido_pausa");
  verificar(hayTexto(item, "En pausa: vuelve a Firefox para seguir."), "si esa ventana pierde el foco, avisa de la pausa");
  accion("rapido_sigue");
  verificar(!vista->property("vigiaPausado").toBool(), "al volver, sigue");
  verificar(gemini.vigias == QList<bool>{true}, "con «Pantalla» y la cola vacía, el vigía se enciende");
  accion("rapido_auto");
  verificar(gemini.resueltas.size() == 2 && vista->property("rapidoLote").toInt() == 1,
            "un disparo del vigía resuelve la ventana actual");
  verificar(gemini.solas.last(), "y pide que solo valga la ventana fijada");
  verificar(!gemini.vigias.isEmpty() && !gemini.vigias.last(), "mientras analiza, el vigía se pausa");
  emit gemini.respuesta("A) 3\n2 + 1", "Rápido · 1 captura · sin fuentes.", true);
  esperar();
  verificar(!gemini.vigias.isEmpty() && gemini.vigias.last(), "al terminar, vuelve a vigilar");
  accion("rapido_anexar");
  verificar(!gemini.vigias.last(), "con capturas en la cola, el vigía se pausa");
  accion("rapido_auto");
  verificar(gemini.resueltas.size() == 2, "y un disparo del vigía no resuelve nada");
  gemini.limpiarRapido();
  esperar();
  verificar(gemini.vigias.last(), "al limpiar la cola, vuelve a vigilar");
  gemini.errorResolver = "otra ventana";
  const auto antesDelFoco = vista->property("rapidoLinea1");
  accion("rapido_auto");
  verificar(!vista->property("pendiente").toBool() && vista->property("rapidoLinea1") == antesDelFoco,
            "si el foco cambió justo al capturar, no envía ni muestra un error");
  gemini.errorResolver.clear();
  esperar(1200);
  verificar(gemini.resueltas.size() == 3 && gemini.solas.last(), "y lo intenta otra vez con la misma ventana");
  emit gemini.respuesta("A) 3\n2 + 1", "Rápido · 1 captura · sin fuentes.", true);
  esperar();
  eval("vista.alternarPantalla()");
  esperar();
  verificar(gemini.sueltas == 1 && !gemini.vigias.last() && hayTexto(item, "Pantalla"), "al apagarlo, suelta la ventana");
  eval("vista.alternarPantalla()");
  esperar();

  std::cout << "Errores y cierre\n";
  gemini.errorResolver = "No encontré la ventana del ejercicio. Haz clic en ella y vuelve a intentarlo.";
  accion("rapido_resolver");
  verificar(vista->property("rapidoEstado") == "error" && vista->property("rapidoLinea1") == gemini.errorResolver &&
                !vista->property("pendiente").toBool(),
            "si no hay ventana, lo dice y no queda esperando");
  gemini.errorResolver.clear();
  vista->setProperty("rapido", false);
  eval("vista.preguntar('Why UDP?')");
  emit gemini.parcial("UDP does not");
  esperar();
  const int guardadas = eval("feed.count").toInt();
  evento({{"tipo", "error"}, {"motivo", "fuente"}});
  verificar(eval("feed.count").toInt() == guardadas && eval("feed.get(feed.count-1).texto").toString() == "UDP does not" &&
                panel->property("hud").toBool(),
            "si falla el audio, las respuestas se quedan en pantalla");
  verificar(hayTexto(item, "No llega audio. Comprueba la fuente seleccionada.") && hayTexto(item, "Reiniciar audio"),
            "avisa del fallo y ofrece «Reiniciar audio»");
  emit gemini.respuesta("UDP does not guarantee delivery.", "", true);
  esperar();
  verificar(eval("feed.get(feed.count-1).texto").toString().endsWith("delivery.") && !vista->property("pendiente").toBool(),
            "la consulta en curso termina aunque no haya audio");
  verificar(!gemini.calientes.last(), "sin audio no hay reserva de Gemini");
  eval("vista.arrancar()");
  esperar();
  verificar(voz.inicios == 1 && vista->property("fase") == "cargando" && eval("feed.count").toInt() == guardadas &&
                vista->property("aviso").toString().isEmpty() && !hayTexto(item, "Reiniciar audio"),
            "«Reiniciar audio» vuelve a capturar sin tocar las respuestas");
  evento({{"tipo", "escuchando"}});
  evento({{"tipo", "salida"}});
  verificar(vista->property("fase") == "escuchando" && eval("feed.count").toInt() == guardadas &&
                hayTexto(item, "Cambió la salida de audio. Ya escucho la nueva."),
            "al cambiar de auriculares lo dice y sigue escuchando, con las respuestas en su sitio");
  verificar(eval("(() => { const f = formato.fases('Hoja: Excel 2019 · =SUMA(A1;A2)\\n### Fase 1 · Total\\n[ESCRIBE] En `F2`:\\n"
                 "```excel\\n=SI(A1<>2;1;0)\\n```', false).fases; return f.length === 1 && !JSON.stringify(f).includes('Hoja:')"
                 " && f[0].bloques[1].crudo === '=SI(A1<>2;1;0)' })()").toBool(),
            "la nota sobre la hoja de Excel no se muestra y la fórmula se copia sola");
  evento({{"tipo", "error"}, {"motivo", "salida"}});
  verificar(vista->property("fase") == "sin_audio" && eval("feed.count").toInt() == guardadas &&
                hayTexto(item, "Cambió la salida de audio y no pude seguirla. Vuelve a escuchar.") && hayTexto(item, "Reiniciar audio"),
            "si no puede seguir la salida, avisa y ofrece reiniciar el audio");
  eval("vista.arrancar()");
  evento({{"tipo", "escuchando"}});
  vista->setProperty("automatico", true);
  evento({{"tipo", "consulta"}, {"texto", "T1?"}, {"idAudio", "51"}});
  evento({{"tipo", "consulta"}, {"texto", "T2?"}, {"idAudio", "52"}});
  const int antesPausa = gemini.consultas.size();
  gemini.descartados.clear();
  evento({{"tipo", "error"}, {"motivo", "pausa"}});
  verificar(eval("feed.count").toInt() == 0 && vista->property("fase") == "texto", "con la privacidad en pausa, se borra todo");
  verificar(eval("colaAuto.length").toInt() == 0 && gemini.descartados.contains("52"), "también la cola de Auto y sus clips");
  emit gemini.respuesta("tarde", "", true);
  esperar();
  verificar(gemini.consultas.size() == antesPausa, "y al reanudar no sale ninguna pregunta que esperaba");
  eval("vista.arrancar()");
  evento({{"tipo", "error"}, {"motivo", "motor"}});
  verificar(vista->property("fase") == "texto", "si falla al empezar y no hay nada que conservar, vuelve a la sesión sin escuchar");
  vista->setProperty("fase", "escuchando");
  esperar();
  eval("vista.detenerEscucha()");
  verificar(voz.detenidas > 0 && vista->property("fase") == "texto" && panel->property("hud").toBool(),
            "dejar de escuchar no cierra Voz: sigue la sesión para escribir");
  verificar(!gemini.calientes.last(), "al dejar de escuchar, la reserva de Gemini se suelta");

  std::cout << "Vista unificada\n";
  eval("vista.parar()");
  verificar(vista->property("activa").toBool() && vista->property("fase") == "texto" && panel->property("hud").toBool(),
            "sin escuchar, Voz ya está lista para escribir, leer la pantalla y resolver ejercicios");
  verificar(hayTexto(item, "Hola. ¿Qué quieres hacer?") && hayTexto(item, "Leer pantalla") && hayTexto(item, "Escuchar"),
            "la primera vez sale la bienvenida, con la fila para escribir y el botón Escuchar");
  capturar("1-bienvenida");
  panel->setProperty("accionPendiente", "copiar");
  eval("vista.atenderPendiente()");
  verificar(panel->property("accionPendiente").toString().isEmpty() &&
                vista->property("aviso").toString() == "No hay código que copiar todavía.",
            "una tecla que abrió Voz se atiende al cargar, y si no puede actuar lo dice");
  eval("vista.aviso = ''");
  accion("fase_siguiente");
  verificar(vista->property("aviso").toString().startsWith("Todavía no hay pasos"), "cambiar de paso sin ejercicio también avisa");
  eval("vista.empezarCon(1)");
  verificar(panel->property("bienvenidaVista").toBool() && eval("modoVisible").toString() == "tecnico" &&
                hayTexto(item, "Dale a Ghost el ejercicio") && hayTexto(item, "Leer ejercicio"),
            "elegir «Resolver un ejercicio» deja Técnico marcado y explica cómo darle el ejercicio");
  capturar("2-tecnico-vacio");
  eval("vista.alternarEscucha()");
  verificar(vista->property("configEscucha").toBool() && hayTexto(item, "Empezar a escuchar") && !hayTexto(item, "Leer ejercicio"),
            "«Escuchar» despliega sus ajustes bajo la barra");
  capturar("3-escuchar");
  eval("vista.alternarEscucha()");
  eval("vista.verAyuda = true");
  esperar();
  verificar(hayTexto(item, "Teclas de Ghost") && hayTexto(item, "Leer la ventana del ejercicio") && hayTexto(item, "Super Alt V"),
            "«?» muestra todas las teclas");
  capturar("4-teclas");
  eval("vista.verAyuda = false");
  panel->setProperty("contexto", panel->property("contextoFalso"));
  eval("vista.verFuentes = true");
  esperar(60);
  verificar(hayTexto(item, "Añade tu CV o una nota") && hayTexto(item, "Fuentes · 2") && !hayTexto(item, "Dale a Ghost el ejercicio"),
            "«+» abre el gestor de fuentes dentro de Voz, sin perder la sesión");
  capturar("6-fuentes");
  eval("vista.verFuentes = false");
  const int antesLeer = gemini.consultas.size();
  eval("vista.leerPantalla()");
  verificar(gemini.consultas.size() == antesLeer + 1 && gemini.consultas.last()[3].toBool() &&
                gemini.consultas.last()[7].toString() == "tecnico",
            "«Leer ejercicio» manda la ventana como un ejercicio Técnico, sin haber escuchado");
  eval("vista.enviarEscrito('otra')");
  verificar(gemini.consultas.size() == antesLeer + 1 && vista->property("aviso").toString() == "Espera a que termine la respuesta.",
            "escribir mientras responde avisa y no pisa la respuesta");
  emit gemini.respuesta("### Fase 1\n[ESCRIBE] Recorre la lista.\n```python\nfor x in xs:\n    pass\n```", "", true);
  esperar();
  eval("vista.modoFijo = ''");
  const int antesEscrito = gemini.consultas.size();
  eval("vista.enviarEscrito('¿Por qué usas un bucle?')");
  verificar(gemini.consultas.size() == antesEscrito + 1 && gemini.consultas.last()[7].toString() == "lateral",
            "lo que escribes con un ejercicio en pantalla se contesta junto a él");
  emit gemini.respuesta("Porque recorro la lista una vez.", "", true);
  esperar();
  capturar("5-fases-y-lateral");

  std::cout << "Ejercicio largo, audio y ocultar\n";
  eval("vista.parar(); modoFijo = ''; preguntar('Write a function that adds two numbers')");
  emit gemini.respuesta("### Fase 1\n[ESCRIBE]\n```python\na = 1\n```\n### Fase 2\n[ESCRIBE]\n```python\nb = 2\n```", sinFuentes, true);
  accion("fase_siguiente");
  vista->setProperty("fase", "escuchando");
  for (int i = 0; i < 100; ++i) emit voz.evento({{"tipo", "turno"}, {"canal", "micro"}, {"idioma", "es"}, {"texto", QString("frase %1").arg(i)}});
  esperar();
  verificar(eval("anclado").toBool() && eval("indiceFase").toInt() == 1 && eval("feed.count").toInt() <= 40 &&
                eval("feed.get(feed.count-1).texto").toString() == "frase 99",
            "cien frases por el micrófono no quitan el ejercicio ni cambian su fase");
  for (int i = 0; i < 30; ++i) {
    eval(QString("preguntar('Side question %1')").arg(i));
    emit gemini.respuesta(QString("Answer %1").arg(i), sinFuentes, true);
  }
  esperar();
  verificar(eval("anclado").toBool() && eval("feed.get(0).consulta").toString().startsWith("Write a function") && eval("feed.count").toInt() <= 40 &&
                eval("lateralActual.texto").toString() == "Answer 29" && eval("laterales.every(l => l.texto === 'Answer ' + l.pregunta.split(' ')[2])").toBool(),
            "ni treinta preguntas laterales, y cada una sigue con su respuesta");
  eval("vista.parar(); modoFijo = 'qa'");
  for (int i = 0; i < 15; ++i) {
    eval(QString("preguntar('Question %1')").arg(i));
    emit gemini.respuesta(QString("Answer %1").arg(i), sinFuentes, true);
  }
  eval("vista.irA(9)");
  const QString leyendo = eval("preguntaActual()").toString();
  for (int i = 15; i < 25; ++i) {
    eval(QString("preguntar('Question %1')").arg(i));
    emit gemini.respuesta(QString("Answer %1").arg(i), sinFuentes, true);
  }
  esperar();
  verificar(leyendo == "Question 9" && eval("preguntaActual()").toString() == leyendo && eval("inicios.length").toInt() == 20,
            "al salir los turnos viejos, sigues en el que estabas leyendo");

  eval("vista.parar(); modoFijo = ''; fase = 'escuchando'; automatico = true; usarAudio = true");
  evento({{"tipo", "consulta"}, {"texto", "What is an index?"}, {"idAudio", "71"}});
  evento({{"tipo", "consulta"}, {"texto", "And a view?"}, {"idAudio", "72"}});
  const int antesParar = gemini.consultas.size();
  eval("vista.detenerEscucha()");
  verificar(vista->property("pendiente").toBool() && eval("colaAuto.length").toInt() == 0, "al dejar de escuchar, la respuesta en curso sigue y la cola se vacía");
  emit gemini.respuesta("An index speeds up reads.", sinFuentes, true);
  esperar();
  verificar(!vista->property("pendiente").toBool() && eval("feed.get(feed.count-1).texto").toString() == "An index speeds up reads." &&
                gemini.consultas.size() == antesParar,
            "llega completa y no sale ninguna otra");
  eval("fase = 'escuchando'; preguntar('Typed by hand?'); alternarAuto()");
  verificar(!vista->property("automatico").toBool() && vista->property("pendiente").toBool(), "apagar Auto no cancela lo que preguntaste a mano");
  emit gemini.respuesta("Yes.", sinFuentes, true);
  eval("alternarAuto()");
  evento({{"tipo", "consulta"}, {"texto", "What is a view?"}});
  eval("alternarAuto()");
  verificar(!vista->property("pendiente").toBool(), "pero sí la pregunta que hizo Auto");

  eval("vista.parar(); modoFijo = ''; leerPantalla()");
  verificar(gemini.consultas.last()[7].toString() == "qa" && gemini.consultas.last()[3].toBool(), "«Leer pantalla» en Q&A se queda en Q&A");
  emit gemini.respuesta("It shows an exercise.", sinFuentes, true);
  eval("elegirModo('tecnico')");
  verificar(gemini.consultas.last()[7].toString() == "tecnico" && gemini.consultas.last()[3].toBool(), "pasarla a Técnico vuelve a leer la pantalla");
  emit gemini.respuesta("ok", sinFuentes, true);
  eval("vista.parar(); modoFijo = ''");
  accion("capturar");
  verificar(gemini.consultas.last()[7].toString() == "tecnico", "la tecla de leer el ejercicio abre Técnico");
  emit gemini.respuesta("### Fase 1\n[ESCRIBE]\n```python\na = 1\n```", sinFuentes, true);
  esperar();

  std::cout << "Ejercicio de Excel\n";
  eval("vista.parar(); modoFijo = ''");
  vista->setProperty("fase", "escuchando");
  vista->setProperty("automatico", true);
  evento({{"tipo", "turno"}, {"canal", "sistema"}, {"idioma", "es"}, {"texto", "Esto se dijo hace rato."}});
  eval("turnos.setProperty(0, 'instante', Date.now() - 121000)");
  evento({{"tipo", "turno"}, {"canal", "sistema"}, {"idioma", "es"}, {"texto", "Quiero el total por vendedor."}});
  evento({{"tipo", "turno"}, {"canal", "micro"}, {"idioma", "es"}, {"texto", "Claro, dame un segundo."}});
  accion("capturar");
  verificar(gemini.consultas.last()[3].toBool() && gemini.consultas.last()[12].toStringList() == QStringList{"Quiero el total por vendedor."},
            "«Leer ejercicio» lleva lo que pidieron en los dos últimos minutos, sin tu micrófono");
  emit gemini.respuesta("Hoja: menús en español · =SUMA(C2,C3)\n### Fase 1 · Total\n[ESCRIBE] En `F2`:\n```excel\n=SUMAR.SI(A:A,E2,C:C)\n```", sinFuentes, true);
  esperar();
  const int paginasHoja = eval("inicios.length").toInt();
  evento({{"tipo", "consulta"}, {"texto", "Ahora solo los de la región Norte."}});
  verificar(gemini.consultas.last()[7] == "tecnico" && gemini.consultas.last()[8] == "cambio" && !gemini.consultas.last()[3].toBool() &&
                gemini.consultas.last()[9].toString().contains("SUMAR.SI(A:A") && eval("inicios.length").toInt() == paginasHoja + 1,
            "un cambio dicho después abre un paso nuevo a partir de la misma hoja");
  // La tabla dinámica no lleva código: la hoja se reconoce por la nota de Gemini.
  emit gemini.respuesta("Hoja: menús en español\n### Fase 1 · Tabla\n[ESCRIBE] Ve a `Insertar` > `Tabla dinámica`.", sinFuentes, true);
  esperar();
  evento({{"tipo", "consulta"}, {"texto", "¿Puedes hacerlo por mes?"}});
  verificar(gemini.consultas.last()[8] == "cambio" && gemini.consultas.last()[9].toString().contains("Tabla dinámica"), "y otro más, a partir de ese");
  emit gemini.respuesta("Hoja: menús en español\n### Fase 1 · Tabla\n[ESCRIBE] Arrastra `Mes` a `Filas`.", sinFuentes, true);
  esperar();
  evento({{"tipo", "consulta"}, {"texto", "¿Por qué usaste una tabla dinámica?"}});
  verificar(gemini.consultas.last()[7] == "lateral" && eval("inicios.length").toInt() == paginasHoja + 2, "una pregunta sobre lo hecho sigue en la franja");
  emit gemini.respuesta("Porque resume sin fórmulas.", sinFuentes, true);
  esperar();
  eval("vista.preguntar('Write a function that adds two numbers', false, '', 'tecnico', '', false, [], true)");
  emit gemini.respuesta("### Fase 1 · Suma\n[ESCRIBE]\n```python\nreturn a + b\n```", sinFuentes, true);
  esperar();
  evento({{"tipo", "consulta"}, {"texto", "¿Puedes hacerlo por mes?"}});
  verificar(gemini.consultas.last()[7] == "lateral" && gemini.consultas.last()[8] == "", "en un ejercicio de programación, todo sigue en la franja");
  emit gemini.respuesta("No aplica.", sinFuentes, true);
  esperar();
  eval("vista.parar(); modoFijo = ''");
  eval("vista.preguntar('Why REST?')");
  emit gemini.respuesta("REST uses resources.", sinFuentes, true);
  esperar();
  eval("vista.preguntar('Please split the full name into first and last name.')");
  verificar(gemini.consultas.last()[7] == "tecnico" && gemini.consultas.last()[8] == "hoja" && gemini.consultas.last()[9] == "",
            "una tarea de Excel sin hoja lo dice, y no arrastra la respuesta anterior");
  emit gemini.respuesta("ok", sinFuentes, true);
  esperar();
  eval("vista.parar(); modoFijo = ''; leerPantalla(true)");
  verificar(gemini.consultas.last()[12].toStringList().isEmpty(), "sin nada dicho, solo va la captura");
  emit gemini.respuesta("### Fase 1\n[ESCRIBE]\n```python\na = 1\n```", sinFuentes, true);
  esperar();

  QQuickWindow aparte;
  item->setParentItem(aparte.contentItem());
  aparte.show();
  esperar();
  vista->setProperty("fase", "escuchando");
  eval("autoPantalla = true");
  gemini.cola = 2;
  const int paradas = voz.detenidas, entradasAntes = eval("feed.count").toInt();
  aparte.hide();
  panel->setProperty("oculto", true);
  esperar();
  verificar(eval("feed.count").toInt() == entradasAntes && eval("anclado").toBool() && voz.detenidas == paradas + 1 &&
                vista->property("fase") == "texto" && !vista->property("autoPantalla").toBool() && gemini.cola == 0,
            "ocultar Ghost conserva las respuestas, deja de escuchar y de mirar, y suelta las capturas");
  eval("preguntar('Late answer?')");
  emit gemini.respuesta("It arrived.", sinFuentes, true);
  esperar();
  aparte.show();
  panel->setProperty("oculto", false);
  esperar();
  verificar(eval("lateralActual.texto").toString() == "It arrived.", "la respuesta que llega con Ghost oculto está al volver");
  item->setParentItem(nullptr);

  std::cout << "Fácil de usar\n";
  QQuickWindow raton;
  raton.resize(860, 720);
  raton.setColor(QColor("#1e1f22"));
  item->setParentItem(raton.contentItem());
  item->setPosition(QPointF(30, 24));
  raton.show();
  esperar(80);
  const auto foto = [&](const char *nombre) {
    if (!carpetaCapturas.isEmpty()) { esperar(80); raton.grabWindow().save(carpetaCapturas + "/" + nombre + ".png"); }
  };
  const auto mover = [&](QPointF p) {
    QMouseEvent e(QEvent::MouseMove, p, raton.mapToGlobal(p), Qt::NoButton, Qt::NoButton, Qt::NoModifier);
    QCoreApplication::sendEvent(&raton, &e);
    esperar(20);
  };
  const auto tocar = [&](QQuickItem *i) {
    if (!i) return;
    const QPointF p = i->mapToScene(QPointF(i->width() / 2, i->height() / 2));
    for (auto t : {QEvent::MouseButtonPress, QEvent::MouseButtonRelease}) {
      QMouseEvent e(t, p, raton.mapToGlobal(p), Qt::LeftButton, t == QEvent::MouseButtonPress ? Qt::LeftButton : Qt::NoButton, Qt::NoModifier);
      QCoreApplication::sendEvent(&raton, &e);
    }
    esperar();
  };
  const auto centro = [](QQuickItem *i) { return i ? i->mapToScene(QPointF(i->width() / 2, i->height() / 2)) : QPointF(); };
  eval("vista.parar(); modoFijo = ''");
  panel->setProperty("bienvenidaVista", true);
  esperar(60);

  auto *mas = boton(item, "simbolo", "+");
  const qreal altoSinPista = item->height();
  const QImage sinPista = raton.grabWindow();
  mover(centro(mas));
  verificar(!eval("verPista").toBool(), "la pista no sale al pasar de largo");
  esperar(500);
  verificar(eval("verPista").toBool() && hayTexto(item, "Añadir o quitar fuentes (PDF y notas)"), "con el ratón quieto, «+» explica para qué sirve");
  verificar(item->height() == altoSinPista && raton.contentItem()->childItems().size() == 1 && QGuiApplication::topLevelWindows().count(&raton) == 1,
            "la pista se dibuja dentro de Ghost y no cambia su alto");
  const QPointF enPista = eval("globoPista.mapToItem(null, globoPista.width / 2, globoPista.height / 2)").toPointF();
  const QRect zona = QRect(enPista.toPoint() - QPoint(40, 8), QSize(80, 16));
  verificar(raton.grabWindow().copy(zona) != sinPista.copy(zona), "y se dibuja de verdad encima de lo demás");
  foto("7-pista");
  mover(centro(boton(item, "simbolo", "?")));
  verificar(eval("verPista").toBool() && eval("pista").toString().startsWith("Ayuda"), "de un botón a otro, la siguiente sale al momento");
  mover(QPointF(400, 700));
  verificar(!eval("verPista").toBool(), "al salir se quita");

  tocar(boton(item, "simbolo", "•••"));
  verificar(vista->property("verMenu").toBool(), "«•••» abre el menú");
  foto("8-menu");
  tocar(boton(item, "simbolo", "?"));
  verificar(vista->property("verAyuda").toBool() && !vista->property("verMenu").toBool(), "abrir la ayuda cierra el menú: solo hay una cosa abierta");
  QCoreApplication::postEvent(&raton, new QEvent(QEvent::WindowActivate));
  raton.requestActivate();
  esperar(60);
  QKeyEvent esc(QEvent::KeyPress, Qt::Key_Escape, Qt::NoModifier);
  if (!QCoreApplication::sendEvent(&raton, &esc) || vista->property("verAyuda").toBool()) {
    QKeyEvent atajo(QEvent::ShortcutOverride, Qt::Key_Escape, Qt::NoModifier);
    QCoreApplication::sendEvent(&raton, &atajo);
  }
  std::cout << "        Esc " << (vista->property("verAyuda").toBool() ? "no llega en esta prueba sin pantalla\n" : "cierra la ayuda\n");
  eval("alternarCapa('')");

  eval("fuente = 'sistema'; automatico = false; fase = 'escuchando'");
  esperar();
  verificar(hayTexto(item, "Escuchando, pero solo respondo si me lo pides: toca la frase en la barra y pulsa «Responder»."),
            "escuchando sin Auto, no promete respuestas que no llegarán");
  tocar(boton(item, "text", "Responder solo cuando pregunten"));
  verificar(vista->property("automatico").toBool() && hayTexto(item, "Escuchando. Cuando alguien pregunte, la respuesta sale aquí."),
            "y ofrece encenderlo ahí mismo");
  eval("alternarAuto(); fase = 'texto'");

  eval("preguntar('What is REST?')");
  emit gemini.respuesta("REST is a style for web APIs. It uses resources and HTTP verbs.", "Sin fuentes personales.", true);
  esperar(60);
  auto *copiar = boton(item, "text", "Copiar");
  verificar(copiar && copiar->isVisible(), "la respuesta tiene su botón «Copiar»");
  foto("9-respuesta");
  eval("alternarCapa('menu')");
  esperar(80);
  tocar(boton(item, "text", "Borrar respuestas"));
  verificar(eval("feed.count").toInt() == 2 && boton(item, "text", "Se borran las respuestas. ¿Seguro?"), "borrar pide un segundo toque");
  tocar(boton(item, "text", "Volver al inicio"));
  verificar(panel->property("audio").toBool(), "volver al inicio también, porque las borraría");
  tocar(boton(item, "text", "Se borran las respuestas. ¿Seguro?"));
  verificar(eval("feed.count").toInt() == 0 && panel->property("audio").toBool(), "con el segundo toque se borran, y solo eso");
  eval("alternarCapa('')");

  eval("preguntar('What is SQL?')");
  emit gemini.respuesta("Gemini no responde ahora.", "No se confirma ningún envío de contexto.", false);
  esperar(60);
  foto("10-error");
  const int antesReintento = gemini.consultas.size();
  tocar(boton(item, "text", "Reintentar"));
  verificar(gemini.consultas.size() == antesReintento + 1 && gemini.consultas.last()[0].toString() == "What is SQL?",
            "si falla, «Reintentar» la vuelve a pedir sin escribirla otra vez");
  eval("vista.parar(); modoFijo = ''");

  panel->setProperty("contexto", QVariant::fromValue(panel->property("contextoFalso")));
  eval("panel.contexto = Object.assign({}, panel.contextoFalso, {activas: 0})");
  esperar();
  tocar(boton(item, "text", "Sin fuentes"));
  verificar(vista->property("verFuentes").toBool(), "«Sin fuentes» lleva a añadirlas");
  eval("alternarCapa('')");
  panel->setProperty("bienvenidaVista", false);
  esperar();
  tocar(boton(item, "simboloModo", "tecnico"));
  verificar(hayTexto(item, "Dale a Ghost el ejercicio"), "elegir Técnico en la bienvenida enseña ya su guía");
  eval("modoFijo = ''; alternarCapa('escucha')");
  foto("11-escuchar");
  eval("alternarCapa('ayuda')");
  foto("12-ayuda");
  eval("alternarCapa(''); rapido = true");
  vista->setProperty("width", 380);
  foto("13-rapido");
  eval("alternarCapa('ayuda')");
  foto("14-rapido-ayuda");
  eval("alternarCapa('menu')");
  foto("15-rapido-menu");
  vista->setProperty("width", 640);
  eval("rapido = false; automatico = true; alternarCapa('escucha')");
  foto("16-escuchar-estrecho");
  item->setParentItem(nullptr);

  verificar(errores.isEmpty(), "sin errores de QML");
  for (const auto &e : errores) std::cout << "        " << e.toStdString() << "\n";
  std::cout << (fallos ? "FALLOS: " : "Feed de Voz OK, fallos: ") << fallos << "\n";
  delete raiz;
  return fallos != 0;
}

#include "feed.moc"
