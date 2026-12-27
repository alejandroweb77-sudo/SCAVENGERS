#!/usr/bin/env python3
"""Graba tramos del mundo, sin apuro, para la transmisión en bucle (VIDEO=bucle en transmitir.sh).

En el servidor no hay placa de video y en vivo salen pocos cuadros por segundo. Acá cada tramo se
pinta con calma, cuadro por cuadro a 24 por segundo, y queda un video fluido que después se
transmite tal cual (emisor_bucle.py), sin volver a codificar.

Para cada tramo, por turno de mundo:
  1. abre un Chromium sin pantalla con el visor en ``&grabar=SEG&mundo=…``: elige el tramo (los
     últimos SEG segundos de video que el mundo ya tiene), lo avisa en POST /rango y manda cada
     cuadro (JPEG) a POST /cuadro, que van derecho a un ffmpeg que los codifica;
  2. abre otro con ``musica.html?grabar``, que pide el tramo en GET /rango y manda la música de
     ese mismo tramo a POST /pcm;
  3. cuando los dos avisan POST /fin, junta imagen y sonido en CARPETA/<mundo>-<hora>.mp4,
     deja los dos últimos de cada mundo y escribe CARPETA/lista.json.

Uso: grabador.py CARPETA. Variables: URL_BASE (http://127.0.0.1:8765/), NAVEGADOR, PUERTO_GRABADOR
(8772), SEGMENTO_SEG (1200), PRIMER_SEG (120: el primer tramo, para salir al aire pronto),
LIENZO (720), CARTEL (vacío: sin cartel), BITRATE (5000k), PRESET (faster), CONSULTA (agregados a la dirección del visor),
PARTE ("1/1"): con "1/2" y "2/2" corren dos grabadores en paralelo sobre la misma CARPETA, cada uno con la
mitad de los mundos (y su propio PUERTO_GRABADOR); juntos rinden casi el doble que uno solo.
"""
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

CARPETA = Path(sys.argv[1] if len(sys.argv) > 1 else "segmentos")
URL_BASE = os.environ.get("URL_BASE", "http://127.0.0.1:8765/")
NAVEGADOR = os.environ.get("NAVEGADOR", "chromium")
PUERTO = int(os.environ.get("PUERTO_GRABADOR", "8772"))
SEGMENTO = float(os.environ.get("SEGMENTO_SEG", "1200"))
PRIMER = float(os.environ.get("PRIMER_SEG", "120"))
LIENZO = os.environ.get("LIENZO", "720")
CARTEL = os.environ.get("CARTEL", "Un día dura 8 horas. Elegí tu mundo en la web:|scavengers-eco.top")
CARTEL_URL = urllib.parse.quote(CARTEL, safe="")
BITRATE = os.environ.get("BITRATE", "5000k")
PRESET = os.environ.get("PRESET", "faster")   # x264: más rápido = menos CPU por cuadro
CONSULTA = os.environ.get("CONSULTA", "")
PARTE, PARTES = (int(x) for x in os.environ.get("PARTE", "1/1").split("/"))
GUARDAR_POR_MUNDO = 2
TRABAJO = CARPETA / f"trabajo-{PUERTO}"     # cada grabador en paralelo tiene la suya


def log(*a):
    print("grabador:", *a, file=sys.stderr, flush=True)




