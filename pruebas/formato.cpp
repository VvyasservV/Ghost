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
  // Elección de interfaz: ejercicios de código a Técnico; lo demás, a Q&A.
  assert(f.tipoConsulta("Can you write a function that reverses a linked list?") == "tecnico");
  assert(f.tipoConsulta("Escribe una consulta SQL que devuelva los 5 clientes con más pedidos") == "tecnico");
  assert(f.tipoConsulta("I'm getting this error: TypeError in line 4") == "tecnico");
  assert(f.tipoConsulta("def suma(a, b): return a+b ¿qué falla?") == "tecnico");
  assert(f.tipoConsulta("Why did you choose that particular major?") == "qa");
  assert(f.tipoConsulta("¿Qué te gusta de Python?") == "qa");
  assert(f.tipoConsulta("Tell me about a project you're proud of") == "qa");
  // Enunciados como los de LeetCode, sin «escribe una función»; también pegados en varias líneas.
  for (const char *e : {"Given an array of integers nums and an integer target, return indices of the two numbers such that they add up to target.",
                        "Find the longest substring without repeating characters.", "Given the root of a binary tree, return its depth",
                        "Given a string s,\nreturn the longest\npalindromic substring in s.", "You have n stairs.\nConstraints:\n1 <= n <= 45",
                        "Dado un arreglo de enteros, encuentra los dos números que suman el objetivo.",
                        "Encuentra la subcadena más larga sin caracteres repetidos", "Dada la raíz de un árbol binario, devuelve su altura",
                        "What is the time complexity of quicksort?", "¿Qué complejidad tiene este algoritmo?", "Me sale un error al compilar",
                        "Programa una función que ordene la lista", "¿Por qué da error de sintaxis?"})
    assert(f.tipoConsulta(QString::fromUtf8(e)) == "tecnico" || !(std::cerr << "debía ser Técnico: " << e << "\n"));
  // Preguntas sobre la persona o el trabajo que hablan de errores, código o complejidad.
  for (const char *e : {"¿Cuál fue el error más grande que has cometido en un proyecto?", "Tell me about a time you had to fix errors made by your team",
                        "¿Cómo manejas la complejidad de trabajar con varios equipos?", "Have you ever written a function that caused a bug in production?",
                        "¿Qué haces cuando un programa social pierde la lista de inscritos?", "¿Has construido alguna API en tu trabajo anterior?",
                        "What did you learn from the program and the classes you took?", "Given your experience, how would you handle a list of priorities?",
                        "Cuéntame de una vez que tuviste que corregir el código de alguien más", "¿Cómo reaccionas ante el error de un compañero?",
                        "Can you find time to return my call?"})
    assert(f.tipoConsulta(QString::fromUtf8(e)) == "qa" || !(std::cerr << "debía ser Q&A: " << e << "\n"));
  // El código llega con operadores que se teclean, aunque Gemini escriba ≠ o ≤.
  {
    const auto b = f.bloques(QString::fromUtf8("```python\nif x ≠ 0 and y ≤ 3:\n    pass\n```"), false);
    assert(b.size() == 1 && b[0].toMap()["crudo"].toString() == "if x != 0 and y <= 3:\n    pass");
  }
  // Fases del modo Técnico, con sus etiquetas, diff y prueba.
  const QString tec =
      "Plan rápido.\n\n"
      "### Fase 1 · Estructura (~2 min)\n"
      "[PAUSA ~20s] Di en voz alta el caso base.\n"
      "[ESCRIBE] La firma y el bucle.\n"
      "```python\ndef reverse(head):\n    prev = None\n    return prev\n```\n"
      "[TEST] reverse(None) → None\n\n"
      "### Fase 2: Invertir punteros (~3 min)\n"
      "[BORRA / CAMBIA] Sustituye el return.\n"
      "```diff\n@@ -1 +1 @@\n-    return prev\n+    while head:\n+        head.next, prev, head = prev, head, head.next\n+    return prev\n```\n"
      "[TEST] 1→2→3 da 3→2→1\n";
  const auto r = f.fases(tec, false);
  const auto lista = r["fases"].toList();
  assert(lista.size() == 2 && r["lenguaje"] == "python");
  const auto f1 = lista[0].toMap();
  assert(f1["numero"] == 1 && f1["titulo"] == "Estructura" && f1["tiempo"] == "~2 min" && f1["pausa"] == 20);
  assert(f1["test"] == "reverse(None) → None");
  const auto b1 = f1["bloques"].toList();
  assert(b1.size() == 3 && b1[0].toMap()["etiqueta"] == "PAUSA" && b1[2].toMap()["tipo"] == "codigo");
  // La etiqueta va aparte, para el chip de color, y no dentro del texto.
  assert(b1[1].toMap()["etiqueta"] == "ESCRIBE" && !b1[1].toMap()["html"].toString().contains("ESCRIBE"));
  const auto f2 = lista[1].toMap();
  assert(f2["titulo"] == "Invertir punteros" && f2["pausa"] == 0);
  const auto d = f2["bloques"].toList().last().toMap();
  // El texto ya dice «BORRA / CAMBIA»: la cabecera del diff no lo repite.
  assert(d["tipo"] == "diff" && d["lenguaje"] == "python" && d["etiqueta"] == "");
  const auto lineas = d["lineas"].toList();
  assert(lineas.size() == 4 && lineas[0].toMap()["signo"] == "-" && lineas[1].toMap()["signo"] == "+");
  assert(d["crudo"].toString().startsWith("    while head:") && !d["crudo"].toString().contains("-    return"));
  // Lo que copia «Copiar» tiene que ser el código tal cual.
  const auto copia = [&](const QString &bloque) {
    const auto l = f.fases("### Fase 1 · A\n[BORRA / CAMBIA] Cambia esto.\n" + bloque, false)["fases"].toList();
    return l[0].toMap()["bloques"].toList().last().toMap();
  };
  auto dif = copia("```diff\n--- a/x.c\n+++ b/x.c\n@@ -1,3 +1,4 @@\n while (i < n) {\n-  i = i + 1;\n+++i;\n+--j;\n }\n```");
  assert(dif["tipo"] == "diff" && dif["crudo"] == "while (i < n) {\n++i;\n--j;\n}");
  dif = copia("```diff\n--- filtra los activos\n+SELECT 1\n```");
  assert(dif["lineas"].toList().size() == 2 && dif["crudo"] == "SELECT 1");
  // Contexto sin el espacio inicial del diff: la sangría no se toca.
  dif = copia("```diff\ndef f(x):\n    y = x\n-    return x\n+    return y\n```");
  assert(dif["crudo"] == "def f(x):\n    y = x\n    return y");
  // Un bloque normal bajo [BORRA / CAMBIA] no es un diff.
  const QString py = "def f(x):\n    if x:\n        return -x\n    return x";
  dif = copia("```python\n" + py + "\n```");
  assert(dif["tipo"] == "codigo" && dif["lenguaje"] == "python" && dif["crudo"] == py);
  // Sin marcar, pero con forma de diff, sí lo es.
  dif = copia("```\n-a = 1\n+a = 2\n```");
  assert(dif["tipo"] == "diff" && dif["crudo"] == "a = 2");
  // Sin fases, la lista va vacía y la vista se queda en Q&A.
  assert(f.fases("Solo texto, sin fases.", false)["fases"].toList().isEmpty());
  std::cout << "Pruebas de Formato correctas\n";
}
