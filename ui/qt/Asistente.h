#pragma once
#include <QCoreApplication>
#include "Contexto.h"
#include <QProcess>
#include <QRegularExpression>
#include <QLocale>
#include <QSet>
#include <QSettings>
#include <QTimer>
#include <QJsonDocument>
#include <QJsonArray>
#include <QJsonObject>

class Asistente : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool ocupado READ ocupado NOTIFY cambio)
    Q_PROPERTY(bool confirmado READ confirmado NOTIFY cambio)
    Q_PROPERTY(int enCola READ enCola NOTIFY cambio)
    Q_PROPERTY(bool hayLote READ hayLote NOTIFY cambio)
public:
    // Subir si cambia lo que se envía o las condiciones descritas en AvisoGemini.qml.
    static constexpr int AVISO = 4;
private:
    Contexto *ctx;
    QProcess *actual = nullptr;
    bool permiso = false;
    // Resumen del contexto de la consulta en curso; solo se publica con su respuesta.
    QString resumen;
    QString clip, idClip;
    quint64 secuencia = 0;
    bool enviandoAudio = false;
    // Modo Rápido (ADR-0005): capturas PNG solo en memoria. «cola» espera a «Resolver»;
    // «lote» es lo último enviado, para «Re-analizar», y caduca a los 120 s.
    QList<QByteArray> cola, lote;
    quint64 idLote = 0;
    bool vigiaPedido = false;

    static QByteArray ejecutar(const QString &programa, const QStringList &args, int ms) {
        QProcess p;
        p.setStandardErrorFile(QProcess::nullDevice());
        p.start(programa, args);
        if (!p.waitForStarted(1000)) return {};
        p.closeWriteChannel();
        if (!p.waitForFinished(ms)) { p.kill(); p.waitForFinished(500); return {}; }
        return p.exitStatus() == QProcess::NormalExit && p.exitCode() == 0 ? p.readAllStandardOutput() : QByteArray();
    }
    static QString geometria(const QJsonObject &v) {
        const auto at = v["at"].toArray(), size = v["size"].toArray();
        const int x = at.at(0).toInt(), y = at.at(1).toInt(), w = size.at(0).toInt(), h = size.at(1).toInt();
        if (at.size() < 2 || size.size() < 2 || w < 40 || h < 40) return {};
        return QString("%1,%2 %3x%4").arg(x).arg(y).arg(w).arg(h);
    }
    // Ventana enfocada según Hyprland. Ghost nunca pide el foco, pero si lo tuviera
    // se usa la anterior en el historial de foco, nunca la propia ventana de Ghost.
    static QString zonaActiva() {
        const auto activa = QJsonDocument::fromJson(ejecutar("/usr/bin/hyprctl", {"-j", "activewindow"}, 1500)).object();
        if (!activa.isEmpty() && !activa["class"].toString().startsWith("ghost")) return geometria(activa);
        QJsonObject mejor;
        for (const auto &c : QJsonDocument::fromJson(ejecutar("/usr/bin/hyprctl", {"-j", "clients"}, 1500)).array()) {
            const auto o = c.toObject();
            if (!o["mapped"].toBool() || o["hidden"].toBool() || o["class"].toString().startsWith("ghost")) continue;
            if (mejor.isEmpty() || o["focusHistoryID"].toInt(1 << 30) < mejor["focusHistoryID"].toInt(1 << 30)) mejor = o;
        }
        return mejor.isEmpty() ? QString() : geometria(mejor);
    }
    // Captura nativa (sin reescalar) por tubería: nunca toca el disco.
    static QByteArray capturar(const QString &monitor) {
        const auto zona = zonaActiva();
        static const QRegularExpression nombre("^[A-Za-z0-9_.-]{1,100}$");
        if (zona.isEmpty() && !nombre.match(monitor).hasMatch()) return {};
        const auto png = ejecutar("/usr/bin/grim", zona.isEmpty() ? QStringList{"-o", monitor, "-"} : QStringList{"-g", zona, "-"}, 5000);
        return png.startsWith("\x89PNG\r\n\x1a\n") && png.size() <= 13000000 ? png : QByteArray();
    }
    void olvidarLote() { lote.clear(); idLote = 0; }