class Tramo:
    """Lo que llega de un tramo mientras se graba."""

    def __init__(self):
        self.rango = None
        self.codificador = None
        self.cuadros = 0
        self.audio = open(TRABAJO / "audio.raw", "wb")
        self.bytes_audio = 0
        self.fin = set()
        self.cambio = threading.Condition()
        self.candado = threading.Lock()

    def cuadro(self, datos: bytes):
        with self.candado:
            if self.codificador is None:
                self.codificador = subprocess.Popen(
                    ["nice", "-n", "5", "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                     "-f", "image2pipe", "-c:v", "mjpeg", "-framerate", "24", "-i", "pipe:0",
                     "-vf", "scale=1920:1080:flags=bicubic", "-c:v", "libx264", "-preset", PRESET,
                     "-b:v", BITRATE, "-maxrate", BITRATE, "-bufsize", "10000k", "-g", "48",
                     "-keyint_min", "48", "-sc_threshold", "0", "-pix_fmt", "yuv420p",
                     str(TRABAJO / "video.mp4")], stdin=subprocess.PIPE)
            self.codificador.stdin.write(datos)
            self.cuadros += 1

    def pcm(self, datos: bytes):
        with self.candado:
            self.audio.write(datos)
            self.bytes_audio += len(datos)

    def terminar(self, parte: str):
        with self.cambio:
            self.fin.add(parte)
            self.cambio.notify_all()

    def cerrar(self):
        self.audio.close()
        if self.codificador:
            try:
                self.codificador.stdin.close()
            except OSError:
                pass
            self.codificador.wait()


tramo: Tramo | None = None


class Manejador(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _responder(self, datos=None, codigo=200):
        cuerpo = json.dumps(datos if datos is not None else {"ok": True}).encode()
        self.send_response(codigo)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "*")
        self.send_header("Content-Length", str(len(cuerpo)))
        self.end_headers()
        self.wfile.write(cuerpo)

    def do_OPTIONS(self):
        self._responder()

    def do_GET(self):
        t = tramo
        if self.path.startswith("/rango"):
            return self._responder(t.rango if t and t.rango else {})
        if self.path.startswith("/pcm"):
            return self._responder({"cola": 0})
        return self._responder({"rango": t and t.rango, "cuadros": t and t.cuadros,
                                "audio_s": t and t.bytes_audio / 192000, "fin": t and sorted(t.fin)})

    def do_POST(self):
        largo = int(self.headers.get("Content-Length") or 0)
        datos = self.rfile.read(largo) if largo else b""
        t = tramo
        if t is None:
            return self._responder({"error": "sin tramo"}, 409)
        if self.path.startswith("/rango"):
            t.rango = json.loads(datos or b"{}")
            log(f"tramo de {t.rango.get('mundo')}: ticks {t.rango['desde']:.1f} a {t.rango['hasta']:.1f}")
        elif self.path.startswith("/cuadro"):
            t.cuadro(datos)
        elif self.path.startswith("/pcm"):
            t.pcm(datos[: len(datos) - len(datos) % 4])
            return self._responder({"cola": 0})
        elif self.path.startswith("/fin"):
            t.terminar("audio" if "audio" in self.path else "video")
        self._responder()


def mundos() -> list[str]:
    try:
        with urllib.request.urlopen(URL_BASE + "mundos", timeout=10) as r:
            return [m["clave"] for m in json.load(r).get("mundos", [])] or [""]
    except (OSError, ValueError):
        return [""]


def chromium(url: str, perfil: str, extra: list[str]) -> subprocess.Popen:
    return subprocess.Popen(
        ["nice", "-n", "10", NAVEGADOR, "--headless=new", "--no-first-run", "--no-default-browser-check",
         "--disable-gpu", "--mute-audio", "--autoplay-policy=no-user-gesture-required",
         "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
         f"--user-data-dir={TRABAJO / perfil}", *extra, url],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def parar(p: subprocess.Popen | None):
    if p and p.poll() is None:
        try:
            os.killpg(p.pid, signal.SIGTERM)
            p.wait(10)
        except (OSError, subprocess.TimeoutExpired):
            try:
                os.killpg(p.pid, signal.SIGKILL)
            except OSError:
                pass


def duracion(ruta: Path) -> float:
    try:
        return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                                              "-of", "csv=p=0", str(ruta)]).strip())
    except (subprocess.CalledProcessError, ValueError):
        return 0.0


def escribir_lista():
    """lista.json: el último tramo de cada mundo, en el orden de los mundos."""
    orden = mundos()
    elegidos = []
    for m in orden:
        tramos = sorted(CARPETA.glob(f"{m or 'unico'}-*.mp4"))
        if tramos:
            elegidos.append(tramos[-1].name)
    tmp = CARPETA / f"lista.json.{PUERTO}.tmp"
    tmp.write_text(json.dumps({"tramos": elegidos}), encoding="utf-8")
    tmp.replace(CARPETA / "lista.json")


