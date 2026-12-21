# Voz pública de referencia

Se usó [Common Voice 17, conjunto test de habla leída, CC0](https://huggingface.co/datasets/fsicoli/common_voice_17_0). Cada corte tiene al menos tres votos positivos registrados, ninguno negativo, al menos seis palabras, sin cifras y entre 1 y 10 segundos. Se excluyeron las etiquetas con varios acentos separados por coma por el [aviso de Mozilla](https://community.mozilladatacollective.com/common-voice-v28/). Las etiquetas de acento de la primera muestra están vacías. Los votos reflejan revisión comunitaria. No se verificó individualmente cada voto ni se puede establecer cobertura regional o ausencia de solapamiento con datos de entrenamiento.

Se tomaron por orden de archivo 24 identificadores distintos de hablante por idioma. La primera mitad se usó para comparar servicios y la segunda para comprobar el resultado local con otras voces. Se alternan español e inglés entre frases. No mide cambios de idioma dentro de una frase, muletillas ni diálogo espontáneo. El WER incluye sustituciones, omisiones e inserciones. La media por consulta excluye la espera entre peticiones y la segmentación en vivo.

## Resultados por muestra

| Muestra | Motor | Español | Inglés | WER total | Media |
|---|---|---:|---:|---:|---:|
| A | Local automático | 17,17 % | 8,13 % | 27/222 (12,16 %) | 1261 ms |
| A | Local completo | 5,05 % | 8,94 % | 16/222 (7,21 %) | 2039 ms |
| A | Groq Turbo | 6,06 % | 8,94 % | 17/222 (7,66 %) | 598 ms |
| A | Deepgram Nova-3 multi | 29,29 % | 15,45 % | 48/222 (21,62 %) | 855 ms |
| A | Groq Large V3 | 5,05 % | 10,57 % | 18/222 (8,11 %) | 593 ms |
| B | Local automático | 28,93 % | 4,13 % | 40/242 (16,53 %) | 1315 ms |
| B | Local completo | 14,88 % | 5,79 % | 25/242 (10,33 %) | 2061 ms |

En los 48 cortes, el modo completo baja de 67 a 41 ediciones sobre 464 palabras. En español baja de 52 a 23 y en inglés sube de 15 a 18. No se cambió el valor predeterminado.

## Repetición local

En una carpeta de datos, guardar transcript/es/test.tsv y transcript/en/test.tsv del repositorio citado como es.tsv y en.tsv. Guardar los primeros 83886080 bytes de audio/es/test/es_test_0.tar y audio/en/test/en_test_0.tar como es.big y en.big. Con ffmpeg y el motor local compilado, ejecutar desde prototipos/p4-local.

```bash
python3 -B voz_publica.py /ruta/datos
python3 -B voz_publica.py /ruta/datos --completa
python3 -B voz_publica.py /ruta/datos --reserva
python3 -B voz_publica.py /ruta/datos --reserva --completa
```

El archivo common-voice-17.txt fija el orden de las muestras. El evaluador local no realiza peticiones externas.
