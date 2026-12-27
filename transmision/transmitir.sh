#!/usr/bin/env bash
# Transmite el visor de SCAVENGERS a YouTube Live, con imagen y sonido.
#
# Abre el visor en Chromium dentro de una pantalla virtual (Xvfb), manda su
# sonido a una salida virtual de PulseAudio y ffmpeg envía las dos cosas por
# RTMP. Pensado para un servidor Linux sin pantalla (Debian 12 o parecido).
#
# Antes: el mundo tiene que estar corriendo en esta misma máquina:
#   python -m scavengers.perpetuo --mundo todos --retomar --carpeta ~/mundo
# En un servidor nuevo, transmision/instalar.sh deja todo armado.
#
# La clave de transmisión se lee de la variable YOUTUBE_CLAVE. No la escribas
# en este archivo ni en el repositorio: ponela en un archivo aparte, solo
# legible por vos (ver transmision/youtube.env.ejemplo).
#
#   YOUTUBE_CLAVE=xxxx-xxxx-xxxx-xxxx-xxxx ./transmision/transmitir.sh
#
# Prueba sin YouTube (graba 60 s en un archivo; PRUEBA_SEG cambia la duración):
#   PRUEBA=prueba.mp4 ./transmision/transmitir.sh
#
# Otras variables (opcionales):
#   URL_VISOR   por defecto http://127.0.0.1:8765/?vivo&transmision&gl=0&rotar=20
#               (gl=0: sin placa de video; rotar=20: cambia de mundo cada 20 min)
#   RTMP        por defecto rtmp://a.rtmp.youtube.com/live2
#   CARTEL      texto fijo abajo a la derecha, líneas separadas por | (vacío: sin cartel)
#   VIGILANTE_SEG  segundos sin mandar nada antes de reconectar (45)
#   SALIDA      1080 (por defecto) o 720, para servidores de 2 núcleos
#   FPS         cuadros por segundo (por defecto 30)
#   VIDEO_KBPS  por defecto 6000 en 1080 y 4000 en 720 (mínimos de YouTube: 5000 y 3000)
#   PRESET      preset de x264 (por defecto veryfast; superfast o ultrafast gastan menos CPU)
#   CAPTURA     tamaño de la pantalla virtual: 1080 (por defecto) o 720. Con 720 Chromium
#               dibuja y ffmpeg graba 1280×720 sin reescalar: para máquinas de 1 núcleo.
#   NAVEGADOR   ruta de Chromium o Chrome, si no lo encuentra solo
#   NAVEGADOR_EXTRA  opciones de más para Chromium (en el contenedor: --no-sandbox)
#   VIDEO       bucle: transmite los tramos grabados por grabador.py (servicio scavengers-grabador)
#               en $SEGMENTOS (~/segmentos), fluidos a 24 cuadros por segundo, sin volver a codificar.
#   VIDEO       adelantado (por defecto): imagen y música se calculan por adelantado y se emiten
#               parejas desde colas de RETRASO_MUSICA segundos (ver emisor_adelantado.py);
#               CUADROS_ENTRADA (12) es el máximo de cuadros distintos por segundo; LIENZO=720
#               pinta los cuadros a 1280×720 (casi el doble de cuadros; se agrandan). pantalla:
#               graba la pantalla virtual al instante, como antes (y usa MUSICA).
#   MUSICA      adelantada (por defecto): la música se calcula aparte, por adelantado, y sale
#               de una cola de RETRASO_MUSICA segundos (120); el visor muestra el mundo con esa
#               demora para que imagen y sonido vayan juntos. aparte: música en otro Chromium,
#               al instante. junta: un solo Chromium con todo (como antes).
set -euo pipefail

URL_VISOR="${URL_VISOR:-http://127.0.0.1:8765/?vivo&transmision&gl=0&rotar=20}"
RTMP="${RTMP:-rtmp://a.rtmp.youtube.com/live2}"
SALIDA="${SALIDA:-1080}"
FPS="${FPS:-30}"
case "$SALIDA" in
  1080) VIDEO_KBPS="${VIDEO_KBPS:-6000}"; ESCALA=() ;;
  720)  VIDEO_KBPS="${VIDEO_KBPS:-4000}"; ESCALA=(-vf "scale=1280:720:flags=bilinear") ;;
  *) echo "SALIDA tiene que ser 1080 o 720" >&2; exit 1 ;;
