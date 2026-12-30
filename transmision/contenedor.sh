#!/usr/bin/env bash
# Lo que corre dentro del contenedor (ver transmision/Dockerfile): primero el mundo
# perpetuo, después la transmisión. Si alguno de los dos se cae, el contenedor termina
# y systemd (o docker) lo vuelve a levantar; el mundo sigue desde su último guardado.
#
# Variables: YOUTUBE_CLAVE (sin ella corre solo el mundo), SALIDA, FPS, PRUEBA,
# JUGADOR (por defecto simulado, que no usa la API).
set -u
cd /app

/app/.venv/bin/python -m scavengers.perpetuo --mundo todos --retomar --carpeta /mundo \
  --jugador "${JUGADOR:-simulado}" &
MUNDO=$!
trap 'kill "$MUNDO" 2>/dev/null' EXIT INT TERM

for _ in $(seq 90); do
  curl -fsS http://127.0.0.1:8765/estado >/dev/null 2>&1 && break
  kill -0 "$MUNDO" 2>/dev/null || { echo "El mundo no arrancó." >&2; exit 1; }
  sleep 2
done

if [[ -z "${YOUTUBE_CLAVE:-}" && -z "${PRUEBA:-}" ]]; then
  echo "Sin YOUTUBE_CLAVE: corre solo el mundo. Poné la clave en /etc/scavengers/youtube.env y reiniciá."
  wait "$MUNDO"
  exit 1
fi

# Dentro de un contenedor, Chromium no puede armar su propio encierro: ya está aislado.
NAVEGADOR_EXTRA="--no-sandbox" /app/transmision/transmitir.sh &
TRANSMISION=$!
trap 'kill "$MUNDO" "$TRANSMISION" 2>/dev/null' EXIT INT TERM
if [[ -n "${PRUEBA:-}" ]]; then wait "$TRANSMISION"; exit $?; fi
wait -n "$MUNDO" "$TRANSMISION"
exit 1
