# Gemini frente a OpenAI para Ghost

Estado de esta comparación histórica. El [ADR-0008](../adr/0008-proveedor-ia.md) cerró la elección de P4 el 2026-12-22. Whisper local transcribe y alimenta el disparador. En Auto con audio, Gemini recibe la intervención del sistema para responder. Las hipótesis y pruebas que siguen corresponden al diseño inicial.

Fuentes consultadas el 2026-12-16. Las páginas de Google (`ai.google.dev`) redirigen a `aistudio.google.com/docs/…`; las de OpenAI (`platform.openai.com/docs`) redirigen a `developers.openai.com/api/docs/…`.

- Gemini: models, live-api/live-transcribe, live-api/capabilities, live-api/session-management, pricing, terms, logs-policy, usage-policies, libraries, text-generation.
- OpenAI: models, pricing, deprecations, guides/realtime-transcription, guides/realtime-conversations, guides/speech-to-text, guides/your-data, libraries.

Algunas páginas se leyeron de forma parcial (lo indico donde importa). Todo procede de esas páginas [Doc]. Nada de esta comparación está probado todavía.

## 1. Modelos candidatos por función

| Función en Ghost | Gemini | OpenAI |
| --- | --- | --- |
| Transcripción en vivo | `gemini-transcribe-live-1` (nuevo). Anterior: `gemini-3.5-transcribe-live` | `gpt-live-transcribe` (recomendado en tiempo real). También `gpt-transcribe` (recomendado para audio grabado; admite sesiones en tiempo real) y `gpt-realtime-whisper` |
| Clasificador de eventos (proactivo) | `gemini-3.5-flash-lite`, `gemini-3.1-flash-lite` | `gpt-6-luna` |
| Respuesta principal | `gemini-3.8-flash` | `gpt-5.4-mini`, `gpt-6-luna` |
| Modelo de voz conversacional (alternativa, no previsto) | `gemini-live-1`: **solo audio** como salida | `gpt-realtime-2.1` / `-mini`: **admite salida solo texto** (`output_modalities: ["text"]`) |

Modelos de OpenAI ya retirados o en retiro: `gpt-4o-transcribe` y `gpt-4o-mini-transcribe` (27-feb-2027), `gpt-realtime` y `gpt-realtime-mini` (20-ene-2027), `gpt-5-mini` y `gpt-5-nano` (retirados el 11-dic-2026). Una ventaja que no esperaba de OpenAI: su modelo de voz en tiempo real sí puede responder solo con texto, cosa que Gemini Live no permite.

## 2. Audio en tiempo real

| Aspecto | Gemini `gemini-transcribe-live-1` | OpenAI `gpt-live-transcribe` |
| --- | --- | --- |
| Transporte | WebSocket (Live API, `BidiGenerateContent`) | WebSocket `wss://api.openai.com/v1/realtime?intent=transcription` (WebRTC para navegador) |
| Formato de entrada | PCM 16 bits, **16 kHz** u 8 kHz, mono, bloques de ~100 ms | PCM16 mono **24 kHz** (no encontré mención de 16 kHz) |
| Parciales | `interim_input_transcription` ("hipótesis parciales especulativas") | eventos `…input_audio_transcription.delta` |
| Final | `input_transcription` cuando el hablante hace pausa | `…input_audio_transcription.completed` |
| Detección de voz (VAD) | Automática por defecto; también híbrida y manual | **No admite VAD de servidor** con este modelo: VAD en el cliente y `input_audio_buffer.commit` manual |
| Control de latencia | No documentado | `transcription.delay`: minimal…xhigh |
| Duración de sesión | **10 minutos** (hay que rotar) | 60 min documentado para sesiones de voz; no confirmado para transcripción |
| Diarización | No en vivo | No en tiempo real |
| Marcas de tiempo por palabra | No | No |
| Vocabulario | Hasta 1.000 términos (`custom_vocabulary`) | `prompt` y `keywords` |
| Cifras de latencia publicadas | Ninguna ("low-latency") | Ninguna |

### Español de México

- Gemini lista `es-419` (Latinoamérica) y `es-US`. No existe `es-MX`. Detección automática si no se indica idioma.
- OpenAI usa códigos ISO 639-1 (`es`), sin variante regional. No encontré una declaración explícita de calidad para español.
- Ninguno publica métricas para español mexicano. **Solo una prueba con grabaciones propias lo resolverá.**

## 3. Comprensión de contexto, modos reactivo y proactivo

La documentación no permite comparar la calidad de comprensión: ambos ofrecen modelos de texto con streaming y salida estructurada (JSON). Las diferencias relevantes son operativas:

