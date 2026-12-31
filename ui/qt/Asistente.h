#pragma once
#include <QCoreApplication>
#include "Contexto.h"
#include <QElapsedTimer>
#include <QProcess>
#include <QRegularExpression>
#include <QLocale>
#include <QHash>
#include <QSet>
#include <QSettings>
#include <QTimer>
#include <QJsonDocument>
#include <QJsonArray>
#include <QJsonObject>

// Último lote de Rápido, para «Re-analizar». Cada lote recibe un número que nunca se repite
// (ni al limpiar), así el temporizador de uno viejo no borra uno nuevo.
struct LoteRapido {
    QList<QByteArray> capturas;
    quint64 id = 0;
    quint64 guardar(const QList<QByteArray> &c) { capturas = c; return ++id; }
    bool caducar(quint64 viejo) {
        if (viejo != id || capturas.isEmpty()) return false;
        capturas.clear();
        return true;
    }
    void olvidar() { capturas.clear(); }
};

class Asistente : public QObject {
    Q_OBJECT
    Q_PROPERTY(bool ocupado READ ocupado NOTIFY cambio)
    Q_PROPERTY(bool confirmado READ confirmado NOTIFY cambio)
    Q_PROPERTY(int enCola READ enCola NOTIFY cambio)
    Q_PROPERTY(bool hayLote READ hayLote NOTIFY cambio)
public:
    // Subir si cambia lo que se envía o las condiciones descritas en AvisoGemini.qml.
    static constexpr int AVISO = 5;
private:
    Contexto *ctx;
    QProcess *actual = nullptr;
    // Proceso de reserva: gemini.py --reserva con la clave leída y la conexión TLS abierta,
    // esperando la consulta. Solo mientras Voz lo pide (Auto encendido) y con permiso.
    QProcess *reserva = nullptr;
    QElapsedTimer vidaReserva;
    bool calentando = false;
    bool permiso = false;
    // Resumen del contexto de la consulta en curso; solo se publica con su respuesta.
    QString resumen;
    // Clips de Auto que esperan su consulta, cada uno con su id. Varias preguntas seguidas
    // esperan en la cola de Voz y cada una conserva su audio. Solo en memoria.
    struct Clip { QString dato; bool recortado = false; };  // recortado: solo los últimos 15 s
    QHash<QString, Clip> clips;
    quint64 secuencia = 0;
    bool enviandoAudio = false;
    // Texto de la consulta en curso que ya está en la vista. Si la consulta falla a medias, no se
    // pierde. En Rápido no se guarda: un resultado a medias puede leerse como otro resultado.
    QString mostrado;
    bool conservar = false;
    // Modo Rápido (ADR-0005): capturas PNG solo en memoria. «cola» espera a «Resolver»;
    QList<QByteArray> cola;
    LoteRapido lote;
    bool vigiaPedido = false;
    // Auto-pantalla: dirección (address) de la única ventana que se vigila y se captura sola.
    QString fijada;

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
    static QJsonObject ventanaActiva() {
        return QJsonDocument::fromJson(ejecutar("/usr/bin/hyprctl", {"-j", "activewindow"}, 1500)).object();
    }
    static QJsonObject ventanaElegida() {
        return elegirVentana(ventanaActiva(),
                             QJsonDocument::fromJson(ejecutar("/usr/bin/hyprctl", {"-j", "clients"}, 1500)).array(),
                             QJsonDocument::fromJson(ejecutar("/usr/bin/hyprctl", {"-j", "monitors"}, 1500)).array());
    }
    // Solo la ventana fijada y solo si tiene el foco. Se comprueba antes y después de capturar: si
    // cambió mientras grim trabajaba, la imagen puede ser de otra ventana y se descarta.
    QByteArray capturarFijada() const {
        const auto zona = zonaFijada(ventanaActiva(), fijada);
        if (zona.isEmpty()) return {};
        const auto png = capturarZona(zona);
        return zonaFijada(ventanaActiva(), fijada) == zona ? png : QByteArray();
    }
    // Captura nativa (sin reescalar) por tubería: nunca toca el disco. Sin una ventana verificable
    // no se captura nada: nunca se cambia en silencio a la pantalla entera.
    static QByteArray capturar() { return capturarZona(geometria(ventanaElegida())); }
    static QByteArray capturarZona(const QString &zona) {
        if (zona.isEmpty()) return {};
        const auto png = ejecutar("/usr/bin/grim", {"-g", zona, "-"}, 5000);
        return png.startsWith("\x89PNG\r\n\x1a\n") && png.size() <= 13000000 ? png : QByteArray();
    }
    void olvidarLote() { lote.olvidar(); }
public:
    static constexpr auto SIN_VENTANA = "No encontré la ventana del ejercicio. Haz clic en ella y vuelve a intentarlo.";
    // Ventana enfocada según Hyprland. Ghost nunca pide el foco, pero si lo tuviera se usa la
    // anterior en el historial de foco, y solo si está en un escritorio visible: otra, en un
    // escritorio oculto, daría unas coordenadas que ahora muestran otra cosa.
    static QString elegirZona(const QJsonObject &activa, const QJsonArray &clientes, const QJsonArray &monitores) {
        return geometria(elegirVentana(activa, clientes, monitores));
    }
    static QJsonObject elegirVentana(const QJsonObject &activa, const QJsonArray &clientes, const QJsonArray &monitores) {
        if (!activa.isEmpty() && !activa["class"].toString().startsWith("ghost")) return activa;
        QSet<int> visibles;
        for (const auto &m : monitores)
            for (const auto clave : {"activeWorkspace", "specialWorkspace"}) {
                const int id = m.toObject()[clave].toObject()["id"].toInt(0);
                if (id) visibles.insert(id);
            }
        QJsonObject mejor;
        for (const auto &c : clientes) {
            const auto o = c.toObject();
            if (!o["mapped"].toBool() || o["hidden"].toBool() || o["class"].toString().startsWith("ghost")) continue;
            if (!o["pinned"].toBool() && !visibles.contains(o["workspace"].toObject()["id"].toInt(0))) continue;
            if (mejor.isEmpty() || o["focusHistoryID"].toInt(1 << 30) < mejor["focusHistoryID"].toInt(1 << 30)) mejor = o;
        }
        return mejor;
    }
    // Recuadro de la ventana activa, solo si es la fijada.
    static QString zonaFijada(const QJsonObject &activa, const QString &direccion) {
        return !direccion.isEmpty() && activa["address"].toString() == direccion ? geometria(activa) : QString();
    }
    // «org.mozilla.firefox» y «firefox» se leen «Firefox». Nunca el título: puede llevar datos privados.
    static QString nombreApp(const QJsonObject &ventana) {
        auto n = ventana["class"].toString().section('.', -1).simplified();
        if (n.isEmpty()) return "Ventana";
        n[0] = n[0].toUpper();
        return n;
    }
    // La línea de contexto de una respuesta dice si se hizo con tus documentos.
    static bool conFuentes(const QString &envio) { return envio.startsWith("Contexto enviado"); }
    // Con «Incluir fuentes» apagado no viajan turnos cuya respuesta se hizo con tus documentos.
    static QJsonArray historialPara(const QVariantList &turnos, bool fuentes) {
        QJsonArray r;
        for (const auto &t : turnos) {
            const auto m = t.toMap();
            if (!fuentes && conFuentes(m["envio"].toString())) continue;
            r.append(QJsonObject{{"pregunta", m["pregunta"].toString()}, {"respuesta", m["respuesta"].toString()}});
        }
        while (r.size() > 5) r.removeFirst();
        return r;
    }
    int enCola() const { return cola.size(); }
    bool hayLote() const { return !lote.capturas.isEmpty(); }
    // Devuelve un aviso o una cadena vacía si la captura quedó en la cola.
    Q_INVOKABLE QString anexar(QString) {
        if (!permiso) return "Privacidad en pausa: no se captura la pantalla.";
        if (cola.size() >= 4) return "La cola ya tiene 4 capturas. Resuelve o límpiala.";
        const auto png = capturar();
        if (png.isEmpty()) return SIN_VENTANA;
        cola.append(png);
        emit cambio();
        return {};
    }
    Q_INVOKABLE void limpiarRapido() {
        cola.clear();
        olvidarLote();
        emit cambio();
    }
    // Auto-pantalla: fija la ventana del ejercicio y devuelve el nombre de su app, o nada si no hay.
    Q_INVOKABLE QString fijarVentana() {
        fijada.clear();
        if (!permiso) return {};
        const auto v = ventanaElegida();
        if (geometria(v).isEmpty()) return {};
        fijada = v["address"].toString();
        return fijada.isEmpty() ? QString() : nombreApp(v);
    }
    Q_INVOKABLE void soltarVentana() {
        vigiar(false);
        fijada.clear();
    }
    // La vista decide cuándo debe vigilar ghostd (nunca con capturas en cola).
    Q_INVOKABLE void vigiar(bool activo) {
        activo = activo && permiso && !fijada.isEmpty();
        if (activo == vigiaPedido) return;
        vigiaPedido = activo;
        emit vigia(activo, fijada);
    }
    bool vigiando() const { return vigiaPedido; }
    QString ventanaVigilada() const { return fijada; }
    // reusar: «Re-analizar» reenvía el último lote al modelo más capaz.
    // sola: la pide Auto-pantalla; solo vale la ventana fijada.
    Q_INVOKABLE QString resolver(QString, bool reusar = false, bool sola = false) {
        if (!permiso) return "Privacidad en pausa: no se captura la pantalla.";
        if (!confirmado()) return "Acepta antes el aviso de Gemini.";
        if (actual) return "Ya hay una consulta en curso.";
        QList<QByteArray> envio;
        if (reusar) {
            if (lote.capturas.isEmpty()) return "No hay un lote reciente que re-analizar.";
            envio = lote.capturas;
        } else {
            if (cola.size() >= 4) envio = cola;
            else {
                const auto png = sola ? capturarFijada() : capturar();
                if (png.isEmpty()) return SIN_VENTANA;
                envio = cola;
                envio.append(png);
            }
        }
        QJsonArray imagenes;
        for (const auto &png : envio) imagenes.append(QString::fromLatin1(png.toBase64()));
        cola.clear();
        const auto id = lote.guardar(envio);
        QTimer::singleShot(120000, this, [this, id]{ if (lote.caducar(id)) emit cambio(); });
        resumen = QString("Rápido · %1 %2 · sin fuentes.").arg(envio.size()).arg(envio.size() == 1 ? "captura" : "capturas");
        qInfo("ghost-ui: rapido capturas=%d fuerte=%d", int(envio.size()), int(reusar));
        lanzar(QJsonObject{{"modo", "rapido"}, {"imagenes", imagenes}, {"fuerte", reusar}});
        return {};
    }
    // Sin id descarta todos los clips; con id, solo ese.
    Q_INVOKABLE void descartarClip(const QString &id = {}) {
        if (id.isEmpty()) clips.clear(); else clips.remove(id);
    }
    void desactivarAudio() {
        descartarClip();
        if (enviandoAudio) cancelar();
    }
    // Caben los de la cola de Voz (4) y el que acaba de llegar; si no, la pregunta irá por texto.
    static constexpr int MAX_CLIPS = 5;
    int caducidadClip = 65000;  // desde la captura; las pruebas la acortan
    int clipsGuardados() const { return clips.size(); }
    bool tieneClip(const QString &id) const { return clips.contains(id); }
    QString guardarClip(const QString &dato, bool recortado = false) {
        if (!permiso || !confirmado() || dato.isEmpty() || dato.size()>640060) return {};
        if (clips.size() >= MAX_CLIPS) { qInfo("ghost-ui: sin hueco para otro clip; esa pregunta irá por texto"); return {}; }
        const auto id=QString::number(++secuencia);
        clips.insert(id, {dato, recortado});
        QTimer::singleShot(caducidadClip,this,[this,id]{ clips.remove(id); });
        // Si llega mientras Gemini responde otra, solo se prepara la conexión (clave y TLS).
        // El audio espera su turno en memoria y no sale hasta su consulta.
        if (actual) prepararReserva(true);
        return id;
    }
    explicit Asistente(Contexto *c):ctx(c) {
        connect(c,&Contexto::reinicio,this,[this]{ descartarClip(); });
        connect(c,&Contexto::reinicio,this,&Asistente::cancelar);
        connect(c,&Contexto::reinicio,this,&Asistente::limpiarRapido);
    }
    bool ocupado() const {return actual != nullptr;}
    // IA4 del ADR-0008: nada sale hacia Google sin aceptar antes el aviso vigente. Tampoco Auto.
    static bool confirmado() {return QSettings().value("gemini/aviso",0).toInt() == AVISO;}
    Q_INVOKABLE void confirmar(bool si) {
        QSettings s;
        if (si) s.setValue("gemini/aviso",AVISO);
        else {s.remove("gemini/aviso"); soltarReserva(); descartarClip(); cancelar(); cola.clear(); olvidarLote();}
        s.sync();
        emit cambio();
    }
    void privacidad(bool p) {
        permiso=p;
        if (!p) {soltarReserva(); descartarClip(); cancelar(); cola.clear(); olvidarLote(); soltarVentana(); emit cambio();}
        else prepararReserva();
    }
    // Voz la enciende con Auto: la siguiente consulta llega sin arrancar Python ni abrir TLS.
    // No se envía nada a Gemini hasta que hay consulta; solo se abre la conexión.
    Q_INVOKABLE void calentar(bool activo) {
        calentando=activo;
        if (activo) prepararReserva(); else soltarReserva();
    }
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
        prepararReserva();
    }
    // modo «tecnico» pide la respuesta por fases; accion (fix, fases, solucion) trabaja
    // sobre la respuesta técnica anterior, que llega en «anterior» con su línea de contexto.
    Q_INVOKABLE bool consultar(QString pregunta, bool tecnica, bool fuentes, bool imagen, QString monitor, bool automatica = false, QString idAudio = {},
                               QString modo = {}, QString accion = {}, QString anterior = {}, QVariantList historial = {}, QString envioAnterior = {}, QStringList contexto = {}) {
        if (!permiso || !confirmado() || actual || pregunta.trimmed().isEmpty() || pregunta.size()>8000) return false;
        // El mismo filtro que el historial: con las fuentes apagadas no sale lo que se hizo con ellas.
        if (!fuentes && conFuentes(envioAnterior)) {
            if (accion == "continuar") return false;  // sin el texto no hay nada que continuar
            anterior.clear();
        }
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
        // Lo que se derive de una respuesta hecha con fuentes sigue contando como tal.
        if (!docs && !anterior.isEmpty() && conFuentes(envioAnterior))
            resumen = "Contexto enviado: la respuesta anterior, hecha con tus fuentes.";
        qInfo("ghost-ui: gemini fuentes=%d caracteres=%d", docs, letras);
        QJsonObject datos{{"solicitud",QJsonObject::fromVariantMap(solicitud)},{"imagen",imagen},{"monitor",monitor}};
        // Pregunta lateral: llega mientras programas un ejercicio Técnico, que viaja en «anterior».
        if (modo == "lateral" && accion != "continuar" && !anterior.isEmpty()) {
            datos["modo"]="lateral";
            datos["ejercicio"]=anterior.left(12000);
            resumen += " Con el ejercicio en curso.";
        }
        if (modo == "tecnico") {
            datos["modo"]="tecnico";
            if (QStringList{"fix","fases","solucion","cambio","hoja"}.contains(accion)) {
                datos["accion"]=accion;
                datos["anterior"]=anterior.left(12000);
            }
        }
        // «Continuar» retoma una respuesta cortada, en cualquier modo. Va entera: importa el final.
        if (accion == "continuar") datos["continuar"]=anterior;
        // Últimos turnos de la sesión, para que Gemini entienda las repreguntas.
        const auto previos = historialPara(historial, fuentes);
        if (!previos.isEmpty()) datos["historial"]=previos;
        // Lo que dijo el sistema justo antes: en Auto lo reúne vivo.py; al leer un ejercicio, Voz.qml.
        if ((automatica || imagen) && !contexto.isEmpty()) {
            datos["contextoReciente"]=QJsonArray::fromStringList(contexto.mid(qMax(0, contexto.size()-60)));
            if (imagen) resumen += " Con lo que se acaba de decir.";
        }
        if (automatica && !imagen) {
            datos["automatica"]=true;
            // Cada pregunta lleva su propio clip; si caducó, va solo con texto.
            if (!idAudio.isEmpty() && clips.contains(idAudio)) {
                const auto c=clips.take(idAudio);
                datos["audioAuto"]=c.dato;
                if (c.recortado) datos["recortado"]=true;
                enviandoAudio=true;
            }
        }
        lanzar(datos);
        return true;
    }