esac
PRESET="${PRESET:-veryfast}"
CAPTURA="${CAPTURA:-1080}"
case "$CAPTURA" in
  1080) TAM=1920x1080; TAM_COMA=1920,1080 ;;
  720)  TAM=1280x720;  TAM_COMA=1280,720
        [[ $SALIDA == 720 ]] || { echo "CAPTURA=720 va con SALIDA=720" >&2; exit 1; }
        ESCALA=() ;;
  *) echo "CAPTURA tiene que ser 1080 o 720" >&2; exit 1 ;;
esac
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
# PulseAudio y Chromium necesitan una carpeta propia; bajo systemd no hay sesión de usuario.
if [[ -z "${XDG_RUNTIME_DIR:-}" ]]; then
  export XDG_RUNTIME_DIR="${HOME:-/tmp}/.cache/scavengers-run"
  mkdir -p "$XDG_RUNTIME_DIR" && chmod 700 "$XDG_RUNTIME_DIR"
fi
PIDS=()
limpiar() {
  for pid in "${PIDS[@]}" ${FF:-} ${VIGILA:-}; do kill "$pid" 2>/dev/null || true; done
  rm -rf "$PERFIL"
}
trap limpiar EXIT
trap 'exit 0' INT TERM   # al parar (systemd o docker), salir del bucle y limpiar

# 1. Pantalla virtual de 1920×1080 (o 1280×720 con CAPTURA=720) (si quedó un candado de una corrida anterior, se borra).
pgrep -f "Xvfb $PANTALLA" >/dev/null || rm -f "/tmp/.X${PANTALLA#:}-lock"
Xvfb "$PANTALLA" -screen 0 ${TAM}x24 -nolisten tcp >/dev/null 2>&1 &
PIDS+=($!)
export DISPLAY="$PANTALLA"
sleep 1

# 2. Sonido: una salida virtual de PulseAudio que ffmpeg puede grabar.
AUDIO=(-f lavfi -i "anullsrc=channel_layout=stereo:sample_rate=48000")
if command -v pulseaudio >/dev/null && command -v pactl >/dev/null; then
  pulseaudio --check 2>/dev/null || pulseaudio --start --exit-idle-time=-1 --disallow-exit
  pactl list short sinks | grep -q scavengers \
    || pactl load-module module-null-sink sink_name=scavengers sink_properties=device.description=SCAVENGERS >/dev/null
  pactl set-default-sink scavengers
  AUDIO=(-f pulse -i scavengers.monitor)
  AUDIO_PULSE=1
else
  echo "Sin PulseAudio: la transmisión va a salir sin sonido. En Debian: sudo apt install pulseaudio" >&2
fi

# 3. El visor en Chromium, a pantalla completa, con sonido sin tener que hacer clic.
# El perfil arranca con el traductor apagado y el idioma en español: si no, Chromium
# ofrece traducir la página (está en español y el servidor en inglés) y el cartel sale al aire.
mkdir -p "$PERFIL/Default"
printf '%s' '{"translate":{"enabled":false},"intl":{"accept_languages":"es"}}' > "$PERFIL/Default/Preferences"
# --audio-buffer-size=4096: Chromium calcula el sonido de a ~90 ms y no de a ~10 ms; sin eso el
# hilo de la música no llegaba a tiempo y en el vivo había huecos de silencio.
# PULSE_LATENCY_MSEC: búfer de 150 ms hacia PulseAudio; con el de 23 ms por defecto el sonido se
# cortaba cada vez que el servidor se cargaba.
OPCIONES=(--lang=es --accept-lang=es --audio-buffer-size=4096 --no-first-run --noerrdialogs --disable-infobars
  --disable-session-crashed-bubble --disable-dev-shm-usage --hide-scrollbars --autoplay-policy=no-user-gesture-required
  --disable-gpu --no-default-browser-check --disable-features=Translate,MediaRouter)
