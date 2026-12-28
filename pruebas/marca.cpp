// Marca del borde por el que entró el puntero: dónde queda y cuándo sale.
#include <QGuiApplication>
#include <QMouseEvent>
#include <QQmlEngine>
#include <QQmlExpression>
#include <QQuickItem>
#include <QQuickView>
#include <QTimer>
#include <cmath>
#include <iostream>

int main(int argc, char **argv) {
  QGuiApplication app(argc, argv);
  app.setOrganizationName("ghost");
  app.setApplicationName("prueba-marca");
  int fallos = 0;
  QStringList errores;
  const auto verificar = [&](bool ok, const char *que) {
    std::cout << (ok ? "  ok    " : "  FALLA ") << que << "\n";
    fallos += !ok;
  };
  const auto esperar = [](int ms = 30) {
    QEventLoop l;
    QTimer::singleShot(ms, &l, &QEventLoop::quit);
    l.exec();
  };
  const auto estado = [](const char *mensaje) {
    return QVariantMap{{"privacidad", "activa"}, {"ajustes", QVariantMap{{"activado", false}}}, {"observacion", QVariantMap{{"tipos", QStringList{"monitor"}}, {"consumidores", QVariantList{}}, {"entorno", QVariantMap{{"parche_captura", "activo"}}}}},
                       {"visibilidad", QVariantMap{}}, {"valoracion", QVariantMap{{"mensaje_id", mensaje}, {"nivel", "advertencia"}, {"basado_en", QVariantMap{}}}}};
  };
  QQuickView v;
  QObject::connect(v.engine(), &QQmlEngine::warnings, &app, [&](const QList<QQmlError> &l) { for (const auto &e : l) errores << e.toString(); });
  v.setColor(QColor("#1e1f22"));
  v.setInitialProperties({{"estado", estado("transmision_advertencia")}, {"width", 388}});
  v.setSource(QUrl::fromLocalFile(app.arguments().value(1) + "/PanelGhost.qml"));
  auto *panel = v.rootObject();
  if (!panel) return 1;
  v.show();
  esperar(700);  // pasa el margen de «Ghost acaba de aparecer»
  const auto eval = [&](const QString &e) { return QQmlExpression(qmlContext(panel), panel, e).evaluate(); };
  const auto mover = [&](qreal x, qreal y) {
    QMouseEvent e(QEvent::MouseMove, QPointF(x, y), v.mapToGlobal(QPointF(x, y)), Qt::NoButton, Qt::NoButton, Qt::NoModifier);
    QCoreApplication::sendEvent(&v, &e);
    esperar();
  };
  const auto salir = [&] {
    QEvent e(QEvent::Leave);
    QCoreApplication::sendEvent(&v, &e);
    esperar();
  };
  const auto seVe = [&] { return eval("marcaEntrada.visible").toBool(); };
  const auto en = [&](qreal x, qreal y) {
    const auto p = eval("marcaEntrada.punto").toPointF();
    const bool ok = std::abs(p.x() - x) < 1 && std::abs(p.y() - y) < 1;
    if (!ok) std::cout << "        salió en " << p.x() << "," << p.y() << "; esperaba " << x << "," << y << "\n";
    return ok;
  };
  const qreal w = panel->width(), h = panel->height();
  std::cout << "Panel de " << w << " x " << h << "\n";

  salir();  // el modo sin pantalla pone un puntero propio al abrir
  verificar(!seVe(), "sin el puntero encima no hay marca");
  mover(3, h / 2);
  verificar(seVe() && en(0, h / 2), "al entrar despacio por la izquierda, la marca queda en ese borde");
  if (argc > 2) v.grabWindow().save(app.arguments().at(2));
  mover(w / 2, h / 2);
  mover(w - 30, h / 2);
  verificar(seVe() && en(0, h / 2), "no se mueve mientras el puntero recorre Ghost, tampoco sobre los botones");
  salir();
  verificar(!seVe(), "al salir desaparece");
  mover(w - 4, 20);
  verificar(en(w, 20), "por la derecha");
  salir();
  mover(100, 2);
  verificar(en(100, 0), "por arriba");
  salir();
  mover(100, h - 2);
  verificar(en(100, h), "por abajo");
  salir();
  mover(120, h / 2);
  mover(180, h / 2);
  verificar(en(0, h / 2), "al entrar rápido, sigue el movimiento hacia atrás hasta el borde correcto");
  const auto p = eval("bordeEntrada(Qt.point(100, 60), Qt.point(150, 80), 400, 200)").toPointF();
  verificar(std::abs(p.x()) < 1 && std::abs(p.y() - 20) < 1, "también en diagonal");
  verificar(eval("marcaEntrada.x >= 0 && marcaEntrada.y >= 0 && marcaEntrada.x + marcaEntrada.width <= width && marcaEntrada.y + marcaEntrada.height <= height").toBool(),
            "la marca entera cabe dentro de Ghost");

  eval("atravesar = true");
  verificar(!seVe(), "con los clics atravesando no sale");
  eval("atravesar = false");
  panel->setProperty("estado", estado("sin_transmision_observable"));
  esperar();
  verificar(!seVe(), "sin compartir no sale");
  panel->setProperty("estado", estado("transmision_compatible"));
  esperar();
  verificar(seVe(), "si empiezo a compartir con el puntero dentro, sale");
  eval("arrastreExterno = true");
  verificar(!seVe(), "al arrastrar Ghost se quita");
  eval("arrastreExterno = false");
  salir();

  v.hide();
  esperar();
  v.show();
  esperar(60);
  salir();
  mover(200, h / 2);
  verificar(en(200, h / 2), "si Ghost aparece bajo el puntero, la marca queda justo ahí");

  if (argc > 3) {
    salir();
    eval("abierto = true");
    v.resize(388, int(eval("implicitHeight").toReal()));
    esperar(80);
    v.grabWindow().save(app.arguments().at(3));
  }
  verificar(errores.isEmpty(), "sin errores de QML");
  for (const auto &e : errores) std::cout << "        " << e.toStdString() << "\n";
  std::cout << (fallos ? "FALLOS: " : "Marca de entrada OK, fallos: ") << fallos << "\n";
  return fallos != 0;
}
