"""Servidor web chico para el visor. Sin dependencias: solo la biblioteca estándar.

Sirve:

- ``/``: el visor (``scavengers/visor/``).
- ``/partida.jsonl``: la partida a repetir (con ``python -m scavengers.ver``).
- ``/historia``: lo último del mundo perpetuo (por defecto, el último día de
  juego), para que un visor recién abierto tenga estela y línea de tensión.
- ``/vivo``: el mundo perpetuo en vivo, como Server-Sent Events.

Escucha en 127.0.0.1 por defecto: solo lo ve esa máquina. Para la
transmisión alcanza, porque el navegador que se transmite corre en la misma.
Con ``--host 0.0.0.0`` escucha en la red local, para mirarlo desde un
teléfono conectado al mismo Wi-Fi; ``direcciones`` dice qué dirección abrir.
"""

from __future__ import annotations

import json
import mimetypes
import queue
import threading
from collections import deque
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

CARPETA_VISOR = Path(__file__).parent / "visor"
# Los parámetros que entiende el visor (visor/app.js y agente.js): con alguno, "/" abre el visor.
PARAMETROS_VISOR = {"agente", "canal", "cartel", "criatura", "cuadros", "estilo", "fondo", "giro", "gl", "grabar",
                    "grande", "lienzo", "ligero", "lupa", "menu", "mundo", "particulas", "partida", "piso", "puerto",
                    "retraso", "rotar", "solosonido", "sonido", "stream", "transmision", "velocidad", "vivo"}


def ip_local() -> str | None:
    """La dirección de esta máquina en la red local (sin mandar nada: un socket UDP
    solo elige por qué interfaz saldría)."""
    import socket
    for destino in ("10.255.255.255", "192.168.255.255", "8.8.8.8"):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((destino, 1))
                ip = s.getsockname()[0]
                if ip and not ip.startswith("127."):
                    return ip
        except OSError:
            continue
    return None


def direcciones(host: str, puerto: int, ruta: str = "/") -> list[tuple[str, str]]:
    """Las direcciones para abrir el visor: [(dónde, url)]."""
    if host in ("0.0.0.0", "", "::"):
        salida = [("en esta compu", f"http://127.0.0.1:{puerto}{ruta}")]
        ip = ip_local()
        if ip:
            salida.append(("desde el teléfono (mismo Wi-Fi)", f"http://{ip}:{puerto}{ruta}"))
        else:
            salida.append(("desde el teléfono (mismo Wi-Fi)",
                           f"http://<la IP de esta compu>:{puerto}{ruta}  (no pude averiguarla)"))
        return salida
    return [("", f"http://{host}:{puerto}{ruta}")]


def imprimir_direcciones(titulo: str, host: str, puerto: int, ruta: str = "/") -> str:
    """Imprime dónde abrir el visor y devuelve la dirección local."""
    lista = direcciones(host, puerto, ruta)
    print(titulo, flush=True)
    for donde, url in lista:
        print(f"  {url}" + (f"   ← {donde}" if donde else ""), flush=True)
    if host in ("0.0.0.0", "", "::"):
        print("  Si el teléfono no la abre: en la Mac, Configuración del Sistema → Red → Firewall, "
              "permití conexiones entrantes para python3.", flush=True)
    return lista[0][1]
LATIDO_SEGUNDOS = 15


class Difusor:
    """Guarda lo último que pasó y se lo manda a los visores conectados."""

    def __init__(self, ventana_ticks: int = 1440):
        self.ventana = ventana_ticks
        self.inicio: str | None = None
        self._buffer: deque[tuple[int, str, str]] = deque()  # (tick, tipo, texto)
        self._ultimos: dict[str, str] = {}   # último 'campo' y 'regla' que salieron del buffer
        self._clientes: set[queue.Queue] = set()
        self._candado = threading.Lock()

    def enviar(self, linea: dict) -> None:
        texto = json.dumps(linea, ensure_ascii=False, separators=(",", ":"))
        tick = int(linea.get("tick") or 0)
        with self._candado:
            if linea.get("t") == "inicio":
                self.inicio = texto
            else:
                self._buffer.append((tick, linea.get("t", ""), texto))
                limite = tick - self.ventana
                while self._buffer and self._buffer[0][0] < limite:
                    _, tipo, viejo = self._buffer.popleft()
                    if tipo in ("campo", "regla", "est", "reflexion"):
                        self._ultimos[tipo] = viejo
            clientes = list(self._clientes)
        for q in clientes:
            try:
                q.put_nowait(texto)
            except queue.Full:   # un visor que no lee: se lo corta
                self.quitar(q)

    def historia(self) -> str:
        with self._candado:
            lineas = ([self.inicio] if self.inicio else []) + list(self._ultimos.values()) \
                + [t for _, _, t in self._buffer]
        return "\n".join(lineas) + "\n"

    def agregar(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=5000)
        with self._candado:
            self._clientes.add(q)
        return q

    def quitar(self, q: queue.Queue) -> None:
        with self._candado:
            self._clientes.discard(q)

    @property
    def conectados(self) -> int:
        return len(self._clientes)


