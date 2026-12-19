#!/usr/bin/env bash
# Deja un servidor Debian 12 o 13 recién creado (o una compu con Debian) listo para transmitir SCAVENGERS a YouTube.
#
# Correr una sola vez, como root, en el servidor:
#   curl -fsSL https://raw.githubusercontent.com/alejandroweb77-sudo/SCAVENGERS/claude/project-thread-rlyltu/transmision/instalar.sh | sudo bash
# o, con el repo ya bajado:
#   sudo bash transmision/instalar.sh
#
# Qué hace: instala Chromium, Xvfb, PulseAudio y ffmpeg; crea el usuario
# "scavengers"; baja el repo; arma el entorno de Python; instala los dos
# servicios (el mundo y la transmisión) y crea /etc/scavengers/youtube.env vacío.
# Arranca el mundo, pero no la transmisión: esa espera a que pongas la clave.
#
# Variables opcionales: RAMA (por defecto claude/project-thread-rlyltu), REPO.
set -euo pipefail

RAMA="${RAMA:-claude/project-thread-rlyltu}"
REPO="${REPO:-https://github.com/alejandroweb77-sudo/SCAVENGERS.git}"
USUARIO=scavengers
CASA=/home/$USUARIO
CODIGO=$CASA/SCAVENGERS

[[ $EUID -eq 0 ]] || { echo "Correlo como root: sudo bash $0" >&2; exit 1; }
if ! grep -q '^ID=debian' /etc/os-release 2>/dev/null; then
  echo "Este instalador es para Debian 12 o 13 (en Ubuntu, Chromium viene como snap y no anda igual)." >&2
  exit 1
fi

echo "1/6 Paquetes del sistema…"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q git python3 python3-venv python3-pip curl ca-certificates \
  xvfb pulseaudio ffmpeg chromium fonts-dejavu-core procps

echo "2/6 Usuario $USUARIO…"
id "$USUARIO" >/dev/null 2>&1 || useradd --create-home --shell /bin/bash "$USUARIO"

echo "3/6 Código ($RAMA)…"
if [[ -d $CODIGO/.git ]]; then
  sudo -u "$USUARIO" git -C "$CODIGO" fetch -q origin "$RAMA"
  sudo -u "$USUARIO" git -C "$CODIGO" checkout -q "$RAMA"
  sudo -u "$USUARIO" git -C "$CODIGO" merge -q --ff-only "origin/$RAMA"
else
  sudo -u "$USUARIO" git clone -q --branch "$RAMA" "$REPO" "$CODIGO"
fi
chmod +x "$CODIGO/transmision/transmitir.sh"

echo "4/6 Entorno de Python…"
sudo -u "$USUARIO" python3 -m venv "$CODIGO/.venv"
sudo -u "$USUARIO" "$CODIGO/.venv/bin/pip" install -q --upgrade pip
sudo -u "$USUARIO" "$CODIGO/.venv/bin/pip" install -q -e "$CODIGO"
sudo -u "$USUARIO" mkdir -p "$CASA/mundo"

echo "5/6 Archivo de la clave…"
install -d -m 755 /etc/scavengers
if [[ ! -f /etc/scavengers/youtube.env ]]; then
  install -m 600 -o "$USUARIO" -g "$USUARIO" "$CODIGO/transmision/youtube.env.ejemplo" /etc/scavengers/youtube.env
  # Con menos de 4 núcleos reales (los hilos no cuentan: un i7-4500U tiene 2 núcleos y 4 hilos),
  # transmitir en 720p a 24 cuadros por segundo.
  NUCLEOS=$(lscpu -p=core,socket 2>/dev/null | grep -v '^#' | sort -u | wc -l)
  (( NUCLEOS > 0 )) || NUCLEOS=$(nproc)
  if (( NUCLEOS < 4 )); then
    sed -i 's/^SALIDA=1080/SALIDA=720/' /etc/scavengers/youtube.env
    printf '\n# Puesto por el instalador: %s núcleos reales.\nFPS=24\n' "$NUCLEOS" >> /etc/scavengers/youtube.env
  fi
fi

echo "6/6 Servicios…"
# Que no se duerma nunca, ni al cerrar la tapa (para una notebook usada como servidor).
install -d /etc/systemd/logind.conf.d
cat > /etc/systemd/logind.conf.d/scavengers.conf <<'LOGIND'
[Login]
HandleLidSwitch=ignore
HandleLidSwitchExternalPower=ignore
HandleLidSwitchDocked=ignore
IdleAction=ignore
LOGIND
systemctl mask -q sleep.target suspend.target hibernate.target hybrid-sleep.target
install -m 644 "$CODIGO/transmision/scavengers-mundo.service" /etc/systemd/system/
install -m 644 "$CODIGO/transmision/scavengers-transmision.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable scavengers-mundo.service scavengers-transmision.service
# En una actualización, reinicia lo que ya corría (el mundo sigue desde su último guardado).
systemctl restart scavengers-mundo.service
if systemctl is-active -q scavengers-transmision.service; then systemctl restart scavengers-transmision.service; fi

cat <<FIN

Listo. El mundo ya corre (systemctl status scavengers-mundo).

Falta la clave de YouTube:
  1. sudo nano /etc/scavengers/youtube.env   y completá YOUTUBE_CLAVE=
  2. Probá sin salir al aire (graba 60 s):
       sudo -u $USUARIO bash -c 'set -a; . /etc/scavengers/youtube.env; PRUEBA=/tmp/prueba.mp4 $CODIGO/transmision/transmitir.sh'
     y bajá /tmp/prueba.mp4 para mirarlo (por ejemplo con scp).
  3. Salí al aire:
       sudo systemctl start scavengers-transmision
     y mirá los mensajes con:  journalctl -u scavengers-transmision -f
FIN
