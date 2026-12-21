# Comparación de transcripción por fragmento

Usamos los 36 cortes de voz y las 470 palabras de [la evaluación local](precision.md). El WER suma sustituciones, inserciones y omisiones y divide por el total de palabras. El objetivo de menos del 6 % admite hasta 28 ediciones. Esta muestra de desarrollo incluye solo cinco cortes mixtos. La prueba con cortes fijos deja fuera la detección del final de turno y los silencios sin voz.

## Reproducción

Desde este directorio, con el entorno de medir_dialogos.py, ejecutar primero las pruebas locales.

```sh
python3 -B prueba_proveedores.py
```

El comparador acepta gemini, gemini35, deepgram, groq, groq-turbo, cloudflare, deepseek y openai. Cada ejecución consulta solo un proveedor. Las pruebas simuladas verifican el formato y la lectura de respuestas. Falta validar cada servicio con su cuenta y cuota.

Para guardar una clave, sustituir deepgram por el proveedor. Groq comparte clave entre las dos variantes. Cloudflare necesita también su identificador en cloudflare-id. Gemini usa el llavero del panel.

```sh
secret-tool store --label='Ghost Deepgram' servicio ghost proveedor deepgram
```

El primer comando siguiente envía voz sintética. El segundo envía la muestra real y requiere autorización de los participantes. Ambos pueden consumir saldo. El comparador imprime métricas sin guardar las voces ni las transcripciones.

```sh
python3 -B comparar_api.py deepgram
python3 -B comparar_api.py deepgram --enviar-36-autorizados
```

## Resultados

La media local mide el motor cargado. Para la API se incluye el tiempo de red y de reintentos, excluyendo las pausas entre solicitudes. Las medidas corresponden a una pasada.

Gemini 3.1 Flash-Lite acumuló cuatro fallos seguidos en solicitudes individuales. La prueba exploratoria con seis audios por solicitud solo completó dos lotes de seis. Gemini 3.5 Flash-Lite completó los seis lotes agrupados con 420 ediciones (89,36 %). Se descartó agrupar porque las respuestas mezclaban segmentos.

| Motor por corte | Español | Inglés | Mixto | Global | Media |
|---|---:|---:|---:|---:|---:|
| Whisper Turbo Q5 local | 26,85 % | 29,08 % | 29,31 % | 132/470 (28,09 %) | 2,09 s |
| Gemini 3.5 Flash-Lite | 92/216 (42,59 %) | 65/196 (33,16 %) | 15/58 (25,86 %) | 172/470 (36,60 %) | 3,05 s |

Se reanudó desde el corte 12 tras una interrupción. El corte 27 falló con HTTP 503 y se repitió aparte. La media incluye reintentos internos de cada llamada satisfactoria y excluye la llamada fallida anterior del corte 27. Se verificaron los 36 índices únicos. La ventaja en mixto equivale a dos ediciones.

Mantener Whisper local por precisión global, tiempo medio y ausencia de cargos por minuto. En esa ronda faltaban las credenciales de los demás proveedores. No se estimó la factura de Gemini.

## Segunda ronda con cortes fijos

Se compilaron dos variantes temporales de motor.cpp con el mismo modelo Turbo Q5 y se ejecutó medir_dialogos.py con --real --sin-sinteticos. El motor instalado quedó intacto.

| Variante | Español | Inglés | Mixto | Global | Media | p95 |
|---|---:|---:|---:|---:|---:|---:|
| WHISPER_SAMPLING_BEAM_SEARCH con beam_size = 5 | 26,85 % | 37,24 % | 27,59 % | 147/470 (31,28 %) | 1919 ms | 3969 ms |
| Greedy con temperature_inc = 0 y suppress_nst = true | 26,85 % | 29,08 % | 29,31 % | 132/470 (28,09 %) | 1950 ms | 3869 ms |

Ambas acertaron el idioma de 30 de los 31 cortes monolingües. La segunda iguala el error de referencia. La diferencia de tiempos entre pasadas únicas requiere repetición antes de cambiar la configuración.

Se volvió a intentar Gemini 3.1 Flash-Lite individualmente. Hubo 12 respuestas válidas en los primeros 16 cortes, tres tiempos de espera agotados y un HTTP 503. Se detuvo al cuarto fallo acumulado. Se omite el WER por cobertura incompleta.

## Tercera ronda con Deepgram y Groq

Las tres rutas y el control local completaron los mismos 36 cortes (298,54 s de voz, 470 palabras). Los tiempos excluyen el intervalo entre consultas impuesto por el comparador y la detección del final de turno. Los p95 de red son aproximados por redondeo. Los modelos se midieron en momentos distintos.

| Motor | Español | Inglés | Mixto | WER | Errores | Media | p95 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Whisper Turbo Q5 local | 26,85 % | 29,08 % | 29,31 % | 28,09 % | 132 | 1773 ms | 3541 ms |
| Groq Whisper Large V3 Turbo | 25,00 % | 33,16 % | 29,31 % | 28,94 % | 136 | 900 ms | 2070 ms |
| Groq Whisper Large V3 | 27,31 % | 32,65 % | 31,03 % | 30,00 % | 141 | 608 ms | 880 ms |
| Deepgram Nova-3 multi | 34,72 % | 34,18 % | 41,38 % | 35,32 % | 166 | 844 ms | 1190 ms |

Groq Turbo mejora en 6 cortes, empata en 26 y empeora en 4 frente al control. La diferencia global es pequeña y la muestra procede de una sola conversación. Los cuatro motores cometen algún error en 33 cortes. Incluso eligiendo a posteriori la salida completa con menos errores por corte se obtienen 120/470 (25,53 %).

Revisar el índice 20 (20:21,62 a 20:30,74 de la grabación). Hay 10 palabras de referencia, 21 en la salida local y de 15 a 16 ediciones en los cuatro motores. Verificar la cobertura de la referencia antes de atribuir la discrepancia al motor. Se conservó íntegro en las métricas.

Con el [mínimo de Groq](https://console.groq.com/docs/speech-to-text) de 10 s por archivo, cada modelo suma 360 s facturables. A tarifa publicada de pago equivaldrían a 0,004 USD para Turbo y 0,0111 USD para Large V3. El cargo efectivo depende del plan. Se mantiene el motor local por precisión global y ausencia de cargos de API. Cloudflare, DeepSeek y OpenAI siguen pendientes.

## Límites de la referencia de la llamada

Revisión del 2026-12-21. La referencia de los 36 cortes contiene contracciones sin apóstrofo («dont»), erratas y bordes que no coinciden con el recorte, y todo eso cuenta como error. Se volvió a medir una salida de Whisper Turbo Q5 con contexto completo y sin texto inicial, ignorando los acentos.

| Grupo | Original | Contracciones igualadas | Sin palabras de más en los bordes |
|---|---:|---:|---:|
| Español | 12,0 % | 12,0 % | 11,1 % |
| Inglés | 30,6 % | 21,4 % | 11,2 % |
| Mixto | 22,4 % | 22,4 % | 20,7 % |
| Total | 21,1 % | 17,3 % | 12,3 % |

La última columna es optimista, porque también perdona palabras inventadas en los bordes. Los porcentajes de las tablas anteriores usan la misma referencia sin esta corrección y no se han recalculado, así que pueden estar inflados y el orden entre motores podría cambiar.

En los mismos 36 cortes y los 47 de [DRAL](dral.md) se probó un texto inicial en español con vocabulario técnico. El error total subió de 15,9 % a 31,8 %. En los ejemplos revisados, Whisper tradujo al español el audio en inglés. No se usa.