- **Proactivo:** necesita un clasificador barato y rápido en cada turno final de "ellos". Los candidatos son `gemini-3.5-flash-lite` frente a `gpt-6-luna`. Se decide midiendo precisión, falsos positivos y latencia con transcripciones etiquetadas.
- **Reactivo:** prioriza calidad y tiempo hasta el primer token. Candidatos: `gemini-3.8-flash` frente a `gpt-5.4-mini`.
- **Quick Response:** es una segunda generación concurrente con contexto compartido. Lo que importa es el tiempo hasta el primer token con contexto en caché y que dos flujos simultáneos no se bloqueen. Ninguno de los dos publica cifras.

## 4. Costos

### Precios publicados (USD)

| Concepto | Gemini | OpenAI |
| --- | --- | --- |
| Transcripción en vivo | `gemini-transcribe-live-1`: entrada 0,0038/min + salida 0,0026/min = **0,0064/min** | `gpt-live-transcribe`: **0,017/min**. `gpt-transcribe`: **0,0045/min** |
| Clasificador | `gemini-3.5-flash-lite`: 0,30 entrada / 2,50 salida por 1M (Flex: 0,15 / 1,25) | `gpt-6-luna`: 0,10 / 0,50 por 1M (caché 0,01) |
| Respuesta | `gemini-3.8-flash`: 0,75 / 3,75 por 1M **hasta el 31-dic-2026; 1,50 / 7,50 desde el 1-ene-2027** | `gpt-5.4-mini`: 0,75 / 4,50 por 1M (caché 0,075) |

### Estimación por hora (hipótesis de uso, no medida)

Supuestos: reunión de 60 min; transcripción continua de dos flujos (con VAD el costo baja en proporción al silencio); 120 turnos/h al clasificador (1.500 tokens de entrada y 50 de salida cada uno); 20 respuestas/h (6.000 tokens de entrada y 300 de salida cada una); sin caché.

| Partida | Gemini | OpenAI (`gpt-live-transcribe`) | OpenAI (`gpt-transcribe`) |
| --- | --- | --- | --- |
| Transcripción, 1 flujo | 0,38 | 1,02 | 0,27 |
| Transcripción, 2 flujos | 0,77 | 2,04 | 0,54 |
| Clasificador | 0,07 | 0,02 | 0,02 |
| Respuestas | 0,23 (precio 2027) | 0,12 | 0,12 |
| **Total, 2 flujos** | **~1,07** | **~2,18** | **~0,68** |

Lectura: la transcripción domina el costo. `gpt-transcribe` es la opción más barata, aunque OpenAI lo recomienda para audio grabado: su latencia en tiempo real es una incógnita. El texto cuesta menos con OpenAI. Las cifras cambian con el uso real, así que P4 debe medir tokens y minutos.

## 5. Privacidad

| Aspecto | Gemini | OpenAI |
| --- | --- | --- |
| Nivel gratuito | Usa el contenido para mejorar productos; revisión humana posible. **Inaceptable para audio de reuniones** | No aplica (API de pago) |
| Entrenamiento (pago) | No usa prompts ni respuestas para mejorar productos | No entrena con datos de la API salvo que optes por ello |
| Retención por abuso | 55 días (usage-policies) | Hasta 30 días; `/v1/realtime`: 30 días; `/v1/audio/transcriptions`: sin retención |
| Registros del desarrollador | Activados por defecto en proyectos creados desde el 26-oct-2026; se pueden desactivar; retención configurable de 7 a 55 días | Responses: 30 días de estado si `store=true` |
| Retención cero (ZDR) | No encontrada en las páginas leídas | Disponible con aprobación previa; `/v1/realtime` es elegible |

Conclusión provisional: OpenAI documenta un control de retención más fino (ZDR, transcripción sin retención en el endpoint de archivos). Con Gemini hay que desactivar los registros del proyecto y aceptar 55 días de retención por abuso.

## 6. Integración con Rust