def grabar(mundo: str, segundos: float) -> bool:
    global tramo
    shutil.rmtree(TRABAJO, ignore_errors=True)
    TRABAJO.mkdir(parents=True)
    tramo = Tramo()
    sep = "&" if "?" in URL_BASE else "?"
    consulta = f"{CONSULTA}&" if CONSULTA else ""
    base_mundo = f"mundo={mundo}&" if mundo else ""
    visor = (f"{URL_BASE}{sep}{consulta}{base_mundo}vivo&transmision&gl=0&sonido=0&grabar={segundos:g}"
             f"&puerto={PUERTO}&lienzo={LIENZO}" + (f"&cartel={CARTEL_URL}" if CARTEL_URL else ""))
    base = URL_BASE.split("?")[0]
    musica = f"{base}musica.html?{consulta}grabar&puerto={PUERTO}"
    inicio = time.monotonic()
    pv = chromium(visor, "visor", ["--window-size=1920,1080"])
    pm = chromium(musica, "musica", [])
    limite = 60 + segundos * 30          # a menos de un cuadro por segundo, algo anda mal
    ok = False
    with tramo.cambio:
        while len(tramo.fin) < 2 and time.monotonic() - inicio < limite:
            tramo.cambio.wait(30)
            if pv.poll() is not None or pm.poll() is not None:
                break
        ok = len(tramo.fin) == 2
    parar(pv)
    parar(pm)
    tramo.cerrar()
    demora = time.monotonic() - inicio
    if not ok:
        log(f"el tramo de {mundo or 'único'} no terminó ({tramo.cuadros} cuadros en {demora / 60:.0f} min)")
        return False
    nombre = f"{mundo or 'unico'}-{time.strftime('%Y%m%d-%H%M%S')}.mp4"
    tmp = CARPETA / ("." + nombre)
    r = subprocess.run(["nice", "-n", "5", "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
                        "-i", str(TRABAJO / "video.mp4"), "-f", "s16le", "-ar", "48000", "-ac", "2",
                        "-i", str(TRABAJO / "audio.raw"), "-map", "0:v", "-map", "1:a", "-c:v", "copy",
                        "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-shortest", "-f", "mp4", str(tmp)])
    if r.returncode != 0 or duracion(tmp) < segundos * 0.9:
        log(f"no pude juntar el tramo de {mundo or 'único'}")
        tmp.unlink(missing_ok=True)
        return False
    tmp.replace(CARPETA / nombre)
    for viejo in sorted(CARPETA.glob(f"{mundo or 'unico'}-*.mp4"))[:-GUARDAR_POR_MUNDO]:
        viejo.unlink(missing_ok=True)
    escribir_lista()
    log(f"listo {nombre}: {segundos / 60:.0f} min de video en {demora / 60:.0f} min "
        f"({tramo.cuadros / demora:.1f} cuadros/s)")
    return True


def main():
    CARPETA.mkdir(parents=True, exist_ok=True)
    servidor = ThreadingHTTPServer(("127.0.0.1", PUERTO), Manejador)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    log(f"escuchando en 127.0.0.1:{PUERTO}; tramos en {CARPETA}; parte {PARTE}/{PARTES}")
    escribir_lista()
    turno = 0
    while True:
        todos = mundos()
        orden = [m for i, m in enumerate(todos) if i % PARTES == PARTE - 1] or todos
        mundo = orden[turno % len(orden)]
        turno += 1
        # Un mundo que todavía no tiene tramo sale primero con uno corto, para estar pronto al aire.
        tiene = any(CARPETA.glob(f"{mundo or 'unico'}-*.mp4"))
        if not grabar(mundo, SEGMENTO if tiene else PRIMER):
            time.sleep(30)


if __name__ == "__main__":
    main()
