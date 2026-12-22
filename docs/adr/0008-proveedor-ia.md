# ADR-0008: proveedor de IA por función (P4)

- Estado: **propuesta, en revisión**
- Fecha: 2026-12-19
- Relacionada: ADR-0002 (puertos `Transcriber` y `Generador`, en propuesta), [comparación de proveedores](../proveedores/comparacion.md), ADR-0005 (persistencia), arquitectura v0.2 (principio 6; 2.4; A12 y A13)

## Contexto

Ghost ya detecta cuándo se comparte la pantalla y se mantiene fuera de la transmisión. Su función de copiloto, transcribir la reunión y responder, todavía no existe: el chat solo contesta preguntas locales sobre el propio Ghost.

Ya hay tres piezas escritas:

- **ADR-0002** separa el núcleo de los proveedores con puertos neutros y permite un proveedor distinto por función (transcripción, clasificador y respuesta). Sigue en propuesta.
- **La comparación de proveedores** contrasta Gemini y OpenAI con su documentación del 2026-12-16 y propone las pruebas P4a–P4g. Nada está medido.
- **ADR-0005** fija que el audio y las capturas nunca van a disco y que lo que conserve el proveedor se documenta por proveedor.

Falta decidir qué condiciones debe cumplir un proveedor antes de recibir datos, qué candidatos se prueban, qué sale exactamente del equipo y cómo se elige con los resultados. Eso es lo que propone este ADR.

## Decisiones propuestas

### IA1. Condiciones de datos, antes que cualquier otra cosa

Un proveedor solo puede recibir audio, transcripción o capturas si cumple todas estas condiciones, comprobadas en sus condiciones publicadas y anotadas en `docs/proveedores/` con fecha:

1. **API de pago** con condiciones de empresa o desarrollador. Quedan fuera los niveles gratuitos que usan el contenido para mejorar sus productos o permiten revisión humana (es el caso del nivel gratuito de Gemini, según la comparación).
2. **Sin entrenamiento** con los datos enviados, por defecto y sin tener que pedirlo.
3. **Retención documentada**, con plazo. Se prefiere retención cero o la más corta disponible.
4. **Conexión directa** con el proveedor del modelo. Las pasarelas que reenvían a otros proveedores (OpenRouter y similares) añaden un tercero que también ve los datos, así que quedan fuera salvo que el usuario las elija sabiendo esto.

Un proveedor que no pasa IA1 no entra en las pruebas con datos reales, aunque sea el más barato o el más rápido.

### IA2. Candidatos por función

Se prueban como mucho tres candidatos por función, para que P4 sea abarcable:

| Función | Candidatos | Motivo |
| --- | --- | --- |
| Transcripción en vivo | Gemini (`gemini-transcribe-live-1`), OpenAI (`gpt-live-transcribe` y `gpt-transcribe`), **local** con whisper.cpp | Los dos primeros ya están comparados. La opción local es la única con la que el audio no sale del equipo; hay que medir si el portátil la mueve en tiempo real |
| Clasificador | Gemini (`gemini-3.5-flash-lite`), OpenAI (`gpt-6-luna`), Anthropic (`claude-haiku-5-5`) | Modelos pequeños y rápidos |
| Respuesta | Gemini (`gemini-3.8-flash`), OpenAI (`gpt-5.4-mini`), Anthropic (`claude-sonnet-5-5`) | Calidad y tiempo hasta el primer token |

Los precios, la retención y la política de datos de Anthropic están en la [sección 10 de la comparación](../proveedores/comparacion.md), leídos de su documentación el 2026-12-19. Anthropic no ofrece transcripción, así que solo compite en clasificador y respuesta.

### IA3. Qué sale del equipo y qué no

