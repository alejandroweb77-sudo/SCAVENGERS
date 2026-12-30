"""Repetir una partida guardada en el visor web.

    python -m scavengers.ver partidas/visor/pulgas_haiku_semilla0.visor.jsonl
    python -m scavengers.ver partidas/visor/          # todas las de la carpeta, con un menú

Abre el navegador en http://127.0.0.1:8765. Para generar el archivo:

    python -m scavengers.evaluar --jugadores simulado --semillas 1 --dias 10 --visor partidas/visor
"""

from __future__ import annotations

import argparse
import json
import sys
import webbrowser
from pathlib import Path

from .config import MUNDOS
from .servidor import crear_servidor, imprimir_direcciones


def _archivos(rutas: list[str]) -> list[Path]:
    """Los archivos del visor: los que se nombran y, de una carpeta, los .visor.jsonl que tiene."""
    out: list[Path] = []
    for r in rutas:
        p = Path(r)
        if p.is_dir():
            out += sorted(p.glob("*.visor.jsonl")) or sorted(p.glob("dia-*.jsonl"))[-1:]
        elif p.is_file():
            out.append(p)
    return out


def _nombre(ruta: Path) -> str:
    """Cómo se llama en el menú: el mundo, el jugador y la semilla (de la línea de inicio)."""
    try:
        with open(ruta, encoding="utf-8") as f:
            ini = json.loads(f.readline())
        mundo = MUNDOS.get(ini.get("mundo") or ("pulgas" if ini.get("reproduccion") else "fijo"), "")
        return " · ".join(x for x in (mundo, ini.get("nombre")) if x)
    except (OSError, ValueError):
        return ruta.stem


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(prog="python -m scavengers.ver", description="Repite partidas en el visor web.")
    a.add_argument("archivos", nargs="+",
                   help="uno o más .visor.jsonl (de evaluar --visor), o una carpeta con varios; con más de uno, "
                        "el visor muestra un menú para pasar de uno a otro")
    a.add_argument("--puerto", type=int, default=8765)
    a.add_argument("--host", default="127.0.0.1",
                   help="dónde escucha (por defecto solo esta compu); 0.0.0.0 = toda la red local, "
                        "para verlo desde el teléfono en el mismo Wi-Fi")
    a.add_argument("--velocidad", type=float, default=10, help="minutos de juego por segundo (por defecto 10)")
    a.add_argument("--no-abrir", action="store_true", help="no abre el navegador")
    args = a.parse_args(argv)

    rutas = _archivos(args.archivos)
    if not rutas:
        print(f"No encuentro partidas en {' '.join(args.archivos)}", file=sys.stderr)
        return 1
    partidas = {r.name.replace(".visor.jsonl", "").replace(".jsonl", ""): r for r in rutas}
    nombres = {k: _nombre(r) for k, r in partidas.items()}
    servidor = crear_servidor(args.puerto, args.host, partida=partidas, nombres=nombres)
    titulo = (f"Repitiendo {rutas[0].name}" if len(rutas) == 1 else f"Repitiendo {len(rutas)} partidas, con un menú")
    url = imprimir_direcciones(f"{titulo} (Ctrl+C para parar):", args.host, args.puerto,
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