def crear_servidor(puerto: int = 8765, host: str = "127.0.0.1",
                   partida: str | Path | dict[str, Path] | None = None,
                   difusor: Difusor | dict[str, Difusor] | None = None,
                   nombres: dict[str, str] | None = None,
                   en_pantalla=None, cuaderno=None) -> ThreadingHTTPServer:
    """Sirve el visor. ``partida`` (para repetir) y ``difusor`` (en vivo) pueden ser uno solo o
    varios por nombre: entonces el visor muestra un menú para pasar de uno a otro
    (``/mundos`` los lista; cada ruta toma ``?mundo=clave``)."""
    partidas = ({k: Path(v) for k, v in partida.items()} if isinstance(partida, dict)
                else {"partida": Path(partida)} if partida else {})
    difusores = (dict(difusor) if isinstance(difusor, dict) else {"vivo": difusor} if difusor else {})
    nombres = dict(nombres or {})

    def elegir(fuentes: dict, consulta: str):
        clave = (parse_qs(consulta).get("mundo") or [None])[0]
        if clave in fuentes:
            return fuentes[clave]
        return next(iter(fuentes.values()), None)

    class Manejador(BaseHTTPRequestHandler):
        def log_message(self, formato, *args):  # silencio: el mundo perpetuo ya imprime lo suyo
            pass

        def _enviar(self, cuerpo: bytes, tipo: str, estado: int = 200) -> None:
            self.send_response(estado)
            self.send_header("Content-Type", tipo)
            self.send_header("Content-Length", str(len(cuerpo)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(cuerpo)

        def do_GET(self):  # noqa: N802 - nombre de http.server
            url = urlparse(self.path)
            ruta = url.path
            partida = elegir(partidas, url.query)
            difusor = elegir(difusores, url.query)
            if ruta == "/mundos":
                fuentes = difusores or partidas
                lista = [{"clave": k, "nombre": nombres.get(k, k)} for k in fuentes]
                return self._enviar(json.dumps({"vivo": bool(difusores), "mundos": lista},
                                               ensure_ascii=False).encode("utf-8"), "application/json")
            if ruta == "/en-pantalla":
                # La rotación del canal: qué ecosistema va ahora (o null si no hay rotación).
                info = en_pantalla() if en_pantalla else {"mundo": None}
                return self._enviar(json.dumps(info).encode(), "application/json")
            if ruta == "/cuaderno.json":
                # El cuaderno del agente (lo arma el mundo perpetuo): la página /cuaderno lo muestra.
                if cuaderno is None:
                    return self.send_error(HTTPStatus.NOT_FOUND, "no hay agente en vivo")
                return self._enviar(json.dumps(cuaderno(), ensure_ascii=False, default=str).encode("utf-8"),
                                    "application/json; charset=utf-8")
            if ruta == "/cuaderno":
                return self._estatico("/cuaderno.html")
            if ruta in ("", "/") and not (set(parse_qs(url.query, keep_blank_values=True)) & PARAMETROS_VISOR):
                # La portada de la web; el visor es "/?vivo" (y la transmisión lo abre con parámetros).
                # Otros parámetros (?fbclid de Instagram, ?utm_...) siguen llevando a la portada.
                return self._estatico("/inicio.html")
            if ruta == "/privacidad":
                # Política de privacidad (la pide Google para la app del vigía del vivo).
                return self._estatico("/privacidad.html")
            if ruta == "/proyecto":
                # Qué es SCAVENGERS, en secciones (la descripción larga del canal, ordenada).
                return self._estatico("/proyecto.html")
            if ruta == "/partida.jsonl":
                if partida is None or not partida.exists():
                    return self.send_error(HTTPStatus.NOT_FOUND, "no hay partida para repetir")
                return self._enviar(partida.read_bytes(), "application/x-ndjson; charset=utf-8")
            if ruta == "/historia":
                if difusor is None:
                    return self.send_error(HTTPStatus.NOT_FOUND, "no hay mundo en vivo")
                return self._enviar(difusor.historia().encode("utf-8"), "application/x-ndjson; charset=utf-8")
            if ruta == "/vivo":
                if difusor is None:
                    return self.send_error(HTTPStatus.NOT_FOUND, "no hay mundo en vivo")
                return self._vivo(difusor)
            if ruta == "/estado":
                info = {"vivo": bool(difusores), "partida": partida.name if partida else None,
                        "visores": sum(d.conectados for d in difusores.values())}
                return self._enviar(json.dumps(info).encode(), "application/json")
            return self._estatico(ruta)

        def _estatico(self, ruta: str) -> None:
            nombre = "index.html" if ruta in ("", "/") else ruta.lstrip("/")
            archivo = (CARPETA_VISOR / nombre).resolve()
            if CARPETA_VISOR.resolve() not in archivo.parents or not archivo.is_file():
                return self.send_error(HTTPStatus.NOT_FOUND)
            tipo = mimetypes.guess_type(archivo.name)[0] or "application/octet-stream"
            if tipo.startswith("text/") or tipo.endswith("javascript"):
                tipo += "; charset=utf-8"
            self._enviar(archivo.read_bytes(), tipo)

        def _vivo(self, difusor: Difusor) -> None:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            q = difusor.agregar()
            try:
                self.wfile.write(b": hola\n\n")
                self.wfile.flush()
                while True:
                    try:
                        texto = q.get(timeout=LATIDO_SEGUNDOS)
                        self.wfile.write(f"data: {texto}\n\n".encode("utf-8"))
                    except queue.Empty:
                        self.wfile.write(b": latido\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                difusor.quitar(q)

    servidor = ThreadingHTTPServer((host, puerto), Manejador)
    servidor.daemon_threads = True
    return servidor


def en_hilo(servidor: ThreadingHTTPServer) -> threading.Thread:
    hilo = threading.Thread(target=servidor.serve_forever, name="servidor-visor", daemon=True)
    hilo.start()
    return hilo
