# Selección experimental de transcripciones bilingües

Experimento local aislado del panel y de la captura en vivo. El binario normal excluye las dos modificaciones mediante GHOST_PARES_WHISPER. El selector se entrena sobre señales de Whisper Large V3 Turbo Q5. Los pesos de Whisper permanecen congelados.

## Datos y método

169 turnos originales de [DRAL](https://cs.utep.edu/nigel/dral/) con audio CC0 y [referencias TOPI](https://cs.utep.edu/nigel/topi/). Se excluyen las recreaciones y las referencias marcadas como malas. El motor recibe únicamente PCM. Cada turno se procesa por separado, sin historial. Los cortes no simulan la compresión de una reunión.

- A usa el motor bilingüe local sin reintento asistido.
- B reutiliza el idioma detectado (inglés o español por defecto) con una pista bilingüe fija, sin marcas temporales ni incremento de temperatura.
- La regresión ridge aprende con las diferencias de confianza, longitud, desacuerdo e idioma. Predice las ediciones ahorradas más dos puntos por expresión recuperada, con penalización equivalente por pérdida. El objetivo se limita a ±4. Se conserva A si la ventaja estimada de B no supera 0,5, si B queda vacía o si ambas coinciden.
- modelo.json se ajustó con 63 turnos nuevos y 82 históricos. Hubo 42 pares distintos para aprender. Los otros 24 turnos proceden de seis voces y conversaciones ajenas al ajuste. Para evaluar cada turno histórico se vuelve a entrenar excluyendo tanto su hablante como su conversación. La reserva histórica ya se usó en experimentos anteriores.
- Elegimos el margen tras examinar los préstamos y ajustamos el rescate tras ver un fallo de validación. Estos resultados son exploratorios. Hace falta otra muestra independiente antes de activar cambios.

## Resultados

WER agregado por palabras, con la normalización de medir_dialogos.py. Cada celda indica ediciones y porcentaje. La última columna usa la referencia para elegir la mejor hipótesis completa en cada turno, algo imposible en vivo.

| Grupo | Palabras | A original | B con rescate | Selector con rescate | Mejor de las dos con rescate |
|---|---:|---:|---:|---:|---:|
| 35 frases con anglicismos | 372 | 67 (18,01 %) | 59 (15,86 %) | 60 (16,13 %) | 54 (14,52 %) |
| 15 turnos mixtos históricos | 198 | 33 (16,67 %) | 35 (17,68 %) | 31 (15,66 %) | 31 (15,66 %) |
| 24 turnos nuevos ES y EN | 220 | 24 (10,91 %) | 11 (5,00 %) | 19 (8,64 %) | 9 (4,09 %) |

En las 35 frases, A conservó 27 expresiones completas, B conservó 26 y el selector 28. En siete faltaban en ambas. Con margen cero el selector conservaba 26 y cometía 58 errores. Se priorizó la conservación de anglicismos. En las 24 intervenciones nuevas, A con rescate ya logra 19 errores. El selector conservador no añade mejora ahí. El 5 % de B en ese grupo no se reproduce en las frases mixtas.

Si Silero rechaza el turno y el pico normalizado está en [0,002, 0,10), se repite solo el detector con ganancia ×4 y 200 ms de silencio final. Whisper sigue recibiendo el PCM original. Pasaron de 167 a 168 los turnos detectados de 169. ES_097_6 recuperó sus cinco palabras y EN_103_5 siguió sin detectar. Con amplitud dividida entre ocho pasaron de 157 a 165. Ninguna de 125 señales sintéticas de control activó la detección. Falta medir ruido real y el detector anterior al motor en vivo.

Se reutilizaron los 167 pares ya aceptados y se volvieron a ejecutar los dos rechazados. La mediana de las dos pasadas fue 2,24 s y el percentil 95 fue 5,03 s en 168 turnos aceptados. Incluye arranque de inferencia y excluye la espera de fin de voz y la respuesta de Gemini.

## Reproducción desde p4-local

Se requiere NumPy, whisper.cpp compilado con Vulkan, los modelos locales de Ghost y el directorio DRAL con fragments-short.csv, ES.txt, EN.txt, ES.bad, EN.bad y clips/ID.wav en PCM mono de 16 bits a 16 kHz. Los identificadores están en particiones.txt, ../dral-47.txt y ../dral-prestamos.tsv respecto a este documento. Usar nombres de salida nuevos.

```bash
bash selector/compilar.sh
python3 -B selector/prueba.py
python3 -B selector/prueba_vad.py /ruta/dral
GHOST_RESCATE_VOZ_BAJA=1 python3 -B selector/extraer.py /ruta/dral pares.jsonl
python3 -B selector/entrenar.py /ruta/dral pares.jsonl modelo-nuevo.json
```

Para comparar sin rescate, repetir la extracción con GHOST_RESCATE_VOZ_BAJA=0. El JSONL conserva identificadores, señales, recuentos y tiempos. El modelo solo contiene parámetros y nombres de señales. No se guardan hipótesis ni copias de audio.

## Comprobación adicional con 15 préstamos

Ajusté otro selector con 119 turnos de los que 28 tenían hipótesis distintas. Excluí del ajuste las voces y conversaciones de prueba. Evalué los nueve turnos de reserva de dral-prestamos.tsv y seis más de DRAL (ES_075_15, ES_088_3, ES_102_19, ES_085_4, ES_085_5 y ES_085_10), sin rescate de volumen. Esta muestra es distinta del grupo de 15 turnos mixtos históricos de la tabla, aunque ambos sumen 198 palabras. Los nueve turnos de reserva ya se habían examinado.

| Variante | Ediciones | WER | Expresiones completas |
|---|---:|---:|---:|
| A original | 33 | 16,67 % | 11/15 |
| B con pista fija | 31 | 15,66 % | 10/15 |
| Selector | 35 | 17,68 % | 11/15 |

El selector solo cambió ES_088_3 y añadió dos errores. La pista fija perdió una expresión en ES_085_9. En cuatro turnos ninguna hipótesis conservó el préstamo. Mantengo A en vivo. El modelo de siete coeficientes de este directorio corresponde al experimento anterior.
