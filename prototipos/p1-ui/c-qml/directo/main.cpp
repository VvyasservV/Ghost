// P1-C: la interfaz reutiliza PanelGhost.qml. El Core es la autoridad de visibilidad.
#include <QGuiApplication>
#include <QJsonDocument>
#include <QJsonObject>
#include <QLocalSocket>
#include <QQmlApplicationEngine>
#include <QTimer>
#include <QWindow>

class Canal : public QObject {
    Q_OBJECT
    QLocalSocket socket;
    QTimer reintento;
    QWindow *ventana;
    qint64 ultimo = -1;

    void conectar() {
        if (socket.state() == QLocalSocket::UnconnectedState)
            socket.connectToServer(qEnvironmentVariable("XDG_RUNTIME_DIR") + "/ghost/ghostd.sock");
    }

    void enviar(QJsonObject datos) {
        if (socket.state() != QLocalSocket::ConnectedState)
            return;
        datos["version"] = 1;
        socket.write(QJsonDocument(datos).toJson(QJsonDocument::Compact) + '\n');
    }

    void leer() {
        while (socket.canReadLine()) {
            const auto m = QJsonDocument::fromJson(socket.readLine()).object();
            if (m["version"].toInt() != 1)
                continue;
            if (m["tipo"] == "estado") {
                ventana->setProperty("estado", m.toVariantMap());
                continue;
            }
            const auto id = m["id"].toInteger(-1);
            const auto modo = m["visibilidad"].toString();
            if (m["tipo"] != "orden" || id <= ultimo || (modo != "visible" && modo != "oculta"))
                continue;
            ventana->setVisible(modo == "visible");
            const QString real = ventana->isVisible() ? "visible" : "oculta";
            if (real == modo)
                ultimo = id;
            enviar({{"orden", real == modo ? "orden_completada" : "orden_fallida"},
                    {"id",id}, {"visibilidad_real",real}, {"ultimo_id_aplicado",ultimo}});
        }
    }

public:
    explicit Canal(QWindow *w) : ventana(w) {
        reintento.setInterval(350);
        reintento.setSingleShot(true);
        connect(&reintento, &QTimer::timeout, this, &Canal::conectar);
        connect(&socket, &QLocalSocket::connected, this, [this]{
            reintento.stop();
            enviar({{"orden","suscribir"}, {"rol","ui"}});
        });
        connect(&socket, &QLocalSocket::readyRead, this, &Canal::leer);
        connect(&socket, &QLocalSocket::disconnected, this, [this]{
            ventana->hide();
            ventana->setProperty("estado", QVariant::fromValue(nullptr));
            ultimo = -1;
            reintento.start();
        });
        connect(&socket, &QLocalSocket::errorOccurred, this, [this]{ reintento.start(); });
        connect(w, SIGNAL(solicitud(QString)), this, SLOT(solicitar(QString)));
        conectar();
    }
public slots:
    void solicitar(QString orden) {
        if (orden == "ocultar" || orden == "reactivar")
            enviar({{"orden",orden}});
    }
};

int main(int argc, char **argv) {
    if (qEnvironmentVariableIsEmpty("XDG_RUNTIME_DIR"))
        return 1;
    qputenv("QT_QPA_PLATFORM", "wayland");
    qputenv("QT_WAYLAND_SHELL_INTEGRATION", "layer-shell");
    QGuiApplication app(argc, argv);
    app.setQuitOnLastWindowClosed(false);
    QQmlApplicationEngine engine;
    engine.load(QUrl::fromLocalFile(app.applicationDirPath() + "/Ghost.qml"));
    auto *w = qobject_cast<QWindow *>(engine.rootObjects().value(0));
    if (!w)
        return 1;
    Canal canal(w);
    return app.exec();
}
#include "main.moc"
