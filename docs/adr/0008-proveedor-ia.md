# ADR-0008: proveedor de IA por función (P4)

- Estado: **aprobada como decisión de arquitectura** el 2026-12-22
- Propuesta inicial del 2026-12-19
- Relacionada con [ADR-0002](0002-interfaz-proveedores.md) (puertos, todavía en propuesta), [ADR-0005](0005-persistencia.md), [comparación inicial](../proveedores/comparacion.md) y las pruebas A12 y A13 de la arquitectura.

## Decisión

Ghost usa **Whisper local para transcribir en vivo y detectar cuándo consultar**. En Auto con audio, **Gemini escucha la intervención del sistema para contestar**. El texto local es una referencia secundaria. La segunda escucha busca conservar términos técnicos y cambios de idioma que Whisper puede perder. La aprobación fija el reparto de funciones. La eficacia de Gemini en respuestas bilingües queda por medir.

### IA1. Condiciones de datos

Para reuniones reales se mantiene el requisito de una API de pago con términos documentados, sin entrenamiento con el contenido por defecto, retención conocida y conexión directa al proveedor. Se prefiere la menor retención disponible. Una pasarela adicional requiere una decisión informada por separado. La clave se obtiene de Secret Service en el adaptador y nunca pasa por el núcleo.

El panel no puede verificar la facturación ni las condiciones aplicables al proyecto configurado. Su aceptación no demuestra que se cumpla IA1. Antes de usar datos reales se deben comprobar y registrar la facturación y las condiciones vigentes de [Gemini](https://ai.google.dev/gemini-api/terms) y su [política de uso](https://ai.google.dev/gemini-api/docs/usage-policies). Sin esa comprobación, usar la vía local para reuniones privadas. La aprobación de este ADR no certifica una cuenta concreta ni concede consentimiento por terceros.

### IA2. Ruta de voz

1. PipeWire, mediante su servidor PulseAudio, entrega PCM mono de 16 kHz y 16 bits. Se identifica el monitor de la salida predeterminada y se valida por separado la entrada seleccionada. Cada canal tiene su proceso de captura, estado de Silero, margen de inicio e historial de idioma.
2. Whisper Large V3 Turbo Q5 original, mediante whisper.cpp, transcribe los turnos. Las reglas locales de preguntas y solicitudes técnicas observan solo Sistema. Auto agrupa las continuaciones y espera al menos 1,5 s desde la última voz del sistema y a que terminen sus turnos pendientes. El motor se comparte y puede añadir espera.
3. Con Auto y Audio habilitados, el adaptador de Gemini recibe una consulta con el WAV y el texto. El modelo configurado al cierre es `gemini-3.1-flash-lite`. Si la intervención no cabe en los 15 s, el WAV va marcado como recortado y el texto manda en la parte que no se oye. La respuesta va directamente al usuario. No se sustituye la transcripción local por una nueva transcripción de Gemini.
4. Si el clip falta, es inválido, caducó o resulta insuficiente, se usa el texto. El adaptador vuelve a texto ante rechazo del adjunto y determinados fallos temporales o de conexión. Un fallo de credenciales, permisos o cuota se comunica al usuario. Nunca se reenvía el audio en el intento de texto.

Un error local que impida reconocer la consulta también impide la segunda escucha. Una cifra de WER no permite inferir por sí sola si Gemini entendió y resolvió una pregunta.

### IA3. Datos que salen del equipo

| Función | Contenido que recibe el proveedor |
| --- | --- |
| Transcripción local con Auto apagado | Ninguno por transcribir |
| Auto de texto | Consulta del sistema, transcripción de lo dicho por el sistema en el minuto anterior (hasta 2000 caracteres, desde la versión 5 del aviso), plantilla, turnos previos disponibles y hasta 16 000 caracteres de fuentes activas si se incluyen |
| Auto con audio | Los mismos datos y un WAV en memoria de hasta 15 s del sistema. Puede incluir otras voces, música y notificaciones. No se mezcla el canal del micrófono |
| Transcripción en la nube seleccionada explícitamente | Los turnos de los canales elegidos, incluido el micrófono si se habilita. Es una ruta distinta de Auto con audio |
| Chat y acciones de pantalla | Texto y contexto solicitados, hasta 60 000 caracteres de fuentes según el modo. Las acciones de imagen pueden adjuntar capturas. Rápido admite hasta cuatro por consulta y Auto-pantalla requiere activación aparte |

La selección de fuentes limita las referencias directas. El historial de respuestas puede contener información ya utilizada. La consulta automática de voz no adjunta imágenes. El estado de captura, la matriz, los PID y los títulos de ventanas no se envían como metadatos de diagnóstico (A13). Una imagen o un audio pueden contener información visible o audible del entorno.

### IA4. Activación y privacidad

La captura y las consultas externas requieren una acción del usuario. Auto de texto también requiere haber aceptado el aviso vigente, porque envía turnos previos y fuentes; con aceptarlo una vez basta (cambio del 2026-12-22, por decisión del usuario; antes bastaba pulsar su botón). Adjuntar audio requiere habilitar Audio y aceptar el aviso vigente. Se necesita consentimiento de las personas cuya voz se envíe. En ambos canales, hablar por el micrófono no inicia una consulta de Auto.

El anillo de Sistema conserva hasta 15 s en RAM mientras Audio está habilitado. Se alinea con el margen de Whisper, normalmente 384 ms y hasta 1 280 ms ante un indicio débil. La ventana incluye el tiempo transcurrido hasta el disparo. Una intervención larga o una transcripción lenta pueden desplazar el inicio. Nunca se rellena una consulta ya vencida con audio posterior. Desactivar Audio vacía el anillo e invalida rangos anteriores. El clip pendiente de la interfaz caduca a los 65 s.

Con privacidad pausada no se autoriza ningún envío nuevo (A12). Se descartan respuestas tardías y se detiene la sesión. La pausa no recupera lo que el proveedor ya recibió. El audio y las capturas de la sesión permanecen fuera del disco según ADR-0005. Los datos públicos de ensayo se mantienen separados de las sesiones de usuario.

### IA5. Alcance y alternativas

La selección por función permite cambiar de proveedor más adelante. Se conserva la transcripción local como ruta principal y Gemini como proveedor de respuesta. La transcripción remota es opcional. No se requiere otro clasificador en la nube. Los demás candidatos de la comparación quedan como alternativas para evaluaciones futuras. Esta decisión no aprueba ADR-0002 ni autoriza nuevas cuentas, instalaciones, grabaciones, envíos o gastos. Se conserva el presupuesto de P4 de 5 USD en total, sin ampliar autorizaciones.

### IA6. Evidencia de DRAL

Se usó audio original de [DRAL de UTEP, CC0](https://cs.utep.edu/nigel/dral/) y transcripciones de [TOPI](https://cs.utep.edu/nigel/topi/). Se excluyeron las recreaciones y los cortes de las listas de problemas. La colección ampliada incluye 190 cortes de 79 conversaciones. Se usaron 129 para entrenar, 55 para evaluar y se excluyeron seis por solapamiento. Las voces y conversaciones de entrenamiento y evaluación son disjuntas. Parte de esta prueba ya se había explorado en experimentos anteriores.

WER cuenta inserciones, omisiones y sustituciones por palabra de referencia. Cada fila compara exactamente los mismos audios. Las filas bilingües agrupan 11 cambios de idioma y 15 frases con préstamos de siete voces. Los nombres propios se puntúan aparte. Las filas de detalle están incluidas en los totales.

| Muestra | Palabras | Whisper original | Ajuste experimental |
| --- | ---: | ---: | ---: |
| Control ES | 98 | 16/98 · 16,33 % | 14/98 · 14,29 % |
| Control EN | 122 | 8/122 · 6,56 % | 8/122 · 6,56 % |
| Cambios de idioma | 145 | 25/145 · 17,24 % | 26/145 · 17,93 % |
| Préstamos en español | 198 | 33/198 · 16,67 % | 36/198 · 18,18 % |
| Bilingüe original | 343 | 58/343 · 16,91 % | 62/343 · 18,08 % |
| Bilingüe con Opus a 16 kb/s | 343 | 75/343 · 21,87 % | 75/343 · 21,87 % |
| Total original, incluidos cinco turnos de nombres | 638 | 91/638 · 14,26 % | 92/638 · 14,42 % |

Ambos ajustes modificaron la normalización final del decodificador. El de Opus incluyó copias comprimidas de 31 turnos de entrenamiento. Se conservaron 11/15 expresiones con audio original y 10/15 con Opus en ambas variantes. Comprimir los mismos 26 cortes añadió 17 ediciones al motor original. El ensayo aproxima un códec de llamada sin reproducir toda la cadena de una reunión.

En la ronda anterior de 44 cortes y 484 palabras, el ajuste de escalas Q5 pasó de 68 a 69 errores en el motor nativo. LoRA pasó de 66 a 68 en un decodificador de PyTorch distinto. En consecuencia se conservan los pesos originales. La meta de menos del 6 % sigue sin alcanzarse. En las 343 palabras bilingües harían falta 20 errores o menos.

### IA7. Idiomas y validación

La transcripción debe seguir el español y el inglés sin reiniciar la sesión. El idioma detectado por intervención es orientativo. Se pide a Gemini que conteste en el idioma de la pregunta y conserve los términos técnicos. Para una pregunta mixta se espera el idioma en el que termina.

La [prueba de inicio y separación de canales](../../prototipos/p4-local/README.md#voz-en-directo-desde-qt) comprueba el recorte. No mide la calidad de la respuesta. Para validar P4i hay que comparar a ciegas texto frente a audio en los mismos ejemplos, incluyendo preguntas omitidas, términos preservados, corrección de la solución e idioma. Se medirán por separado los falsos disparos por hora, el tiempo al texto final, el tiempo al primer token y el coste. Los objetivos de 1,5 s para transcribir y 1 s al primer token siguen siendo metas de la comparación. La pausa de detección de Auto es un intervalo distinto. P4h sigue exigiendo la verificación del proyecto indicada en IA1.
