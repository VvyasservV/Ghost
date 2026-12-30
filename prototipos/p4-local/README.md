# Transcripción de un turno local · P4

Prueba experimental que se ejecuta a petición. Requiere el nuevo ghostd con la orden de verificación de privacidad. Una instancia anterior rechazará el comando. Compilar no reinicia el proceso del escritorio.

## Preparación

Desde la raíz del repositorio, con Python 3, g++ y el árbol de laboratorio de whisper.cpp c331e9c con el parche P4, compilado para Vulkan. Se usa `GHOST_P4` (por defecto `$HOME/ghost-p4`), con `src/whisper.cpp/build-vulkan/bin`, el Silero v6.2.0 incluido en el árbol de pruebas y `modelos/ggml-large-v3-turbo-q5_0.bin`. Mantén las mismas bibliotecas al ejecutar. Estos recursos externos no se descargan ni se incluyen aquí.

```bash
cargo build --workspace --offline --locked
prototipos/p4-local/compilar.sh
python3 prototipos/p4-local/prueba.py
```

La última orden usa un directorio temporal, un WAV sintético de silencio y un ghostd aparte. Para probar los tres modos y cancelar durante el cálculo, añade al final de esa orden la ruta de un WAV con voz y los argumentos de intervalo. Las pruebas no imprimen la transcripción.

## Uso con el núcleo actualizado

Con ghostd en ejecución y privacidad activa, para un WAV PCM de 16 bits mono a 16 kHz, selecciona de 0,25 a 15 segundos. Si omites la duración se toma hasta el final, con el mismo límite.

```bash
prototipos/p4-local/transcribir llamada.wav --inicio 12.5 --duracion 6 --modo auto
```

La salida JSON incluye el texto y queda visible en la terminal. No se abre el micrófono, no se transmite audio al daemon ni a la red y no se escribe una copia del audio o el texto. La aplicación que invoca el comando puede conservar su salida.

- `rapido` usa 768 unidades de contexto de audio.
- `preciso` usa la ventana completa del modelo para el mismo recorte.
- `auto` repite con contexto completo si la confianza del idioma es inferior a 0,80, no se puede leer o la etiqueta queda fuera de español e inglés. La confianza se toma del registro de esta versión local y no describe la precisión de las palabras. El umbral es experimental.

Silero se ejecuta antes de cargar Whisper. Si no detecta voz se devuelve `sin_voz`. Puede equivocarse. `revisar_idioma` señala una etiqueta final fuera de español e inglés. No se identifican hablantes o cambios de idioma dentro del turno. El proceso se crea por solicitud y carga los modelos en frío, por lo que no representa la latencia del motor residente.

## Privacidad

El cliente se suscribe como monitor. La orden `verificar_privacidad` devuelve una marca solo a ese cliente por la misma cola del socket. El cliente verifica antes de leer, antes de iniciar el motor y antes de publicar. Mientras Whisper trabaja, cualquier pausa recibida cancela el proceso y descarta su respuesta, aunque ya se haya reanudado. También se descarta la respuesta si se corta el canal o expira el plazo. La última verificación delimita la entrega. Una pausa posterior no borra el texto ya entregado a la terminal.

El comando para archivos es independiente de la vista de voz del panel.

## Voz en directo desde Qt

Con Python 3.11 o posterior, PipeWire con compatibilidad PulseAudio, `pactl`, `parec` y los recursos anteriores, compila `prototipos/p4-local/compilar.sh` antes de abrir la nueva versión de Ghost. Si ya hay una instancia anterior, `./ghost` solo la muestra. La versión de voz entra en servicio en el siguiente arranque completo del núcleo y su interfaz Qt.

