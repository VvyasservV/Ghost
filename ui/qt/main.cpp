// Canal IPC de ghost-ui. La visibilidad siempre la decide ghostd.
#include <QFile>
#include <atomic>
#include <csignal>
#include <QJsonArray>
#include <QProcess>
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
        if (orden == "ocultar" || orden == "reactivar" ||
            orden == "pausar_privacidad" || orden == "reanudar_privacidad")
            enviar({{"orden",orden}});
    }
};

// QML no construye QMargins; el panel los pide aquí para moverse.
class Util : public QObject {
    Q_OBJECT
public:
    Q_INVOKABLE QVariant margenes(int l, int t, int r, int b) const { return QVariant::fromValue(QMargins(l, t, r, b)); }

    // Modo ventana. Wayland no da al cliente su posición ni la del cursor: se piden al
    // socket de órdenes de Hyprland (sin lanzar procesos, para poder hacerlo cada fotograma).
    QByteArray hypr(const QString &orden) const {
        const QString sig = qEnvironmentVariable("HYPRLAND_INSTANCE_SIGNATURE");
        if (sig.isEmpty())
            return {};
        QLocalSocket s;
        s.connectToServer(qEnvironmentVariable("XDG_RUNTIME_DIR") + "/hypr/" + sig + "/.socket.sock");
        if (!s.waitForConnected(150))
            return {};
        s.write(orden.toUtf8());
        s.flush();
        QByteArray r;
        while (s.waitForReadyRead(150))
            r += s.readAll();
        return r;
    }
    Q_INVOKABLE QVariantList posicionVentana() const {
        for (const auto &c : QJsonDocument::fromJson(hypr("j/clients")).array()) {
            const auto o = c.toObject();
            if (o["class"].toString() == "ghost-ui" && o["pid"].toInteger() == QCoreApplication::applicationPid()) {
                const auto at = o["at"].toArray();
                return {at[0].toInt(), at[1].toInt()};
            }
        }
        return {};
    }
    Q_INVOKABLE QVariantList cursor() const {
        const auto o = QJsonDocument::fromJson(hypr("j/cursorpos")).object();
        if (!o.contains("x"))
            return {};
        return {o["x"].toInt(), o["y"].toInt()};
    }
    Q_INVOKABLE void moverVentana(int x, int y) const {
        hypr(QString("dispatch hl.dsp.window.move({ x = %1, y = %2, window = \"pid:%3\" })")
                 .arg(x).arg(y).arg(QCoreApplication::applicationPid()));
    }
    // Mientras Ghost se ve, Hyprland no cambia el cursor a flechas de redimensionar en los
    // bordes (general:hover_icon_on_border): ese cursor saldría en lo que se comparte. El valor
    // original se guarda en $XDG_RUNTIME_DIR/ghost/ para devolverlo aunque la UI se relance.
    Q_INVOKABLE void iconoBordes(bool permitir) const {
        QFile f(qEnvironmentVariable("XDG_RUNTIME_DIR") + "/ghost/icono-bordes-original");
        bool original = true;
        if (f.open(QIODevice::ReadOnly)) {
            original = f.readAll().trimmed() != "0";
            f.close();
        } else {
            const auto o = QJsonDocument::fromJson(hypr("j/getoption general:hover_icon_on_border")).object();
            if (!o.contains("bool"))
                return;
            original = o["bool"].toBool();
            if (f.open(QIODevice::WriteOnly)) {
                f.write(original ? "1" : "0");
                f.close();
            }
        }
        const bool valor = permitir && original;
        hypr(QString("eval hl.config({ general = { hover_icon_on_border = %1 } })").arg(valor ? "true" : "false"));
        if (permitir)
            f.remove();
    }
};

static std::atomic_bool terminar{false};

int main(int argc, char **argv) {
    if (qEnvironmentVariableIsEmpty("XDG_RUNTIME_DIR"))
        return 1;
    qputenv("QT_QPA_PLATFORM", "wayland");
    // Por defecto, ventana flotante normal: la mueve Hyprland (reglas de la clase ghost-ui).
    // Con $XDG_RUNTIME_DIR/ghost/ui-capa, vuelve a la capa layer-shell.
    const bool modoVentana = !QFile::exists(qEnvironmentVariable("XDG_RUNTIME_DIR") + "/ghost/ui-capa");
    if (!modoVentana)
        qputenv("QT_WAYLAND_SHELL_INTEGRATION", "layer-shell");
    QGuiApplication app(argc, argv);
    QGuiApplication::setDesktopFileName("ghost-ui");
    // Preferencias del panel en $XDG_CONFIG_HOME/ghost/ui.conf (ADR-0005, "Configuración").
    QCoreApplication::setOrganizationName("ghost");
    QCoreApplication::setApplicationName("ui");
    app.setQuitOnLastWindowClosed(false);
    QQmlApplicationEngine engine;
    Util util;
    // Al terminar (también por SIGTERM de ghostd), devuelve el cursor de los bordes.
    std::signal(SIGTERM, [](int) { terminar = true; });
    std::signal(SIGINT, [](int) { terminar = true; });
    QTimer vigia;
    QObject::connect(&vigia, &QTimer::timeout, &app, [] { if (terminar) QCoreApplication::quit(); });
    vigia.start(200);
    QObject::connect(&app, &QCoreApplication::aboutToQuit, &app, [&util, modoVentana] { if (modoVentana) util.iconoBordes(true); });
    engine.setInitialProperties({{"reducirMovimiento", qEnvironmentVariableIntValue("GHOST_REDUCIR_MOVIMIENTO") == 1},
                                 {"margen", QVariant::fromValue(QMargins(0, 12, 12, 0))},
                                 {"util", QVariant::fromValue(&util)},
                                 {"modoVentana", modoVentana}});
    engine.load(QUrl::fromLocalFile(app.applicationDirPath() + (modoVentana ? "/GhostVentana.qml" : "/Ghost.qml")));
    auto *w = qobject_cast<QWindow *>(engine.rootObjects().value(0));
    if (!w)
        return 1;
    Canal canal(w);
    return app.exec();
}
#include "main.moc"