| Aspecto | Gemini | OpenAI |
| --- | --- | --- |
| SDK oficial en Rust | No (Python, JS/TS, Go, Java, C#) | No (TS/JS, Python, .NET, Java, Go, Ruby); `async-openai` es comunitario |
| Transcripción | WebSocket JSON con audio en base64 | WebSocket JSON con audio en base64 |
| Texto en streaming | HTTP con streaming (la documentación actual usa la Interactions API) | Responses API con eventos SSE |
| Rotación de sesión | Obligatoria cada 10 min | Probablemente innecesaria en una reunión de una hora (por confirmar) |
| Remuestreo | No (16 kHz nativo en PipeWire) | Pedir 24 kHz a PipeWire |
| VAD | El del servidor basta; el local ahorra costo | **VAD local obligatorio** con `gpt-live-transcribe` |

En ambos casos el cliente Rust se escribe a mano con `tokio-tungstenite` y `reqwest`. Son unos pocos cientos de líneas por proveedor, lo que encaja con la interfaz de proveedores (ADR-0002).

## 7. Limitaciones comunes

- Ninguno distingue hablantes en vivo: la separación "ellos/yo" la dan los dos flujos de PipeWire, no el proveedor.
- Ninguno publica latencias. Toda cifra tendrá que salir de P4.
- Con altavoces, el eco hace que el flujo "yo" contenga a "ellos" (P2a). Eso afecta a ambos proveedores por igual.

## 8. Combinaciones posibles

La interfaz de proveedores permite separar funciones: por ejemplo, transcripción con Gemini y texto con OpenAI, o al revés. No hay razón técnica para casarse con un único proveedor. El costo es tener dos claves y dos políticas de datos.

## 9. Pruebas antes de decidir (P4)

| # | Prueba | Métrica | Criterio orientativo |
| --- | --- | --- | --- |
| P4a | Corpus de 20–30 min de español mexicano: reuniones simuladas con consentimiento y audio con jerga técnica. Mismo corpus para todos los modelos | WER (tasa de error por palabra), errores en términos técnicos | Comparación relativa |
| P4b | Latencia de transcripción: reproducir el corpus en tiempo real | Tiempo hasta el primer parcial y del fin de la frase hasta el final | Objetivo hipotético: final < 1,5 s |
| P4c | Estabilidad: sesión de 60 min, rotación (Gemini) y reconexión forzada | Huecos o duplicados en la transcripción | Sin pérdida de texto |
| P4d | Clasificador: 100–200 turnos etiquetados a mano (pregunta dirigida a mí / no dirigida / continuación) | Precisión, exhaustividad, falsos positivos por hora, latencia | Pocos falsos positivos antes que exhaustividad |
| P4e | Respuesta reactiva y Quick Response concurrentes | Tiempo hasta el primer token con 1 y 2 generaciones simultáneas | Objetivo hipotético: < 1 s |
| P4f | Costo real: registrar minutos y tokens de cada prueba | USD por hora | Contrastar con la tabla de la sección 4 |
| P4g | Calidad de respuestas: evaluación ciega de 30 respuestas por modelo | Puntuación 1–5 por relevancia y brevedad | Comparación relativa |

Todas pasan por la interfaz de proveedores: un mismo arnés de pruebas cambia de proveedor por configuración.

## 10. Anthropic (clasificador y respuesta)

Añadido el 2026-12-19 como candidato de IA2 en el [ADR-0008](../adr/0008-proveedor-ia.md). Fuentes consultadas ese día: `platform.claude.com/docs/en/about-claude/pricing` y `platform.claude.com/docs/en/manage-claude/api-and-data-retention` [Doc]. Nada está probado.

**Sin transcripción.** Anthropic no aparece como candidato de transcripción: la página de precios no lista ningún servicio de voz a texto. Si se elige, va combinado con otro proveedor de transcripción (sección 8).

| Función en Ghost | Modelo | Entrada / salida por 1M | Lectura de caché por 1M |
| --- | --- | --- | --- |
| Clasificador | `claude-haiku-5-5` | 0,10 / 0,50 (prompts de hasta 100 000 tokens; por encima, 0,50 / 2,50) | 0,01 |
| Respuesta | `claude-sonnet-5-5` | 2 / 10 | 0,10 |

La escritura en caché cuesta 1,25 veces la entrada (5 minutos) o 2 veces (1 hora). El procesamiento por lotes no sirve en Ghost, que necesita respuestas en vivo. Con `inference_geo: "us"` los precios suben un 10 %.

| Aspecto de privacidad | Anthropic |
| --- | --- |
| Nivel gratuito | No existe: la API es de pago desde el primer uso |
| Entrenamiento | Los datos retenidos no se usan para entrenar sin permiso expreso |
| Retención por defecto | Prompts y respuestas no se retienen por defecto. La excepción son los "Covered Models" (Fable y Mythos), que exigen 30 días; Haiku y Sonnet no lo son |
| Retención por seguridad | Si los sistemas automáticos marcan una conversación, puede conservarse hasta 2 años, incluso con ZDR |
| Retención cero (ZDR) | Por organización, activada por el equipo de cuentas de Anthropic. Cubre la API de mensajes; quedan fuera la ejecución de código, Managed Agents y las versiones recientes de búsqueda y lectura web |

Las tres funciones que Ghost usaría (streaming por SSE, salida JSON estructurada con `output_config.format` y entrada de imágenes para las capturas) están en la API de mensajes.

Conclusión provisional: pasa IA1 en lo documentado. Para el texto de la reunión, su política por defecto es más estricta que la de los otros dos (sin retención de contenido salvo marca de seguridad). Su precio de clasificador coincide con `gpt-6-luna` y su modelo de respuesta es más caro que `gemini-3.8-flash` y `gpt-5.4-mini`; P4e y P4g dirán si la calidad o la latencia lo compensan.
