# ghost-ui · Qt Quick

Desde la raíz, `./ghost` compila el núcleo y la interfaz de desarrollo. Si el núcleo ya está en marcha, pide mostrar el panel. Para cambiar de interfaz hay que detener primero la ejecución previa. `GHOST_UI=quickshell ./ghost` elige el adaptador anterior.

## Fedora 45 x86_64

La compilación usa g++, pkg-config, flock y moc. Con Qt instalado se necesitan los paquetes de desarrollo de Qt 6 Base y Declarative y el complemento layer-shell-qt. Se comprueban las rutas de Fedora. No se instala software automáticamente.

Para trabajar con el SDK privado, reúne en una carpeta de confianza un RPM x86_64 firmado por paquete. Usa la misma versión para todos los paquetes Qt. En el laboratorio se usaron qt6-qtbase, qt6-qtbase-gui, qt6-qtbase-devel, qt6-qtdeclarative, qt6-qtdeclarative-devel y qt6-qtsvg 6.12.1, con layer-shell-qt 6.8.4. El script verifica las firmas y extrae archivos sin ejecutar scripts de instalación.

```bash
ui/qt/preparar-sdk.sh /ruta/a/los/rpm
ui/qt/compilar.sh
./ghost
```

El SDK reside en target/qt-sdk y el ejecutable en target/qt. Ambos son locales y no se versionan. Limpiar target también borra el SDK. Conservar los RPM para reconstruirlo. El adaptador ejecutar.sh limita las variables de bibliotecas a la interfaz. El SDK privado no recibe las actualizaciones de DNF del sistema.

## Comprobaciones

`cargo test --workspace --offline --locked` prueba Rust. Tras `cargo build --workspace --offline --locked`, `python3 pruebas/entorno_lento.py` usa sockets locales temporales y comandos simulados para retrasar la respuesta de Hyprland durante una reconexión. El panel de escritorio queda fuera de esa prueba.

`pruebas/capa.sh` carga `Ghost.qml` sin pantalla y comprueba el teclado y los márgenes que pediría a Hyprland, y que cada cambio de sitio dibuja un fotograma: `layer-shell-qt` envía los márgenes sin commit, y sin él Hyprland no mueve la capa. El foco real, la fluidez del arrastre y la captura hay que mirarlos en la sesión.

## Foco, teclado y posición

Ghost es una capa `layer-shell` y no acepta el teclado: aparecer, pasar el ratón o pulsar un botón no le quita el foco a tu ventana. Solo lo pide mientras escribes:

- **Entrar:** haz clic en un campo de Voz, Chat o Fuentes, o usa `ghostctl escribir`, que abre Voz si hace falta. El borde de Ghost cambia de color.
- **Salir:** Escape, `ghostctl escribir` otra vez, sacar el ratón de Ghost, cerrar el campo u ocultar Ghost. El borrador se conserva. Si entraste con el ratón fuera, sigue hasta Escape o el atajo.

Mientras escribes, el teclado es exclusivo de Ghost (`KeyboardInteractivityExclusive`). `OnDemand` no sirve: Hyprland no da el foco al activarlo, espera a que el ratón se mueva sobre la capa.

Arrastra Ghost por la barra o usa «Izquierda», «Arriba», «Derecha» y «Centro» en sus ajustes; las tres primeras son del borde superior. `ghostctl posicion` pasa de una a otra. Recuerda el último sitio en `ui.conf` y no se sale de la pantalla. `ghostctl` no crea atajos: `escribir` y `posicion` necesitan su tecla en Hyprland.

La ventana flotante anterior queda como respaldo: crea `$XDG_RUNTIME_DIR/ghost/ui-ventana` y reinicia Ghost. Ahí pulsar el panel sí le da el foco.

## Una sola vista

