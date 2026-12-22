#pragma once
// Convierte las respuestas de Gemini (Markdown) en bloques que QML pinta sin motor web.
// El texto del proveedor no es fiable: sin HTML, sin imágenes y sin recursos externos.
#include <QClipboard>
#include <QFile>
#include <QGuiApplication>
#include <QHash>
#include <QProcess>
#include <QRegularExpression>
#include <QSet>
#include <QTextBlock>
#include <QTextCursor>
#include <QTextDocument>
#include <QVariantMap>
#include <algorithm>

// Documento que nunca carga recursos: ni imágenes locales ni remotas.
class DocumentoCerrado : public QTextDocument {
protected:
  QVariant loadResource(int, const QUrl &) override { return {}; }
};

class Formato : public QObject {
  Q_OBJECT

  static QString escapar(const QString &s) { return s.toHtmlEscaped(); }

  // Quita las imágenes que hubiera dejado el analizador (p. ej. por referencia).
  static void sinImagenes(QTextDocument &doc) {
    QList<QPair<int, int>> tramos;
    for (auto b = doc.begin(); b != doc.end(); b = b.next())
      for (auto it = b.begin(); !it.atEnd(); ++it) {
        const auto f = it.fragment();
        if (f.isValid() && f.charFormat().isImageFormat())
          tramos.append({f.position(), f.length()});
      }
    std::reverse(tramos.begin(), tramos.end());
    for (const auto &[inicio, largo] : tramos) {
      QTextCursor c(&doc);
      c.setPosition(inicio);
      c.setPosition(inicio + largo, QTextCursor::KeepAnchor);
      c.removeSelectedText();
    }
  }

  static QString textoHtml(QString md, bool claro) {
    // Las imágenes no llegan ni al analizador: se queda su texto alternativo.
    md.replace(QRegularExpression("!\\[([^\\]]*)\\]\\([^)]*\\)"), "\\1");
    DocumentoCerrado doc;
    doc.setMarkdown(md, QTextDocument::MarkdownFeatures(QTextDocument::MarkdownDialectGitHub | QTextDocument::MarkdownNoHTML));
    sinImagenes(doc);
    auto html = doc.toHtml();
    // La tipografía y el color los pone QML; el código en línea usa la monoespaciada.
    html.replace(QRegularExpression("<body style=\"[^\"]*\">"), "<body>");
    html.replace(QRegularExpression("<img[^>]*>"), "");
    html.replace(QRegularExpression("font-family:'[^']*monospace[^']*';"),
                 QString("font-family:'JetBrains Mono'; background-color:%1;")
                     .arg(claro ? "rgba(0,0,0,0.07)" : "rgba(255,255,255,0.10)"));
    html.replace("font-size:xx-large;", "font-size:large;");
    html.replace("font-size:x-large;", "font-size:large;");
    // Los enlaces no se abren desde Ghost: se pintan como texto.
    html.replace(QRegularExpression("<a [^>]*>"), "<span>");
    html.replace("</a>", "</span>");
    return html;
  }

  struct Paleta {
    QString clave, cadena, comentario, numero;
  };
  static Paleta paleta(bool claro) {
    return claro ? Paleta{"#8a2f5c", "#0f6b3f", "#66665f", "#9a4a0b"}
                 : Paleta{"#f2a6c4", "#9fdcab", "#a3a39c", "#f2b880"};
  }

