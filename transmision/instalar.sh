#!/usr/bin/env bash
# Deja una máquina Linux recién creada lista para transmitir SCAVENGERS a YouTube.
#
#   - Debian 12 o 13 (un servidor pago o tu propia compu): instala todo directo.
#   - Ubuntu u otro Linux con apt (por ejemplo Oracle Cloud gratis, ARM o x86): arma
#     un contenedor Docker con Debian 13 adentro, porque en Ubuntu Chromium viene como
#     snap y no anda bien sin pantalla.
#
# Correr como root, en la máquina:
#   curl -fsSL https://raw.githubusercontent.com/alejandroweb77-sudo/SCAVENGERS/claude/project-thread-rlyltu/transmision/instalar.sh | sudo bash
# o, con el repo ya bajado:
#   sudo bash transmision/instalar.sh
# Volver a correrlo actualiza a la última versión de la rama y reinicia (el mundo sigue
# desde su último guardado).
#
# Crea /etc/scavengers/youtube.env vacío, solo legible por root y el usuario
# "scavengers". Arranca el mundo; la transmisión espera a que pongas la clave ahí.
#
# Variables opcionales: RAMA (por defecto claude/project-thread-rlyltu), REPO,
# MODO (directo o docker; por defecto directo en Debian y docker en lo demás).
set -euo pipefail

RAMA="${RAMA:-claude/project-thread-rlyltu}"
REPO="${REPO:-https://github.com/alejandroweb77-sudo/SCAVENGERS.git}"
USUARIO=scavengers
CASA=/home/$USUARIO
CODIGO=$CASA/SCAVENGERS
MUNDO=$CASA/mundo
CLAVES=/etc/scavengers/youtube.env

[[ $EUID -eq 0 ]] || { echo "Correlo como root: sudo bash $0" >&2; exit 1; }
command -v apt-get >/dev/null || { echo "Este instalador necesita un Linux con apt (Debian o Ubuntu)." >&2; exit 1; }
if [[ -z "${MODO:-}" ]]; then
  if grep -q '^ID=debian' /etc/os-release 2>/dev/null; then MODO=directo; else MODO=docker; fi
fi
[[ $MODO == directo || $MODO == docker ]] || { echo "MODO tiene que ser directo o docker" >&2; exit 1; }
echo "Instalando en modo $MODO."

export DEBIAN_FRONTEND=noninteractive
echo "1/6 Paquetes del sistema…"
apt-get update -q
if [[ $MODO == directo ]]; then
  apt-get install -y -q git python3 python3-venv python3-pip curl ca-certificates \
    xvfb pulseaudio ffmpeg chromium fonts-dejavu-core procps
else
  apt-get install -y -q git curl ca-certificates docker.io
  systemctl enable --now docker
fi

echo "2/6 Usuario $USUARIO…"
if ! id "$USUARIO" >/dev/null 2>&1; then
  # uid 1500, el mismo que usa el contenedor, así la carpeta del mundo es de los dos.
  if getent passwd 1500 >/dev/null; then useradd --create-home --shell /bin/bash "$USUARIO"
  else useradd --uid 1500 --create-home --shell /bin/bash "$USUARIO"; fi
fi

echo "3/6 Código ($RAMA)…"
if [[ -d $CODIGO/.git ]]; then
  sudo -u "$USUARIO" git -C "$CODIGO" fetch -q origin "$RAMA"
  sudo -u "$USUARIO" git -C "$CODIGO" checkout -q "$RAMA"
  sudo -u "$USUARIO" git -C "$CODIGO" merge -q --ff-only "origin/$RAMA"
else
  sudo -u "$USUARIO" git clone -q --branch "$RAMA" "$REPO" "$CODIGO"
fi
chmod +x "$CODIGO/transmision/transmitir.sh" "$CODIGO/transmision/contenedor.sh"
install -d -o "$USUARIO" -g "$USUARIO" "$MUNDO"

