// Modo capa: carga el Ghost.qml real y mira lo que pediría a Hyprland (teclado y márgenes).
// Gemini, la voz, las fuentes y el cursor son simulados. No comprueba el compositor.
#include "Formato.h"
#include <QGuiApplication>
#include <QMargins>
#include <QMouseEvent>
#include <QQmlApplicationEngine>
#include <QQmlContext>
#include <QQmlExpression>
#include <QQuickItem>
#include <QQuickWindow>
#include <QScreen>
#include <QSettings>
#include <QTimer>
#include <iostream>
#include <memory>

// La misma entrada que usa QTest: pasa por los atajos, como una tecla de verdad.
Q_GUI_EXPORT void qt_handleKeyEvent(QWindow *, QEvent::Type, int, Qt::KeyboardModifiers, const QString & = QString(), bool = false, ushort = 1);

class GeminiFalso : public QObject {
  Q_OBJECT
  Q_PROPERTY(bool confirmado READ si NOTIFY cambio)
  Q_PROPERTY(bool ocupado READ no NOTIFY cambio)
  Q_PROPERTY(int enCola READ cero NOTIFY cambio)
  Q_PROPERTY(bool hayLote READ no NOTIFY cambio)
public:
  bool si() const { return true; }
  bool no() const { return false; }
  int cero() const { return 0; }
  Q_INVOKABLE void cancelar() {}
  Q_INVOKABLE void descartarClip(QString = {}) {}
  Q_INVOKABLE void vigiar(bool) {}
  Q_INVOKABLE void calentar(bool) {}
  Q_INVOKABLE void soltarVentana() {}
  Q_INVOKABLE void limpiarRapido() {}
signals:
  void cambio();
  void respuesta(QString texto, QString envio, bool ok);
  void cortada(QString texto, QString envio, QString motivo);
  void parcial(QString texto);
};

class VozFalsa : public QObject {
  Q_OBJECT
public:
  Q_INVOKABLE void iniciar(const QString &, bool) {}
  Q_INVOKABLE void detener() {}
  Q_INVOKABLE void audioAuto(bool) {}
signals:
  void evento(QVariantMap datos);
};

class LecturaFalsa : public QObject {
  Q_OBJECT
  Q_PROPERTY(QString aviso MEMBER aviso NOTIFY cambio)
  Q_PROPERTY(bool ocupada MEMBER ocupada NOTIFY cambio)
public:
  QString aviso;
  bool ocupada = false;
  int areas = 0;
  Q_INVOKABLE void cancelar() {}
  Q_INVOKABLE void iniciar() { ++areas; }
signals:
  void cambio();
  void leida(QString texto, bool pantalla);
};

class ContextoFalso : public QObject {
  Q_OBJECT
  Q_PROPERTY(QVariantList fuentes MEMBER fuentes NOTIFY cambio)
  Q_PROPERTY(QStringList tipos MEMBER tipos NOTIFY cambio)
  Q_PROPERTY(int perfil MEMBER cero NOTIFY cambio)
  Q_PROPERTY(int activas MEMBER cero NOTIFY cambio)
  Q_PROPERTY(QString aviso MEMBER aviso NOTIFY cambio)
  Q_PROPERTY(bool ocupado MEMBER ocupado NOTIFY cambio)
public:
  QVariantList fuentes;
  QStringList tipos{"Nota"};
  int cero = 0;
  QString aviso;
  bool ocupado = false;
  Q_INVOKABLE QString regla(int) { return {}; }
signals:
  void cambio();
  void reinicio();
};

class UtilFalso : public QObject {
  Q_OBJECT
public:
  QPoint raton{500, 400};
  Q_INVOKABLE QVariant margenes(int l, int t, int r, int b) const { return QVariant::fromValue(QMargins(l, t, r, b)); }
  Q_INVOKABLE QVariantList cursor() const { return {raton.x(), raton.y()}; }
};

static int fallos = 0;
static QStringList errores;