  static const QSet<QString> &claves(const QString &l) {
    static const QHash<QString, QSet<QString>> tabla = [] {
      QHash<QString, QSet<QString>> t;
      const QSet<QString> c = {"auto","break","case","catch","class","const","continue","default","delete",
        "do","else","enum","explicit","false","for","if","include","inline","namespace","new","nullptr",
        "private","protected","public","return","static","struct","switch","template","this","throw",
        "true","try","typedef","typename","using","virtual","void","while","int","char","bool","double",
        "float","long","short","unsigned","signed","final","override","import","package","extends",
        "implements","interface","boolean","null","var","let","function","async","await","export","from",
        "of","in","instanceof","typeof","yield","fn","mut","impl","pub","use","mod","match","loop","self",
        "Self","trait","where","func","go","defer","chan","map","range","type","select","String"};
      for (auto l : {"c", "cpp", "c++", "h", "hpp", "java", "js", "javascript", "ts", "typescript",
                     "jsx", "tsx", "rust", "rs", "go", "golang", "kotlin", "kt", "swift", "cs", "csharp", "qml"})
        t[l] = c;
      t["python"] = t["py"] = {"and","as","assert","async","await","break","class","continue","def",
        "del","elif","else","except","False","finally","for","from","global","if","import","in","is",
        "lambda","None","nonlocal","not","or","pass","raise","return","True","try","while","with","yield","self"};
      t["sql"] = {"select","from","where","join","inner","left","right","outer","on","group","by",
        "order","having","insert","into","values","update","set","delete","create","table","primary",
        "key","foreign","references","not","null","and","or","as","distinct","limit","union","all",
        "index","view","drop","alter","case","when","then","else","end","in","is","like","count","sum",
        "avg","min","max","with","over","partition"};
      t["bash"] = t["sh"] = t["shell"] = t["zsh"] = {"if","then","else","elif","fi","for","while","do",
        "done","case","esac","function","in","return","local","export","echo","exit","sudo","cd"};
      return t;
    }();
    static const QSet<QString> vacio;
    auto it = tabla.find(l.toLower());
    return it == tabla.end() ? vacio : *it;
  }

public:
  // Resaltado léxico simple: comentarios, cadenas, números y palabras clave.
  static QString resaltar(const QString &codigo, const QString &lenguaje, bool claro) {
    const auto p = paleta(claro);
    const auto l = lenguaje.toLower();
    const auto &kw = claves(l);
    const bool almohadilla = QSet<QString>{"python", "py", "bash", "sh", "shell", "zsh", "yaml", "yml",
                                           "toml", "ruby", "rb", "r", "conf"}.contains(l);
    const bool guiones = l == "sql" || l == "lua" || l == "haskell";
    const bool barras = !almohadilla && !guiones;
    QString out;
    auto pintar = [&](const QString &t, const QString &color) {
      out += QString("<span style=\"color:%1\">%2</span>").arg(color, escapar(t));
    };
    const int n = codigo.size();
    int i = 0;
    while (i < n) {
      const QChar c = codigo[i];
      if ((almohadilla && c == '#') || (guiones && codigo.mid(i, 2) == "--") ||
          (barras && codigo.mid(i, 2) == "//")) {
        int fin = codigo.indexOf('\n', i);
        if (fin < 0) fin = n;
        pintar(codigo.mid(i, fin - i), p.comentario);
        i = fin;
        continue;
      }
      if (!almohadilla && codigo.mid(i, 2) == "/*") {
        int fin = codigo.indexOf("*/", i + 2);
        fin = fin < 0 ? n : fin + 2;
        pintar(codigo.mid(i, fin - i), p.comentario);
        i = fin;
        continue;
      }
      if (c == '"' || c == '\'' || c == '`') {
        int j = i + 1;
        while (j < n && codigo[j] != c && codigo[j] != '\n') {
          if (codigo[j] == '\\') ++j;
          ++j;
        }
        j = qMin(n, j + 1);
        pintar(codigo.mid(i, j - i), p.cadena);
        i = j;
        continue;
      }
      if (c.isDigit()) {
        int j = i;
        while (j < n && (codigo[j].isLetterOrNumber() || codigo[j] == '.' || codigo[j] == '_')) ++j;
        pintar(codigo.mid(i, j - i), p.numero);
        i = j;
        continue;
      }
      if (c.isLetter() || c == '_') {
        int j = i;
        while (j < n && (codigo[j].isLetterOrNumber() || codigo[j] == '_')) ++j;
        const auto palabra = codigo.mid(i, j - i);
        if (kw.contains(l == "sql" ? palabra.toLower() : palabra))
          pintar(palabra, p.clave);
        else
          out += escapar(palabra);
        i = j;
        continue;
      }
      out += escapar(QString(c));
      ++i;
    }
    // Text.RichText no conserva los saltos ni la sangría sin esto.
    out.replace(" ", "&nbsp;");
    out.replace("<span&nbsp;style", "<span style");
    out.replace("\n", "<br>");
    return out;
  }

  // [{tipo:"texto", html}, {tipo:"codigo", lenguaje, html, crudo}]
  Q_INVOKABLE QVariantList bloques(const QString &markdown, bool claro) const {
    QVariantList salida;
    QStringList texto, codigo;
    QString lenguaje;
    bool enCodigo = false;
    auto cerrarTexto = [&] {
      const auto t = texto.join('\n').trimmed();
      if (!t.isEmpty())
        salida.append(QVariantMap{{"tipo", "texto"}, {"html", textoHtml(t, claro)}, {"lenguaje", ""}, {"crudo", ""}});
      texto.clear();
    };
    auto cerrarCodigo = [&] {
      auto crudo = codigo.join('\n');
      while (crudo.endsWith('\n')) crudo.chop(1);
      salida.append(QVariantMap{{"tipo", "codigo"},
                                {"lenguaje", lenguaje},
                                {"crudo", crudo},
                                {"html", resaltar(crudo, lenguaje, claro)}});
      codigo.clear();
    };
    static const QRegularExpression valla("^\\s*(```|~~~)\\s*([A-Za-z0-9_+#.-]*)\\s*$");
    for (const auto &linea : markdown.split('\n')) {
      const auto m = valla.match(linea);
      if (m.hasMatch()) {
        if (enCodigo) {
          cerrarCodigo();
          enCodigo = false;
        } else {
          cerrarTexto();
          lenguaje = m.captured(2);
          enCodigo = true;
        }
        continue;
      }
      (enCodigo ? codigo : texto).append(linea);
    }
    if (enCodigo)
      cerrarCodigo();
    cerrarTexto();
    return salida;
  }

  // En Wayland el portapapeles exige foco de teclado; wl-copy no.
  Q_INVOKABLE bool copiar(const QString &texto) const {
    if (texto.isEmpty() || texto.size() > 500000)
      return false;
    if (QFile::exists("/usr/bin/wl-copy")) {
      QProcess p;
      p.setStandardOutputFile(QProcess::nullDevice());
      p.setStandardErrorFile(QProcess::nullDevice());
      p.start("/usr/bin/wl-copy", {"--type", "text/plain;charset=utf-8"});
      if (p.waitForStarted(1000)) {
        p.write(texto.toUtf8());
        p.closeWriteChannel();
        // wl-copy se queda sirviendo el portapapeles en segundo plano; este proceso termina.
        if (p.waitForFinished(2000) && p.exitStatus() == QProcess::NormalExit && p.exitCode() == 0)
          return true;
      }
    }
    QGuiApplication::clipboard()->setText(texto);
    return true;
  }
};