public:
    int enCola() const { return cola.size(); }
    bool hayLote() const { return !lote.isEmpty(); }
    // Devuelve un aviso o una cadena vacía si la captura quedó en la cola.
    Q_INVOKABLE QString anexar(QString monitor) {
        if (!permiso) return "Privacidad en pausa: no se captura la pantalla.";
        if (cola.size() >= 4) return "La cola ya tiene 4 capturas. Resuelve o límpiala.";
        const auto png = capturar(monitor);
        if (png.isEmpty()) return "No se pudo capturar la ventana.";
        cola.append(png);
        emit cambio();
        return {};
    }
    Q_INVOKABLE void limpiarRapido() {
        cola.clear();
        olvidarLote();
        emit cambio();
    }
    // Auto-pantalla: la vista decide cuándo debe vigilar ghostd (nunca con capturas en cola).
    Q_INVOKABLE void vigiar(bool activo) {
        activo = activo && permiso;
        if (activo == vigiaPedido) return;
        vigiaPedido = activo;
        emit vigia(activo);
    }
    bool vigiando() const { return vigiaPedido; }
    // reusar: «Re-analizar» reenvía el último lote al modelo más capaz.
    Q_INVOKABLE QString resolver(QString monitor, bool reusar = false) {
        if (!permiso) return "Privacidad en pausa: no se captura la pantalla.";
        if (!confirmado()) return "Acepta antes el aviso de Gemini.";
        if (actual) return "Ya hay una consulta en curso.";
        QList<QByteArray> envio;
        if (reusar) {
            if (lote.isEmpty()) return "No hay un lote reciente que re-analizar.";
            envio = lote;
        } else {
            if (cola.size() >= 4) envio = cola;
            else {
                const auto png = capturar(monitor);
                if (png.isEmpty()) return "No se pudo capturar la ventana.";
                envio = cola;
                envio.append(png);
            }
        }
        QJsonArray imagenes;
        for (const auto &png : envio) imagenes.append(QString::fromLatin1(png.toBase64()));
        cola.clear();
        lote = envio;
        const auto id = ++idLote;
        QTimer::singleShot(120000, this, [this, id]{ if (id == idLote) { olvidarLote(); emit cambio(); } });
        resumen = QString("Rápido · %1 %2 · sin fuentes.").arg(envio.size()).arg(envio.size() == 1 ? "captura" : "capturas");
        qInfo("ghost-ui: rapido capturas=%d fuerte=%d", int(envio.size()), int(reusar));
        lanzar(QJsonObject{{"modo", "rapido"}, {"imagenes", imagenes}, {"fuerte", reusar}});
        return {};
    }
    Q_INVOKABLE void descartarClip() {
        clip.clear();
        idClip.clear();
    }
    void desactivarAudio() {
        descartarClip();
        if (enviandoAudio) cancelar();
    }
    QString guardarClip(const QString &dato) {
        descartarClip();
        if (!permiso || !confirmado() || dato.isEmpty() || dato.size()>640060) return {};
        clip=dato;
        idClip=QString::number(++secuencia);
        const auto id=idClip;
        QTimer::singleShot(65000,this,[this,id]{ if (id==idClip) descartarClip(); });
        return id;
    }
    explicit Asistente(Contexto *c):ctx(c) {
        connect(c,&Contexto::reinicio,this,&Asistente::descartarClip);
        connect(c,&Contexto::reinicio,this,&Asistente::cancelar);
        connect(c,&Contexto::reinicio,this,&Asistente::limpiarRapido);
    }
    bool ocupado() const {return actual != nullptr;}
    // IA4 del ADR-0008: nada sale hacia Google sin aceptar antes el aviso vigente,
    // salvo las consultas de Auto, que se autorizan al pulsar su botón.
    static bool confirmado() {return QSettings().value("gemini/aviso",0).toInt() == AVISO;}
    Q_INVOKABLE void confirmar(bool si) {
        QSettings s;
        if (si) s.setValue("gemini/aviso",AVISO);
        else {s.remove("gemini/aviso"); descartarClip(); cancelar(); cola.clear(); olvidarLote();}
        s.sync();
        emit cambio();
    }
    void privacidad(bool p) {permiso=p; if (!p) {descartarClip(); cancelar(); cola.clear(); olvidarLote(); vigiar(false); emit cambio();}}
    Q_INVOKABLE void cancelar() {
        auto *p=actual;
        actual=nullptr;
        enviandoAudio=false;
        if (!p) return;
        p->disconnect(this);
        if (p->state()==QProcess::NotRunning) p->deleteLater();
        else {
            connect(p,&QProcess::finished,p,&QObject::deleteLater);
            connect(p,&QProcess::started,p,&QProcess::kill);
            connect(p,&QProcess::errorOccurred,p,[p](auto e){if(e==QProcess::FailedToStart)p->deleteLater();});
            p->kill();
        }
        emit cambio();
    }
    // modo «tecnico» pide la respuesta por fases; accion (fix, fases, solucion) trabaja
    // sobre la respuesta técnica anterior, que llega en «anterior».
    Q_INVOKABLE bool consultar(QString pregunta, bool tecnica, bool fuentes, bool imagen, QString monitor, bool automatica = false, QString idAudio = {},
                               QString modo = {}, QString accion = {}, QString anterior = {}, QVariantList historial = {}) {
        if (!permiso || (!automatica && !confirmado()) || actual || pregunta.trimmed().isEmpty() || pregunta.size()>8000) return false;
        auto solicitud = ctx->preparar(pregunta,tecnica ? 1 : -1);
        if (solicitud.isEmpty()) return false;
        int docs=0, letras=0;
        if (fuentes) {
            // Auto consulta a menudo: menos texto por consulta, la misma regla de selección.
            const auto refs=ctx->documentos(pregunta, automatica ? Contexto::PRESUPUESTO_AUTO : Contexto::PRESUPUESTO);
            QSet<QString> nombres;
            for (const auto &r : refs) {
                const auto m=r.toMap();
                nombres.insert(m["fuente"].toString());
                letras+=m["texto"].toString().size();
            }
            docs=nombres.size();
            solicitud["referencias"]=refs;
        } else solicitud.remove("referencias");
        const auto miles=[](int n){return QLocale(QLocale::Spanish).toString(n);};
        resumen = !fuentes ? QString("Sin fuentes: «Incluir fuentes» está apagado (%1 activas).").arg(ctx->activas())
               : docs ? QString("Contexto enviado: %1 %2 · %3 caracteres.").arg(docs).arg(docs==1?"fuente":"fuentes").arg(miles(letras))
                      : ctx->ocupado() ? QString("Sin fuentes: los PDF todavía se están leyendo.")
                      : QString("Sin fuentes: no hay ninguna activa en este perfil. Actívalas en Contexto.");
        qInfo("ghost-ui: gemini fuentes=%d caracteres=%d", docs, letras);
        QJsonObject datos{{"solicitud",QJsonObject::fromVariantMap(solicitud)},{"imagen",imagen},{"monitor",monitor}};
        if (modo == "tecnico") {
            datos["modo"]="tecnico";
            if (QStringList{"fix","fases","solucion"}.contains(accion)) {
                datos["accion"]=accion;
                datos["anterior"]=anterior.left(12000);
            }
        }
        // Últimos turnos de la sesión, para que Gemini entienda las repreguntas.
        if (!historial.isEmpty()) datos["historial"]=QJsonArray::fromVariantList(historial.mid(qMax(0, historial.size()-5)));
        if (automatica && !imagen) {
            datos["automatica"]=true;
            if (!idAudio.isEmpty() && idAudio==idClip && confirmado()) {
                datos["audioAuto"]=clip;
                enviandoAudio=true;
                descartarClip();
            }
        }
        lanzar(datos);
        return true;
    }
