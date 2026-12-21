# Prueba local de Parakeet TDT 0.6B V3

Se compararon las mismas 470 palabras de la llamada y los cortes de [la prueba de Whisper](precision.md). Los 36 fragmentos revisados se dividieron en 51 turnos con Silero. Se suman sustituciones, inserciones y omisiones antes de dividir entre las palabras de referencia. Menos es mejor.

| Motor | Español | Inglés | Mixto | Total | Errores | Media por turno |
|---|---:|---:|---:|---:|---:|---:|
| Whisper Turbo Q5 | 29,63 % | 29,59 % | 43,10 % | 31,28 % | 147 | 2411 ms |
| Parakeet INT8 directo | 29,63 % | 42,35 % | 34,48 % | 35,53 % | 167 | 238 ms |
| Parakeet INT8 con búsqueda en haz | 26,39 % | 40,82 % | 41,38 % | 34,26 % | 161 | 292 ms |

Se conserva Whisper para Voz. Parakeet es candidato para una vista preliminar o un modo en español. No se ha probado el cambio automático entre motores. Elegir el mejor motor por idioma usando la etiqueta humana filtraría la respuesta correcta a la prueba.

Parakeet se ejecutó en CPU con cuatro hilos. Los tiempos miden inferencia con el modelo cargado. Whisper se midió en otra sesión con Vulkan e incluye su tubería y una comprobación de voz adicional. No se contabilizan la espera de silencio, el detector inicial, la cola ni el dibujo. La prueba es una simulación con audio grabado, sin micrófono. Es una sola conversación y los cinco cortes mixtos no bastan para generalizar.

## Repetición

Usar el entorno de P4, Python 3.12, numpy 2.5.5 y sherpa-onnx 2.0.4. El [modelo INT8 de sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8.tar.bz2) se verificó con SHA256 a2bc508667e1016024d4a335627c1f3d866a0b9e70a2279fed299b18e756e3d1. Pasar la carpeta con los tres archivos ONNX y tokens.txt.

```bash
python -B prototipos/p4-local/probar_parakeet.py /ruta/modelo
python -B prototipos/p4-local/probar_parakeet.py /ruta/modelo --haz
```

## Resultados agregados de las dos pasadas, directa y en haz

```text
fijo es palabras 216 errores 67 WER 31.02 turnos 17 ms 311 p95 451
fijo en palabras 196 errores 82 WER 41.84 turnos 14 ms 339 p95 383
fijo mixto palabras 58 errores 30 WER 51.72 turnos 5 ms 297 p95 354
fijo total palabras 470 errores 179 WER 38.09 turnos 36 ms 320 p95 411
flujo es palabras 216 errores 64 WER 29.63 turnos 21 ms 253 p95 393
flujo en palabras 196 errores 83 WER 42.35 turnos 21 ms 247 p95 400
flujo mixto palabras 58 errores 20 WER 34.48 turnos 9 ms 185 p95 321
flujo total palabras 470 errores 167 WER 35.53 turnos 51 ms 238 p95 396
ciempiess es palabras 483 errores 46 WER 9.52 turnos 20 ms 305 p95 368
ciempiess total palabras 483 errores 46 WER 9.52 turnos 20 ms 305 p95 368
reserva es palabras 424 errores 40 WER 9.43 turnos 20 ms 279 p95 354
reserva total palabras 424 errores 40 WER 9.43 turnos 20 ms 279 p95 354
sintetico es palabras 94 errores 5 WER 5.32 turnos 12 ms 135 p95 168
sintetico en palabras 99 errores 2 WER 2.02 turnos 12 ms 126 p95 155
sintetico total palabras 193 errores 7 WER 3.63 turnos 24 ms 130 p95 165
fijo es palabras 216 errores 67 WER 31.02 turnos 17 ms 357 p95 464
fijo en palabras 196 errores 85 WER 43.37 turnos 14 ms 412 p95 464
fijo mixto palabras 58 errores 29 WER 50.0 turnos 5 ms 368 p95 428
fijo total palabras 470 errores 181 WER 38.51 turnos 36 ms 380 p95 463
flujo es palabras 216 errores 57 WER 26.39 turnos 21 ms 306 p95 486
flujo en palabras 196 errores 80 WER 40.82 turnos 21 ms 298 p95 463
flujo mixto palabras 58 errores 24 WER 41.38 turnos 9 ms 247 p95 481
flujo total palabras 470 errores 161 WER 34.26 turnos 51 ms 292 p95 489
ciempiess es palabras 483 errores 47 WER 9.73 turnos 20 ms 355 p95 437
ciempiess total palabras 483 errores 47 WER 9.73 turnos 20 ms 355 p95 437
reserva es palabras 424 errores 43 WER 10.14 turnos 20 ms 324 p95 409
reserva total palabras 424 errores 43 WER 10.14 turnos 20 ms 324 p95 409
sintetico es palabras 94 errores 7 WER 7.45 turnos 12 ms 164 p95 200
sintetico en palabras 99 errores 2 WER 2.02 turnos 12 ms 149 p95 179
sintetico total palabras 193 errores 9 WER 4.66 turnos 24 ms 156 p95 197
```