SEP="&"; [[ "$URL_VISOR" == *\?* ]] || SEP="?"
MUSICA="${MUSICA:-adelantada}"
VIDEO="${VIDEO:-adelantado}"
RETRASO="${RETRASO_MUSICA:-120}"
CUADROS_ENTRADA="${CUADROS_ENTRADA:-12}"
export PUERTO_MUSICA="${PUERTO_MUSICA:-8770}"   # donde escucha el emisor (o el alimentador de música)
BASE="${URL_VISOR%%\?*}"; CONSULTA=""; [[ "$URL_VISOR" == *\?* ]] && CONSULTA="${URL_VISOR#*\?}&"
# Cartel fijo en pantalla (líneas separadas por |); CARTEL= vacío lo saca.
CARTEL="${CARTEL-Un día dura 8 horas. Elegí tu mundo en la web:|scavengers-eco.top}"
CARTEL_URL=$(python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1], safe=""))' "$CARTEL")
if [[ "$VIDEO" == "bucle" ]]; then
  # Video grabado: transmision/grabador.py (servicio scavengers-grabador) graba tramos de cada
  # mundo, fluidos, sin apuro, en $SEGMENTOS; emisor_bucle.py los pasa uno detrás de otro y
  # ffmpeg los manda tal cual, sin volver a codificar.
  SEGMENTOS="${SEGMENTOS:-$HOME/segmentos}"
  TUBO_BUCLE="$PERFIL/bucle.ts"
  python3 "$(dirname "$0")/emisor_bucle.py" "$SEGMENTOS" "$TUBO_BUCLE" &
  PIDS+=($!)
  until [[ -s "$SEGMENTOS/lista.json" ]] && grep -q '\.mp4' "$SEGMENTOS/lista.json"; do
    echo "$(date '+%F %T') esperando el primer tramo grabado en $SEGMENTOS…" >&2
    sleep 30 & wait $!
  done
elif [[ "$VIDEO" == "adelantado" ]]; then
  # Video y música calculados por adelantado. Nada sale al instante de un navegador: un Chromium
  # sin pantalla pinta el visor cuadro por cuadro (&cuadros), cada cuadro con su instante del
  # mundo, otro calcula la música (musica.html), y emisor_adelantado.py junta las dos cosas y se
  # las pasa a ffmpeg a ritmo real desde colas de RETRASO segundos. Si el servidor dibuja pocos
  # cuadros, el video tiene menos cuadros por segundo pero parejos: no se congela ni se corta.
  TUBO_VIDEO="$PERFIL/video.mjpeg"; TUBO_AUDIO="$PERFIL/audio.pcm"
  CUADROS_ENTRADA="$CUADROS_ENTRADA" python3 "$(dirname "$0")/emisor_adelantado.py" "$TUBO_VIDEO" "$TUBO_AUDIO" &
  PIDS+=($!)
  sleep 1
  "$NAVEGADOR" --headless=new "${OPCIONES[@]}" --disable-background-timer-throttling --disable-renderer-backgrounding \
    ${NAVEGADOR_EXTRA:-} --user-data-dir="$PERFIL/musica" "${BASE}musica.html?${CONSULTA}retraso=$RETRASO&puerto=$PUERTO_MUSICA" >/dev/null 2>&1 &
  PIDS+=($!)
  "$NAVEGADOR" --headless=new "${OPCIONES[@]}" --disable-background-timer-throttling --disable-renderer-backgrounding \
    ${NAVEGADOR_EXTRA_VISOR:-${NAVEGADOR_EXTRA:-}} --window-size=$TAM_COMA --user-data-dir="$PERFIL/cuadros" \
    "${URL_VISOR}${SEP}sonido=0&cuadros&retraso=$RETRASO&puerto=$PUERTO_MUSICA&lienzo=${LIENZO:-1080}&cartel=$CARTEL_URL" >/dev/null 2>&1 &
  PIDS+=($!)