| Dato | Sale | Cuándo |
| --- | --- | --- |
| Audio de los dos flujos ("ellos" y "yo") | Sí, al proveedor de transcripción | Solo con la privacidad `activa` y una transcripción configurada. Con la opción local, nunca |
| Transcripción y contexto de la sesión | Sí, a los proveedores de clasificador y respuesta | Solo con la privacidad `activa` |
| Capturas de pantalla | Sí, al proveedor de respuesta | Solo cuando el usuario pide adjuntar una, una por petición |
| Estado de captura, valoración, títulos de ventanas, PID, matriz | **Nunca** | Principio 6 de la arquitectura; pruebas A13 |
| Claves de API | Nunca salen de Secret Service hacia el núcleo | ADR-0002, regla 6 |

Con la privacidad en `pausada` no sale nada (A12).

### IA4. Desactivada hasta que el usuario elija

Sin configuración, la IA está apagada y Ghost no abre ninguna conexión. Al activarla por primera vez, el panel muestra qué proveedor recibe cada dato (la tabla de IA3 para ese proveedor) y su retención, y no envía nada hasta que el usuario confirme. Las claves las introduce el usuario y se guardan en Secret Service.

### IA5. Un proveedor por función

Se mantiene la selección por función de ADR-0002 (`[ia] transcripcion`, `clasificador`, `respuesta`). Una combinación mixta (por ejemplo, transcripción local y respuesta en la nube) es válida si cada proveedor pasa IA1.

### IA7. Conversaciones mixtas en español e inglés

Las reuniones del usuario mezclan español e inglés, a veces en la misma intervención. Ghost debe:

1. **Transcribir los dos idiomas** sin que el usuario elija uno antes. Quedan fuera los modelos solo de inglés (por ejemplo, los `.en` de Whisper) y los proveedores que obliguen a fijar el idioma de la sesión.
2. **Marcar el idioma de cada intervención** en la transcripción, para que el núcleo sepa en qué idioma le hablaron.
3. **Responder en el idioma de la pregunta:** si la pregunta dirigida al usuario llega en inglés, la sugerencia de qué decir va en inglés; si llega en español, en español. Si la pregunta mezcla los dos, se usa el idioma en el que termina.
4. **Seguir el cambio** de un idioma a otro entre intervenciones sin reiniciar la sesión.

Whisper detecta el idioma por ventana de audio, no por palabra, así que un cambio de idioma dentro de una misma frase puede salir mal transcrito. P4i lo mide.

### IA6. Cómo se elige con los resultados de P4

Para cada función, en este orden:

1. **Condiciones de datos (IA1).** Filtro: quien no pasa, queda fuera.
2. **Latencia.** Umbral: final de transcripción en menos de 1,5 s y primer token de respuesta en menos de 1 s (los objetivos hipotéticos de la comparación). Quien no lo cumple con el corpus en tiempo real queda fuera.
3. **Calidad.** WER en español de México para transcripción; precisión y falsos positivos por hora para el clasificador; evaluación ciega para la respuesta.
4. **Costo** por hora de reunión, medido.

Si la opción local cumple la latencia y su calidad queda cerca de la mejor de la nube, se prefiere la local para transcripción, porque el audio no sale del equipo. Qué es "cerca" se fija al ver los resultados, no antes.

## Pruebas (P4)

Las de la [comparación](../proveedores/comparacion.md) (sección 9, P4a–P4g), con dos cambios:

- **P4a–P4c incluyen la opción local**, medida en este portátil: uso de CPU, memoria y si aguanta dos flujos en tiempo real.
- **P4i. Cambio de idioma:** parte del corpus es una conversación mixta en español e inglés, con cambios entre intervenciones y dentro de una misma frase. Se mide el WER en cada idioma, si el idioma marcado de cada intervención es correcto y si la respuesta sugerida sale en el idioma de la pregunta.
- **P4h. Condiciones de datos:** para cada candidato, una ficha en `docs/proveedores/` con su retención, su política de entrenamiento, si ofrece retención cero y la fecha de consulta.

Todas pasan por un arnés que usa los puertos de ADR-0002, así que cambiar de proveedor es cambiar la configuración.

