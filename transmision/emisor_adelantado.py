#!/usr/bin/env python3
"""Emisor de la transmisión adelantada: música y video ya calculados, a ritmo real.

En el servidor no hay placa de video y el visor no llega a dibujar 24 cuadros por segundo;
dibujado al instante, la imagen se congelaba de a ratos. Con esto nada se calcula al instante:

- musica.html (scavengers/visor/musica.js) calcula la música por adelantado y la manda acá
  (POST /pcm: PCM s16le estéreo a 48 kHz, con X-Tick = instante del mundo de la primera muestra
  y X-Vel = ticks por segundo).
- El visor con &cuadros pinta cuadro por cuadro, cada uno con su instante del mundo, y los manda
  acá (POST /cuadro: JPEG, con X-Tick).

Esto guarda las dos cosas en colas de unos minutos y las escribe en dos tuberías que lee ffmpeg:
la música a ritmo real, y el video a CUADROS_ENTRADA cuadros por segundo, poniendo en cada
momento el último cuadro cuyo instante ya sonó. Si el servidor dibuja pocos cuadros, el video
tiene menos cuadros por segundo, pero parejos: no se congela. GET /cola dice cuánto hay listo.

Uso: emisor_adelantado.py TUBERIA_VIDEO TUBERIA_AUDIO   (las crea si no existen)
Variables: PUERTO_MUSICA (8770), CUADROS_ENTRADA (12), ARRANQUE (segundos de música en cola
antes de empezar a emitir, 20).
"""
import bisect
import collections
import http.server
import json
import os
import sys
import threading
import time

PUERTO = int(os.environ.get("PUERTO_MUSICA", "8770"))
CUADROS = int(os.environ.get("CUADROS_ENTRADA", "12"))
ARRANQUE = float(os.environ.get("ARRANQUE", "20"))
TASA = 48000
BYTES_POR_SEG = TASA * 4
BLOQUE = BYTES_POR_SEG // 20          # 50 ms

cerrojo = threading.Lock()
audio = collections.deque()           # [bytes, tick0, vel, desplazamiento]
bytes_en_cola = 0
tick_sonando = None                   # instante del mundo de lo que se está emitiendo
vel_sonando = 1.0
cuadros = []                          # [(tick, jpeg)] en orden de tick
vacios_audio = 0
cuadros_recibidos = 0
cuadros_emitidos = 0
empezo = threading.Event()


def estado():
    with cerrojo:
        cola = bytes_en_cola / BYTES_POR_SEG
        if tick_sonando is not None:
            base = tick_sonando
        elif audio:
            base = audio[0][1] + (audio[0][3] / BYTES_POR_SEG) * audio[0][2]
        else:
            base = None
        ultimo = cuadros[-1][0] if cuadros else None
        cola_video = 0.0 if base is None or ultimo is None else max(0.0, (ultimo - base) / (vel_sonando or 1))
        return {"cola": round(cola, 3), "cola_video": round(cola_video, 3), "tick": base, "vel": vel_sonando,
                "vacios": vacios_audio,
                "cuadros": cuadros_recibidos, "emitidos": cuadros_emitidos}


def abrir(ruta):
    return open(ruta, "wb", buffering=0)   # se bloquea hasta que ffmpeg la abre para leer


def emitir_audio(ruta):
    global bytes_en_cola, tick_sonando, vel_sonando, vacios_audio
    silencio = bytes(BLOQUE)
    while True:
        salida = abrir(ruta)
        empezo.wait()
        proximo = time.monotonic()
        try:
            while True:
                trozo = b""
                with cerrojo:
                    while len(trozo) < BLOQUE and audio:
                        a = audio[0]
                        if len(trozo) == 0:
                            tick_sonando = a[1] + (a[3] / BYTES_POR_SEG) * a[2]
                            vel_sonando = a[2]
                        tomar = min(BLOQUE - len(trozo), len(a[0]) - a[3])
                        trozo += a[0][a[3]:a[3] + tomar]
                        a[3] += tomar
                        if a[3] >= len(a[0]):
                            audio.popleft()
                    bytes_en_cola -= len(trozo)
                    if len(trozo) < BLOQUE:
                        vacios_audio += 1
                        if tick_sonando is not None:
                            tick_sonando += (BLOQUE - len(trozo)) / BYTES_POR_SEG * vel_sonando
                salida.write(trozo + silencio[len(trozo):])
                proximo += 0.05
                espera = proximo - time.monotonic()
                if espera > 0:
                    time.sleep(espera)
                elif espera < -1:          # ffmpeg se trabó: no apurarse para recuperar
                    proximo = time.monotonic()
        except (BrokenPipeError, OSError):
            print("emisor: ffmpeg cerró el audio; espero que vuelva", flush=True)
            time.sleep(1)


