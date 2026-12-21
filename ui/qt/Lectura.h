#pragma once
#include <QProcess>
#include <QRegularExpression>
#include <QTimer>

// Una acción explícita por lectura. Imagen y texto viajan solo por tuberías.
class Lectura : public QObject {
    Q_OBJECT
    Q_PROPERTY(QString aviso MEMBER mensaje NOTIFY cambio)
    Q_PROPERTY(bool ocupada READ ocupada NOTIFY cambio)
    QProcess *actual = nullptr;
    QString mensaje;
    bool completa = false;
    bool habilitada = false;
    void finalizar(QString aviso) {
        if (auto *p = actual) {
            actual = nullptr;
            p->disconnect(this);
            if (p->state() == QProcess::NotRunning) p->deleteLater();
            else {
                connect(p,&QProcess::finished,p,&QObject::deleteLater);
                connect(p,&QProcess::errorOccurred,p,[p](auto e){
                    if (e == QProcess::FailedToStart) p->deleteLater();
                });
                connect(p,&QProcess::started,p,&QProcess::kill);
                p->kill();
            }
        }
        mensaje = aviso;
        emit cambio();
    }
    enum Paso { Seleccion, Imagen, Texto };
    void ejecutar(Paso paso, QString programa, QStringList args, QByteArray entrada = {}) {
        auto *p = actual = new QProcess(this);
        auto env = QProcessEnvironment::systemEnvironment();
        for (auto k : {"LD_LIBRARY_PATH","QML_IMPORT_PATH","QT_PLUGIN_PATH","TESSDATA_PREFIX"})
            env.remove(k);
        env.insert("OMP_THREAD_LIMIT","2");
        p->setProcessEnvironment(env);
        p->setStandardErrorFile(QProcess::nullDevice());
        mensaje = paso == Seleccion ? "Selecciona el ejercicio con el ratón. Esc cancela."
                : paso == Imagen ? "Capturando el área…" : "Leyendo el texto…";
        connect(p,&QProcess::errorOccurred,this,[this,p](auto){
            if (actual == p) finalizar("No se pudo ejecutar " + p->program().section('/',-1) + ".");
        });
        connect(p,&QProcess::readyReadStandardOutput,this,[this,p,paso]{
            if (actual == p && p->bytesAvailable() > (paso == Imagen ? 48000000 : 100000))
                finalizar("Selecciona un área más pequeña.");
        });
        connect(p,&QProcess::finished,this,[this,p,paso](int codigo, QProcess::ExitStatus estado){
            if (actual != p) return;
            auto datos = p->readAllStandardOutput();
            actual = nullptr;
            p->deleteLater();
            if (codigo || estado != QProcess::NormalExit)
                return finalizar(paso == Seleccion ? "Selección cancelada." :
                    paso == Imagen ? "No se pudo capturar el área." : "Error al reconocer texto. Revisa los idiomas spa y eng.");
            if (paso == Seleccion) {
                const auto area = QString::fromLatin1(datos).trimmed();
                auto m = QRegularExpression(R"(^-?\d{1,7},-?\d{1,7} (\d{1,5})x(\d{1,5})$)").match(area);
                auto w = m.captured(1).toLongLong(), h = m.captured(2).toLongLong();
                if (w < 12 || h < 12 || w*h > 10000000)
                    return finalizar("Selecciona solo el rectángulo del ejercicio.");
                ejecutar(Imagen,"/usr/bin/grim",{"-g",area,"-"});
            } else if (paso == Imagen) {
                if (datos.isEmpty()) return finalizar("La captura está vacía.");
                ejecutar(Texto,"/usr/bin/tesseract",{"stdin","stdout","-l","spa+eng","--psm",completa ? "3" : "6","-c","preserve_interword_spaces=1"},datos);
            } else {
                QString texto = QString::fromUtf8(datos);
                while (texto.endsWith('\n')) texto.chop(1);
                if (texto.trimmed().isEmpty()) return finalizar("No encontré texto. Amplía el ejercicio y vuelve a intentar.");
                if (texto.size()>(completa ? 32000 : 8000)) return finalizar("Demasiado texto. Selecciona un bloque más pequeño.");
                finalizar({});
                if (habilitada) emit leida(texto, completa);
            }
        });
        QTimer::singleShot(paso == Seleccion ? 60000 : 15000,p,[this,p]{
            if (actual == p) finalizar("Se agotó el tiempo. Inténtalo de nuevo.");
        });
        p->start(programa,args);
        if (!entrada.isEmpty()) p->write(entrada);
        p->closeWriteChannel();
        emit cambio();
    }
public:
    bool ocupada() const { return actual != nullptr; }
    void privacidad(bool activa) { habilitada = activa; if (!activa) cancelar(); }
    Q_INVOKABLE void cancelar() { finalizar({}); }
    Q_INVOKABLE void iniciar() {
        if (!habilitada || actual) return;
        completa = false;
        ejecutar(Seleccion,"/usr/bin/slurp",{"-f","%x,%y %wx%h"});
    }
    Q_INVOKABLE void pantalla(QString monitor) {
        if (!habilitada || actual) return;
        if (monitor.trimmed().isEmpty()) return finalizar("No pude identificar el monitor de Ghost.");
        completa = true;
        ejecutar(Imagen,"/usr/bin/grim",{"-o",monitor,"-"});
    }
signals:
    void cambio();
    void leida(QString texto, bool pantalla);
};