«Abrir» en el panel lleva a Voz, que ya sirve sin escuchar: arriba el selector Q&A, Técnico y Rápido; abajo un campo para escribir o pegar una pregunta, «Leer pantalla» (en Técnico, «Leer ejercicio», que recorta la última ventana que usaste, en cualquier monitor) y las fuentes. La tecla `Super+Alt+R` lee la ventana como ejercicio, salvo que hayas fijado Q&A. «Escuchar» despliega bajo la barra tres preguntas (a quién escucho, si respondo solo o cuando me lo pides, y quién pasa la voz a texto) y «Empezar a escuchar»; pulsarlo otra vez deja de escuchar sin borrar las respuestas: la que esté en curso termina y las preguntas en espera se descartan. Apagar Auto cancela la consulta que hizo Auto, no la que escribiste. La primera vez sale una tarjeta con tres caminos (escuchar, resolver un ejercicio, una gráfica o un test); `bienvenida` en `ui.conf` recuerda que ya se vio. Sin turnos, Técnico explica cómo darle el ejercicio y Q&A deja una pista corta. «?» muestra las teclas y lo que se hace con el ratón. Con el ratón quieto medio segundo sobre un botón, una pista dice qué hace; se dibuja dentro de Ghost, porque un globo aparte podría salir en lo que se comparte. Menú, ayuda, fuentes y ajustes de escucha se abren de uno en uno y se cierran con Esc. Cada respuesta tiene «Copiar» y, si falla, «Reintentar». Lo que borraría las respuestas (borrar, volver al inicio, ir al Chat) pide un segundo toque. «+» junto a Fuentes abre aquí mismo el gestor de fuentes del chat, sin perder la sesión.

Las teclas nunca se pierden: con Voz cerrada, la abren y hacen la acción; si no pueden (no hay código que copiar, no hay pasos, Gemini aún responde), lo dicen en un aviso que se va a los 6 s. El chat sigue para el área de pantalla con OCR y los perfiles, en ••• → «Chat y área de pantalla»; con la privacidad en pausa, el panel ofrece «Reanudar».

## Chat local

En Qt, abre Chat y elige una consulta o escribe una pregunta sobre la captura, el parche o los límites de detección. Enter envía. Escape devuelve el teclado a tu ventana sin cerrar el chat. Las respuestas se calculan con el estado disponible al preguntar. El chat empieza en modo local. Para enviar preguntas a Google elige «Activar Gemini».

La interfaz conserva hasta 12 intercambios en memoria. Cerrar el chat conserva el borrador. Limpiar vacía el hilo y el campo de texto. Pausar y borrar pide la pausa de privacidad a ghostd y descarta la conversación cuando se confirma. Reanudar empieza un hilo vacío. La interfaz temporal de Quickshell sigue sin chat.

Usa `GHOST_REDUCIR_MOVIMIENTO=1 ./ghost` al iniciar una sesión nueva para desactivar las animaciones de los controles.

## Lectura de ejercicios

En Chat, «Leer pantalla completa» captura una vez el monitor de Ghost con grim. «Elegir área» abre slurp y permite seleccionar un rectángulo. El monitor puede incluir mensajes privados y notificaciones. Tesseract usa los idiomas spa y eng. La imagen pasa por memoria y no se guarda en archivos. La lectura completa busca un enunciado por palabras y secciones en español o inglés. Si ofrece un extracto, «Ver todo» recupera el resto. Revisa los símbolos y las restricciones antes de pulsar «Usar ejercicio». El chat aplica la plantilla técnica al texto aceptado. Con Gemini activado, «Resolver con Gemini» envía el texto revisado. El botón «Enviar pantalla completa a Gemini» envía una imagen nueva del monitor de Ghost, incluidas las notificaciones visibles.

## Lectura de respuestas

Mientras se comparte la pantalla, un punto rojo suave en el borde marca por dónde entró el ratón: ahí ven los demás el cursor quieto (parche v4). Si sales cerca del punto, casi no salta. Es aproximado cuando entras rápido, se quita al arrastrar Ghost y no sale con los clics atravesando. `pruebas/marca.sh` lo comprueba sin pantalla.