if [[ $MODO == directo ]]; then
  echo "4/6 Entorno de Python…"
  sudo -u "$USUARIO" python3 -m venv "$CODIGO/.venv"
  sudo -u "$USUARIO" "$CODIGO/.venv/bin/pip" install -q --upgrade pip
  sudo -u "$USUARIO" "$CODIGO/.venv/bin/pip" install -q -e "$CODIGO"
else
  echo "4/6 Contenedor con Debian 13 (la primera vez tarda unos minutos)…"
  docker build -q -f "$CODIGO/transmision/Dockerfile" -t scavengers "$CODIGO" >/dev/null
  chown 1500:1500 "$MUNDO"
fi

echo "5/6 Archivo de la clave…"
install -d -m 755 /etc/scavengers
if [[ ! -f $CLAVES ]]; then
  install -m 600 -o "$USUARIO" -g "$USUARIO" "$CODIGO/transmision/youtube.env.ejemplo" "$CLAVES"
  # Con menos de 4 núcleos reales (los hilos no cuentan: un i7-4500U tiene 2 núcleos y 4 hilos),
  # transmitir en 720p a 24 cuadros por segundo.
  NUCLEOS=$(lscpu -p=core,socket 2>/dev/null | grep -v '^#' | sort -u | wc -l)
  (( NUCLEOS > 0 )) || NUCLEOS=$(nproc)
  if (( NUCLEOS < 4 )); then
    sed -i 's/^SALIDA=1080/SALIDA=720/' "$CLAVES"
    printf '\n# Puesto por el instalador: %s núcleos reales.\nFPS=24\n' "$NUCLEOS" >> "$CLAVES"
  fi
  # Con 1 solo núcleo (por ejemplo la Ampere gratis de Oracle con 1 OCPU): Chromium dibuja
  # directo en 1280×720 y x264 usa un preset más liviano.
  if (( NUCLEOS < 2 )); then
    sed -i 's/^FPS=24$/FPS=20/' "$CLAVES"
    printf 'CAPTURA=720\nPRESET=superfast\n' >> "$CLAVES"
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

if [[ $MODO == directo ]]; then
  install -m 644 "$CODIGO/transmision/scavengers-mundo.service" /etc/systemd/system/
  install -m 644 "$CODIGO/transmision/scavengers-transmision.service" /etc/systemd/system/
  systemctl daemon-reload
  systemctl enable -q scavengers-mundo.service scavengers-transmision.service
  # En una actualización, reinicia lo que ya corría (el mundo sigue desde su último guardado).
  systemctl restart scavengers-mundo.service
  if systemctl is-active -q scavengers-transmision.service; then systemctl restart scavengers-transmision.service; fi
  PRUEBA_CMD="sudo -u $USUARIO bash -c 'set -a; . $CLAVES; PRUEBA=/tmp/prueba.mp4 $CODIGO/transmision/transmitir.sh'"
  ARRANCAR="sudo systemctl start scavengers-transmision"
  MIRAR="journalctl -u scavengers-transmision -f"
else
  install -m 644 "$CODIGO/transmision/scavengers-docker.service" /etc/systemd/system/
  systemctl daemon-reload
  systemctl enable -q scavengers-docker.service
  systemctl restart scavengers-docker.service
  PRUEBA_CMD="sudo docker run --rm --init --shm-size=1g --env-file $CLAVES -e PRUEBA=/tmp/p/prueba.mp4 -v /tmp:/tmp/p scavengers"
  ARRANCAR="sudo systemctl restart scavengers-docker"
  MIRAR="journalctl -u scavengers-docker -f"
fi

cat <<FIN

Listo. El mundo ya corre.

Falta la clave de YouTube:
  1. sudo nano $CLAVES      y completá YOUTUBE_CLAVE=
  2. Probá sin salir al aire (graba 60 s en /tmp/prueba.mp4; bajalo con scp y miralo):
       $PRUEBA_CMD
  3. Salí al aire:
       $ARRANCAR
     y mirá cómo va con:  $MIRAR
FIN