private:
    void lanzar(const QJsonObject &datos) {
        auto *p=actual=new QProcess(this);
        auto env=QProcessEnvironment::systemEnvironment();
        env.remove("LD_LIBRARY_PATH");
        p->setProcessEnvironment(env);
        p->setStandardErrorFile(QProcess::nullDevice());
        // gemini.py escribe una línea {"parcial": texto} por trozo y, al final, la respuesta.
        auto leer=[this,p]{
            while (p->canReadLine()) {
                const auto o=QJsonDocument::fromJson(p->readLine()).object();
                if (o.contains("parcial")) { if (p==actual && permiso) emit parcial(o["parcial"].toString()); }
                else if (!o.isEmpty()) p->setProperty("final", o);
            }
        };
        connect(p,&QProcess::readyReadStandardOutput,this,leer);
        connect(p,&QProcess::finished,this,[this,p,leer]{
            if(p!=actual) return;
            leer();
            const auto resto=QJsonDocument::fromJson(p->readAllStandardOutput()).object();
            if (!resto.isEmpty() && !resto.contains("parcial")) p->setProperty("final", resto);
            const auto o=p->property("final").toJsonObject();
            QString texto=o["texto"].toString();
            const bool ok=!texto.isEmpty();
            if(!ok) texto=o["error"].toString("Falló la conexión con Gemini.");
            auto envio = ok ? resumen : QString("Gemini no respondió; no se confirma ningún envío de contexto.");
            if (ok && o["via"]=="fuerte") envio += " Re-analizado con un modelo más capaz.";
            else if (ok && o["via"]=="respaldo") envio += " Re-analizado con Flash-Lite y más razonamiento: los modelos más capaces no respondieron.";
            else if (ok && (o["via"]=="audio" || o["via"]=="texto"))
                envio += o["via"]=="audio" ? " Auto · audio del sistema." : " Auto · solo texto.";
            cancelar();
            if(permiso) emit respuesta(texto, envio, ok);
        });
        connect(p,&QProcess::errorOccurred,this,[this,p](auto e){
            if(p==actual && e==QProcess::FailedToStart) {
                cancelar(); emit respuesta("No se pudo abrir el adaptador de Gemini.", "No se envió nada.", false);
            }
        });
        QTimer::singleShot(60000,p,[this,p]{
            if(p==actual) {cancelar();emit respuesta("Gemini tardó demasiado. Vuelve a intentarlo.", "Sin respuesta; no se confirma ningún envío de contexto.", false);}
        });
        p->start("/usr/bin/python3",{"-I","-B",QCoreApplication::applicationDirPath()+"/../../ui/qt/gemini.py"});
        p->write(QJsonDocument(datos).toJson(QJsonDocument::Compact));
        p->closeWriteChannel();
        emit cambio();
    }
signals:
    void vigia(bool activo);
    void cambio();
    void respuesta(QString texto, QString envio, bool ok);
    void parcial(QString texto);
};
