#!/usr/bin/env bash
# Transmite el visor de SCAVENGERS a YouTube Live, con imagen y sonido.
#
# Abre el visor en Chromium dentro de una pantalla virtual (Xvfb), manda su
# sonido a una salida virtual de PulseAudio y ffmpeg envía las dos cosas por
# RTMP. Pensado para un servidor Linux sin pantalla (Debian 12 o parecido).
#
# Antes: el mundo tiene que estar corriendo en esta misma máquina:
#   python -m scavengers.perpetuo --retomar --jugador haiku
#
# La clave de transmisión se lee de la variable YOUTUBE_CLAVE. No la escribas
# en este archivo ni en el repositorio: ponela en un archivo aparte, solo
# legible por vos (ver transmision/youtube.env.ejemplo).
#
#   YOUTUBE_CLAVE=xxxx-xxxx-xxxx-xxxx-xxxx ./transmision/transmitir.sh
#
# Prueba sin YouTube (graba 60 s en un archivo):
#   PRUEBA=prueba.mp4 ./transmision/transmitir.sh
#
# Otras variables (opcionales):
#   URL_VISOR   por defecto http://127.0.0.1:8765/?vivo&transmision&rotar=15 (con varios mundos, pasa
#               de uno a otro cada 15 minutos)
#   RTMP        por defecto rtmp://a.rtmp.youtube.com/live2
#   FPS         cuadros por segundo (por defecto 30)
#   VIDEO_KBPS  por defecto 4500 (YouTube recomienda 4500 a 9000 para 1080p30)
#   NAVEGADOR   ruta de Chromium o Chrome, si no lo encuentra solo
set -euo pipefail

URL_VISOR="${URL_VISOR:-http://127.0.0.1:8765/?vivo&transmision&rotar=15}"
RTMP="${RTMP:-rtmp://a.rtmp.youtube.com/live2}"
FPS="${FPS:-30}"
VIDEO_KBPS="${VIDEO_KBPS:-4500}"
PANTALLA="${PANTALLA:-:99}"
PRUEBA="${PRUEBA:-}"

if [[ -z "$PRUEBA" && -z "${YOUTUBE_CLAVE:-}" ]]; then
  echo "Falta YOUTUBE_CLAVE (la clave de transmisión de YouTube Studio), o PRUEBA=archivo.mp4 para probar." >&2
  exit 1
fi

NAVEGADOR="${NAVEGADOR:-$(command -v chromium || command -v chromium-browser || command -v google-chrome || true)}"
for programa in Xvfb ffmpeg curl; do
  command -v "$programa" >/dev/null || { echo "Falta $programa. En Debian: sudo apt install xvfb ffmpeg curl" >&2; exit 1; }
done
[[ -n "$NAVEGADOR" ]] || { echo "Falta Chromium. En Debian: sudo apt install chromium" >&2; exit 1; }

if ! curl -fsS "${URL_VISOR%%\?*}estado" >/dev/null 2>&1; then
  echo "No contesta el visor en $URL_VISOR. ¿Está corriendo python -m scavengers.perpetuo?" >&2
  exit 1
fi

PERFIL="$(mktemp -d)"
PIDS=()
limpiar() {
  for pid in "${PIDS[@]}"; do kill "$pid" 2>/dev/null || true; done
  rm -rf "$PERFIL"
}
trap limpiar EXIT INT TERM

# 1. Pantalla virtual de 1920×1080.
Xvfb "$PANTALLA" -screen 0 1920x1080x24 -nolisten tcp >/dev/null 2>&1 &
PIDS+=($!)
export DISPLAY="$PANTALLA"
sleep 1

# 2. Sonido: una salida virtual de PulseAudio que ffmpeg puede grabar.
AUDIO=(-f lavfi -i "anullsrc=channel_layout=stereo:sample_rate=48000")
if command -v pulseaudio >/dev/null && command -v pactl >/dev/null; then
  pulseaudio --check 2>/dev/null || pulseaudio --start --exit-idle-time=-1
  pactl list short sinks | grep -q scavengers \
    || pactl load-module module-null-sink sink_name=scavengers sink_properties=device.description=SCAVENGERS >/dev/null
  pactl set-default-sink scavengers
  AUDIO=(-f pulse -i scavengers.monitor)
else
  echo "Sin PulseAudio: la transmisión va a salir sin sonido. En Debian: sudo apt install pulseaudio" >&2
fi

# 3. El visor en Chromium, a pantalla completa, con sonido sin tener que hacer clic.
"$NAVEGADOR" --kiosk --no-first-run --noerrdialogs --disable-infobars --disable-session-crashed-bubble \
  --disable-dev-shm-usage --hide-scrollbars --autoplay-policy=no-user-gesture-required \
  --window-position=0,0 --window-size=1920,1080 --user-data-dir="$PERFIL" "$URL_VISOR" >/dev/null 2>&1 &
PIDS+=($!)
sleep 8

# 4. ffmpeg: graba la pantalla y el sonido, y los manda a YouTube.
#    -loglevel warning: para que la clave no aparezca en la consola ni en los registros.
CODIFICAR=(
  -c:v libx264 -preset veryfast -pix_fmt yuv420p
  -b:v "${VIDEO_KBPS}k" -maxrate "${VIDEO_KBPS}k" -bufsize "$((VIDEO_KBPS * 2))k"
  -g "$((FPS * 2))" -keyint_min "$((FPS * 2))"
  -c:a aac -b:a 160k -ar 48000
)
ENTRADA=(-thread_queue_size 1024 -f x11grab -draw_mouse 0 -video_size 1920x1080 -framerate "$FPS" -i "$PANTALLA"
         -thread_queue_size 1024 "${AUDIO[@]}")

if [[ -n "$PRUEBA" ]]; then
  echo "Grabando 60 s en $PRUEBA…"
  ffmpeg -hide_banner -loglevel warning -y "${ENTRADA[@]}" "${CODIFICAR[@]}" -t 60 "$PRUEBA"
  echo "Listo: $PRUEBA"
  exit 0
fi

echo "Transmitiendo $URL_VISOR a YouTube (Ctrl+C para parar)…"
# Si la conexión se corta, vuelve a intentar a los 10 s.
while true; do
  ffmpeg -hide_banner -loglevel warning "${ENTRADA[@]}" "${CODIFICAR[@]}" -f flv "$RTMP/$YOUTUBE_CLAVE" || true
  echo "$(date '+%F %T') ffmpeg se cortó; reintento en 10 s" >&2
  sleep 10
done
