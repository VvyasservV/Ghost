// Asistente con un gemini.py falso (pruebas/gemini_falso.py): comprueba qué sale hacia el
// adaptador y qué llega a la vista. Sin red, sin llavero y sin pantalla.
#include "Asistente.h"
#include <QCoreApplication>
#include <QTemporaryDir>
#include <iostream>
#include <string>
#include <tuple>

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
  guion("{\"texto\": \"ok\"}\n");
  ia.consultar("Lee el ejercicio", true, false, true, "ventana:eDP-1", false, {}, "tecnico", {}, {}, {}, {}, {"Quiero el total por vendedor."});
  esperar();
  verificar(enviado()["contextoReciente"].toArray() == QJsonArray{"Quiero el total por vendedor."} && llegada.value(2).contains("lo que se acaba de decir"),
            "«Leer ejercicio» lleva lo que acaban de pedir y lo dice en su línea de contexto");
  guion("{\"texto\": \"ok\"}\n");
  ia.consultar("Ahora por mes", true, false, false, "", true, {}, "tecnico", "cambio", "Hoja: supuesta", {}, "Sin fuentes: apagado.");
  esperar();
  verificar(enviado()["accion"] == "cambio" && enviado()["anterior"] == "Hoja: supuesta", "un cambio en la hoja lleva la solución anterior");
  guion("{\"texto\": \"ok\"}\n");
  ia.consultar("Split the full name", true, false, false, "", true, {}, "tecnico", "hoja");
  esperar();
  verificar(enviado()["accion"] == "hoja", "una tarea de Excel sin hoja llega marcada");
  for (const bool recortado : {true, false}) {
    guion("{\"texto\":\"ok\",\"via\":\"audio\"}\n");
    const auto id = ia.guardarClip("UklGRg==", recortado);
    ia.consultar("¿Cómo buscarías?", false, false, false, "", true, id, "qa");
    esperar();
    verificar(enviado()["audioAuto"] == "UklGRg==" && enviado()["recortado"].toBool() == recortado &&
                  enviado().contains("recortado") == recortado,
              recortado ? "un clip recortado llega marcado" : "la marca no se queda para el clip siguiente");
  }
  guion("{\"texto\":\"llegó\",\"via\":\"audio\"}\n");
  ia.consultar("¿Qué es un índice?", false, false, false, "", true, ia.guardarClip("UklGRg=="), "qa");
  ia.guardarClip("UklGRg==");
  ia.descartarClip();
  verificar(ia.ocupado() && !ia.clipsGuardados(), "dejar de escuchar suelta los clips en espera");
  esperar();
  verificar(llegada.value(0) == "respuesta" && llegada.value(1) == "llegó", "y la consulta que ya salió termina");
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

  std::cout << "Preguntas laterales\n";
  const QString ejercicio = "Enunciado: invierte una lista\nVoy en la fase 2 de 3 · Recorrer.";
  guion("{\"texto\":\"ok\"}\n");
  ia.consultar("What are you doing?", false, false, false, "", true, {}, "lateral", {}, ejercicio, {}, "Sin fuentes: apagado.");
  esperar();
  verificar(enviado()["modo"] == "lateral" && enviado()["ejercicio"] == ejercicio && llegada.value(2).endsWith("Con el ejercicio en curso."),
            "una pregunta lateral lleva el ejercicio en curso y lo dice en su línea de contexto");
  guion("{\"texto\":\"ok\"}\n");
  ia.consultar("What are you doing?", false, false, false, "", true, {}, "lateral", {}, "hecho con DATO_DEL_CV", {}, conCv);
  esperar();
  verificar(!enviado().contains("ejercicio") && !QJsonDocument(enviado()).toJson().contains("DATO_DEL_CV"),
            "con las fuentes apagadas, no reenvía un ejercicio hecho con ellas");
  guion("{\"texto\":\"ok\"}\n");
  ia.consultar("What are you doing?", false, false, false, "", false, {}, "lateral", "continuar", "I'm comparing", {}, "Sin fuentes: apagado.");
  esperar();
  verificar(enviado()["continuar"] == "I'm comparing" && !enviado().contains("ejercicio"), "«Continuar» una lateral solo envía lo ya mostrado");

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

  std::cout << "Clips de preguntas seguidas\n";
  const auto procesos = [&] {
    int n = 0;
    for (auto *p : ia.findChildren<QProcess *>()) n += p->state() != QProcess::NotRunning;
    return n;
  };
  // Una reserva sirve cuando ya arrancó: gemini.py está leyendo la clave y abriendo TLS.
  const auto arrancados = [&] {
    int n = 0;
    for (auto *p : ia.findChildren<QProcess *>()) n += p->state() == QProcess::Running;
    return n;
  };
  const auto hasta = [&](auto condicion) {
    QElapsedTimer t;
    t.start();
    while (!condicion() && t.elapsed() < 5000) QCoreApplication::processEvents(QEventLoop::AllEvents, 10);
    return condicion();
  };
  ia.descartarClip();
  const auto c1 = ia.guardarClip("AAAA"), c2 = ia.guardarClip("BBBB", true), c3 = ia.guardarClip("CCCC");
  verificar(!c1.isEmpty() && c1 != c2 && c2 != c3 && ia.clipsGuardados() == 3, "tres preguntas seguidas guardan tres clips");
  for (const auto &[id, dato, recortado] : {std::tuple{c1, "AAAA", false}, std::tuple{c3, "CCCC", false}, std::tuple{c2, "BBBB", true}}) {
    guion("{\"texto\":\"ok\",\"via\":\"audio\"}\n");
    ia.consultar("¿Y eso?", false, false, false, "", true, id, "qa");
    esperar();
    verificar(enviado()["audioAuto"] == dato && enviado()["recortado"].toBool() == recortado && !ia.tieneClip(id),
              (std::string("cada pregunta sale con su propio clip (") + dato + ") y lo suelta").c_str());
  }
  guion("{\"texto\":\"ok\"}\n");
  ia.consultar("¿Y eso?", false, false, false, "", true, c1, "qa");
  esperar();
  verificar(!enviado().contains("audioAuto"), "un clip ya usado no sale dos veces");
  for (int i = 0; i < Asistente::MAX_CLIPS; ++i) ia.guardarClip("DDDD");
  verificar(ia.guardarClip("EEEE").isEmpty() && ia.clipsGuardados() == Asistente::MAX_CLIPS,
            "con la memoria de clips llena, la pregunta nueva irá solo con texto");
  const auto suelto = ia.guardarClip("FFFF");
  ia.descartarClip();
  const auto a = ia.guardarClip("AAAA"), b = ia.guardarClip("BBBB");
  ia.descartarClip(a);
  verificar(suelto.isEmpty() && !ia.tieneClip(a) && ia.tieneClip(b), "descartar uno no toca los demás");
  ia.caducidadClip = 80;
  const auto viejo = ia.guardarClip("VVVV");
  ia.caducidadClip = 65000;
  verificar(hasta([&] { return !ia.tieneClip(viejo); }) && ia.tieneClip(b), "cada clip caduca por su cuenta");
  guion("{\"texto\":\"ok\",\"via\":\"texto\"}\n");
  ia.consultar("¿Y eso?", false, false, false, "", true, viejo, "qa");
  esperar();
  verificar(!enviado().contains("audioAuto") && enviado()["automatica"].toBool() && llegada.value(2).contains("solo texto"),
            "si su audio caducó, la pregunta sale solo con texto");
  ia.desactivarAudio();
  verificar(ia.clipsGuardados() == 0, "apagar el audio suelta todos los clips");
  ia.guardarClip("AAAA");
  ia.privacidad(false);
  verificar(ia.clipsGuardados() == 0 && ia.guardarClip("AAAA").isEmpty(), "la pausa de privacidad también, y no guarda más");
  ia.privacidad(true);
  ia.guardarClip("AAAA");
  ia.confirmar(false);
  verificar(ia.clipsGuardados() == 0, "retirar el aviso también");
  ia.confirmar(true);

  std::cout << "Reserva anticipada\n";
  ia.calentar(true);
  verificar(hasta([&] { return procesos() == 1 && arrancados() == 1; }), "con Auto, hay una conexión preparada");
  QFile espera(carpeta.filePath("espera"));
  if (espera.open(QIODevice::WriteOnly)) { espera.write("1.5"); espera.close(); }
  guion("{\"texto\":\"primera\"}\n");
  ia.consultar("¿Primera?", false, false, false, "", true, {}, "qa");
  verificar(procesos() == 1 && ia.ocupado(), "la primera pregunta usa esa conexión");
  const auto segundo = ia.guardarClip("SSSS");
  verificar(procesos() == 2 && hasta([&] { return arrancados() == 2; }), "si llega otra mientras responde, se prepara ya su conexión");
  esperar();
  verificar(llegada.value(1) == "primera" && !enviado().contains("audioAuto") && ia.tieneClip(segundo),
            "el audio de la segunda no sale antes de su turno");
  QFile::remove(carpeta.filePath("espera"));
  guion("{\"texto\":\"segunda\",\"via\":\"audio\"}\n");
  ia.consultar("¿Segunda?", false, false, false, "", true, segundo, "qa");
  verificar(procesos() == 1, "la segunda sale por la conexión ya preparada");
  esperar();
  verificar(enviado()["audioAuto"] == "SSSS", "y lleva su propio audio");
  verificar(hasta([&] { return procesos() == 1 && arrancados() == 1; }), "al terminar se prepara otra conexión");
  if (espera.open(QIODevice::WriteOnly)) { espera.write("3"); espera.close(); }
  guion("{\"texto\":\"tarde\"}\n");
  ia.consultar("¿Tercera?", false, false, false, "", true, {}, "qa");
  ia.guardarClip("TTTT");
  verificar(procesos() == 2, "con una respuesta en curso y otra pregunta esperando, hay dos procesos");
  ia.privacidad(false);
  verificar(hasta([&] { return procesos() == 0; }) && !ia.ocupado() && ia.clipsGuardados() == 0,
            "la pausa de privacidad corta la respuesta, cierra la conexión anticipada y suelta el clip");
  hasta([] { return false; });  // 5 s: más de lo que tardaba la respuesta cortada
  verificar(llegada.isEmpty(), "y no llega nada tarde");
  QFile::remove(carpeta.filePath("espera"));
  ia.privacidad(true);
  ia.calentar(false);
  verificar(hasta([&] { return procesos() == 0; }), "sin Auto, no queda ninguna conexión abierta");

  std::cout << (fallos ? "FALLOS: " : "Asistente OK, fallos: ") << fallos << "\n";
  return fallos != 0;
}
