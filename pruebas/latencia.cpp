// Mide la primera palabra en pantalla: desde que Ghost pide la respuesta hasta el primer
// fotograma con texto en una ventana Wayland real. Usa el Asistente, gemini.py y Respuesta.qml
// de verdad, con preguntas públicas, sin fuentes, historial ni audio, en un perfil temporal.
// Compara la consulta en frío (proceso nuevo) con la reserva preparada (Auto encendido).
#include "Asistente.h"
#include "Contexto.h"
#include "Formato.h"
#include <QGuiApplication>
#include <QQmlContext>
#include <QQmlEngine>
#include <QQuickItem>
#include <QQuickView>
#include <QTemporaryDir>
#include <algorithm>
#include <atomic>
#include <cstdio>
#include <vector>

static double mediana(std::vector<double> v) {
  if (v.empty()) return 0;
  std::sort(v.begin(), v.end());
  return v.size() % 2 ? v[v.size() / 2] : (v[v.size() / 2 - 1] + v[v.size() / 2]) / 2;
}

int main(int argc, char **argv) {
  QTemporaryDir datos;
  qputenv("XDG_DATA_HOME", datos.path().toUtf8());
  QGuiApplication app(argc, argv);
  QTemporaryDir config;
  QSettings::setPath(QSettings::NativeFormat, QSettings::UserScope, config.path());
  QCoreApplication::setOrganizationName("ghost");
  QCoreApplication::setApplicationName("latencia");
  const QString qml = argc > 1 ? argv[1] : "ui/qt";
  const int rondas = argc > 2 ? atoi(argv[2]) : 2;
  const QStringList preguntas{"What is the difference between a process and a thread?",
                              "¿Qué ventajas tiene usar índices en una base de datos?",
                              "How would you explain REST to a non-technical colleague?"};

  Contexto ctx;
  Asistente ia(&ctx);
  Formato formato;
  ctx.privacidad(true);
  ia.confirmar(true);   // en el perfil temporal; con las fuentes apagadas no sale ningún documento
  ia.privacidad(true);

  QQuickView vista;
  vista.setColor(QColor("#141618"));
  vista.engine()->rootContext()->setContextProperty("formato", &formato);
  vista.setSource(QUrl::fromLocalFile(qml + "/Respuesta.qml"));
  QQuickItem *raiz = vista.rootObject();
  if (!raiz) return 1;
  raiz->setWidth(720);
  vista.resize(760, 360);
  vista.setTitle("Ghost · medición de latencia");
  vista.show();

  QElapsedTimer reloj;
  std::atomic<bool> puesto{false}, armado{false};
  std::atomic<qint64> tFrame{-1};
  qint64 tParcial = -1;
  // El primer fotograma con texto es el que sincroniza la escena después de ponerlo.
  QObject::connect(&vista, &QQuickWindow::afterSynchronizing, &vista, [&] { if (puesto.exchange(false)) armado = true; },
                   Qt::DirectConnection);
  QObject::connect(&vista, &QQuickWindow::frameSwapped, &vista, [&] { if (armado.exchange(false)) tFrame = reloj.nsecsElapsed(); },
                   Qt::DirectConnection);
  QObject::connect(&ia, &Asistente::parcial, [&](QString t) {
    raiz->setProperty("texto", t);
    if (tParcial < 0) { tParcial = reloj.nsecsElapsed(); puesto = true; }
  });

  struct Fila { bool reserva; double parcial, pantalla, fin; };
  std::vector<Fila> filas;
  int paso = 0;
  const int total = rondas * preguntas.size() * 2;
  std::function<void()> siguiente;
  QObject::connect(&ia, &Asistente::respuesta, [&](QString texto, QString, bool ok) {
    const bool reserva = paso % 2;
    const double fin = reloj.nsecsElapsed() / 1e6;
    if (!ok) std::printf("  error: %s\n", qPrintable(texto));
    else if (tParcial >= 0 && tFrame >= 0) {
      filas.push_back({reserva, tParcial / 1e6, tFrame / 1e6, fin});
      std::printf("  %-8s primer parcial %4.0f ms · en pantalla %4.0f ms (+%2.0f) · fin %4.0f ms\n",
                  reserva ? "reserva" : "frío", tParcial / 1e6, tFrame / 1e6, (tFrame - tParcial) / 1e6, fin);
    }
    std::fflush(stdout);
    ++paso;
    QTimer::singleShot(7000, siguiente);  // el plan gratuito limita las solicitudes por minuto
  });
  QObject::connect(&ia, &Asistente::cortada, [&](QString, QString, QString motivo) {
    std::printf("  respuesta incompleta: %s\n", qPrintable(motivo));
    ++paso;
    QTimer::singleShot(7000, siguiente);
  });
  siguiente = [&] {
    if (paso >= total) {
      for (bool r : {false, true}) {
        std::vector<double> p, s;
        for (auto &f : filas) if (f.reserva == r) { p.push_back(f.parcial); s.push_back(f.pantalla); }
        std::printf("%s: mediana hasta el primer parcial %.0f ms · hasta la pantalla %.0f ms (n=%zu)\n",
                    r ? "reserva" : "frío", mediana(p), mediana(s), s.size());
      }
      ia.calentar(false);
      app.quit();
      return;
    }
    const bool reserva = paso % 2;
    ia.calentar(reserva);
    // La reserva necesita un momento para leer la clave y abrir la conexión.
    QTimer::singleShot(reserva ? 1500 : 200, [&] {
      raiz->setProperty("texto", "");
      tParcial = -1;
      tFrame = -1;
      puesto = armado = false;
      reloj.start();
      if (!ia.consultar(preguntas[(paso / 2) % preguntas.size()], false, false, false, "", true)) {
        std::printf("  no se pudo consultar\n");
        app.quit();
      }
    });
  };
  QTimer::singleShot(800, siguiente);
  return app.exec();
}
