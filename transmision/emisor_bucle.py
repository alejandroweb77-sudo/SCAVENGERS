#!/usr/bin/env python3
"""Pasa los tramos grabados (grabador.py) a ffmpeg, uno detrás de otro y para siempre.

Lee CARPETA/lista.json (el último tramo de cada mundo, en orden) al empezar cada tramo, así que
uno nuevo sale al aire en la siguiente vuelta. Cada tramo se vuelca a la TUBERIA como MPEG-TS sin
volver a codificar, con las marcas de tiempo corridas para que sigan de largo: ffmpeg (en
transmitir.sh) lo lee a ritmo real con -re y lo manda a YouTube con -c copy.

Uso: emisor_bucle.py CARPETA TUBERIA
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

CARPETA, TUBERIA = Path(sys.argv[1]), sys.argv[2]


def log(*a):
    print("emisor bucle:", *a, file=sys.stderr, flush=True)


def lista() -> list[Path]:
    try:
        nombres = json.loads((CARPETA / "lista.json").read_text(encoding="utf-8")).get("tramos", [])
    except (OSError, ValueError):
        return []
    return [CARPETA / n for n in nombres if (CARPETA / n).exists()]


def duracion(ruta: Path) -> float:
    """Lo que dura el tramo: el más largo de sus flujos (el sonido AAC suele pasarse unos ms)."""
    try:
        salida = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "stream=duration",
                                          "-of", "csv=p=0", str(ruta)], text=True)
        return max(float(x) for x in salida.replace(",", " ").split() if x not in ("", "N/A"))
    except (subprocess.CalledProcessError, ValueError):
        return 0.0


turno = 0


def main():
    if not os.path.exists(TUBERIA):
        os.mkfifo(TUBERIA)
    while True:
        tramos = lista()
        if not tramos:
            time.sleep(5)
            continue
        log(f"esperando a ffmpeg ({len(tramos)} tramos en la lista)")
        try:
            emitir(tramos)
        except (BrokenPipeError, OSError) as e:
            log(f"tubería cerrada ({e}); espero que vuelva")
        time.sleep(1)


def emitir(tramos: list[Path]):
    global turno
    with open(TUBERIA, "wb") as salida:          # se traba hasta que ffmpeg abre la tubería
        t = 0.0
        while True:
            tramos = lista() or tramos
            tramo = tramos[turno % len(tramos)]
            turno += 1
            d = duracion(tramo)
            if d <= 0:
                log(f"no pude leer cuánto dura {tramo.name}; lo salteo")
                time.sleep(1)
                continue
            log(f"al aire: {tramo.name} ({d / 60:.1f} min)")
            r = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(tramo),
                                "-c", "copy", "-output_ts_offset", f"{t:.3f}", "-muxdelay", "0",
                                "-f", "mpegts", "-"], stdout=salida)
            if r.returncode != 0:
                log("ffmpeg cerró la tubería; espero que vuelva")
                return
            t += d + 0.15     # un respiro: el video arranca unos cuadros después del 0 (cuadros B)


if __name__ == "__main__":
    main()