Con Voz o Chat abiertos, el panel usa el ancho de lectura (560 px por defecto, de 440 a 720 en ••• → «Ancho de lectura») y crece como mucho hasta el 70 % del alto de la pantalla; a partir de ahí desplaza por dentro. Las respuestas de Gemini se muestran en Markdown sin HTML, imágenes ni enlaces activos (`Formato.h`). El código aparece en bloques con JetBrains Mono, resaltado básico, desplazamiento horizontal y «Copiar» (usa `wl-copy`, porque el portapapeles de Wayland exige foco). La lista solo baja sola si ya estabas al final; si subiste a leer, aparece «Nueva respuesta ↓». `pruebas/formato.cpp` comprueba el saneado y los bloques de código. `pruebas/feed.sh` carga `Voz.qml` sin pantalla ni red, con Gemini, la voz y el panel simulados, y recorre la vista sin escuchar, Q&A, Técnico, los atajos, Rápido, Auto-pantalla y lo que pasa al ocultar Ghost. `pruebas/ghostd_sesion.py` arranca `ghostd` en una carpeta temporal, simula un reinicio de Hyprland y comprueba que relanza la interfaz en la sesión nueva. Con `FEED_CAPTURAS=<carpeta>` guarda además capturas de la bienvenida, Técnico vacío, Escuchar, las teclas, las fuentes y las fases.

## Voz

La vista Voz permite iniciar manualmente la transcripción de la salida del sistema, el micrófono o ambos. La transcripción ocupa una línea con el último turno; al tocarla se despliegan los últimos turnos, cada uno con «Responder». Debajo, el feed reúne las preguntas enviadas, lo que dices por el micrófono y las respuestas. El [adaptador local](../../prototipos/p4-local/README.md) necesita una compilación independiente. Al cerrar Voz se detiene la captura y se vacía el texto. Al ocultar Ghost se deja de escuchar, se apaga «Pantalla» y se sueltan las capturas en cola, pero las respuestas siguen en memoria y están al volver. Con Ghost oculto, sus teclas lo muestran antes de actuar, menos las de transparencia, `Super+Alt+T` y `ghostctl rapido limpiar`. El feed guarda hasta 40 entradas: salen primero las frases del micrófono y después los turnos más viejos, nunca el ejercicio que tienes en pantalla. Si la captura falla a media sesión, las respuestas se quedan en pantalla y aparece «Reiniciar audio». Los controles están en las dos variantes de Qt.

## Contexto y plantillas de respuesta

En **Voz → «+» junto a Fuentes** (o **Chat → Contexto**), elige General, Técnico o Presentación. Este selector organiza las fuentes y las instrucciones del chat. No modifica los ajustes de captura.

- **Fuentes** permite añadir una nota, un enlace con su resumen o un PDF local con texto seleccionable de hasta 20 MB. Para documentos escaneados se necesita una nota. Se usa pdftotext en un proceso local. El selector de archivos es una ventana aparte que podría verse durante una transmisión.
- Se activan las fuentes que añades. Usa Sí o No para cambiar la selección. Al cambiar de perfil, pausar la privacidad o cerrar la aplicación, las fuentes se desactivan. Desactivar, editar o eliminar una fuente limpia la conversación local. Quitar un PDF no modifica el archivo original.
- **Cómo responder** permite editar, guardar o restaurar una plantilla por categoría y perfil. La de ejercicios técnicos parte de la sección 16 de GHOST_CONTEXT.md. La selección automática usa palabras clave en español e inglés. Pulsa «Plantilla» debajo de una pregunta para comprobar las instrucciones que se seleccionaron. Cierra la edición después de guardar para no perder cambios.
- Las notas, los enlaces, las rutas y las instrucciones personalizadas se conservan en texto plano con permisos 0600 en `$XDG_DATA_HOME/ghost/contexto.json` (por defecto `~/.local/share/ghost/contexto.json`). No guardes credenciales. Los PDF no se copian, el texto extraído queda en memoria y las URL no se visitan.
- El chat muestra coincidencias locales, hasta tres extractos de fuentes distintas. Se conservan por separado la pregunta, la plantilla y las referencias con la página de origen. En modo Gemini, «Incluir fuentes» autoriza que se envíe a Google, en cada consulta, el texto completo de las fuentes activas del perfil si suma hasta 60 000 caracteres; si pasa de ahí, se envían los fragmentos con más coincidencias hasta ese límite. Las consultas de «Auto» usan un límite de 16 000 caracteres. Debajo de cada respuesta se indica cuántas fuentes y caracteres llevó esa consulta, solo si Gemini respondió. Activar una fuente más apaga «Incluir fuentes» en Voz y Chat hasta que se vuelva a elegir. «Activar todas» activa de un clic las fuentes del perfil; como cualquier activación, dura solo esta sesión. La plantilla se envía con la pregunta incluso si no se incluyen fuentes.


