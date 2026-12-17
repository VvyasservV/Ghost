#!/usr/bin/env bash
# P0b: arranca Hyprland 0.57.2 anidado dentro del contenedor ghost-p0b.
# Uso (desde el host): toolbox run -c ghost-p0b bash prototipos/p0b/lanzar.sh
# Aislamiento: D-Bus propio (dbus-run-session), XDG_* y HOME de Firefox en una carpeta temporal,
# sin exportar variables a systemd. No lee ni modifica ~/.config/hypr.
set -eu
LAB=${P0B_LAB:-/tmp/claude-1000/s/724515685674/scratchpad/p0b-lab}
CFG="$(cd "$(dirname "$0")" && pwd)/hyprland-p0b.lua"
mkdir -p "$LAB"/{config,data,state,cache,home,runtime-info}

# Variables de la sesión real que no deben heredarse
unset HYPRLAND_INSTANCE_SIGNATURE DISPLAY DBUS_SESSION_BUS_ADDRESS

export XDG_CONFIG_HOME="$LAB/config" XDG_DATA_HOME="$LAB/data" XDG_STATE_HOME="$LAB/state" XDG_CACHE_HOME="$LAB/cache"
export XDG_CURRENT_DESKTOP=Hyprland XDG_SESSION_DESKTOP=Hyprland
export HYPRLAND_NO_SD_VARS=1 HYPRLAND_NO_SD_TARGET=1
export P0B_LAB="$LAB"

exec dbus-run-session -- sh -c '
  echo "$DBUS_SESSION_BUS_ADDRESS" > "$P0B_LAB/runtime-info/dbus"
  exec Hyprland -c "$0"
' "$CFG"
