# Anglicismos en conversación espontánea

Se usaron 35 intervenciones originales en español de [DRAL, Universidad de Texas en El Paso](https://cs.utep.edu/nigel/dral/), audio CC0 y [referencias de TOPI](https://cs.utep.edu/nigel/topi/). El motor recibe el PCM sin conocer el término, el texto esperado ni el idioma de referencia. No se usaron reuniones privadas.

El manifiesto dral-prestamos.tsv identifica una expresión por turno. La métrica de conservación exige la secuencia de palabras completa y contigua tras la normalización de medir_dialogos.py. Por ejemplo, «lab» no coincide con «laboratorio». WER cuenta todas las inserciones, sustituciones y omisiones de la frase, incluso las ajenas al anglicismo. Para bajar del 6 % sobre 372 palabras hay que cometer como máximo 22 ediciones.

Son 26 cortes de desarrollo (253 palabras) y 9 de reserva (119 palabras), separados por conversación. Hay hablantes compartidos y la reserva ya se consultó al comparar variantes. Se trata de resultados exploratorios, sin garantía de generalización. No se excluyeron muletillas ni frases difíciles. Todos los turnos contienen al menos un préstamo o una expresión inglesa, así que este conjunto por sí solo no detecta si se está introduciendo inglés en frases que carecían de él. Se usa dral-47.txt como control adicional.

## Reproducción

Seguir la preparación de [DRAL](dral.md) y añadir en clips/ los WAV indicados en la segunda columna del manifiesto. Desde prototipos/p4-local, con los pesos y el motor local instalados, ejecutar

```bash
python3 -B prueba_prestamos.py
python3 -B evaluar_prestamos.py /ruta/dral --verificar
python3 -B evaluar_prestamos.py /ruta/dral
```

El evaluador admite --motor para un ejecutable experimental compatible con el protocolo local. Nunca abre la red ni escribe hipótesis, audio o claves. La comparación de servicios externos se realizó aparte con grabaciones públicas.

## Resultados sobre los mismos 35 cortes

| Motor o variante | Ediciones | WER | Expresiones conservadas |
|---|---:|---:|---:|
| Whisper Turbo Q5 actual | 67 | 18,01 % | 27/35 |
| Pista ES/EN solo al reintentar | 66 | 17,74 % | 27/35 |
| Pista ES/EN desde el primer intento | 59 | 15,86 % | 26/35 |
| Sin marcas de tiempo ni pista, temperatura fija | 67 | 18,01 % | 27/35 |
| Español fijo con margen acústico | 68 | 18,28 % | 26/35 |
| Margen de silencio, temperatura fija | 74 | 19,89 % | 25/35 |
| Whisper al 82 % de velocidad | 86 | 23,12 % | 26/35 |
| Ganancia limitada antes de transcribir | 74 | 19,89 % | 26/35 |
| Deepgram Nova-3 multilingüe | 80 | 21,51 % | 21/35 |
| Groq Large V3 con español fijo | 60 | 16,13 % | 25/35 |
| Qwen3-ASR 0.6B local | 70 | 18,82 % | 23/35 |
| Borrador local y segunda escucha de Gemini 3.5 Flash-Lite | 63 | 16,94 % | 27/35 |

El mínimo retrospectivo al elegir entre las salidas completas de cada turno fue de 37 ediciones. La selección necesita la referencia y no está disponible durante una conversación. No es una cota para otros modelos.

## Interpretación

Con GHOST_REINTENTO_BILINGUE=1, el modo automático de whisper.cpp usa una pista bilingüe fija solo si la primera detección ya requería repetir. La primera pasada y las consultas normales conservan el comportamiento previo. La opción está desactivada por defecto. En los 47 turnos de control pasó de 63 a 61 ediciones. En los 35 préstamos pasó de 67 a 66 sin cambiar la conservación de las expresiones. La mejora es pequeña y no se han reentrenado los pesos.

La variante con pista desde el primer intento redujo las ediciones a 59 pero perdió una expresión inglesa. El ensayo externo con Gemini revisaba el borrador para transcribirlo. La nueva función Auto con audio responde a la consulta directamente y requiere evaluar la corrección de la respuesta por separado.