`pruebas/contexto.sh` comprueba también qué envía `Asistente` y cómo trata una respuesta cortada, con un `gemini.py` falso. Usa una carpeta temporal para verificar selección, edición, aislamiento entre perfiles, pausa y restauración. Si recibe una ruta absoluta a un PDF sintético con «Python» en la segunda página comprueba además extracción, citas y cancelación.


## Gemini opcional

El adaptador usa gemini-3.1-flash-lite mediante generateContent. La clave se guarda en el llavero con `secret-tool store --label='Ghost Gemini' servicio ghost proveedor gemini`. Las variables de entorno con claves se ignoran.

La primera vez, Ghost muestra qué recibe Google, cuándo puede usarlo y cuánto lo conserva, y no envía nada hasta que aceptes. Esto incluye «Auto»: la primera vez que lo enciendes aparece el aviso, y con aceptarlo una vez basta. La aceptación se guarda en `~/.config/ghost/ui.conf`. En Chat, «Datos» vuelve a mostrar el aviso y permite retirar el permiso. Las condiciones se consultaron el 2026-12-21 en [Gemini API](https://ai.google.dev/gemini-api/terms) y sus [políticas de uso](https://ai.google.dev/gemini-api/docs/usage-policies).

Voz empieza local. «Audio a Gemini» envía cada turno de los canales seleccionados a Google en WAV, después de detectar la voz en el equipo. No es una transmisión continua. Los errores de servicio 500, 502, 503 y 504 permiten un reintento de audio. Al agotarse la cuota o fallar el acceso se detiene la sesión.

«Responder con Gemini» envía el texto elegido. «Auto» detecta en el audio del sistema preguntas, peticiones técnicas («Implementa una función…») e invitaciones a hablar («Háblame de tu experiencia», «Walk me through…») con reglas locales por palabras. Las frases de cortesía o de prueba de sonido, como «¿Me escuchan bien?», no cuentan. Con cada pregunta envía también lo que dijo el sistema en el minuto anterior (hasta 2000 caracteres), porque el planteamiento suele llegar en frases aparte. Eso vive en memoria, solo sale junto con una consulta y nunca incluye tu micrófono. Consulta a Gemini cuando pasan 1,5 s sin voz. Si la persona sigue hablando, la espera vuelve a empezar y la frase se envía completa. Puede omitir preguntas o interpretar frases como preguntas. `python3 -B prototipos/p4-local/prueba_consultas.py` comprueba estas reglas. Si se acumulan varias mientras llega una respuesta, las atiende en orden (hasta 4 en espera). Las respuestas se muestran en pantalla y no se reproducen en la llamada. Cambiar a Chat cierra Voz.

### Auto con una segunda escucha

En Voz, selecciona Sistema o Ambos y Audio local. Activa Auto y pulsa «Enviar audio del sistema a Gemini». Es un permiso de esta sesión. Si lo dejas apagado, Auto solo envía texto. El modo separado «Audio a Gemini» transcribe en la nube y no usa esta función.

Whisper y el detector de consultas siguen en el equipo. Solo cuando se dispara una consulta, Gemini recibe en la misma petición la pregunta grabada, la transcripción como referencia y, si se eligieron, hasta 16 000 caracteres de fuentes. Se incluyen hasta 300 ms antes de empezar a hablar y el audio hasta el disparo tras la pausa. Se conservan como máximo los últimos 15 segundos. Si la intervención fue más larga, el clip llega marcado como recortado, y Gemini toma del texto completo la parte inicial que no se oye. Pueden oírse otras personas o notificaciones reproducidas por el sistema. No se adjunta el canal de micrófono.

El anillo y el WAV están en memoria. El panel guarda como máximo un clip pendiente, ligado a su pregunta, y lo descarta al sustituirlo, cancelar, desactivar o detener. El indicador distingue «Auto · audio del sistema» y «Auto · solo texto». Si falta el clip, está dañado, Gemini no distingue el audio o hay un error temporal al subirlo, se vuelve a intentar con texto. Los errores de cuota o de credenciales se informan directamente. Si Whisper no detecta una consulta, no se manda ningún clip.

Prueba sin red con `python3 -B pruebas/prueba_auto_audio.py`.

### Latencia hasta la primera palabra

Con Auto encendido y la sesión en marcha, Ghost deja preparado un `gemini.py --reserva` con la clave leída y la conexión TLS abierta. No envía nada hasta que hay consulta. Si en 45 s no la recibe, se cierra y se prepara otra. Así la respuesta no espera a que arranque Python, se lea el llavero ni se abra el TLS. Sin Auto, cada consulta arranca su propio proceso.

Si Auto detecta otra pregunta mientras Gemini responde, la deja en una cola de hasta cuatro. Salen en orden, una a la vez, cada una con su texto, el minuto anterior y su propio clip de audio, y con el historial que incluye la respuesta que acaba de terminar. Mientras esperan, Ghost solo prepara otra conexión. El audio sigue en memoria hasta su turno y caduca a los 65 s de capturarlo; si caduca, la pregunta sale solo con texto. Con la cola llena, la pregunta nueva se omite y un aviso lo dice. Cancelar, apagar el audio, pasar a Rápido o la pausa de privacidad vacían la cola y sueltan sus clips. `pruebas/asistente.cpp` y `pruebas/feed.sh` lo comprueban sin red.

Sin imagen, el primer intento espera como mucho 4 s (5 s con audio) a que Gemini empiece a responder. Si no llega nada, se repite al momento, y el segundo intento espera el plazo largo. En las mediciones se colgaba cerca de una solicitud de cada veinte.

El reintento solo ocurre si todavía no se ha mostrado nada. Si la respuesta se corta a medias, por red o por llegar al límite de tokens, Voz conserva el texto, avisa «Respuesta incompleta» y ofrece «Continuar», que pide solo lo que falta y lo une en la misma burbuja. En Chat también se conserva, sin ese enlace. En Rápido no, porque un resultado a medias puede leerse como otro. El límite es de 8192 tokens en Técnico y de 4096 en Q&A.

Con un ejercicio Técnico en pantalla (el último turno, con fases), lo que te pregunten mientras programas queda anclado a él: no cambia de vista, de fase ni de turno. Cada pregunta, sea sobre el código o sobre otra cosa, se contesta en una franja encima de la fase, con la pregunta en gris y la respuesta en burdeos, su propio «‹ n / m ›» y una «×» para plegarla. Al cambiar de fase, también con `Super`+`Alt`+`→`/`←`, se pliega sola en una línea. Gemini recibe el enunciado, la fase en la que vas y el código por fases, y responde en primera persona qué haces y por qué; si la pregunta no tiene que ver, contesta sin mencionar el ejercicio. «Fuentes» sigue mandando: si está encendido, van tus documentos, con el mismo tope que en Auto. «Abrir como ejercicio» convierte una pregunta lateral en un turno Técnico propio.

Para medir con Gemini real, con preguntas públicas y sin fuentes, historial ni audio del usuario:

- `pruebas/latencia.sh [rondas] [carpeta de DRAL]`: abre una ventana de medición y mide hasta el primer fotograma con texto, en frío y con la reserva. Con la carpeta de DRAL usa clips públicos como en Auto, por texto y por audio, con el minuto anterior de la conversación como contexto reciente (unos cuatro minutos con dos rondas).
- `python3 -I -B pruebas/medir_gemini.py`: tiempo de cada etapa (llavero, conexión, cabeceras, primer texto). Con `--adaptador CARPETA_DRAL` compara la ruta de texto con la de audio usando clips de DRAL, y con `--contexto` mide el peso de 16 000 caracteres de fuentes.

El plan gratuito limita las solicitudes por minuto, así que las dos herramientas esperan 7 s entre consultas.

### Ejercicios de Excel

Usa Técnico y «Leer ejercicio» (`Super`+`Alt`+`R`) con la hoja a la vista. Cada paso dice la celda, hasta dónde arrastrar y una sola fórmula, que se copia con `Super`+`Alt`+`C`. Las funciones salen en el idioma de los menús, y las tablas dinámicas o los gráficos, con la ruta del menú. Deja visibles los encabezados, la última fila de datos y la barra de fórmulas: Ghost solo conoce lo que se ve y no ejecuta la fórmula.

Gemini anota primero, en una línea que Ghost no muestra, el idioma, la versión, la fórmula de la barra y los rangos. Si luego usa otro separador (`,` o `;`), `separador_visible` lo corrige con el de esa barra. Con captura, Técnico usa 1024 tokens de razonamiento y tarda unos 2 s.

`python3 -B pruebas/medir_excel.py SALIDA.json` envía 10 hojas inventadas a Gemini y ejecuta cada fórmula en LibreOffice, también arrastrada. Con `--banco` valida las hojas y el corrector sin red.

Si la tarea se dice en la reunión, Auto la reconoce y la abre en Técnico. Con la hoja abierta, «Leer ejercicio» envía además lo que dijeron los demás en los dos últimos minutos (nunca tu micrófono) y la línea de contexto lo indica. Sin hoja, Ghost supone las columnas y lo dice en el primer paso: si las tuyas son otras, cambia las letras. Un cambio posterior («ahora solo los de Norte») abre un paso nuevo sobre la misma tabla; las demás preguntas se contestan en la franja.

`python3 -B pruebas/medir_excel_voz.py SALIDA.json` mide 15 de estas tareas, con una consulta por caso. `--banco` valida el corrector sin red.

### Modo Rápido

En la barra de Voz, el selector `Q&A | Técnico | Rápido` encoge Ghost a una franja de unos 380 × 130 px para gráficas, tablas, cálculos y preguntas de opción múltiple. La primera línea da la opción o el resultado exacto; la segunda, la cuenta o la regla que lo comprueba.

«Resolver» captura la ventana activa con `hyprctl activewindow -j` y `grim -g`, en resolución nativa. Si la ventana activa fuera Ghost, se usa la anterior en el historial de foco. «Anexar» guarda capturas previas de un mismo problema; «Resolver» las envía junto con la actual, hasta 4 por consulta. Las capturas viven solo en memoria. El último lote se guarda 120 s para «Re-analizar» y se borra antes si limpias la cola, resuelves otro lote, detienes Voz o cierras Ghost.

Rápido usa Gemini 3.1 Flash-Lite con un poco de razonamiento (unos 2 s por captura). «Re-analizar» prueba en orden modelos más capaces y salta al siguiente si alguno no tiene cuota o está saturado. Si ninguno responde, repite con Flash-Lite y un presupuesto de razonamiento de 8192 tokens, y el pie lo indica.

«Pantalla» (Auto-pantalla) fija la ventana que está activa al encenderlo y pide a `ghostd` que vigile solo esa. La barra muestra el nombre de su app. Si cambias a otra ventana, el vigía se pausa, y nada de esa otra ventana se captura ni se envía; al volver, sigue. Para vigilar otra, apaga «Pantalla» y vuelve a encenderlo en ella. Cada segundo compara un dHash de 64 bits de una miniatura a 1/16. Si la ventana cambia mucho y se queda quieta al menos 0,8 s, Ghost la analiza sin que pulses nada. `ghostd` no guarda ni envía píxeles: la captura real la toma la interfaz. El vigía se pausa mientras haya capturas en la cola o una consulta en curso, y se apaga al salir de Rápido, detener Voz u ocultar Ghost. En Rápido, Auto de voz no consulta.

Desde el teclado o un botón del ratón: `ghostctl rapido anexar|resolver|reanalizar|limpiar`.

Usa las opciones de red con consentimiento y revisa la facturación y las condiciones de datos del proyecto. Cancelar detiene la espera local y descarta respuestas tardías. No puede retirar material ya recibido por el proveedor. El adaptador no conserva las imágenes, los audios ni las respuestas en archivos. La configuración de privacidad del proveedor es independiente.
