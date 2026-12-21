# Segunda evaluación de Voz

## Objetivo y método

Para bajar del 6 % de error por palabra en las 470 palabras de la llamada se admiten como máximo 28 ediciones entre sustituciones, inserciones y omisiones. También hay que comprobarlo por idioma. El WER se calcula con los cortes y las palabras de referencia fijos. No se suprimen vacilaciones de las referencias ni se elige el resultado más parecido por frase.

El banco inicial es de desarrollo. Ya sirvió para comparar configuraciones y no constituye una prueba independiente. La llamada contiene 17 tramos de español, 14 de inglés y 5 mixtos. Se compara además una selección de CIEMPIESS de 20 hablantes. Un segundo corte por hablante sirve para comprobar si se repite el efecto en español. Cambian los fragmentos, no los hablantes.

## Comparación sobre los mismos cortes

| Modelo y forma de decodificar | Español | Inglés | Mixto | Llamada | Tiempo medio del motor | CIEMPIESS |
|---|---:|---:|---:|---:|---:|---:|
| Turbo Q5 con contexto 1024, referencia anterior | 26,85 % | 29,08 % | 29,31 % | 28,09 % | 2086 ms | 10,97 % |
| Turbo Q5 sin marcas de tiempo | 25,46 % | 31,63 % | 29,31 % | 28,51 % | 1966 ms | 10,35 % |
| Turbo sin cuantización Q5 | 26,39 % | 32,14 % | 29,31 % | 29,15 % | 2259 ms | 10,97 % |
| Large v3 Q5 | 28,70 % | 34,18 % | 32,76 % | 31,49 % | 2745 ms | 10,77 % |

Los tiempos de la llamada corresponden a una pasada por condición con el modelo cargado. No incluyen la espera del silencio, el tiempo en cola ni el dibujo del resultado. Las configuraciones no se midieron simultáneamente. El equipo también ejecutaba otras tareas. Una diferencia pequeña de tiempo no basta para establecer una ventaja.

En la segunda selección de 20 cortes de CIEMPIESS se pasó de 19,10 % a 16,51 % al suprimir las marcas. En un único corte se pasó de 14 errores a uno. Los demás cortes juntos empeoraron en dos ediciones. El resultado agregado favorece esta configuración en español, pero aún hay riesgo en cambios de idioma. En inglés conservar las marcas produjo menos errores en los cortes de la llamada.

## Efecto de las pausas

La simulación inyecta PCM de 16 kHz en bloques de 32 ms. Se inicia un detector nuevo por corte independiente y se conserva el estado dentro de él. Se añaden dos segundos de silencio final para cerrar el turno. Cada turno recibe la pista de idioma que le corresponde dentro de ese corte. Se unen las hipótesis antes de medir el WER. Esto no simula el enrutamiento físico de PipeWire, el solapamiento entre fuentes ni la cola de una videollamada real.

| Espera | Español | Inglés | Mixto | Errores / palabras | WER | Turnos |
|---|---:|---:|---:|---:|---:|---:|
| 768–896 ms | 35,19 % | 32,14 % | 48,28 % | 167 / 470 | 35,53 % | 69 |
| 1280–1472 ms | 29,63 % | 29,59 % | 43,10 % | 147 / 470 | 31,28 % | 51 |
| 1280–1472 ms y pista española sin marcas | 29,63 % | 29,59 % | 43,10 % | 147 / 470 | 31,28 % | 51 |

Se conserva la espera prolongada. Se descarta la supresión condicionada por el idioma anterior porque no redujo el error total sin perjudicar algún grupo.

La media de inferencia por turno subió de 2288 a 2411 ms. Se redujo el tiempo acumulado de cálculo al procesar 18 turnos menos. La respuesta individual puede llegar más tarde. El límite superior de espera corresponde a intervenciones con menos de 1,28 s de voz detectada. Los tramos largos aprovechan pausas breves cerca del límite de 12 segundos. Las diferencias con el procesamiento de cortes fijos incluyen los límites de audio, silencios añadidos al cerrar el turno y la pista de idioma por canal. No se puede atribuir todo el cambio a una sola causa.

## Corrección aprendida de palabras

Se probó un diccionario por idioma en seis bloques cronológicos con los resultados archivados de ventana completa, distintos de la referencia Turbo 1024. Se aprendió solo de los otros cinco bloques en cada vuelta. Exigir dos ejemplos y el 90 % de concordancia redujo de 137 a 136 los errores. Con un ejemplo se pasó a 138 y con tres se mantuvo en 137. Se descartó el diccionario automático. No se guardaron palabras personales ni se entrenaron pesos con material de evaluación.

## Repetición

Usar Python 3 desde la raíz con el entorno de P4 y los recursos locales documentados en el README. Las métricas no escriben las hipótesis ni los audios. El ejemplo de modelo alternativo requiere una ruta a un archivo compatible con whisper.cpp.

```bash
python3 -B prototipos/p4-local/prueba_precision.py
python3 -B prototipos/p4-local/evaluar_correcciones.py
python3 -B prototipos/p4-local/prueba_cambio.py
python3 -B prototipos/p4-local/medir_flujo.py --pausa breve
python3 -B prototipos/p4-local/medir_flujo.py --pausa prolongada
python3 -B prototipos/p4-local/medir_dialogos.py target/p4-local/motor --sin-sinteticos --mexicano --indice 2
python3 -B prototipos/p4-local/medir_dialogos.py target/p4-local/motor --sin-sinteticos --real --modelo /ruta/modelo.bin
```

La herramienta preparar_reserva.py necesita la página local ciega.html, el WAV original y los índices anteriores. Crea reserva-02.html una sola vez. Incluye 40 intervalos de la misma llamada sin solapamiento con los 48 previos, sin texto ni etiquetas sugeridas. Es una reserva para evaluar, no para entrenar. Una vez corregida, se puede evaluar con la opción --referencia seguida de la ruta del JSON y --sin-sinteticos. Una evaluación de generalización requiere otras llamadas y hablantes.