elif [[ "$MUSICA" == "adelantada" && -n "${AUDIO_PULSE:-}" ]]; then
  # La música se calcula por adelantado (musica.html, en un Chromium sin pantalla que no dibuja)
  # y musica_adelantada.py la pasa a PulseAudio a ritmo real desde una cola de RETRASO segundos.
  # El visor que sale al aire va sin sonido y muestra el mundo con esa misma demora, así que
  # imagen y música van juntas. Como el sonido ya está hecho, el dibujo pesado no lo corta.
  python3 "$(dirname "$0")/musica_adelantada.py" &
  PIDS+=($!)
  sleep 1
  "$NAVEGADOR" --headless=new "${OPCIONES[@]}" --disable-background-timer-throttling --disable-renderer-backgrounding \
    ${NAVEGADOR_EXTRA:-} --user-data-dir="$PERFIL/musica" "${BASE}musica.html?${CONSULTA}retraso=$RETRASO&puerto=$PUERTO_MUSICA" >/dev/null 2>&1 &
  PIDS+=($!)
  nice -n 10 "$NAVEGADOR" --kiosk "${OPCIONES[@]}" ${NAVEGADOR_EXTRA_VISOR:-${NAVEGADOR_EXTRA:-}} \
    --window-position=0,0 --window-size=$TAM_COMA --user-data-dir="$PERFIL" "${URL_VISOR}${SEP}sonido=0&retraso=$RETRASO" >/dev/null 2>&1 &
  PIDS+=($!)
elif [[ "$MUSICA" == "aparte" ]]; then
  # La música va en otro Chromium, invisible, que no dibuja nada (&solosonido), y el visor que
  # se ve va sin sonido y con menos prioridad (nice): el dibujo, que sin placa de video ocupa
  # todo un núcleo, ya no le roba tiempo al hilo de la música. Los dos siguen el mismo reloj
  # del mundo (y cambian de mundo a la misma hora), así que imagen y sonido van juntos.
  # MUSICA=junta vuelve a un solo Chromium con todo.
  PERFIL_MUSICA="$PERFIL/musica"; mkdir -p "$PERFIL_MUSICA/Default"
  cp "$PERFIL/Default/Preferences" "$PERFIL_MUSICA/Default/Preferences"
  # (Sin --headless: en ese modo Chromium no saca sonido. Va en una pantallita virtual propia.)
  PANTALLA_MUSICA=":$(( ${PANTALLA#:} + 1 ))"
  pgrep -f "Xvfb $PANTALLA_MUSICA" >/dev/null || rm -f "/tmp/.X${PANTALLA_MUSICA#:}-lock"
  Xvfb "$PANTALLA_MUSICA" -screen 0 320x240x24 -nolisten tcp >/dev/null 2>&1 &
  PIDS+=($!)
  sleep 1
  DISPLAY="$PANTALLA_MUSICA" PULSE_LATENCY_MSEC=150 "$NAVEGADOR" "${OPCIONES[@]}" ${NAVEGADOR_EXTRA:-} \
    --window-size=320,240 --user-data-dir="$PERFIL_MUSICA" "${URL_VISOR}${SEP}solosonido" >/dev/null 2>&1 &
  PIDS+=($!)
  nice -n 10 "$NAVEGADOR" --kiosk "${OPCIONES[@]}" ${NAVEGADOR_EXTRA_VISOR:-${NAVEGADOR_EXTRA:-}} \
    --window-position=0,0 --window-size=$TAM_COMA --user-data-dir="$PERFIL" "${URL_VISOR}${SEP}sonido=0" >/dev/null 2>&1 &
  PIDS+=($!)
else
  PULSE_LATENCY_MSEC=150 "$NAVEGADOR" --kiosk "${OPCIONES[@]}" ${NAVEGADOR_EXTRA:-} \
    --window-position=0,0 --window-size=$TAM_COMA --user-data-dir="$PERFIL" "$URL_VISOR" >/dev/null 2>&1 &
  PIDS+=($!)
fi
sleep 8

# 4. ffmpeg: graba la pantalla y el sonido, y los manda a YouTube.
#    aresample=async: PulseAudio a veces entrega el sonido con la hora corrida hacia atrás;
#    sin esto ffmpeg tira ese pedazo y en el vivo se oye un corte al azar. Con esto lo empalma.
#    -loglevel warning: para que la clave no aparezca en la consola ni en los registros.
CODIFICAR=(
  "${ESCALA[@]}"
  -c:v libx264 -preset "$PRESET" -pix_fmt yuv420p
  -b:v "${VIDEO_KBPS}k" -maxrate "${VIDEO_KBPS}k" -bufsize "$((VIDEO_KBPS * 2))k"
  -g "$((FPS * 2))" -keyint_min "$((FPS * 2))"
  -af aresample=async=1000:first_pts=0
  -c:a aac -b:a 128k -ar 44100 -ac 2
)
ENTRADA=(-thread_queue_size 1024 -f x11grab -draw_mouse 0 -video_size "$TAM" -framerate "$FPS" -i "$PANTALLA"
         -thread_queue_size 1024 "${AUDIO[@]}")