## Sobre el repositorio public-apis

Se revisaron las secciones de aprendizaje automático, análisis de texto y diccionarios de [public-apis](https://github.com/public-apis/public-apis), consultado el 2026-12-19. Es una lista abierta de APIs de terceros; las descripciones son de cada autor y no están verificadas.

- **Como proveedor de Ghost, casi nada sirve tal cual.** La mayoría son servicios pequeños, con niveles gratuitos o sin condiciones de datos publicadas, o pasarelas que reenvían a otros modelos. Ninguno pasaría IA1 sin revisar sus condiciones, y para audio de reuniones el riesgo no compensa.
- **Candidatos para una ronda posterior**, si pasan IA1: Mistral AI y Groq, sobre todo para transcripción o respuesta con modelos abiertos y baja latencia. No los añado a IA2 para no ampliar P4 antes de tener datos de los tres primeros.
- **Útiles como referencia**, sin enviar ningún dato del usuario: los rastreadores públicos de precios y latencias de modelos (como AI Rate Card o LLM Latency Tracker) pueden servir para contrastar las cifras de la comparación. No sustituyen la medición de P4.

## Lo que no autoriza

- Crear cuentas ni claves con ningún proveedor. Eso lo hace el usuario.
- Gastar dinero en pruebas. El presupuesto de P4 se fija aparte.
- Grabar el corpus de P4a. Requiere el consentimiento de quien aparezca en las grabaciones.
- Instalar whisper.cpp ni descargar modelos.
- Implementar los adaptadores.

## Decisiones del usuario (2026-12-19)

- **Opción local:** sí. whisper.cpp entra en P4a–P4c.
- **Presupuesto de P4:** 5 USD en total para las pruebas con proveedores en la nube.
- **Corpus:** primero se busca audio público en español de México con licencia que permita usarlo; si no hay uno adecuado, se grabará una reunión simulada con una persona que dé su consentimiento.
- **Idiomas:** las reuniones mezclan español e inglés; Ghost debe detectar el cambio y responder en el idioma de la pregunta (IA7).

El resto del ADR sigue en propuesta.

## Pendientes de la integración de Gemini (2026-12-21)

La interfaz Qt ya incluye un adaptador de Gemini, activado a mano, aunque este ADR sigue en propuesta. Falta resolver:

1. **Condiciones de datos (IA1).** Sin facturación activa en el proyecto, Google usa el contenido para mejorar sus productos, pueden leerlo revisores humanos y pide no enviar información personal. Con facturación activa no lo usa para eso. En ambos casos lo conserva 55 días para detectar abusos ([condiciones](https://ai.google.dev/gemini-api/terms) y [políticas de uso](https://ai.google.dev/gemini-api/docs/usage-policies), consultadas el 2026-12-21). Falta comprobar la facturación del proyecto del usuario; sin ella, no cumple IA1.
2. **Modelo (IA2).** El adaptador usa `gemini-3.1-flash-lite`; IA2 propone `gemini-3.5-flash-lite`.

Resuelto el 2026-12-21: el panel muestra estas condiciones y no envía nada a Google hasta que se aceptan (IA4), salvo «Auto» en Voz, que por decisión del usuario se activa al pulsarlo sin mostrar el aviso, y la clave se lee solo de Secret Service (IA3).

## Decisiones abiertas

1. **¿Se incluye la opción local (whisper.cpp) en P4?** Recomendación: sí, por ser la única que no envía audio.
2. **¿Se añade Anthropic como candidato de clasificador y respuesta?** Recomendación: sí. Su ficha de datos ya está en la comparación y pasa IA1 en lo documentado.
3. **¿Qué presupuesto tiene P4?** La comparación estima entre 0,7 y 2,2 USD por hora de reunión según el proveedor; las pruebas usan pocas horas de corpus.
4. **¿De dónde sale el corpus de P4a?** Reuniones simuladas grabadas con consentimiento, o audio público en español de México con jerga técnica.