static void verificar(bool c, const char *t) {
  fallos += !c;
  std::cout << (c ? "  ok    " : "  FALLA ") << t << "\n";
}
static void esperar(int ms = 40) {
  // Un bucle de verdad: processEvents no destruye lo que un Loader descarga.
  QEventLoop l;
  QTimer::singleShot(ms, &l, &QEventLoop::quit);
  l.exec();
}
template <class F> static QQuickItem *hallar(QQuickItem *i, F cumple) {
  if (!i || !i->isVisible()) return nullptr;
  if (cumple(i)) return i;
  for (auto *h : i->childItems())
    if (auto *x = hallar(h, cumple)) return x;
  return nullptr;
}

int main(int argc, char **argv) {
  if (argc < 2) return 2;
  QGuiApplication app(argc, argv);
  QCoreApplication::setOrganizationName("ghost");
  QCoreApplication::setApplicationName("ui");
  app.setQuitOnLastWindowClosed(false);
  { QSettings s; s.setValue("panel/bienvenida", true); }

  GeminiFalso gemini;
  VozFalsa voz;
  LecturaFalsa lectura;
  UtilFalso util;
  ContextoFalso contexto;
  Formato formato;
  std::unique_ptr<QQmlApplicationEngine> motor;
  QQuickWindow *w = nullptr;
  const QVariantMap activa{{"privacidad", "activa"}, {"ajustes", QVariantMap{{"activado", false}}},
                           {"observacion", QVariantMap{{"tipos", QStringList{}}, {"consumidores", QVariantList{}}, {"entorno", QVariantMap{{"parche_captura", "activo"}}}}},
                           {"visibilidad", QVariantMap{}},
                           {"valoracion", QVariantMap{{"mensaje_id", "sin_transmision_observable"}, {"nivel", "compatible"}, {"basado_en", QVariantMap{}}}}};
  const auto cargar = [&] {
    motor.reset();
    motor = std::make_unique<QQmlApplicationEngine>();
    QObject::connect(motor.get(), &QQmlEngine::warnings, &app, [](const QList<QQmlError> &l) { for (const auto &e : l) errores << e.toString(); });
    motor->rootContext()->setContextProperty("gemini", &gemini);
    motor->rootContext()->setContextProperty("formato", &formato);
    motor->setInitialProperties({{"lectura", QVariant::fromValue(&lectura)}, {"contexto", QVariant::fromValue(&contexto)},
                                 {"voz", QVariant::fromValue(&voz)}, {"reducirMovimiento", true}, {"util", QVariant::fromValue(&util)}});
    motor->load(QUrl::fromLocalFile(app.arguments().at(1) + "/Ghost.qml"));
    w = qobject_cast<QQuickWindow *>(motor->rootObjects().value(0));
    if (!w) return false;
    w->setProperty("estado", activa);
    w->show();
    w->requestActivate();
    esperar(80);
    return true;
  };
  if (!cargar()) {
    std::cerr << "Ghost.qml no carga\n" << errores.join("\n").toStdString() << "\n";
    return 1;
  }

  // El objeto que layer-shell-qt cuelga de la ventana: es lo que llega a Hyprland.
  const auto capa = [&]() -> QObject * {
    for (auto *o : w->findChildren<QObject *>())
      if (QByteArray(o->metaObject()->className()) == "LayerShellQt::Window") return o;
    return nullptr;
  };
  enum { Ninguno = 0, Exclusivo = 1 };
  const auto teclado = [&] { return capa() ? capa()->property("keyboardInteractivity").toInt() : -1; };
  const auto margenes = [&] { return capa() ? capa()->property("margins").value<QMargins>() : QMargins(-1, -1, -1, -1); };
  auto *panel = [&] { return w->contentItem()->childItems().value(0); }();
  const auto eval = [&](const QString &js) {
    QQmlExpression e(qmlContext(panel), panel, js);
    const auto r = e.evaluate();
    if (e.hasError()) errores << e.error().toString();
    return r;
  };
  const auto accion = [&](const char *n) {
    QMetaObject::invokeMethod(w, "accion", Q_ARG(QVariant, QString(n)));
    esperar(80);
  };
  const auto raton = [&](QEvent::Type t, QPointF p) {
    const bool baja = t == QEvent::MouseButtonPress;
    QMouseEvent e(t, p, w->mapToGlobal(p), t == QEvent::MouseMove ? Qt::NoButton : Qt::LeftButton, baja ? Qt::LeftButton : Qt::NoButton, Qt::NoModifier);
    QCoreApplication::sendEvent(w, &e);
  };
  const auto centro = [](QQuickItem *i) { return i ? i->mapToScene(QPointF(i->width() / 2, i->height() / 2)) : QPointF(-50, -50); };
  const auto tocar = [&](QQuickItem *i) {
    if (!i) { verificar(false, "falta el control que se iba a tocar"); return; }
    raton(QEvent::MouseMove, centro(i));
    raton(QEvent::MouseButtonPress, centro(i));
    raton(QEvent::MouseButtonRelease, centro(i));
    esperar();
  };
  const auto con = [&](const char *prop, const QString &v) {
    return hallar(w->contentItem(), [&](QQuickItem *i) { return i->property(prop).toString() == v; });
  };
  const auto campo = [&](const QString &pista) {
    return hallar(w->contentItem(), [&](QQuickItem *i) { return i->property("placeholderText").toString().startsWith(pista); });
  };
  const auto salir = [&] { QEvent e(QEvent::Leave); QCoreApplication::sendEvent(w, &e); };
  const auto escape = [&] {
    qt_handleKeyEvent(w, QEvent::KeyPress, Qt::Key_Escape, Qt::NoModifier);
    qt_handleKeyEvent(w, QEvent::KeyRelease, Qt::Key_Escape, Qt::NoModifier);
    esperar();
  };
  const auto porNombre = [&](const QString &n) {
    return hallar(w->contentItem(), [&](QQuickItem *i) {
      return (i->inherits("QQuickTextField") || i->inherits("QQuickTextArea")) &&
             QQmlExpression(qmlContext(i), i, "Accessible.name").evaluate().toString() == n;
    });
  };

  std::cout << "Teclado en Voz\n";
  verificar(teclado() == Ninguno, "al aparecer, Ghost no acepta teclado");
  tocar(con("titulo", "Abrir"));
  esperar(120);
  verificar(eval("audio").toBool() && teclado() == Ninguno, "pulsar un botón no pide el teclado");
  auto *entrada = porNombre("Pregunta para Gemini");
  tocar(entrada);
  verificar(teclado() == Exclusivo && entrada && entrada->hasActiveFocus(), "tocar el campo de Voz pide el teclado y deja el cursor en él");
  if (entrada) entrada->setProperty("text", "borrador");
  escape();
  verificar(teclado() == Ninguno && eval("audio").toBool(), "Escape lo suelta sin cerrar Voz");
  verificar(entrada && entrada->property("text").toString() == "borrador", "y conserva el borrador");

  accion("escribir");
  verificar(teclado() == Exclusivo && entrada && entrada->hasActiveFocus(), "la acción «escribir» lleva al campo");
  accion("escribir");
  verificar(teclado() == Ninguno, "y otra vez lo suelta");

  std::cout << "Salir con el ratón\n";
  tocar(entrada);
  salir();
  esperar(100);
  raton(QEvent::MouseMove, centro(entrada));
  esperar(600);
  verificar(teclado() == Exclusivo, "salirse un momento no corta la escritura");
  salir();
  esperar(700);
  verificar(teclado() == Ninguno, "sacar el ratón de Ghost devuelve el teclado");
  accion("escribir");
  esperar(700);
  verificar(teclado() == Exclusivo, "con el ratón fuera, «escribir» se queda hasta Escape");
  escape();

  std::cout << "Lo que cierra el campo suelta el teclado\n";
  accion("escribir");
  w->hide();
  esperar();
  verificar(teclado() == Ninguno, "ocultar Ghost");
  w->show();
  w->requestActivate();
  esperar(80);
  verificar(teclado() == Ninguno, "y al volver sigue sin teclado");
  accion("escribir");
  auto pausada = activa;
  pausada["privacidad"] = "pausada";
  w->setProperty("estado", pausada);
  esperar();
  verificar(teclado() == Ninguno, "pausar la privacidad");
  accion("escribir");
  verificar(teclado() == Ninguno, "en pausa, «escribir» no lo pide");
  w->setProperty("estado", activa);
  esperar();
  verificar(!eval("audio").toBool(), "(Voz queda cerrada tras la pausa)");
  accion("escribir");
  esperar(120);
  entrada = porNombre("Pregunta para Gemini");
  verificar(teclado() == Exclusivo && entrada && entrada->hasActiveFocus(), "con Voz cerrada, «escribir» la abre y deja el cursor en el campo");
  eval("audio = false");
  esperar();
  verificar(teclado() == Ninguno, "cerrar Voz");

  std::cout << "Rápido y fuentes\n";
  accion("rapido_limpiar");
  esperar(120);
  accion("escribir");
  entrada = porNombre("Pregunta para Gemini");
  verificar(teclado() == Exclusivo && entrada, "desde Rápido, «escribir» pasa a la vista con campo");
  escape();
  tocar(con("simbolo", "+"));
  esperar(80);
  verificar(teclado() == Ninguno, "abrir las fuentes no pide el teclado");
  tocar(con("text", "+ Nota o enlace"));
  verificar(teclado() == Exclusivo && campo("Título opcional") && campo("Título opcional")->hasActiveFocus(), "crear una nota lleva al título");
  tocar(campo("Qué hiciste"));
  tocar(campo("Título opcional"));
  verificar(teclado() == Exclusivo, "cambiar de campo no lo suelta");
  escape();
  verificar(teclado() == Ninguno && campo("Título opcional"), "Escape lo suelta y deja la nota abierta");
  accion("escribir");
  verificar(teclado() == Exclusivo && campo("Título opcional") && campo("Título opcional")->hasActiveFocus(), "«escribir» vuelve a la nota abierta");
  tocar(con("text", "Cancelar"));
  verificar(teclado() == Ninguno, "cancelar la nota lo suelta");

  std::cout << "Chat\n";
  eval("audio = false; chat = true");
  esperar(80);
  verificar(teclado() == Ninguno, "abrir Chat con el ratón no pide el teclado hasta tocar el campo");
  auto *editor = porNombre("Pregunta local");
  tocar(editor);
  verificar(teclado() == Exclusivo, "tocar el campo de Chat lo pide");
  escape();
  verificar(teclado() == Ninguno && eval("chat").toBool(), "Escape lo suelta sin cerrar Chat");
  accion("escribir");
  verificar(teclado() == Exclusivo && editor && editor->hasActiveFocus() && !eval("audio").toBool(), "«escribir» en Chat usa su campo");
  tocar(con("text", "Elegir área"));
  verificar(teclado() == Ninguno && lectura.areas == 1, "elegir un área suelta el teclado para slurp");
  emit lectura.leida("def f(): pass", false);
  esperar();
  accion("escribir");
  verificar(teclado() == Exclusivo && editor && !editor->hasActiveFocus(), "con un texto leído, «escribir» va a su revisión");
  eval("chat = false");
  esperar();
  verificar(teclado() == Ninguno, "cerrar Chat");

  std::cout << "Posición\n";
  const QSize pantalla = w->screen()->size();
  const auto en = [&](int x, int y) {
    const auto m = margenes();
    const bool ok = std::abs(m.left() - x) <= 1 && std::abs(m.top() - y) <= 1;
    if (!ok) std::cout << "        está en " << m.left() << "," << m.top() << "; esperaba " << x << "," << y << "\n";
    return ok;
  };
  verificar(en(pantalla.width() - w->width() - 12, 12), "la primera vez sale arriba a la derecha");
  // layer-shell-qt envía los márgenes sin commit: Hyprland no los aplica hasta el siguiente fotograma.
  int fotogramas = 0;
  const auto cuenta = QObject::connect(w, &QQuickWindow::frameSwapped, w, [&] { ++fotogramas; });
  esperar(300);
  fotogramas = 0;
  esperar(200);
  verificar(fotogramas == 0, "en reposo Ghost no dibuja nada");
  eval("colocar('arriba')");
  esperar(100);
  verificar(en((pantalla.width() - w->width()) / 2, 12) && fotogramas > 0, "colocarlo dibuja un fotograma, para que Hyprland lo mueva");
  eval("colocar('esquina')");
  esperar();
  accion("posicion");
  verificar(en((pantalla.width() - w->width()) / 2, std::min(int(pantalla.height() * 0.2), pantalla.height() - w->height())), "«posicion» pasa de arriba-derecha al centro, a la altura de la mirada");
  accion("posicion");
  verificar(en(12, 12), "después, a arriba-izquierda");
  accion("posicion");
  verificar(en((pantalla.width() - w->width()) / 2, 12), "y a arriba-centro");
  eval("audio = true");
  esperar(120);
  verificar(en((pantalla.width() - w->width()) / 2, 12), "y sigue centrado cuando Ghost cambia de ancho");
  eval("audio = false");
  esperar();
  accion("posicion");
  verificar(en(pantalla.width() - w->width() - 12, 12), "y vuelve a arriba-derecha");
  eval("abierto = true");
  esperar();
  tocar(con("titulo", "Arriba"));
  verificar(en((pantalla.width() - w->width()) / 2, 12), "los botones de los ajustes también colocan");
  auto *rotulo = con("text", "Posición");
  verificar(rotulo && rotulo->width() >= rotulo->implicitWidth(), "los cuatro botones caben en la fila");
  tocar(con("titulo", "Izquierda"));
  verificar(en(12, 12), "también arriba-izquierda");
  eval("abierto = false");
  esperar();

  std::cout << "Arrastre\n";
  const auto antes = margenes();
  const QPointF asa(120, 20);
  util.raton = {500, 400};
  raton(QEvent::MouseButtonPress, asa);
  esperar();
  fotogramas = 0;
  util.raton = {530, 460};
  esperar(60);
  verificar(en(antes.left() + 30, antes.top() + 60) && fotogramas > 0, "Ghost sigue al cursor sin esperar a soltar, y cada paso se dibuja");
  util.raton = {-5000, 9000};
  esperar(60);
  verificar(en(0, pantalla.height() - w->height()), "no se sale de la pantalla");
  util.raton = {520, 450};
  esperar(60);
  util.raton = {525, 455};
  raton(QEvent::MouseButtonRelease, asa);
  esperar();
  util.raton = {900, 700};
  esperar(60);
  verificar(en(antes.left() + 25, antes.top() + 55), "al soltar se queda justo donde lo dejaste");
  const auto dejado = margenes();
  QObject::disconnect(cuenta);
  verificar(teclado() == Ninguno, "arrastrar no pide el teclado");
  cargar();
  panel = w->contentItem()->childItems().value(0);
  verificar(en(dejado.left(), dejado.top()), "al abrir Ghost otra vez recuerda el sitio");
  accion("posicion");
  const auto elegida = margenes();
  cargar();
  panel = w->contentItem()->childItems().value(0);
  verificar(margenes() == elegida, "y también la posición rápida elegida");

  errores.removeDuplicates();
  verificar(errores.isEmpty(), "sin errores de QML");
  for (const auto &e : errores) std::cout << "        " << e.toStdString() << "\n";
  std::cout << (fallos ? "FALLOS: " : "Modo capa OK, fallos: ") << fallos << "\n";
  motor.reset();
  return fallos != 0;
}
#include "capa.moc"
