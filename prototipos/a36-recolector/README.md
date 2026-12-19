# Recolector de A36

Prototipo de solo lectura usado en A36 (identificación de apps, ADR-0004 D16c) y en las pruebas de receptor R1–R6 y S1–S5. Se ejecuta durante una transmisión por el portal.

- `recoger.py`: lee `pw-dump`, `/proc`, `rpm -qf`, `flatpak info` y `hyprctl clients`, y escribe en stdout un informe JSON por consumidor del portal: `app_id`, nivel de identidad, versión y backend. No guarda la salida de `pw-dump` (contiene el nombre del equipo y del usuario) y el informe no incluye PID, títulos ni nombres de nodo.
- `guardar.py`: convierte un informe en el archivo de una celda de `evidencia/`, sin los datos de proceso.

```bash
python3 -I recoger.py > informe.json
```

Es código experimental: no forma parte de Ghost ni se integra en `ghostd`.
