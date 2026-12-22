// Asistente con un gemini.py falso (pruebas/gemini_falso.py): comprueba qué sale hacia el
// adaptador y qué llega a la vista. Sin red, sin llavero y sin pantalla.
#include "Asistente.h"
#include <QCoreApplication>
#include <QTemporaryDir>
#include <iostream>

static int fallos = 0;
static void verificar(bool c, const char *t) {
  fallos += !c;
  std::cout << (c ? "  ok    " : "  FALLA ") << t << "\n";
}

int main(int argc, char **argv) {
  QTemporaryDir carpeta, datos, config;
  qputenv("GHOST_PRUEBA", carpeta.path().toUtf8());
  qputenv("XDG_DATA_HOME", datos.path().toUtf8());
  QCoreApplication app(argc, argv);
  QSettings::setPath(QSettings::NativeFormat, QSettings::UserScope, config.path());
  QCoreApplication::setOrganizationName("ghost");
  QCoreApplication::setApplicationName("prueba");
  Contexto ctx;
  Asistente ia(&ctx);
  ctx.privacidad(true);
  ia.privacidad(true);
  ia.confirmar(true);

  QStringList llegada;  // señal, texto, envío, motivo
  QObject::connect(&ia, &Asistente::respuesta, [&](QString t, QString e, bool ok) { llegada = {ok ? "respuesta" : "error", t, e, ""}; });
  QObject::connect(&ia, &Asistente::cortada, [&](QString t, QString e, QString m) { llegada = {"cortada", t, e, m}; });
  const auto guion = [&](const char *lineas) {
    QFile f(carpeta.filePath("guion"));
    f.open(QIODevice::WriteOnly);
    f.write(lineas);
    QFile::remove(carpeta.filePath("enviado.json"));
    llegada.clear();
  };
  const auto esperar = [&] {
    QElapsedTimer t;
    t.start();
    while (llegada.isEmpty() && t.elapsed() < 5000) QCoreApplication::processEvents(QEventLoop::AllEvents, 10);
  };
  const auto enviado = [&] {
    QFile f(carpeta.filePath("enviado.json"));
    return f.open(QIODevice::ReadOnly) ? QJsonDocument::fromJson(f.readAll()).object() : QJsonObject();
  };

  std::cout << "Respuestas cortadas\n";
  guion("{\"parcial\":\"Una\"}\n{\"texto\":\"Una respuesta\"}\n");
  ia.consultar("¿Qué es REST?", false, false, false, "");
  esperar();
  verificar(llegada.value(0) == "respuesta" && llegada.value(1) == "Una respuesta", "una respuesta completa llega como siempre");
  guion("{\"parcial\":\"Una res\"}\n{\"texto\":\"Una res\",\"incompleta\":\"limite\"}\n");
  ia.consultar("¿Qué es REST?", false, false, false, "");
  esperar();
  verificar(llegada.value(0) == "cortada" && llegada.value(1) == "Una res" && llegada.value(3).contains("límite"),
            "el límite de tokens conserva el texto");
  guion("{\"parcial\":\"Una res\"}\n{\"error\":\"Error interno\"}\n");
  ia.consultar("¿Qué es REST?", false, false, false, "");
  esperar();
  verificar(llegada.value(0) == "cortada" && llegada.value(1) == "Una res", "un error a media respuesta también");
  guion("{\"parcial\":\"Una res\"}\n");
  ia.consultar("¿Qué es REST?", false, false, false, "");
  esperar();
  verificar(llegada.value(0) == "cortada" && llegada.value(1) == "Una res", "y si el adaptador muere sin terminar");
  guion("{\"error\":\"Sin red\"}\n");
  ia.consultar("¿Qué es REST?", false, false, false, "");
  esperar();
  verificar(llegada.value(0) == "error" && llegada.value(1) == "Sin red", "sin nada mostrado, llega el error");
  guion("{\"texto\":\"ok\"}\n");
  ia.consultar("¿Qué es REST?", false, false, false, "", false, {}, "qa", "continuar", "Una res");
  esperar();
  verificar(enviado()["continuar"] == "Una res" && !enviado().contains("anterior"), "«Continuar» envía lo ya mostrado");

  std::cout << (fallos ? "FALLOS: " : "Asistente OK, fallos: ") << fallos << "\n";
  return fallos != 0;
}
