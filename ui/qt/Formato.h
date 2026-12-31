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
                 : Paleta{"#ff8fbf", "#8ef0a8", "#b4b4ad", "#ffbe6b"};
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

  // Un bloque sin marcar como diff solo se trata como tal si todas sus líneas tienen esa forma.
  static bool pareceDiff(const QStringList &lineas) {
    bool cambios = false;
    for (const auto &l : lineas) {
      if (l.isEmpty() || l[0] == ' ' || l.startsWith("@@")) continue;
      if (l[0] != '+' && l[0] != '-') return false;
      cambios = true;
    }
    return cambios;
  }

  // Separa un diff en {signo, texto}. Las cabeceras «--- a» y «+++ b» solo cuentan juntas y antes del
  // primer cambio: «+++i;» es la línea «++i;» añadida y «--- nota» puede ser un comentario de SQL borrado.
  static QList<QPair<QChar, QString>> partirDiff(const QStringList &lineas) {
    // Si alguna línea de contexto llega sin su espacio inicial, ninguna lo trae: es sangría.
    const bool conMargen = std::none_of(lineas.begin(), lineas.end(), [](const QString &l) {
      return !l.isEmpty() && !QString("+- @\\").contains(l[0]);
    });
    QList<QPair<QChar, QString>> salida;
    bool cambios = false;
    for (int i = 0; i < lineas.size(); ++i) {
      const auto &l = lineas[i];
      if (l.startsWith("@@") || l.startsWith("\\ No newline")) continue;
      if (!cambios && l.startsWith("--- ") && i + 1 < lineas.size() && lineas[i + 1].startsWith("+++ ")) {
        ++i;
        continue;
      }
      const QChar c = l.isEmpty() ? QChar(' ') : l[0];
      if (c == '+' || c == '-') {
        cambios = true;
        salida.append({c, l.mid(1)});
      } else
        salida.append({' ', c == ' ' && conMargen ? l.mid(1) : l});
    }
    return salida;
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
  // Los intérpretes y jueces en línea (LeetCode, CodeSignal) solo aceptan operadores ASCII:
  // si Gemini escribe símbolos tipográficos dentro del código, se cambian por los que se teclean.
  static QString codigoAscii(QString c) {
    static const QList<QPair<QString, QString>> cambios{
        {QString(u"≠"), "!="}, {QString(u"≤"), "<="}, {QString(u"≥"), ">="}, {QString(u"→"), "->"}, {QString(u"⇒"), "=>"},
        {QString(u"−"), "-"}, {QString(u"×"), "*"}, {QString(u"“"), "\""}, {QString(u"”"), "\""}, {QString(u"‘"), "'"}, {QString(u"’"), "'"},
        {QString(u"\u00a0"), " "}};
    for (const auto &[de, a] : cambios) c.replace(de, a);
    return c;
  }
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
      auto crudo = codigoAscii(codigo.join('\n'));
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

  // Una orden al inicio de una frase con algo propio de una hoja de cálculo cerca: «agrega una columna…».
  // vivo.py aplica la misma idea (_HOJA) para que Auto la oiga.
  static const QRegularExpression &ordenHoja() {
    static const QRegularExpression r(
        "(^|[.?!…:] )[¿¡]?"
        "((bueno|ok|okay|y|and|so|entonces|muy bien|perfecto|great|ahora|luego|despu[eé]s|tambi[eé]n|por favor|then|next|now|also|"
        "please|go ahead and|lo que necesito es|(en|in) (excel|google sheets|(la|esta|otra|the|this|another) (hoja|tabla|sheet|table)|"
        "(la |the )?(columna|celda|fila|column|cell|row) \\w+))\\W+)*"
        // Quién la hace: «quiero que», «tienes que», «can you».
        "((quiero|necesito|me gustar[ií]a|quisiera|te (voy a pedir|pido)) que (me |nos |le |les )?|"
        "(tienes que|vas a|necesitas|(me )?(puedes|podr[ií]as)) |(i (want|need)|i['’]d like|i would like) you to |let['’]?s |"
        "(can|could|would) you (please )?|you(['’]ll| will)? (need|have) to )?"
        // Qué se hace.
        "(((agreg|agregu|añad|insert|calcul|sac|saqu|sum|cuent|cont|cruz|cruc|resalt|marc|marqu|colore|orden|filtr|separ|divid|"
        "combin|junt|elimin|borr|quit|reemplaz|reemplac|busc|busqu|tra|traig|arm|gener|us|rellen|complet|aplic|apliqu|fij|bloque|"
        "convert|conviert|redonde|concaten|extra|extraig|agrup|multiplic|multipliqu|rest)(a|e|as|es|ar|er|ir|aras|ieras)|"
        "crea|crees|crear|pon|ponga|pongas|poner|haz|hagas|hacer)(me|le|les|lo|la|los|las|nos)?|"
        "add|create|insert|build|make|calculate|compute|sum|count|pull|look up|highlight|flag|colou?r|mark|sort|filter|split|"
        "separate|merge|combine|remove|delete|replace|fill|drag|apply|use|format|convert|round|extract|group|lock|freeze|"
        "multiply|subtract|divide)\\b"
        // Sobre qué.
        "[^.?!]{0,90}?(?<!\\ben )(?<!\\bin )\\b(excel|google sheets|hojas?|columnas?|filas?|celdas?|f[oó]rmulas?|tablas?|gr[aá]fic[oa]s?|"
        "formato condicional|buscar[vx]|promedios?|porcentajes?|duplicad[oa]s|repetid[oa]s|(sub)?total(es)?|ventas|encabezados?|"
        "lista desplegable|nombre y (el )?apellido|"
        "por (mes|a[ñn]o|trimestre|regi[oó]n|vendedora?|cliente|departamento|producto|categor[ií]a)|"
        "(spread)?sheets?|columns?|rows?|cells?|formulas?|tables?|charts?|conditional formatting|[vx]lookup|average|percentages?|"
        "duplicates?|(sub)?totals?|sales|revenue|headers?|drop-?down|first and last name|"
        "(by|per|for each|each) (month|year|quarter|region|customer|client|department|product|category))\\b",
        QRegularExpression::UseUnicodePropertiesOption);
    return r;
  }
  // Preguntas que piden la fórmula o cómo hacerlo, y los errores de Excel. «¿Qué tal eres con Excel?» no.
  static const QRegularExpression &preguntaHoja() {
    static const QRegularExpression r(
        "\\b(qu[eé]|cu[aá]l|what|which) (f[oó]rmula|formula|(funci[oó]n|function) (de|in) excel)\\b|"
        "\\b(c[oó]mo|how (would|do|can|could|to)|(can|could|would) you|(me )?(puedes|podr[ií]as))\\b[^.?!]{0,90}"
        "\\b(buscar[vx]|[vxh]lookup|(sum|count|average)ifs?|(sumar|contar)\\.si|tablas? din[aá]micas?|pivot tables?|"
        "formato condicional|conditional formatting|celdas?|cells?|columnas?|columns?|"
        "(en|in) (excel|google sheets|una hoja de c[aá]lculo|a spreadsheet))\\b|"
        "#(n/[ad]|¡?ref!|¡?valor!|value!|¡?div/0!|¿?nombre\\?|name\\?|¡?num!|spill!|¡?desbordamiento!)",
        QRegularExpression::UseUnicodePropertiesOption);
    return r;
  }

  // Decide la interfaz de una consulta antes de enviarla: «tecnico» para un ejercicio de
  // programación, depuración o refactorización; «qa» para todo lo demás. Es conservador:
  // ante la duda, Q&A, porque una pregunta abierta en fases se lee mal en voz alta.
  Q_INVOKABLE QString tipoConsulta(const QString &texto) const {
    const auto t = texto.toLower().simplified();
    // Código a la vista, o un enunciado como los de LeetCode: siempre un ejercicio.
    static const QRegularExpression codigo(
        "(\\bdef \\w+\\(|\\bselect .+ from\\b|#include|\\bclass \\w+[:{(]|=>|==|!=|\\w+\\(\\)|;\\s*$|\\{\\s*$)");
    static const QRegularExpression enunciado(
        "\\bgiven (an?|the|two|three|n|some|head|root)\\b.{0,60}\\b(arrays?|strings?|integers?|numbers?|matrix|"
        "(linked |sorted )?lists?|(binary )?trees?|graphs?|grid|nums|words?|intervals?)\\b|"
        "\\bdad[oa]s? (una?|dos|tres|n|el|la|los|las)\\b.{0,60}\\b(arreglos?|arrays?|cadenas?|strings?|enteros?|n[uú]meros?|"
        "matri(z|ces)|listas?|[aá]rbol(es)?|grafos?|palabras?|intervalos?)\\b|"
        "\\b(find|return|count|compute|determine|check|print|encuentra|encontrar|devuelve|devolver|retorna|regresa|"
        "calcula|determina|verifica|imprime)\\b.{0,80}\\b(sub(array|string|sequence)s?|palindrom\\w*|permutations?|anagrams?|"
        "linked list|binary tree|sub(arreglo|cadena|secuencia)s?|pal[ií]ndrom\\w*|permutaciones|anagramas?|"
        "lista enlazada|[aá]rbol binario)\\b|"
        "\\b(constraints|restricciones|example 1|ejemplo 1)\\s*:", QRegularExpression::UseUnicodePropertiesOption);
    // Preguntas sobre la persona: aunque hablen de errores o de código, se responden hablando.
    static const QRegularExpression personal(
        "\\b(tell (me|us) about|(describe|share|example of) (an?|one|your)\\b.{0,30}\\b(time|situation|project|challenge)|"
        "(a|the last) time (you|when|that)|have you|did you ever|your (experience|team|last job|previous job)|"
        "has [a-záéíóúñ]+(ado|ido|cho|to|rto)\\b|cu[eé]nta(me|nos)|h[aá]bla(me|nos)|pl[aá]tica(me|nos)|"
        "tu (experiencia|equipo|trabajo|carrera))", QRegularExpression::UseUnicodePropertiesOption);
    static const QRegularExpression accionObjeto(
        "(\\b(write|implement|debug|fix|refactor|optimi[sz]e|reverse|sort|parse|build|"
        "escribe|escribir|implementa|implementar|programar|depura|depurar|corrige|corregir|"
        "refactoriza|refactorizar|optimiza|optimizar|codifica|invierte|ordena|construye)\\b|"
        // «Program» y «programa» son también nombres: cuentan solo como orden, con su objeto detrás.
        "\\b(code|program|programa) (me |up )?(an?|the|this|una?|el|la|los|las|este|esta)\\b)"
        ".{0,80}\\b(functions?|methods?|class(es)?|quer(y|ies)|algorithms?|script|programs?|loops?|arrays?|"
        "linked list|lists?|strings?|trees?|graphs?|bugs?|errors?|code|endpoint|api|"
        "funci[oó]n|funciones|m[eé]todos?|clases?|consultas?|algoritmos?|bucles?|arreglos?|listas?|"
        "cadenas?|[aá]rbol(es)?|grafos?|errores|c[oó]digo)\\b", QRegularExpression::UseUnicodePropertiesOption);
    static const QRegularExpression senal(
        "\\b(coding (challenge|exercise|interview)|live coding|leetcode|stack ?trace|traceback|"
        "exception|segfault|time complexity|space complexity|big[ -]?o|this error|error message|"
        "(type|value|key|index|attribute|syntax|reference|name|runtime|null ?pointer)(error|exception)|"
        "ejercicio de programaci[oó]n|prueba t[eé]cnica|este error|"
        "error (de|en) (la l[ií]nea|l[ií]nea|compilaci[oó]n|sintaxis|ejecuci[oó]n|tipos?|(el|mi|tu|este) c[oó]digo)|"
        "me (sale|da|marca|aparece|lanza) (un|el|este) error|"
        "complejidad (temporal|espacial|algor[ií]tmica|computacional|en (tiempo|espacio|memoria))|"
        "(qu[eé]|cu[aá]l es la) complejidad (tiene|tendr[ií]a|de (este|ese|tu|la|el) (algoritmo|c[oó]digo|soluci[oó]n|funci[oó]n))|"
        "complejidad (de|del) (algoritmo|c[oó]digo|(quick|merge|heap|bubble)\\s?sort|b[uú]squeda binaria))\\b", QRegularExpression::UseUnicodePropertiesOption);
    const auto hay = [&t](const QRegularExpression &r) { return r.match(t).hasMatch(); };
    if (hay(codigo) || hay(enunciado) || hay(ordenHoja())) return "tecnico";
    return !hay(personal) && (hay(accionObjeto) || hay(senal) || hay(preguntaHoja())) ? "tecnico" : "qa";
  }

  // Una tarea de hoja de cálculo sin hoja a la vista: Gemini tiene que saberlo («split the full name» no dice Excel).
  Q_INVOKABLE bool pideHoja(const QString &texto) const {
    // «Create a table» también es SQL.
    static const QRegularExpression programar(
        "\\b(sql|quer(y|ies)|databases?|bases? de datos|python|pandas|java(script)?|typescript|rust|html|css|scripts?|code|c[oó]digo|"
        "algorithms?|algoritmos?|arrays?|arreglos?|class(es)?|clases?|endpoints?|apis?)\\b", QRegularExpression::UseUnicodePropertiesOption);
    const auto t = texto.toLower().simplified();
    return !programar.match(t).hasMatch() && (ordenHoja().match(t).hasMatch() || preguntaHoja().match(t).hasMatch());
  }

  // Con un ejercicio de Excel en pantalla: pide un cambio en la hoja («ahora solo los de Norte») y no una
  // explicación («¿por qué usaste esa función?»), que se contesta aparte sin tocar los pasos.
  Q_INVOKABLE bool cambiaHoja(const QString &texto) const {
    static const QRegularExpression cambio(
        "(^|[.?!…] )[¿¡]?((bueno|ok|okay|y|and|so|entonces|perfecto|great)\\W+)*("
        "(ahora|now)\\W+(s[oó]lo|solamente|nada m[aá]s|[uú]nicamente|lo mismo|por|para|sin|con|only|just|(do )?the same|by|for|without|with)\\b|"
        "(si|qu[eé] tal si|what if|how about) .{0,40}\\b(s[oó]lo|only|just|en vez|en lugar|instead|quit\\w+|agreg\\w+|cambi\\w+|remove|add|change)\\b|"
        "(s[oó]lo|only|just) (los|las|el|la|para|con|the|those|for)\\b|"
        "(por|by|per) (mes|a[ñn]o|regi[oó]n|cliente|producto|month|year|region|customer|product)\\b|"
        "((ahora|now|por favor|please|(me |lo |la )?(puedes|podr[ií]as)|can you|could you) )?"
        "(hacerl[oa]|hazl[oa]|cambiarl[oa]|c[aá]mbial[oa]|do (it|that)|make it|change (it|that|the))\\b)",
        QRegularExpression::UseUnicodePropertiesOption);
    const auto t = texto.toLower().simplified();
    return cambio.match(t).hasMatch() || ordenHoja().match(t).hasMatch();
  }

  // Respuesta del modo Técnico: «### Fase N · título (~X min)» y sus etiquetas
  // [PAUSA ~Ns], [ESCRIBE], [BORRA / CAMBIA] y [TEST]. Devuelve {fases, lenguaje};
  // si no hay fases, la lista va vacía y la vista vuelve a Q&A.
  // fase: {numero, titulo, tiempo, pausa (s), test, bloques: [texto | codigo | diff]}
  Q_INVOKABLE QVariantMap fases(const QString &markdown, bool claro) const {
    static const QRegularExpression cabecera(
        "^\\s*#{1,4}\\s*(?:fase|phase|paso|step)\\s*(\\d+)\\s*[·:.\\-\\x{2013}\\x{2014}]?\\s*(.*)$",
        QRegularExpression::CaseInsensitiveOption);
    static const QRegularExpression tiempo("\\(\\s*(~?\\s*\\d+\\s*(?:min|s|seg|m)[^)]*)\\)\\s*$",
                                           QRegularExpression::CaseInsensitiveOption);
    static const QRegularExpression etiqueta(
        "^\\s*(?:\\*\\*)?\\[\\s*(pausa|pause|escribe|write|borra\\s*/\\s*cambia|borra|cambia|change|test)([^\\]]*)\\](?:\\*\\*)?\\s*[:\\-]?\\s*(.*)$",
        QRegularExpression::CaseInsensitiveOption);
    static const QRegularExpression segundos("(\\d+)\\s*(min|m|s|seg)?", QRegularExpression::CaseInsensitiveOption);
    static const QRegularExpression valla("^\\s*(```|~~~)\\s*([A-Za-z0-9_+#.-]*)\\s*$");

    QVariantList lista;
    QVariantMap fase;
    QVariantList bloquesFase;
    QStringList texto, codigo, prueba;
    QString lenguajeCodigo, etiquetaActual, principal;
    bool enCodigo = false, enFase = false;

    auto cerrarTexto = [&] {
      const auto t = texto.join('\n').trimmed();
      texto.clear();
      if (t.isEmpty()) return;
      if (etiquetaActual == "TEST") { prueba.append(t); return; }
      // La etiqueta no va en el texto: Respuesta.qml la dibuja como un chip de color.
      bloquesFase.append(QVariantMap{{"tipo", "texto"}, {"html", textoHtml(t, claro)},
                                     {"lenguaje", ""}, {"crudo", ""}, {"etiqueta", etiquetaActual}});
    };
    // La etiqueta va en la cabecera del bloque solo si no la puso ya el texto anterior.
    auto rotuloBloque = [&] {
      if (!bloquesFase.isEmpty()) {
        const auto u = bloquesFase.last().toMap();
        if (u["tipo"] == "texto" && u["etiqueta"] == etiquetaActual) return QString();
      }
      return etiquetaActual;
    };
    auto cerrarCodigo = [&] {
      auto crudo = codigoAscii(codigo.join('\n'));
      codigo.clear();
      while (crudo.endsWith('\n')) crudo.chop(1);
      const bool esDiff = lenguajeCodigo.compare("diff", Qt::CaseInsensitive) == 0 ||
                          ((etiquetaActual.startsWith("BORRA") || etiquetaActual == "CAMBIA") && pareceDiff(crudo.split('\n')));
      if (esDiff) {
        QVariantList lineas;
        QStringList nuevo;
        for (const auto &[signo, resto] : partirDiff(crudo.split('\n'))) {
          if (signo != '-') nuevo.append(resto);
          lineas.append(QVariantMap{{"signo", QString(signo)}, {"html", resaltar(resto, principal, claro)}});
        }
        bloquesFase.append(QVariantMap{{"tipo", "diff"}, {"lenguaje", principal.isEmpty() ? "diff" : principal},
                                       {"lineas", lineas}, {"crudo", nuevo.join('\n')}, {"etiqueta", rotuloBloque()}});
      } else if (etiquetaActual == "TEST") {
        prueba.append(crudo);
      } else {
        if (!lenguajeCodigo.isEmpty()) principal = lenguajeCodigo;
        bloquesFase.append(QVariantMap{{"tipo", "codigo"}, {"lenguaje", lenguajeCodigo}, {"crudo", crudo},
                                       {"html", resaltar(crudo, lenguajeCodigo, claro)}, {"etiqueta", rotuloBloque()}});
      }
    };
    auto cerrarFase = [&] {
      if (!enFase) return;
      cerrarTexto();
      fase["bloques"] = bloquesFase;
      fase["test"] = prueba.join("  ·  ");
      lista.append(fase);
      fase.clear(); bloquesFase.clear(); prueba.clear(); etiquetaActual.clear();
    };

    for (const auto &linea : markdown.split('\n')) {
      const auto v = valla.match(linea);
      if (v.hasMatch()) {
        if (enCodigo) { cerrarCodigo(); enCodigo = false; }
        else { cerrarTexto(); lenguajeCodigo = v.captured(2); enCodigo = true; }
        continue;
      }
      if (enCodigo) { codigo.append(linea); continue; }
      const auto c = cabecera.match(linea);
      if (c.hasMatch()) {
        cerrarFase();
        enFase = true;
        auto titulo = c.captured(2).trimmed().remove("**");
        QString duracion;
        const auto t = tiempo.match(titulo);
        if (t.hasMatch()) { duracion = t.captured(1).simplified(); titulo = titulo.left(t.capturedStart()).trimmed(); }
        fase = QVariantMap{{"numero", c.captured(1).toInt()}, {"titulo", titulo}, {"tiempo", duracion}, {"pausa", 0}};
        continue;
      }
      if (!enFase) continue;
      const auto e = etiqueta.match(linea);
      if (e.hasMatch()) {
        cerrarTexto();
        const auto nombre = e.captured(1).toLower().simplified();
        etiquetaActual = nombre.startsWith("pau") ? "PAUSA" : nombre.startsWith("escr") || nombre == "write" ? "ESCRIBE"
                       : nombre == "test" ? "TEST" : nombre.contains('/') ? "BORRA / CAMBIA"
                       : nombre == "borra" ? "BORRA" : "CAMBIA";
        if (etiquetaActual == "PAUSA") {
          const auto s = segundos.match(e.captured(2));
          if (s.hasMatch()) {
            const auto u = s.captured(2).toLower();
            fase["pausa"] = s.captured(1).toInt() * (u == "min" || u == "m" ? 60 : 1);
          }
        }
        if (!e.captured(3).trimmed().isEmpty()) texto.append(e.captured(3));
        continue;
      }
      texto.append(linea);
    }
    if (enCodigo) cerrarCodigo();
    cerrarFase();
    return QVariantMap{{"fases", lista}, {"lenguaje", principal}};
  }

  // En Wayland el portapapeles exige foco de teclado; wl-copy no.
  // Texto del portapapeles para el atajo «portapapeles». Solo texto plano y con límite:
  // lo pide el usuario con una tecla, nunca se lee por sí solo.
  Q_INVOKABLE QString pegar() const {
    if (!QFile::exists("/usr/bin/wl-paste"))
      return {};
    QProcess p;
    p.setStandardErrorFile(QProcess::nullDevice());
    p.start("/usr/bin/wl-paste", {"--no-newline", "--type", "text/plain"});
    if (!p.waitForFinished(1500) || p.exitStatus() != QProcess::NormalExit || p.exitCode() != 0) {
      p.kill();
      return {};
    }
    return QString::fromUtf8(p.readAllStandardOutput().left(32000)).trimmed();
  }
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