Abre **Voz** y elige Sistema, Micrófono o Ambos. Abrir la vista no inicia la captura. **Iniciar transcripción** carga el modelo una vez, comprueba la privacidad y abre las fuentes elegidas. Sistema incluye todo el audio de la salida predeterminada, también alertas y música. Micrófono usa la entrada predeterminada. Ghost resuelve los nombres al iniciar y rechaza un monitor como micrófono. Si falta una fuente, revisa las predeterminadas y vuelve a iniciar Voz.

Si durante la sesión cambia la salida predeterminada o se desconecta, Sistema pasa a la nueva y Voz lo dice. Descarta el audio que quedaba de la anterior, también el turno que Whisper tenía a medias, para no mezclar intervenciones. Una pregunta ya reconocida sale igual tras la pausa de 1,5 s, solo con texto y separada de lo que llegue por la salida nueva. Si en 5 s no encuentra otra salida, se detiene y avisa. El micrófono no cambia solo: para usar otro, detén y reinicia Voz. `python3 -B prototipos/p4-local/prueba_salida.py` lo comprueba con procesos simulados; con `--pipewire`, en un PipeWire aparte y sin hardware.

Las etiquetas indican la fuente, sin reconocer personas ni excluir el eco. Con ambas fuentes conviene usar audífonos.

**Detener y borrar**, cerrar la vista, ocultar la interfaz, perder la conexión o pausar la privacidad termina la sesión. Reanudar requiere otro inicio explícito. Solo se muestran los últimos 30 turnos en memoria. No se conecta el texto al chat ni al historial. La UI y el proceso auxiliar se comunican por tuberías. La marca de privacidad y el estado viajan por el socket de ghostd. No se pasa audio ni texto al daemon.

Se usa un detector Silero independiente por canal, con bloques PCM de 32 ms, 384 ms previos que se amplían hasta 1 280 ms cuando hay señal débil (probabilidad de al menos 0,35) antes de cruzar 0,5, cierre tras 40 bloques de baja probabilidad (1280 ms) o 46 (1472 ms) si se detectaron menos de 40 bloques de voz y corte a 12 s. Desde los 11 s aprovecha una pausa de 320 ms para reducir el riesgo de cortar una palabra. El estado recurrente de Silero se inicializa en cero al abrir cada canal. Un único motor atiende los turnos en serie y aplica el modo automático con contexto inicial de 1024 en vivo. Consulta la [comparación de pausas y modelos](precision.md) y la [evaluación inicial](evaluacion-voz.md). El proceso de voz conserva como máximo cuatro turnos pendientes. Si se acumulan más, avisa y descarta primero el turno más antiguo del micrófono. Con cuatro turnos del sistema, otro del sistema sustituye al más antiguo y uno del micrófono se omite. La cola del micrófono no bloquea por sí sola el disparo de Auto. La detención descarta el turno en curso. Se entregan transcripciones finales por turno. Los cambios de idioma a mitad de una frase y el eco siguen pendientes. Los procesos auxiliares se detienen si se cierra la entrada de control de la UI.

En [Auto con audio](../../docs/adr/0008-proveedor-ia.md) el inicio del WAV usa el mismo margen que el turno de Whisper, limitado a los datos disponibles desde la activación y a los últimos 15 s de Sistema. El micrófono tiene su propio detector y nunca escribe en ese anillo. El margen recupera audio ya capturado, sin añadir una espera al disparo. Si Silero no detecta voz o Whisper no reconoce la consulta, no se solicita una segunda escucha.

Para probar con audio autorizado sin abrir dispositivos, usa desde la raíz `python3 -B prototipos/p4-local/prueba_vivo.py archivo.wav inicio_segundos duracion_segundos`. Selecciona una frase clara que quepa en un turno. El ensayo inyecta el mismo audio en dos fuentes simuladas y necesita el motor y ghostd compilados. No comprueba el enrutamiento real de PipeWire.


