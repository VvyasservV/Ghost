#pragma once
#include "Plantillas.h"
#include <QDir>
#include <QFileInfo>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QProcess>
#include <QRegularExpression>
#include <QSaveFile>
#include <QSet>
#include <QStandardPaths>
#include <QTimer>
#include <QUrl>
#include <QUuid>
#include <algorithm>

// Solo las notas y las referencias a documentos persisten. El conjunto activo
// pertenece a la sesión y no se vuelve a seleccionar tras una pausa.
class Contexto : public QObject {
  Q_OBJECT
  Q_PROPERTY(QVariantList fuentes READ fuentes NOTIFY cambio)
  Q_PROPERTY(QStringList tipos READ tipos CONSTANT)
  Q_PROPERTY(int perfil READ perfil NOTIFY cambio)
  Q_PROPERTY(int activas READ activas NOTIFY cambio)
  Q_PROPERTY(QString aviso READ aviso NOTIFY cambio)
  Q_PROPERTY(bool ocupado READ ocupado NOTIFY cambio)

  bool permitido = false, valido = true;
  int actual = 0;
  QJsonArray datos;
  QHash<QString, QString> textos;
  QProcess *lector = nullptr;
  // PDF que faltan por leer al activar todas las fuentes.
  QList<QJsonObject> cola;
  QString mensaje;
  const QString ruta =
      QStandardPaths::writableLocation(QStandardPaths::GenericDataLocation) +
      "/ghost/contexto.json";

