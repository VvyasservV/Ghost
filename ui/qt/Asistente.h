#pragma once
#include <QCoreApplication>
#include "Contexto.h"
#include <QProcess>
#include <QTimer>
#include <QJsonDocument>
#include <QJsonObject>

class Asistente : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool ocupado READ ocupado NOTIFY cambio)
    Contexto *ctx;
    QProcess *actual = nullptr;
    bool permiso = false;
public:
    explicit Asistente(Contexto *c):ctx(c) {
        connect(c,&Contexto::reinicio,this,&Asistente::cancelar);
    }
    bool ocupado() const {return actual != nullptr;}
    void privacidad(bool p) {permiso=p; if (!p) cancelar();}
    Q_INVOKABLE void cancelar() {
        auto *p=actual;
        actual=nullptr;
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
    Q_INVOKABLE bool consultar(QString pregunta, bool tecnica, bool fuentes, bool imagen, QString monitor) {
        if (!permiso || actual || pregunta.trimmed().isEmpty() || pregunta.size()>8000) return false;
        auto solicitud = ctx->preparar(pregunta,tecnica ? 1 : -1);
        if (solicitud.isEmpty()) return false;
        if (!fuentes) solicitud.remove("referencias");
        QJsonObject datos{{"solicitud",QJsonObject::fromVariantMap(solicitud)},{"imagen",imagen},{"monitor",monitor}};
        auto *p=actual=new QProcess(this);
        auto env=QProcessEnvironment::systemEnvironment();
        env.remove("LD_LIBRARY_PATH");
        p->setProcessEnvironment(env);
        p->setStandardErrorFile(QProcess::nullDevice());
        connect(p,&QProcess::finished,this,[this,p]{
            if(p!=actual) return;
            const auto o=QJsonDocument::fromJson(p->readAllStandardOutput()).object();
            QString texto=o["texto"].toString();
            if(texto.isEmpty()) texto=o["error"].toString("Falló la conexión con Gemini.");
            cancelar();
            if(permiso) emit respuesta(texto);
        });
        connect(p,&QProcess::errorOccurred,this,[this,p](auto e){
            if(p==actual && e==QProcess::FailedToStart) {
                cancelar(); emit respuesta("No se pudo abrir el adaptador de Gemini.");
            }
        });
        QTimer::singleShot(60000,p,[this,p]{
            if(p==actual) {cancelar();emit respuesta("Gemini tardó demasiado. Vuelve a intentarlo.");}
        });
        p->start("/usr/bin/python3",{"-I","-B",QCoreApplication::applicationDirPath()+"/../../ui/qt/gemini.py"});
        p->write(QJsonDocument(datos).toJson(QJsonDocument::Compact));
        p->closeWriteChannel();
        emit cambio();
        return true;
    }
signals:
    void cambio();
    void respuesta(QString texto);
};
