// Formato: el Markdown de Gemini no puede inyectar HTML, imágenes ni enlaces activos,
// y el código sale en bloques aparte con su lenguaje y el texto original para copiar.
#include "Formato.h"
#include <QGuiApplication>
#include <cassert>
#include <iostream>

int main(int argc, char **argv) {
  qputenv("QT_QPA_PLATFORM", "offscreen");
  QGuiApplication app(argc, argv);
  Formato f;
  const QString md =
      "**Respuesta:** usa dos pilas.\n\n"
      "1. Mete en `entrada`.\n2. Saca de `salida`.\n\n"
      "<script>alert(1)</script> <img src=\"http://ejemplo.invalid/x.png\">\n\n"
      "![rastreo](http://ejemplo.invalid/pixel.png) [enlace](http://ejemplo.invalid)\n\n"
      "```python\n"
      "def push(x):  # comentario\n"
      "    entrada.append(\"<b>\")\n"
      "```\n"
      "Fin.";
  const auto b = f.bloques(md, false);
  assert(b.size() == 3);
  const auto texto = b[0].toMap()["html"].toString();
  assert(texto.contains("<ol") && texto.contains("JetBrains Mono"));
  assert(!texto.contains("<script") && !texto.contains("<img") && !texto.contains("<a "));
  assert(!texto.contains("ejemplo.invalid/pixel") && !texto.contains("href"));
  const auto codigo = b[1].toMap();
  assert(codigo["tipo"] == "codigo" && codigo["lenguaje"] == "python");
  assert(codigo["crudo"].toString() == "def push(x):  # comentario\n    entrada.append(\"<b>\")");
  const auto resaltado = codigo["html"].toString();
  assert(resaltado.contains("&lt;b&gt;") && !resaltado.contains("<b>"));
  assert(resaltado.contains("<br>") && resaltado.contains("&nbsp;&nbsp;&nbsp;&nbsp;entrada"));
  assert(b[2].toMap()["html"].toString().contains("Fin."));
  // Una valla sin cerrar se trata como código hasta el final.
  const auto abierto = f.bloques("Hola\n```js\nlet x = 1;", true);
  assert(abierto.size() == 2 && abierto[1].toMap()["crudo"] == "let x = 1;");
  std::cout << "Pruebas de Formato correctas\n";
}
