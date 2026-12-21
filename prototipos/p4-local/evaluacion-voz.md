# Evaluación local de transcripción bilingüe

Se usa Whisper large-v3-turbo cuantizado en Vulkan. El criterio principal es reducir errores por palabra en conversación real, revisando por separado español, inglés y tramos mixtos. Después se compara el tiempo. No se entrenaron pesos de Whisper.

## Alcance de las medidas

- La muestra de la llamada contiene 36 cortes revisados a ciegas, 470 palabras, 17 fragmentos en español, 14 en inglés y 5 mixtos. Incluye fragmentos difíciles elegidos a propósito. Se usa el mismo audio en cada configuración. La revisión no separa hablantes, por lo que se desactiva la pista de idioma previo.
- El contraste con CIEMPIESS usa un fragmento por cada uno de 20 hablantes, con 483 palabras en total. Es material de evaluación. La referencia literal incluye repeticiones y grafías fonéticas. No se usó para entrenar.
- La prueba de control usa 12 diálogos escritos y 24 turnos sintéticos generados con eSpeak NG. Incluye español de España y Latinoamérica e inglés de EE. UU., Reino Unido, Escocia y el Caribe. Contiene modismos y preguntas técnicas. El motor inicial obtuvo 6,22 % de error, 24 idiomas correctos y 909 ms de media. Son voces artificiales y el resultado no predice la calidad en llamadas reales.
- WER suma inserciones, sustituciones y omisiones y divide por el número de palabras de referencia. Se normalizan mayúsculas y puntuación y se conservan los acentos. Una sola pasada por condición. Los tiempos incluyen la tubería, el detector del motor y la inferencia con el modelo cargado. No incluyen espera del final del turno, cola de dos canales ni interfaz. Los equipos pueden cambiar de frecuencia bajo carga. Una diferencia pequeña no asegura una mejora.
- Los datos de la llamada y las transcripciones no se copian al repositorio. Los informes contienen métricas agregadas.

## Resultados

| Variante | WER llamada | Media / p95 en ms | WER CIEMPIESS | Media en ms |
|---|---:|---:|---:|---:|
| Inicial, contexto 768 | 29,15 % | 1584 / 3291 | 30,85 % | 1427 |
| Sin marcas de tiempo y una alternativa | 28,72 % | 1683 / 3526 | 10,77 % | 1283 |
| Omitir primera decodificación descartada | 29,15 % | 1745 / 3573 | 30,85 % | 1381 |
| Búsqueda en haz de tres con omisión anterior | 32,55 % | 1994 / 3865 | 19,67 % | 1536 |
| Contexto 1024 | 28,09 % | 2086 / 4198 | 10,97 % | 1616 |

| WER por idioma en la llamada | Español | Inglés | Mixto |
|---|---:|---:|---:|
| Inicial | 25,00 % | 32,14 % | 34,48 % |
| Sin marcas de tiempo y una alternativa | 25,46 % | 30,61 % | 34,48 % |
| Búsqueda en haz de tres | 28,70 % | 35,71 % | 36,21 % |
| Contexto 1024 | 26,85 % | 29,08 % | 29,31 % |

Todas las configuraciones acertaron el idioma de 30 de 31 cortes monolingües. Identificar bien el idioma no garantiza que se reconozcan las palabras. El modo de 1024 redujo cinco ediciones en el conjunto de la llamada, con 502 ms más de media. Los cinco fragmentos mixtos no bastan para generalizar.

Se activa el contexto de 1024 en el modo en vivo bilingüe. Obtuvo la menor tasa de error en la conversación de prueba. Frente a la variante sin marcas de tiempo y una alternativa, tuvo tres ediciones menos en la llamada y una más en CIEMPIESS. La diferencia es pequeña. El umbral de confianza, el modelo y los modos de laboratorio anteriores se conservan.

## Calibración y pausas

El ajuste supervisado del umbral de reintento con registros previos eligió 0,85 en toda la muestra. Redujo de 137 a 132 las ediciones en esos mismos ejemplos. Al reservar sucesivamente seis bloques cronológicos, produjo 137 errores, igual que el umbral 0,80. El cambio no demostró una mejora fuera del ajuste y se mantiene 0,80.

Se reinicia el estado recurrente de Silero al abrir cada canal. Diez ejecuciones con una misma frase sintética dieron los mismos cortes. Con una espera fija de 640 ms se dividieron 31 de los 36 tramos de la llamada. Con 768 ms se dividieron 25. Un corte dentro de un fragmento puede ser natural. El recuento por sí mismo no mide precisión. En vivo se espera 768 ms o 896 ms si hay menos de 1,28 s de voz. Se aprovechan pausas a partir de los 11 s y se mantiene el límite de 12 s.

## Repetición

Desde la raíz, con el entorno P4 local, los audios autorizados y el motor compilado, las pruebas disponibles son las siguientes.

```bash
python3 -B prototipos/p4-local/prueba_pausas.py
python3 -B prototipos/p4-local/prueba_detector.py voz-16khz-mono.wav
python3 -B prototipos/p4-local/calibrar.py
python3 -B prototipos/p4-local/medir_pausas.py
python3 -B prototipos/p4-local/medir_dialogos.py target/p4-local/motor --real --mexicano
```

El último comando admite varias rutas de motor para comparar versiones con el mismo protocolo. Sin opciones solo usa los diálogos sintéticos. Requiere ffmpeg y espeak-ng. El parámetro --real lee los 36 cortes locales y --mexicano usa la selección de CIEMPIESS de P4. Para valorar una mejora futura hace falta otra llamada independiente, con palabras corregidas y referencias del idioma por interlocutor.
