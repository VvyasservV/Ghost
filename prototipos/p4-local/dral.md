# Conversación espontánea en español e inglés

[DRAL de UTEP](https://cs.utep.edu/nigel/dral/) está dedicado al dominio público mediante CC0. Se seleccionaron únicamente intervenciones originales marcadas OG, sin recreaciones, y se excluyeron los archivos señalados en las listas problemáticas de [TOPI](https://cs.utep.edu/nigel/topi/). Las referencias provienen de las transcripciones publicadas por TOPI. No se generaron con el motor que se evalúa. No consta una segunda auditoría independiente de cada palabra.

La muestra de desarrollo incluye 47 turnos breves de 40 conversaciones y 27 identificadores únicos de hablante. Se eligieron por su contenido antes de medir las salidas. Hay expresiones coloquiales, pausas, repeticiones y palabras truncadas. Los turnos monolingües tienen el mismo peso por palabra que los mixtos. Se normalizan mayúsculas y puntuación con medir_dialogos.py. Se cuentan las vacilaciones escritas en la referencia.

- Español, 16 cortes. Las etiquetas dialectales incluyen El Paso/Juárez (11), Chihuahua (3), Guanajuato (1) y California (1).
- Inglés, 16 cortes. Todos tienen etiqueta El Paso.
- Mezcla, 15 cortes de ocho conversaciones. Seis parten del español y nueve del inglés. Incluyen conectores, préstamos y frases breves del otro idioma. La etiqueta mixta es una clasificación de esta evaluación. No se consideró suficiente un nombre propio aislado.

Los clips se procesaron individualmente sin comunicar al modelo el idioma de referencia. La media mide el procesamiento por corte, incluida la red en las APIs. Quedan fuera la espera de silencio y la interfaz. Los resultados no evalúan el seguimiento de una conversación continua ni permiten generalizar a otros acentos.

## Resultados

| Motor | Español (177) | Inglés (167) | Mezcla (198) | Total (542) | Media |
|---|---:|---:|---:|---:|---:|
| Local automático | 12,43 % | 4,79 % | 16,67 % | 63/542 (11,62 %) | 1370 ms |
| Local completo | 11,30 % | 4,79 % | 18,18 % | 64/542 (11,81 %) | 2447 ms |
| Local completo con contexto bilingüe | 9,04 % | 5,39 % | 18,18 % | 61/542 (11,25 %) | 2469 ms |
| Deepgram Nova-3 multi | 10,17 % | 7,19 % | 17,17 % | 64/542 (11,81 %) | 639 ms |
| Groq Turbo (42/47) | 13,56 % | 3,59 % | incompleto | sin calcular | — |

Groq devolvió HTTP 429 al llegar al corte 43 y de nuevo al reintentar. El contexto experimental añade a motor.cpp tras p.language la línea siguiente y usa el modo preciso.

```cpp
p.initial_prompt = "Hola, ¿cómo estás? I speak English and Spanish. A veces cambio de idioma, you know?";
```

La frase final de esa pista coincide con una expresión del conjunto. El ensayo es exploratorio. Al elegir retrospectivamente la salida completa con menos ediciones de cada turno entre los cuatro motores con cobertura completa, todavía quedan 38 ediciones (7,01 %). El objetivo estricto exige como máximo 32. No se cambió Ghost.

## Repetición del control local

En una carpeta de datos colocar fragments-short.csv y los WAV de dral-47.txt dentro de clips/ desde [DRAL](https://huggingface.co/datasets/jonavila/DRAL/tree/6a5386cf72d2a148a3d1e7db841bf02cbfa0ed40) (subcarpeta fragments-short). Guardar las transcripciones ES_transcripts.txt y EN_transcripts.txt de TOPI como ES.txt y EN.txt, y las listas ES_problematic.txt y EN_problematic.txt como ES.bad y EN.bad. Con el motor compilado, desde prototipos/p4-local ejecutar

```bash
python3 -B evaluar_dral.py /ruta/datos --verificar
python3 -B evaluar_dral.py /ruta/datos --modo auto
python3 -B evaluar_dral.py /ruta/datos --modo preciso
```