def emitir_video(ruta):
    global cuadros_emitidos
    ultimo = None
    while True:
        salida = abrir(ruta)
        empezo.wait()
        proximo = time.monotonic()
        try:
            while True:
                with cerrojo:
                    ahora = tick_sonando
                    if ahora is None and cuadros and ultimo is None:
                        ultimo = cuadros[0][1]      # ffmpeg necesita cuadros antes de abrir el audio
                    elif ahora is not None and cuadros:
                        # El último cuadro cuyo instante ya sonó; los anteriores ya no sirven.
                        i = bisect.bisect_right([c[0] for c in cuadros], ahora + 1e-6)
                        if i > 0:
                            ultimo = cuadros[i - 1][1]
                            del cuadros[:i - 1]
                        elif ultimo is None:
                            ultimo = cuadros[0][1]
                if ultimo is not None:
                    salida.write(ultimo)
                    cuadros_emitidos += 1
                proximo += 1 / CUADROS
                espera = proximo - time.monotonic()
                if espera > 0:
                    time.sleep(espera)
                elif espera < -1:
                    proximo = time.monotonic()
        except (BrokenPipeError, OSError):
            print("emisor: ffmpeg cerró el video; espero que vuelva", flush=True)
            time.sleep(1)


class Atender(http.server.BaseHTTPRequestHandler):
    def _cabeceras(self, codigo=200):
        self.send_response(codigo)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Tick, X-Vel")

    def do_OPTIONS(self):
        self._cabeceras(204)
        self.end_headers()

    def do_POST(self):
        global bytes_en_cola, cuadros_recibidos
        largo = int(self.headers.get("Content-Length") or 0)
        datos = self.rfile.read(largo) if largo else b""
        try:
            tick = float(self.headers.get("X-Tick") or "nan")
        except ValueError:
            tick = float("nan")
        if tick == tick:   # no es NaN
            if self.path.startswith("/pcm"):
                datos = datos[: len(datos) - len(datos) % 4]
                vel = float(self.headers.get("X-Vel") or 1)
                with cerrojo:
                    audio.append([datos, tick, vel, 0])
                    bytes_en_cola += len(datos)
            elif self.path.startswith("/cuadro") and datos:
                with cerrojo:
                    if cuadros and tick < cuadros[-1][0]:     # saltó para atrás: empezar de nuevo
                        cuadros.clear()
                    cuadros.append((tick, datos))
                    cuadros_recibidos += 1
                    if len(cuadros) > 4000:
                        del cuadros[:len(cuadros) - 4000]
        self._json()

    def do_GET(self):
        self._json()

    def _json(self):
        cuerpo = json.dumps(estado()).encode()
        self._cabeceras()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def log_message(self, *_):
        pass


def arrancar():
    # Aparte de las tuberías: ffmpeg abre primero la del video y no abre la del audio hasta
    # recibir cuadros, así que esperar acá adentro de una de ellas las trabaría a las dos.
    while estado()["cola"] < ARRANQUE:
        time.sleep(0.1)
    empezo.set()


def main():
    if len(sys.argv) != 3:
        sys.exit("uso: emisor_adelantado.py TUBERIA_VIDEO TUBERIA_AUDIO")
    for ruta in sys.argv[1:]:
        if not os.path.exists(ruta):
            os.mkfifo(ruta)
    threading.Thread(target=arrancar, daemon=True).start()
    threading.Thread(target=emitir_video, args=(sys.argv[1],), daemon=True).start()
    threading.Thread(target=emitir_audio, args=(sys.argv[2],), daemon=True).start()
    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", PUERTO), Atender)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    print(f"emisor adelantado: escuchando en 127.0.0.1:{PUERTO}", flush=True)
    antes = estado()
    while True:
        time.sleep(60)
        e = estado()
        print(f"emisor: música {e['cola']:.0f} s, video {e['cola_video']:.0f} s en cola; "
              f"{(e['cuadros'] - antes['cuadros']) / 60:.1f} cuadros nuevos por segundo"
              + (f"; {(e['vacios'] - antes['vacios']) * 50} ms sin música" if e["vacios"] != antes["vacios"] else ""),
              flush=True)
        antes = e


if __name__ == "__main__":
    main()