private:
    static QString adaptador() { return QCoreApplication::applicationDirPath()+"/../../ui/qt/gemini.py"; }
    QProcess *proceso() {
        auto *p=new QProcess(this);
        auto env=QProcessEnvironment::systemEnvironment();
        env.remove("LD_LIBRARY_PATH");
        p->setProcessEnvironment(env);
        p->setStandardErrorFile(QProcess::nullDevice());
        return p;
    }
    // anticipar: hay otra pregunta en cola mientras Gemini responde; se abre ya su conexión.
    void prepararReserva(bool anticipar=false) {
        if (!calentando || !permiso || !confirmado() || reserva || (actual && !anticipar)) return;
        auto *p=reserva=proceso();
        vidaReserva.start();
        connect(p,&QProcess::finished,this,[this,p]{
            if (p!=reserva) return;
            // gemini.py sale a los 45 s sin consulta: se prepara otra. Si murió enseguida
            // (sin red, sin clave), no se insiste; la próxima consulta irá por la vía normal.
            const bool breve=vidaReserva.elapsed()<3000;
            reserva=nullptr;
            p->deleteLater();
            if (!breve) QTimer::singleShot(0,this,[this]{prepararReserva();});
        });
        connect(p,&QProcess::errorOccurred,this,[this,p](auto e){
            if (p==reserva && e==QProcess::FailedToStart) {reserva=nullptr; p->deleteLater();}
        });
        p->start("/usr/bin/python3",{"-I","-B",adaptador(),"--reserva"});
    }
    void soltarReserva() {
        auto *p=reserva;
        reserva=nullptr;
        if (!p) return;
        p->disconnect(this);
        connect(p,&QProcess::finished,p,&QObject::deleteLater);
        if (p->state()==QProcess::NotRunning) p->deleteLater(); else p->kill();
    }
    void lanzar(const QJsonObject &datos) {
        // La reserva sirve si sigue viva y su conexión es reciente (gemini.py la renueva a los 40 s).
        QProcess *p=nullptr;
        if (reserva && reserva->state()==QProcess::Running && vidaReserva.elapsed()<40000) {
            p=reserva;
            reserva=nullptr;
            p->disconnect(this);
        } else soltarReserva();
        const bool nuevo=!p;
        if (nuevo) p=proceso();
        actual=p;
        mostrado.clear();
        conservar=datos["modo"]!="rapido";
        // gemini.py escribe una línea {"parcial": texto} por trozo y, al final, la respuesta.
        auto leer=[this,p]{
            while (p->canReadLine()) {
                const auto o=QJsonDocument::fromJson(p->readLine()).object();
                if (o.contains("parcial")) { if (p==actual && permiso) { mostrado=o["parcial"].toString(); emit parcial(mostrado); } }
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
            const auto motivo=o["incompleta"].toString();
            const bool amedias=!ok && conservar && !mostrado.isEmpty();
            // Si llegó algún trozo, Gemini recibió la solicitud: la línea de contexto es la suya.
            if (amedias) { texto=mostrado; envio=resumen; }
            cancelar();
            if(!permiso) return;
            if (ok && !motivo.isEmpty()) emit cortada(texto, envio, motivo=="limite" ? "llegó al límite de longitud" : "se cortó la conexión");
            else if (amedias) emit cortada(texto, envio, "Gemini dejó de responder");
            else emit respuesta(texto, envio, ok);
        });
        connect(p,&QProcess::errorOccurred,this,[this,p](auto e){
            if(p==actual && e==QProcess::FailedToStart) {
                cancelar(); emit respuesta("No se pudo abrir el adaptador de Gemini.", "No se envió nada.", false);
            }
        });
        QTimer::singleShot(60000,p,[this,p]{
            if(p!=actual) return;
            const auto visto=conservar ? mostrado : QString();
            cancelar();
            if (!visto.isEmpty()) emit cortada(visto, resumen, "Gemini tardó demasiado");
            else emit respuesta("Gemini tardó demasiado. Vuelve a intentarlo.", "Sin respuesta; no se confirma ningún envío de contexto.", false);
        });
        if (nuevo) p->start("/usr/bin/python3",{"-I","-B",adaptador()});
        p->write(QJsonDocument(datos).toJson(QJsonDocument::Compact));
        p->closeWriteChannel();
        emit cambio();
    }
signals:
    void vigia(bool activo, QString ventana);
    void cambio();
    void respuesta(QString texto, QString envio, bool ok);
    // La respuesta se interrumpió cuando ya se había mostrado algo: la vista conserva el texto.
    void cortada(QString texto, QString envio, QString motivo);
    void parcial(QString texto);
};
