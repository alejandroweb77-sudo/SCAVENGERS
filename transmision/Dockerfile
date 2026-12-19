# SCAVENGERS en un contenedor Debian 13: el mundo perpetuo y la transmisión a YouTube.
# Sirve en cualquier Linux con Docker (por ejemplo Ubuntu en Oracle Cloud, ARM o x86).
# transmision/instalar.sh lo arma solo cuando el sistema no es Debian.
#
#   docker build -f transmision/Dockerfile -t scavengers .
#   docker run -d --init --name scavengers --shm-size=1g --env-file /etc/scavengers/youtube.env \
#     -v /home/scavengers/mundo:/mundo scavengers
FROM debian:13

RUN apt-get update \
 && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
      python3 python3-venv chromium xvfb pulseaudio ffmpeg curl ca-certificates \
      fonts-dejavu-core procps \
 && rm -rf /var/lib/apt/lists/*

# Usuario fijo (uid 1500), para que la carpeta del mundo en la máquina sea suya.
RUN useradd --uid 1500 --create-home scavengers

COPY . /app
RUN python3 -m venv /app/.venv \
 && /app/.venv/bin/pip install --no-cache-dir /app \
 && chmod +x /app/transmision/transmitir.sh /app/transmision/contenedor.sh \
 && mkdir -p /mundo && chown scavengers:scavengers /mundo

USER scavengers
ENV HOME=/home/scavengers
WORKDIR /app
VOLUME /mundo
CMD ["/app/transmision/contenedor.sh"]