if [[ "$VIDEO" == "bucle" ]]; then
  ENTRADA=(-re -f mpegts -i "$TUBO_BUCLE")
  # La imagen va tal cual; el sonido se vuelve a codificar (AAC 44,1 kHz, como pide YouTube) con
  # marcas de tiempo parejas: con -c copy el video llegaba perfecto pero la música se entrecortaba.
  CODIFICAR=(-c:v copy -af aresample=async=1000:first_pts=0 -c:a aac -b:a 128k -ar 44100 -ac 2)
elif [[ "$VIDEO" == "adelantado" ]]; then
  # Los cuadros (JPEG) y la música salen de las tuberías del emisor; ffmpeg repite cuadros hasta $FPS.
  ENTRADA=(-f image2pipe -c:v mjpeg -framerate "$CUADROS_ENTRADA" -i "$TUBO_VIDEO"
           -f s16le -ar 48000 -ac 2 -i "$TUBO_AUDIO")
  # Siempre al tamaño de salida (si un cuadro llegara de otro tamaño, x264 no lo aceptaría).
  [[ "$SALIDA" == "720" ]] && TAM_SALIDA=1280:720 || TAM_SALIDA=1920:1080
  CODIFICAR=(-r "$FPS" -vf "scale=$TAM_SALIDA:flags=bilinear" "${CODIFICAR[@]:${#ESCALA[@]}}")
fi

if [[ -n "$PRUEBA" ]]; then
  echo "Grabando ${PRUEBA_SEG:-60} s en $PRUEBA…"
  ffmpeg -hide_banner -loglevel warning -y "${ENTRADA[@]}" "${CODIFICAR[@]}" -t "${PRUEBA_SEG:-60}" "$PRUEBA"
  echo "Listo: $PRUEBA"
  exit 0
fi

echo "Transmitiendo $URL_VISOR a YouTube en ${SALIDA}p${FPS} a ${VIDEO_KBPS} kbps (Ctrl+C para parar)…"
# Si la conexión se corta, vuelve a intentar a los 10 s.
# Vigilante: si la conexión con YouTube queda colgada (conectada pero sin mandar nada), ffmpeg
# se traba escribiendo y deja de anotar su avance en $AVANCE. Si pasan VIGILANTE_SEG segundos
# (45) sin avance, se corta ffmpeg y el bucle vuelve a conectar.
AVANCE="$PERFIL/avance"
VIGILANTE_SEG="${VIGILANTE_SEG:-45}"
while true; do
  : > "$AVANCE"
  ffmpeg -hide_banner -loglevel warning -progress "$AVANCE" -stats_period 2 \
    "${ENTRADA[@]}" "${CODIFICAR[@]}" -f flv "$RTMP/$YOUTUBE_CLAVE" &
  FF=$!
  ( sleep 30   # tiempo para conectar
    while kill -0 "$FF" 2>/dev/null; do
      quieto=$(( $(date +%s) - $(stat -c %Y "$AVANCE" 2>/dev/null || date +%s) ))
      if (( quieto > VIGILANTE_SEG )); then
        echo "$(date '+%F %T') vigilante: ffmpeg lleva ${quieto} s sin mandar nada; lo corto" >&2
        kill "$FF" 2>/dev/null; sleep 5; kill -9 "$FF" 2>/dev/null; break
      fi
      sleep 5
    done ) &
  VIGILA=$!
  wait "$FF" || true
  # || true: con set -e, el wait de un proceso cortado (143) terminaba el script entero.
  kill "$VIGILA" 2>/dev/null || true; wait "$VIGILA" 2>/dev/null || true
  echo "$(date '+%F %T') ffmpeg se cortó; reintento en 10 s" >&2
  sleep 10 & wait $!   # así una orden de parar no espera los 10 s
done
