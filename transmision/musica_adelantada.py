#!/usr/bin/env python3
"""Alimentador de la música adelantada (ver scavengers/visor/musica.js).

La página musica.html calcula la música sin apuro y la manda acá ya hecha, por HTTP
(POST /pcm: PCM s16le estéreo a 48 kHz). Esto la guarda en una cola de unos minutos y la
pasa a PulseAudio (pacat) a ritmo real: como no calcula nada, aunque el servidor esté
cargado por el dibujo el sonido sale parejo. Si la cola se vacía, manda silencio y lo cuenta.

Solo escucha en 127.0.0.1. Variables: PUERTO_MUSICA (8770), SALIDA_PULSE (scavengers).
"""
import collections
import http.server
import json
import os
import subprocess
import sys
import threading
import time

PUERTO = int(os.environ.get("PUERTO_MUSICA", "8770"))
TASA = 48000
BYTES_POR_SEG = TASA * 4            # estéreo, 16 bits
BLOQUE = BYTES_POR_SEG // 20        # 50 ms

cola = collections.deque()
cerrojo = threading.Lock()
recibido = 0       # bytes que llegaron
escrito = 0        # bytes de música que ya salieron hacia PulseAudio
vacios = 0         # bloques de 50 ms en que no había música lista


def en_cola():
    with cerrojo:
        return (recibido - escrito) / BYTES_POR_SEG


def escribir(pacat):
    global escrito, vacios
    silencio = bytes(BLOQUE)
    resto = b""
    while True:
        with cerrojo:
            while len(resto) < BLOQUE and cola:
                resto += cola.popleft()
            trozo, resto = resto[:BLOQUE], resto[BLOQUE:]
            escrito += len(trozo)
        if len(trozo) < BLOQUE:
            if escrito > 0:
                vacios += 1
            trozo += silencio[len(trozo):]
        pacat.stdin.write(trozo)       # se bloquea hasta que PulseAudio pide más: va a ritmo real
        pacat.stdin.flush()


class Atender(http.server.BaseHTTPRequestHandler):
    def _cabeceras(self, codigo=200):
        self.send_response(codigo)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def do_OPTIONS(self):
        self._cabeceras(204)
        self.end_headers()

    def do_POST(self):
        global recibido
        largo = int(self.headers.get("Content-Length") or 0)
        datos = self.rfile.read(largo) if largo else b""
        if not self.path.startswith("/pcm"):
            return self._json()
        datos = datos[: len(datos) - len(datos) % 4]
        with cerrojo:
            cola.append(datos)
            recibido += len(datos)
        self._json()

    def do_GET(self):
        self._json()

    def _json(self):
        cuerpo = json.dumps({"cola": round(en_cola(), 3), "vacios": vacios}).encode()
        self._cabeceras()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def log_message(self, *_):
        pass


def main():
    pacat = subprocess.Popen(
        ["pacat", "--raw", "--format=s16le", f"--rate={TASA}", "--channels=2", "--latency-msec=2000",
         "--client-name=scavengers-musica", "-d", os.environ.get("SALIDA_PULSE", "scavengers")],
        stdin=subprocess.PIPE)
    threading.Thread(target=escribir, args=(pacat,), daemon=True).start()
    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", PUERTO), Atender)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    print(f"música adelantada: escuchando en 127.0.0.1:{PUERTO}", flush=True)
    ultimo_vacio = 0
    while True:
        time.sleep(60)
        if pacat.poll() is not None:
            print("pacat terminó; salgo", flush=True)
            sys.exit(1)
        nuevos = vacios - ultimo_vacio
        ultimo_vacio = vacios
        print(f"música adelantada: {en_cola():.0f} s en cola"
              + (f", {nuevos * 50} ms sin música lista en el último minuto" if nuevos else ""), flush=True)


if __name__ == "__main__":
    main()