  void informar(const QString &s) {
    mensaje = s;
    emit cambio();
  }
  int indice(const QString &id) const {
    for (int i = 0; i < datos.size(); ++i) {
      auto f = datos.at(i).toObject();
      if (f["perfil"].toInt(-1) == actual && f["id"].toString() == id)
        return i;
    }
    return -1;
  }
  // Carpeta solo para el usuario (ADR-0005, D10a). También cierra la que se creó antes con 0755.
  static bool carpetaPrivada(const QString &carpeta) {
    return QDir().mkpath(carpeta) &&
           QFile::setPermissions(carpeta, QFile::ReadOwner | QFile::WriteOwner | QFile::ExeOwner);
  }
  bool guardar(QJsonArray nuevos) {
    if (!permitido || !valido)
      return false;
    QSaveFile archivo(ruta);
    const auto bytes = QJsonDocument(nuevos).toJson(QJsonDocument::Compact);
    if (bytes.size() > 4 * 1024 * 1024 ||
        !carpetaPrivada(QFileInfo(ruta).absolutePath()) ||
        !archivo.open(QIODevice::WriteOnly) ||
        !archivo.setPermissions(QFile::ReadOwner | QFile::WriteOwner) ||
        archivo.write(bytes) != bytes.size() || !archivo.commit()) {
      informar("No se pudo guardar el cambio en este equipo.");
      return false;
    }
    datos = nuevos;
    return true;
  }
  static QString nuevoId() {
    return QUuid::createUuid().toString(QUuid::WithoutBraces);
  }
  void limpiar() {
    if (lector) {
      auto *anterior = lector;
      lector = nullptr;
      anterior->disconnect(this);
      anterior->kill();
      anterior->deleteLater();
    }
    cola.clear();
    textos.clear();
    mensaje.clear();
    emit reinicio();
  }
  void siguiente() {
    while (!cola.isEmpty() && !lector && permitido)
      leerPdf(cola.takeFirst(), false);
  }
  void leerPdf(QJsonObject f, bool nuevo) {
    const auto nombre = f["valor"].toString();
    QFileInfo info(nombre);
    if (!info.isFile() || !info.isReadable() ||
        info.size() > 20 * 1024 * 1024 || info.suffix().toLower() != "pdf") {
      informar(QString("No pude abrir «%1». Selecciona un PDF local legible de hasta 20 MB.")
                   .arg(f["titulo"].toString()));
      return;
    }
    auto *p = new QProcess(this);
    lector = p;
    informar("Leyendo PDF en este equipo…");
    p->setStandardErrorFile(QProcess::nullDevice());
    auto fin = [this, p, f, nuevo](bool ok) {
      if (lector != p)
        return;
      lector = nullptr;
      p->deleteLater();
      if (!permitido)
        return;
      if (!ok) {
        informar("No pude leer el PDF. Comprueba que no esté protegido y que "
                 "pdftotext esté disponible.");
        siguiente();
        return;
      }
      auto contenido = QString::fromUtf8(p->readAllStandardOutput());
      if (contenido.trimmed().isEmpty()) {
        informar(
            "El PDF no contiene texto seleccionable. Prueba con una nota.");
        siguiente();
        return;
      }
      if (nuevo) {
        auto copia = datos;
        copia.append(f);
        if (!guardar(copia))
          return;
      }
      textos.insert(f["id"].toString(), contenido);
      emit ampliacion();
      informar(cola.isEmpty() ? "PDF activo. Se guardó solo la ruta."
                              : "Leyendo PDF en este equipo…");
      siguiente();
    };
    connect(p, &QProcess::finished, this,
            [fin](int codigo, QProcess::ExitStatus estado) {
              fin(codigo == 0 && estado == QProcess::NormalExit);
            });
    connect(p, &QProcess::errorOccurred, this, [fin](auto) { fin(false); });
    connect(p, &QProcess::readyReadStandardOutput, this, [p] {
      if (p->bytesAvailable() > 2 * 1024 * 1024)
        p->kill();
    });
    QTimer::singleShot(12000, p, [p] {
      if (p->state() != QProcess::NotRunning)
        p->kill();
    });
    p->setStandardInputFile(nombre);
    p->start("/usr/bin/pdftotext", {"-enc", "UTF-8", "-", "-"});
  }

public:
  void privacidad(bool activa) {
    if (permitido == activa)
      return;
    permitido = activa;
    limpiar();
    datos = QJsonArray();
    if (activa) {
      valido = true;
      QFile file(ruta);
      if (file.exists()) {
        carpetaPrivada(QFileInfo(ruta).absolutePath());
        valido =
            file.size() <= 4 * 1024 * 1024 && file.open(QIODevice::ReadOnly);
        auto doc =
            valido ? QJsonDocument::fromJson(file.readAll()) : QJsonDocument();
        valido = doc.isArray();
        for (auto x : doc.array()) {
          auto f = x.toObject();
          if (f["id"].toString().isEmpty() || !f["valor"].isString() ||
              !f["tipo"].isString() || !f["titulo"].isString() ||
              f["perfil"].toInt(-1) < 0 || f["perfil"].toInt() > 2)
            valido = false;
        }
        if (valido)
          datos = doc.array();
      }
    }
    emit cambio();
  }
  int perfil() const { return actual; }
  int activas() const { return textos.size(); }
  bool ocupado() const { return lector != nullptr; }
  QString aviso() const {
    return valido ? mensaje
                  : QString("Archivo de contexto dañado o inaccesible. No se "
                            "sobrescribirá.");
  }
  QVariantList fuentes() const {
    QVariantList out;
    for (auto x : datos) {
      auto f = x.toObject();
      if (f["perfil"].toInt() != actual || f["tipo"] == "Instrucción")
        continue;
      f["activa"] = textos.contains(f["id"].toString());
      if (f["tipo"] == "PDF")
        f.remove("valor");
      out.append(f.toVariantMap());
    }
    return out;
  }
  QStringList tipos() const { return plantillas::tipos; }
  int buscarRegla(int tipo) const {
    for (int i = 0; i < datos.size(); ++i) {
      auto f = datos.at(i).toObject();
      if (f["perfil"].toInt() == actual && f["tipo"] == "Instrucción" &&
          f["categoria"].toInt(-1) == tipo)
        return i;
    }
    return -1;
  }
  Q_INVOKABLE QString regla(int tipo) const {
    if (!permitido || tipo < 0 || tipo >= tipos().size())
      return {};
    auto i = buscarRegla(tipo);
    return i < 0 ? plantillas::bases.at(tipo)
                 : datos.at(i).toObject()["valor"].toString();
  }
  Q_INVOKABLE bool guardarRegla(int tipo, QString texto, bool restaurar) {
    if (!permitido || lector || !valido || tipo < 0 || tipo >= tipos().size())
      return false;
    texto = texto.trimmed();
    if (!restaurar && (texto.isEmpty() || texto.size() > 16000))
      return false;
    auto copia = datos;
    auto i = buscarRegla(tipo);
    if (i >= 0)
      copia.removeAt(i);
    if (!restaurar && texto != plantillas::bases.at(tipo)) {
      copia.append(QJsonObject{{"id", nuevoId()},
                               {"tipo", "Instrucción"},
                               {"titulo", tipos()[tipo]},
                               {"valor", texto},
                               {"perfil", actual},
                               {"categoria", tipo}});
    }
    if (!guardar(copia))
      return false;
    informar(restaurar ? "Plantilla original restaurada."
                       : "Instrucciones guardadas en este perfil.");
    return true;
  }
  Q_INVOKABLE QVariantMap preparar(QString pregunta, int tipo) const {
    if (!permitido || pregunta.trimmed().isEmpty() || tipo < -1 ||
        tipo >= tipos().size())
      return {};
    if (tipo == -1)
      tipo = plantillas::clasificar(pregunta);
    return {{"categoria", tipos().at(tipo)},
            {"instrucciones", regla(tipo)},
            {"pregunta", pregunta},
            {"referencias", fragmentos(pregunta)}};
  }
  Q_INVOKABLE void elegir(int perfil) {
    if (!permitido || perfil < 0 || perfil > 2 || perfil == actual)
      return;
    limpiar();
    actual = perfil;
    informar("Perfil seleccionado. Activa las fuentes que quieras usar.");
  }
  Q_INVOKABLE bool nota(QString id, QString tipo, QString titulo,
                        QString valor) {
    if (!permitido || lector || !valido)
      return false;
    valor = valor.trimmed();
    titulo = titulo.simplified();
    if (valor.isEmpty() || tipo == "Instrucción" || valor.size() > 16000 ||
        titulo.size() > 90 || tipo == "PDF") {
      informar("Escribe una nota de hasta 16 000 caracteres.");
      return false;
    }
    if (titulo.isEmpty())
      titulo = tipo;
    int i = indice(id);
    if (!id.isEmpty() && (i < 0 || datos.at(i).toObject()["tipo"] == "PDF"))
      return false;
    if (id.isEmpty())
      id = nuevoId();
    QJsonObject f{{"id", id},
                  {"tipo", tipo},
                  {"titulo", titulo},
                  {"valor", valor},
                  {"perfil", actual}};
    auto copia = datos;
    if (i < 0)
      copia.append(f);
    else
      copia.replace(i, f);
    if (!guardar(copia))
      return false;
    textos.insert(id, valor);
    if (i >= 0)
      emit reinicio();
    else
      emit ampliacion();
    informar("Nota activa para esta sesión.");
    return true;
  }
  Q_INVOKABLE void pdf(QUrl url) {
    if (!permitido || lector || !valido || !url.isLocalFile() ||
        !url.host().isEmpty())
      return;
    auto path = QFileInfo(url.toLocalFile()).absoluteFilePath();
    for (auto x : datos) {
      auto f = x.toObject();
      if (f["tipo"] == "PDF" && f["perfil"].toInt() == actual &&
          f["valor"] == path) {
        leerPdf(f, false);
        return;
      }
    }
    leerPdf({{"id", nuevoId()},
             {"perfil", actual},
             {"tipo", "PDF"},
             {"titulo", QFileInfo(path).fileName()},
             {"valor", path}},
            true);
  }
  Q_INVOKABLE void alternar(QString id) {
    auto i = indice(id);
    if (!permitido || lector || i < 0)
      return;
    if (textos.remove(id)) {
      emit reinicio();
      informar("Fuente desactivada.");
      return;
    }
    auto f = datos.at(i).toObject();
    if (f["tipo"] == "PDF")
      leerPdf(f, false);
    else {
      textos.insert(id, f["valor"].toString());
      emit ampliacion();
      informar("");
    }
  }
  // Activa o desactiva de un clic todas las fuentes del perfil. Sigue siendo
  // estado de sesión (ADR-0005): pausar o cerrar las vuelve a desactivar.
  Q_INVOKABLE void todas(bool activar) {
    if (!permitido || lector || !valido)
      return;
    if (!activar) {
      if (textos.isEmpty())
        return;
      cola.clear();
      textos.clear();
      emit reinicio();
      informar("Fuentes desactivadas.");
      return;
    }
    bool nuevas = false;
    for (auto x : datos) {
      auto f = x.toObject();
      auto id = f["id"].toString();
      if (f["perfil"].toInt() != actual || f["tipo"] == "Instrucción" ||
          textos.contains(id))
        continue;
      if (f["tipo"] == "PDF")
        cola.append(f);
      else {
        textos.insert(id, f["valor"].toString());
        nuevas = true;
      }
    }
    if (nuevas)
      emit ampliacion();
    if (cola.isEmpty())
      informar(nuevas ? "Fuentes activas para esta sesión." : "");
    siguiente();
  }
  Q_INVOKABLE void quitar(QString id) {
    int i = indice(id);
    if (!permitido || lector || i < 0)
      return;
    auto copia = datos;
    copia.removeAt(i);
    if (!guardar(copia))
      return;
    textos.remove(id);
    emit reinicio();
    informar("Fuente eliminada de Ghost.");
  }
  // Para Gemini: el texto completo de las fuentes activas si cabe en el
  // presupuesto; si no, los trozos con más coincidencias hasta llenarlo.
  static constexpr int PRESUPUESTO = 60000, PRESUPUESTO_AUTO = 16000;
  QVariantList documentos(const QString &pregunta,
                          int presupuesto = PRESUPUESTO) const {
    QVariantList salida;
    if (!permitido || textos.isEmpty())
      return salida;
    QList<QJsonObject> activas;
    int total = 0;
    for (auto x : datos) {
      auto f = x.toObject();
      if (f["perfil"].toInt() == actual && textos.contains(f["id"].toString())) {
        activas.append(f);
        total += textos[f["id"].toString()].size();
      }
    }
    if (activas.isEmpty())
      return salida;
    if (total <= presupuesto) {
      for (auto &f : activas)
        salida.append(QVariantMap{{"fuente", f["titulo"].toString()},
                                  {"pagina", 0},
                                  {"texto", textos[f["id"].toString()]}});
      return salida;
    }
    int usado = 0;
    for (auto &v : fragmentos(pregunta, 1000)) {
      auto t = v.toMap()["texto"].toString();
      if (usado + t.size() > presupuesto)
        break;
      usado += t.size();
      salida.append(v);
    }
    // Sin coincidencias: el principio de cada fuente, a partes iguales.
    if (salida.isEmpty())
      for (auto &f : activas)
        salida.append(QVariantMap{
            {"fuente", f["titulo"].toString()},
            {"pagina", 0},
            {"texto", textos[f["id"].toString()].left(presupuesto / activas.size())}});
    return salida;
  }
  // Devuelve extractos identificados, nunca instrucciones del sistema.
  Q_INVOKABLE QVariantList fragmentos(QString pregunta, int limite = 3) const {
    QVariantList salida;
    if (!permitido || textos.isEmpty())
      return salida;
    auto normal = [](QString s) {
      return s.toLower()
          .normalized(QString::NormalizationForm_D)
          .remove(QRegularExpression(QStringLiteral("\\p{M}+")));
    };
    auto claves = normal(pregunta).split(QRegularExpression("[^a-z0-9+#]+"),
                                         Qt::SkipEmptyParts);
    claves.removeDuplicates();
    claves = claves.mid(0, 24);
    const QStringList comunes = {
        "que",   "mis",  "los",   "las", "una",  "con",   "para",
        "por",   "del",  "sobre", "soy", "como", "tengo", "cual",
        "puedo", "dime", "son",   "the", "and",  "what",  "have"};
    struct Candidato {
      int peso;
      QString id;
      QVariantMap fuente;
    };
    QList<Candidato> opciones;
    for (auto x : datos) {
      auto f = x.toObject();
      auto id = f["id"].toString();
      if (f["perfil"].toInt() != actual || !textos.contains(id))
        continue;
      auto titulo = f["titulo"].toString();
      auto cabecera = normal(f["tipo"].toString() + " " + titulo);
      int pagina = 0;
      for (auto bloque : textos[id].split('\f')) {
        ++pagina;
        bloque = bloque.simplified();
        for (int j = 0; j < bloque.size(); j += 440) {
          auto texto = bloque.mid(j, 520);
          auto partes = normal(texto);
          int peso = 0;
          for (auto clave : claves) {
            if ((clave.size() < 3 && clave != "cv" && clave != "ia") ||
                comunes.contains(clave))
              continue;
            if (clave.size() > 4 && clave.endsWith('s'))
              clave.chop(1);
            if (clave == "cv" && f["tipo"] == "PDF")
              peso += 1;
            if (cabecera.contains(clave))
              peso += 2;
            if (partes.contains(clave))
              peso += 3;
          }
          if (peso)
            opciones.append({peso,
                             id,
                             {{"fuente", titulo},
                              {"pagina", f["tipo"] == "PDF" ? pagina : 0},
                              {"texto", texto}}});
        }
      }
    }
    std::stable_sort(opciones.begin(), opciones.end(),
                     [](auto &a, auto &b) { return a.peso > b.peso; });
    QSet<QString> usados;
    for (auto &c : opciones) {
      // Con el límite por defecto, un extracto por fuente (vista local).
      if (limite <= 3 && usados.contains(c.id))
        continue;
      usados.insert(c.id);
      salida.append(c.fuente);
      if (salida.size() == limite)
        break;
    }
    return salida;
  }
signals:
  void cambio();
  void reinicio();
  // Hay una fuente activa más: los permisos de envío de fuentes caducan.
  void ampliacion();
};