El modo en vivo descarta turnos compuestos solo por muletillas como «mmm» o «ehh». Durante ocho segundos conserva por canal el último idioma español o inglés detectado con confianza de al menos 0,80 en una intervención de tres palabras o más. En turnos de hasta tres segundos con confianza inferior a 0,55 tras el segundo intento, puede repetir la transcripción en ese idioma. Esto puede aumentar la latencia y equivocarse en cambios breves de idioma. Ejecuta `python3 -B prototipos/p4-local/prueba_pausas.py` para comprobar los umbrales de pausa, el filtro y el aislamiento de los canales.

### Verificación del inicio y los canales

Desde la raíz, ejecuta `python3 -B prototipos/p4-local/prueba_canales.py` y `python3 -B pruebas/prueba_auto_audio.py`. Usan PCM generado y simulan las peticiones externas. Para medir el margen con Silero, usa `python3 -B prototipos/p4-local/medir_inicio.py /ruta/clips /ruta/opus`. Cada archivo debe ser PCM16 mono de 16 kHz. Se anteponen 32 bloques de silencio y se mide el primer turno aceptado respecto del inicio del archivo, que puede contener silencio. Es una medida de cobertura del recorte y no garantiza precisión por palabra.

| Audio | 192 ms anteriores (Whisper) | 300 ms anteriores (Auto) | 384 ms fijos | Adaptativo |
| --- | ---: | ---: | ---: | ---: |
| 190 originales DRAL | 180 | 185 | 189 | 190 |
| 57 versiones Opus | 54 | 56 | 57 | 57 |

En EN_095_7 la confirmación llegó a los 1 248 ms. El detector había observado un indicio débil antes. El margen adaptativo cubrió el inicio del archivo. En los 247 ensayos se verificó byte por byte que el WAV de Auto al cerrar el primer turno coincide con el PCM entregado al motor y con el intervalo original. No se esperó la inferencia ni se envió audio. Las versiones comprimidas reutilizan 31 ejemplos de entrenamiento y 26 de evaluación.

La prueba con un servidor PipeWire aislado y dos fuentes virtuales simultáneas detectó 440 Hz en Sistema y 880 Hz en Micrófono. Cada pico superó en más de 50 veces la amplitud del otro tono en su canal. Esto valida las rutas virtuales. El eco acústico y las mezclas creadas fuera de Ghost requieren comprobación en el equipo de la reunión.

### Latencia de Auto con audio

Cuando coinciden el micrófono y una pregunta del sistema, el proceso sigue leyendo un solo resultado de Whisper a la vez. Si la transcripción anticipada del sistema ya terminó y coincide con el audio confirmado y la pista de idioma del primer turno en cola, Ghost puede publicarla mientras procesa el micrófono. En este caso el texto del sistema puede aparecer antes que el del micrófono aunque el turno del micrófono haya cerrado primero.

El micrófono tampoco impide que venza la pausa de 1,5 s de una pregunta ya transcrita. Si el sistema vuelve a hablar o tiene un turno por transcribir, la consulta espera. Se comprueba el permiso antes de publicar cada resultado. El audio de la consulta sigue procediendo solo del sistema y puede incluir menos silencio o ruido posterior al enviarse antes. La prueba `python3 -B prototipos/p4-local/prueba_solape.py` comprueba estos casos sin dispositivos ni red.

Con transcripción local y Audio activado, Ghost puede empezar a transcribir después de ocho bloques de silencio digital (256 ms). Si hay ruido espera 14 bloques de señal baja (448 ms). Solo anticipa cuando el motor está libre, no hay turnos en cola y el turno no se acerca al corte de 11 s. El WAV de Auto se arma siempre a partir de la captura real.

Si los ocho bloques son ceros, el motor supone que los seis siguientes también lo serán. Al llegar al bloque 14 comprueba el audio y la pista de idioma. Si difieren, espera la respuesta provisional, la descarta y usa el intento de 448 ms con el fondo real prolongado. Si el motor está ocupado y no se pudo hacer esa comprobación, el cierre verifica también los seis bloques previstos. Un intento descartado puede retrasar la siguiente transcripción.

