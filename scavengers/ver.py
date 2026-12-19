"""Repetir una partida guardada en el visor web.

    python -m scavengers.ver partidas/visor/haiku_semilla0.visor.jsonl

Abre el navegador en http://127.0.0.1:8765. Para generar el archivo:

    python -m scavengers.evaluar --jugadores simulado --semillas 1 --dias 10 --visor partidas/visor
"""

from __future__ import annotations

import argparse
import sys
import webbrowser
from pathlib import Path

from .servidor import crear_servidor, imprimir_direcciones


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(prog="python -m scavengers.ver", description="Repite una partida en el visor web.")
    a.add_argument("archivo", help="un .visor.jsonl (de evaluar --visor) o un dia-NNNNN.jsonl del mundo perpetuo")
    a.add_argument("--puerto", type=int, default=8765)
    a.add_argument("--host", default="127.0.0.1",
                   help="dónde escucha (por defecto solo esta compu); 0.0.0.0 = toda la red local, "
                        "para verlo desde el teléfono en el mismo Wi-Fi")
    a.add_argument("--velocidad", type=float, default=10, help="minutos de juego por segundo (por defecto 10)")
    a.add_argument("--no-abrir", action="store_true", help="no abre el navegador")
    args = a.parse_args(argv)

    ruta = Path(args.archivo)
    if not ruta.is_file():
        print(f"No encuentro {ruta}", file=sys.stderr)
        return 1
    servidor = crear_servidor(args.puerto, args.host, partida=ruta)
    url = imprimir_direcciones(f"Repitiendo {ruta.name} (Ctrl+C para parar):", args.host, args.puerto,
                               f"/?velocidad={args.velocidad:g}")
    if not args.no_abrir:
        webbrowser.open(url)
    try:
        servidor.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        servidor.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
