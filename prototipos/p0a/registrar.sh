#!/usr/bin/env bash
# P0a parte 2: registra, con marca de tiempo, los eventos de captura de Hyprland
# y los nodos de video de PipeWire mientras duran las pruebas.
# Uso: registrar.sh <carpeta_evidencia> [segundos_maximos]
# Solo lee: no cambia nada en Hyprland ni en PipeWire.
set -u
dir="$1"; max="${2:-2400}"
sock="$XDG_RUNTIME_DIR/hypr/$HYPRLAND_INSTANCE_SIGNATURE/.socket2.sock"
ts() { date +%T.%3N; }

# Eventos de Hyprland relacionados con captura y con las superficies de prueba
timeout "$max" socat -u UNIX-CONNECT:"$sock" - | while IFS= read -r l; do
  case "$l" in
    screencast*|openlayer*|closelayer*|openwindow*|closewindow*) echo "$(ts) $l" ;;
  esac
done >> "$dir/P0a-parte2-eventos.log" &

# Nodos de video en PipeWire (cambios solamente), cada 0,5 s
(
  prev=""
  end=$((SECONDS + max))
  while [ $SECONDS -lt $end ]; do
    cur=$(pw-dump 2>/dev/null | jq -r '.[] | select(.type=="PipeWire:Interface:Node")
          | select((.info.props["media.class"] // "") | test("Video"))
          | "\(.id) \(.info.props["media.class"]) \(.info.props["node.name"] // "?")"' | sort)
    if [ "$cur" != "$prev" ]; then
      echo "$(ts) --- nodos de video:"; echo "${cur:-(ninguno)}"
      prev="$cur"
    fi
    sleep 0.5
  done
) >> "$dir/P0a-parte2-pipewire.log" &

wait