Al cerrar el turno, Ghost comprueba que empiece con el mismo PCM, que tenga el tamaño previsto y que la pista de idioma no haya cambiado. Si vuelve la voz, aunque sea débil, el turno se alarga y el tamaño ya no coincide: entonces drena la respuesta pendiente y repite con el audio final completo. Si el turno tiene varias pausas, la última puede reemplazar a una anticipación anterior que ya terminó. El resultado provisional no alimenta el historial ni dispara consultas. Se mantiene la pausa mínima de 1,5 s y la comprobación de privacidad. Si el detector confunde el ruido con voz no hay ahorro. Si se reanuda la voz, el trabajo descartado puede retrasar otro turno del mismo motor. Para desactivar la anticipación usa `GHOST_ANTICIPAR=0` en el entorno del proceso de voz.

Desde la raíz, con el motor local compilado y el directorio de cortes públicos de DRAL:

```bash
python3 -B prototipos/p4-local/prueba_anticipacion.py
python3 -B prototipos/p4-local/medir_latencia.py /ruta/clips
python3 -B prototipos/p4-local/medir_latencia.py /ruta/clips --ruido 40
python3 -B prototipos/p4-local/medir_adaptador.py
```

El banco local reproduce ocho cortes en tiempo real con silencio digital añadido. Sustituye la captura y la barrera del socket por simulaciones y usa Silero y Whisper reales. Mide desde el último bloque con probabilidad de voz de al menos 0,5 hasta el evento de consulta preparado en Python. No incluye el enlace con Qt, la red, la inferencia remota ni el pintado.

| Corte | Antes (ms) | Con anticipación (ms) |
| --- | ---: | ---: |
| EN_078_24 | 2411 | 1525 |
| ES_050_24 | 2546 | 1578 |
| EN_062_2 | 2526 | 1545 |
| ES_028_5 | 4045 | 3219 |
| ES_002_40 | 2366 | 1573 |
| EN_081_33 | 2496 | 1591 |
| ES_004_11 | 4234 | 3170 |
| ES_001_42 | Sin consulta | Sin consulta |

En esta ejecución la mediana de las siete consultas pasó de 2 526 a 1 578 ms. Coincidieron los ocho textos y las decisiones de consulta y adjunto. ES_001_42 se transcribió en ambos casos, pero el detector de preguntas no lo activó. La prueba separada del adaptador usa cinco segundos de PCM generado, 16 000 caracteres sintéticos y una respuesta inmediata simulada. No consulta el llavero ni hace peticiones de red. Esa tabla se midió con silencio digital. Con `--ruido 40`, que rellena las pausas añadidas con ruido blanco de ±40 por muestra, y con Silero y Whisper reales, el tiempo hasta la consulta fue:

| Corte | Sin anticipación (ms) | Con anticipación (ms) |
| --- | ---: | ---: |
| EN_078_24 | 2364 | 1516 |
| ES_050_24 | Sin consulta | Sin consulta |
| EN_062_2 | 2602 | 1504 |
| ES_028_5 | 2347 | 1558 |
| ES_002_40 | 2482 | 1585 |
| EN_081_33 | 2380 | 1525 |
| ES_004_11 | 2406 | 1536 |
| ES_001_42 | Sin consulta | Sin consulta |

La mediana de las seis consultas pasó de 2 393 a 1 531 ms. El único texto distinto fue el de ES_028_5, que también cambió entre dos pasadas sin anticipación. ES_050_24 no se activó en ninguna porque Whisper escribió «como te está yendo en el app», sin tilde ni signos. Completar la pausa con ceros en lugar de ruido subía ES_028_5 y ES_004_11 a unos 3 200 ms. Es ruido sintético y falta medir con el audio de una llamada.

Para medir el tiempo hasta la primera respuesta visible aún hace falta una sesión con el proveedor y el panel.
