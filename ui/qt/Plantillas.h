#pragma once
#include <QRegularExpression>
#include <QStringList>

// Los índices son estables y se guardan en contexto.json como instruccion-N.
namespace plantillas {
inline const QStringList tipos = {"General", "Ejercicios técnicos",
                                  "Experiencia y proyectos", "Cualidades",
                                  "Presentaciones"};
inline const QStringList bases = {
    "Responde en el idioma de la pregunta, en primera persona y con lenguaje "
    "natural para decirlo en voz alta. Empieza por la respuesta directa y "
    "añade un ejemplo si aclara la idea.",
    R"(Resuelve ejercicios de programación, algoritmos, estructuras de datos, SQL y depuración en el idioma de la pregunta. Adapta las fases y la profundidad a la dificultad. Respeta si pido solo una pista, una explicación, una optimización o pruebas.

[PAUSA] Lee el enunciado o la captura autorizada. Comprueba el lenguaje y la versión solicitados. Si el editor visible usa otro lenguaje, adviértelo al principio. Identifica entradas, salidas, restricciones y casos límite. Si falta un dato esencial, pregunta por él. Explica brevemente tu enfoque y por qué lo elegiste.

[ESCRIBE] Implementa la solución con las convenciones del lenguaje y el estilo solicitado. En ejercicios sencillos, sé breve. En los difíciles, separa los pasos y explica las decisiones importantes.

[TEST] Propón casos normales, de frontera y de error con sus resultados esperados. Ejecuta pruebas solo en un entorno disponible y autorizado. Distingue lo ejecutado de lo propuesto.

[BORRA / CAMBIA] Solo si hay un error real, explica su causa y muestra la corrección precisa. Usa un diff si lo pido. No inventes fallos ni pausas. Indica la complejidad temporal y espacial cuando corresponda.)",
    "Responde en primera persona y en el idioma de la pregunta. Elige un "
    "proyecto relevante de mis fuentes activas. Explica la situación, mi "
    "responsabilidad, lo que hice y el resultado. No inventes métricas, cargos "
    "ni tecnologías.",
    "Responde en el idioma de la pregunta. Escoge una cualidad respaldada por "
    "mis notas y describe una situación concreta donde la demostré. Si falta "
    "un ejemplo, pídemelo.",
    "Responde en el idioma de la pregunta. Abre con la idea principal, "
    "desarrolla hasta tres puntos y termina con una conclusión breve. Usa "
    "lenguaje natural para decirlo en voz alta."};
inline int clasificar(QString pregunta) {
  const auto t = pregunta.toLower()
                     .normalized(QString::NormalizationForm_D)
                     .remove(QRegularExpression(QStringLiteral("\\p{M}+")));
  static const QList<QRegularExpression> patrones = {
      QRegularExpression(
          R"(\b(algoritmos?|algorithm|ejercicios?|programa|implementa[r]?|implement|depura[r]?|debug|sql|leetcode|pseudocodigo|complejidad|complexity|optimiza[r]?|codigo|code|funcion|function|estructuras? de datos|data structures?|write a query|time complexity)\b)"),
      QRegularExpression(
          R"(\b(cualidad(es)?|fortalezas?|debilidades|strengths?|weakness(es)?|habilidades blandas)\b)"),
      QRegularExpression(
          R"(\b(presentacion(es)?|presentation|diapositivas?|pitch|exposicion)\b)"),
      QRegularExpression(
          R"(\b(experiencia|experience|proyectos?|projects?|perfil|cv|curriculum|resume|linkedin|github|trayectoria|hablame de ti|tell me about yourself)\b)")};
  const int indices[] = {1, 3, 4, 2};
  for (int i = 0; i < patrones.size(); ++i)
    if (patrones[i].match(t).hasMatch())
      return indices[i];
  return 0;
}
} // namespace plantillas
