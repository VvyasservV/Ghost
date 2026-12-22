// Asistente con un gemini.py falso (pruebas/gemini_falso.py): comprueba qué sale hacia el
// adaptador y qué llega a la vista. Sin red, sin llavero y sin pantalla.
#include "Asistente.h"
#include <QCoreApplication>
#include <QTemporaryDir>
#include <iostream>
#include <string>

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
  ctx.nota("", "Perfil técnico", "CV", "DATO_DEL_CV: experiencia con SQL");

  QStringList llegada;  // señal, texto, envío, motivo
  QObject::connect(&ia, &Asistente::respuesta, [&](QString t, QString e, bool ok) { llegada = {ok ? "respuesta" : "error", t, e, ""}; });
  QObject::connect(&ia, &Asistente::cortada, [&](QString t, QString e, QString m) { llegada = {"cortada", t, e, m}; });
  const auto guion = [&](const char *lineas) {
    QFile f(carpeta.filePath("guion"));
    if (!f.open(QIODevice::WriteOnly)) return;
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

  std::cout << "Aviso y fuentes\n";
  const QString conCv = "Contexto enviado: 1 fuente · 9 caracteres.";
  guion("{\"texto\":\"ok\"}\n");
  verificar(!ia.consultar("¿Qué experiencia tienes?", false, true, false, "", true) && !ia.ocupado() && enviado().isEmpty(),
            "sin aceptar el aviso, Auto no envía nada");
  ia.calentar(true);
  verificar(ia.findChildren<QProcess *>().isEmpty(), "ni abre la conexión de reserva");
  QSettings().setValue("gemini/aviso", 4);
  verificar(!Asistente::confirmado() && !ia.consultar("Hola", false, false, false, "", true),
            "quien aceptó la versión 4 vuelve a ver el aviso, porque ahora se envía más");
  ia.confirmar(true);
  ia.calentar(true);
  verificar(ia.findChildren<QProcess *>().size() == 1, "con el aviso aceptado, sí la prepara");
  ia.calentar(false);
  ia.consultar("¿Qué experiencia tienes?", false, true, false, "", true);
  esperar();
  verificar(QJsonDocument(enviado()).toJson().contains("DATO_DEL_CV") && llegada.value(2).startsWith("Contexto enviado: 1 fuente"),
            "aceptado una vez, Auto consulta con las fuentes elegidas");
  guion("{\"texto\":\"ok\"}\n");
  ia.consultar("¿Cómo buscarías?", false, false, false, "", true, {}, "qa", {}, {}, {}, {}, {"Un arreglo ordenado."});
  esperar();
  verificar(enviado()["contextoReciente"].toArray() == QJsonArray{"Un arreglo ordenado."}, "Auto lleva lo que se dijo antes de la pregunta");
  guion("{\"texto\":\"ok\"}\n");
  ia.consultar("¿Cómo buscarías?", false, false, false, "", false, {}, "qa", {}, {}, {}, {}, {"Un arreglo ordenado."});
  esperar();
  verificar(!enviado().contains("contextoReciente"), "las demás consultas, no");
  for (const bool recortado : {true, false}) {
    guion("{\"texto\":\"ok\",\"via\":\"audio\"}\n");
    const auto id = ia.guardarClip("UklGRg==", recortado);
    ia.consultar("¿Cómo buscarías?", false, false, false, "", true, id, "qa");
    esperar();
    verificar(enviado()["audioAuto"] == "UklGRg==" && enviado()["recortado"].toBool() == recortado &&
                  enviado().contains("recortado") == recortado,
              recortado ? "un clip recortado llega marcado" : "la marca no se queda para el clip siguiente");
  }
  for (const auto accion : {"fix", "fases", "solucion"}) {
    guion("{\"texto\":\"ok\"}\n");
    ia.consultar("Escribe una función", true, false, false, "", false, {}, "tecnico", accion, "hecha con DATO_DEL_CV", {}, conCv);
    esperar();
    verificar(enviado()["accion"] == accion && !QJsonDocument(enviado()).toJson().contains("DATO_DEL_CV"),
              (std::string("con las fuentes apagadas, «") + accion + "» no reenvía la respuesta hecha con ellas").c_str());
  }
  guion("{\"texto\":\"ok\"}\n");
  ia.consultar("Escribe una función", true, false, false, "", false, {}, "tecnico", "solucion", "sin documentos", {}, "Sin fuentes: apagado.");
  esperar();
  verificar(enviado()["anterior"] == "sin documentos", "una respuesta hecha sin fuentes sí viaja");
  guion("{\"texto\":\"ok\"}\n");
  verificar(!ia.consultar("Hola", false, false, false, "", false, {}, "qa", "continuar", "hecha con DATO_DEL_CV", {}, conCv) &&
                enviado().isEmpty(),
            "tampoco se continúa sin permiso para las fuentes");
  ctx.todas(false);
  guion("{\"texto\":\"ok\"}\n");
  ia.consultar("Escribe una función", true, true, false, "", false, {}, "tecnico", "solucion", "hecha con DATO_DEL_CV", {}, conCv);
  esperar();
  verificar(Asistente::conFuentes(llegada.value(2)), "lo que sale de una respuesta con fuentes conserva esa marca");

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
