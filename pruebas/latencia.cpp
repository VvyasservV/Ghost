// Mide la primera palabra en pantalla: desde que Ghost pide la respuesta hasta el primer
// fotograma con texto en una ventana Wayland real. Usa el Asistente, gemini.py y Respuesta.qml
// de verdad, en un perfil temporal, sin fuentes ni historial.
// Sin carpeta de DRAL: preguntas públicas por la ruta de texto, en frío y con la reserva.
// Con carpeta de DRAL: clips públicos como en Auto, por texto y por audio, en frío y con la
// reserva, con el minuto anterior de la misma conversación como contexto reciente.
#include "Asistente.h"
#include "Contexto.h"
#include "Formato.h"
#include <QFile>
#include <QGuiApplication>
#include <QHash>
#include <QQmlContext>
#include <QQmlEngine>
#include <QQuickItem>
#include <QQuickView>
#include <QRegularExpression>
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

struct Pregunta { QString texto, wav; QStringList reciente; };
struct Variante { bool audio, reserva; const char *nombre; };

// Transcripciones de DRAL: «EN_081_33.wav|JS|texto», en orden dentro de cada conversación.
static QList<Pregunta> clipsDral(const QString &carpeta) {
  QHash<QString, QString> textos;
  for (const char *f : {"EN.txt", "ES.txt"}) {
    QFile t(carpeta + "/" + f);
    if (!t.open(QIODevice::ReadOnly)) continue;
    for (const auto &linea : QString::fromUtf8(t.readAll()).split('\n')) {
      const auto c = linea.split('|');
      if (c.size() >= 3) textos[c[0].chopped(4)] = c.mid(2).join('|');
    }
  }
  QList<Pregunta> salida;
  for (const char *nombre : {"EN_081_33", "ES_001_42", "EN_086_11"}) {
    QFile w(carpeta + "/clips/" + nombre + ".wav");
    if (!textos.contains(nombre) || !w.open(QIODevice::ReadOnly)) continue;
    const auto m = QRegularExpression("^(.*_)(\\d+)$").match(nombre);
    QStringList reciente;
    for (int i = qMax(1, m.captured(2).toInt() - 6); i < m.captured(2).toInt(); ++i)
      if (textos.contains(m.captured(1) + QString::number(i))) reciente << textos[m.captured(1) + QString::number(i)];
    salida << Pregunta{textos[nombre], QString::fromLatin1(w.readAll().toBase64()), reciente};
  }
  return salida;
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
  QList<Pregunta> preguntas;
  std::vector<Variante> variantes;
  if (argc > 3) {
    preguntas = clipsDral(argv[3]);
    if (preguntas.isEmpty()) { std::printf("No encontré los clips de DRAL en %s\n", argv[3]); return 1; }
    variantes = {{false, false, "texto · frío"}, {false, true, "texto · reserva"},
                 {true, false, "audio · frío"}, {true, true, "audio · reserva"}};
  } else {
    for (const char *q : {"What is the difference between a process and a thread?",
                          "¿Qué ventajas tiene usar índices en una base de datos?",
                          "How would you explain REST to a non-technical colleague?"})
      preguntas << Pregunta{q, {}, {}};
    variantes = {{false, false, "frío"}, {false, true, "reserva"}};
  }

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

  struct Fila { size_t variante; double parcial, pantalla, fin; };
  std::vector<Fila> filas;
  size_t paso = 0;
  const size_t total = rondas * preguntas.size() * variantes.size();
  const auto variante = [&] { return paso % variantes.size(); };
  std::function<void()> siguiente;
  QObject::connect(&ia, &Asistente::respuesta, [&](QString texto, QString envio, bool ok) {
    const double fin = reloj.nsecsElapsed() / 1e6;
    if (!ok) std::printf("  %-16s error: %s\n", variantes[variante()].nombre, qPrintable(texto));
    else if (tParcial >= 0 && tFrame >= 0) {
      filas.push_back({variante(), tParcial / 1e6, tFrame / 1e6, fin});
      std::printf("  %-16s primer parcial %4.0f ms · en pantalla %4.0f ms (+%2.0f) · fin %4.0f ms · %s\n",
                  variantes[variante()].nombre, tParcial / 1e6, tFrame / 1e6, (tFrame - tParcial) / 1e6, fin,
                  qPrintable(envio.section(" ", -3)));
    }
    std::fflush(stdout);
    ++paso;
    QTimer::singleShot(7000, siguiente);  // el plan gratuito limita las solicitudes por minuto
  });
  siguiente = [&] {
    if (paso >= total) {
      for (size_t v = 0; v < variantes.size(); ++v) {
        std::vector<double> p, s;
        for (auto &f : filas) if (f.variante == v) { p.push_back(f.parcial); s.push_back(f.pantalla); }
        std::printf("%-16s mediana hasta el primer parcial %4.0f ms · hasta la pantalla %4.0f ms (n=%zu)\n",
                    variantes[v].nombre, mediana(p), mediana(s), s.size());
      }
      ia.calentar(false);
      app.quit();
      return;
    }
    const auto &v = variantes[variante()];
    ia.calentar(v.reserva);
    // La reserva necesita un momento para leer la clave y abrir la conexión.
    QTimer::singleShot(v.reserva ? 1500 : 200, [&] {
      const auto &v = variantes[variante()];
      const auto &q = preguntas[(paso / variantes.size()) % preguntas.size()];
      raiz->setProperty("texto", "");
      tParcial = -1;
      tFrame = -1;
      puesto = armado = false;
      const QString id = v.audio ? ia.guardarClip(q.wav) : QString();
      reloj.start();
      if (!ia.consultar(q.texto, false, false, false, "", true, id, {}, {}, {}, {}, {}, q.reciente)) {
        std::printf("  no se pudo consultar\n");
        app.quit();
      }
    });
  };
  QTimer::singleShot(800, siguiente);
  return app.exec();
}
