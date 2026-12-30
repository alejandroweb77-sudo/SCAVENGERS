"""Juega partidas de evaluación y arma la tabla de resultados.

    python -m scavengers.evaluar --semillas 10 --dias 30

Corre en paralelo (un proceso por núcleo). Cada jugador juega las mismas
semillas, con las mismas perturbaciones.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import mean

from .config import MUNDOS, Config, config_de_mundo
from .jugadores import JUGADORES, TODOS, crear
from .partida import jugar


def _una(args: tuple) -> dict:
    (semilla, nombre, dias, perturbaciones, carpeta, despertares_por_dia, max_reglas, visor, criaturas, mundo,
     opciones) = args
    registro = Path(carpeta) / f"{mundo}_{nombre}_semilla{semilla}.jsonl" if carpeta else None
    emisor = None
    if visor:
        from .emisor import Emisor
        emisor = Emisor(Path(visor) / f"{mundo}_{nombre}_semilla{semilla}.visor.jsonl",
                        nombre=f"{nombre} · semilla {semilla}")
    config = config_de_mundo(mundo, perturbaciones=perturbaciones, num_criaturas=criaturas)
    r = jugar(semilla, crear(nombre, **opciones), dias=dias, config=config,
              registro=registro, despertares_por_dia=despertares_por_dia, emisor=emisor,
              **({} if max_reglas is None else {"max_reglas": max_reglas}))
    r["mundo"] = mundo
    return r


def evaluar(jugadores: list[str], semillas: list[int], dias: float = 60, perturbaciones: bool = True,
            carpeta: str | None = None, procesos: int | None = None,
            despertares_por_dia: int | None = None, max_reglas: int | None = None,
            visor: str | None = None, criaturas: int = Config.num_criaturas, mundo: str = "pulgas",
            **opciones) -> list[dict]:
    """``opciones`` (tope_usd, esfuerzo) van a los agentes LLM. ``visor``: carpeta donde
    guardar cada partida en el formato del visor web (``python -m scavengers.ver``)."""
    trabajos = [(s, j, dias, perturbaciones, carpeta, despertares_por_dia, max_reglas, visor, criaturas, mundo, opciones)
                for s in semillas for j in jugadores]
    for c in (carpeta, visor):
        if c:
            Path(c).mkdir(parents=True, exist_ok=True)
    if procesos == 1:
        return [_una(t) for t in trabajos]
    with ProcessPoolExecutor(max_workers=procesos) as ex:
        return list(ex.map(_una, trabajos))


def tabla(resultados: list[dict]) -> str:
    jugadores = list(dict.fromkeys(r["jugador"] for r in resultados))
    semillas = sorted({r["semilla"] for r in resultados})
    por = {(r["jugador"], r["semilla"]): r for r in resultados}
    ganadas = {j: 0 for j in jugadores}
    for s in semillas:
        mejor = max(jugadores, key=lambda j: por[(j, s)]["puntaje"])
        ganadas[mejor] += 1
    repro = any("nacidas" in r for r in resultados)
    cols = ["jugador", "puntaje", "tensión", "% seguro", "acciones", "despertares", "tokens", "US$"]
    cols += (["pob. media", "variación", "nacidas", "de efipio", "gen. máx", "muertes antes de tiempo", "ganó"] if repro
             else ["vivas", "muertes", "ganó"])
    filas = []
    for j in jugadores:
        rs = [por[(j, s)] for s in semillas]
        if repro:
            filas.append([
                j,
                f"{mean(r['puntaje'] for r in rs):+.3f}",
                f"{mean(r['tension_media'] for r in rs):.3f}",
                f"{mean(r['pct_seguro'] for r in rs):.0f}",
                f"{mean(r['acciones'] for r in rs):.0f}",
                f"{mean(r['despertares'] for r in rs):.0f}",
                f"{mean(r['tokens'] for r in rs):.0f}",
                f"{mean(r['dolares'] for r in rs):.3f}",
                f"{mean(r['poblacion_media'] for r in rs):.1f}",
                f"{mean(r['variacion_poblacion'] for r in rs):.2f}",
                f"{mean(r['nacidas'] for r in rs):.0f}",
                f"{mean(r['nacidas_de_efipio'] for r in rs):.1f}",
                f"{mean(r['generacion_max'] for r in rs):.1f}",
                f"{mean(r['muertes_antes_de_tiempo'] for r in rs):.1f}",
                f"{ganadas[j]}/{len(semillas)}",
            ])
            continue
        filas.append([
            j,
            f"{mean(r['puntaje'] for r in rs):+.3f}",
            f"{mean(r['tension_media'] for r in rs):.3f}",
            f"{mean(r['pct_seguro'] for r in rs):.0f}",
            f"{mean(r['acciones'] for r in rs):.0f}",
            f"{mean(r['despertares'] for r in rs):.0f}",
            f"{mean(r['tokens'] for r in rs):.0f}",
            f"{mean(r['dolares'] for r in rs):.3f}",
            f"{sum(r.get('vivas', r['sobrevivio']) for r in rs)}/{sum(r.get('criaturas', 1) for r in rs)}",
            f"{mean(r.get('muertes', 0 if r['sobrevivio'] else 1) for r in rs):.1f}",
            f"{ganadas[j]}/{len(semillas)}",
        ])
    anchos = [max(len(str(x)) for x in col) for col in zip(cols, *filas)]
    linea = lambda f: "  ".join(str(x).ljust(a) for x, a in zip(f, anchos))
    return "\n".join([linea(cols), linea(["-" * a for a in anchos])] + [linea(f) for f in filas])


def _semillas(texto: str) -> list[int]:
    """"10" = semillas 0 a 9; "3-7" = 3 a 7; "1,4,9" = esas."""
    if "," in texto:
        return [int(x) for x in texto.split(",")]
    if "-" in texto:
        a, b = texto.split("-")
        return list(range(int(a), int(b) + 1))
    return list(range(int(texto)))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m scavengers.evaluar",
                                description="Partidas de evaluación: mismas semillas para todos los jugadores.")
    p.add_argument("--jugadores", nargs="+", default=list(JUGADORES), choices=list(TODOS),
                   help="por defecto las tres estrategias de base; 'haiku' usa la API (cuesta), "
                        "'simulado' es el agente sin API")
    p.add_argument("--tope-usd", type=float, help="gasto máximo por partida de cada agente LLM (por defecto 0,50)")
    p.add_argument("--despertares-por-dia", type=int, metavar="N",
                   help="tope de despertares por día de juego, para todos los jugadores (por defecto 3). "
                        "Lo que pasa después del tope llega en el primer despertar del día siguiente")
    p.add_argument("--max-reglas", type=int, metavar="N",
                   help="reglas automáticas que puede tener cada jugador a la vez (por defecto 6)")
    p.add_argument("--esfuerzo", choices=["low", "medium", "high"], help="esfuerzo del agente LLM (por defecto low)")
    p.add_argument("--semillas", default="10", help='"10" = 0 a 9; "3-7"; "1,4,9" (por defecto 10)')
    p.add_argument("--dias", type=float, default=60,
                   help="días de juego por partida (por defecto 60: unas 4 o 5 generaciones de Daphnia)")
    p.add_argument("--criaturas", type=int, default=Config.num_criaturas, choices=range(1, 7), metavar="N",
                   help=f"criaturas de la colonia, de 1 a 6 (por defecto {Config.num_criaturas})")
    p.add_argument("--mundo", nargs="+", default=["pulgas"], choices=[*MUNDOS, "todos"],
                   help="qué mundo: fijo (sin reproducción), pulgas (Daphnia, por defecto), cianobacterias, "
                        "o varios (todos = los tres); una tabla por mundo")
    p.add_argument("--sin-perturbaciones", action="store_true", help="mundo en calma, para calibrar")
    p.add_argument("--registro", metavar="CARPETA", help="guarda un JSONL por partida en esa carpeta")
    p.add_argument("--visor", metavar="CARPETA",
                   help="guarda cada partida para verla en el visor web: python -m scavengers.ver ARCHIVO")
    p.add_argument("--procesos", type=int, default=os.cpu_count(), help="procesos en paralelo")
    p.add_argument("--json", metavar="ARCHIVO", help="guarda los resultados de cada partida en un JSON, para comparar")
    p.add_argument("--detalle", action="store_true", help="una línea por partida, además de la tabla")
    a = p.parse_args(argv)

    semillas = _semillas(a.semillas)
    print(f"{len(a.jugadores)} jugadores × {len(semillas)} semillas × {a.dias:g} días, "
          f"{a.criaturas} criatura{'s' if a.criaturas > 1 else ''}"
          f"{' sin perturbaciones' if a.sin_perturbaciones else ''}"
          f"{f', hasta {a.despertares_por_dia} despertares por día' if a.despertares_por_dia else ''}...\n",
          flush=True)
    if "haiku" in a.jugadores:
        tope = a.tope_usd if a.tope_usd is not None else 0.50
        print(f"Ojo: 'haiku' llama a la API de Anthropic. Tope: US$ {tope:.2f} por partida, "
              f"{len(semillas)} partidas → como mucho US$ {tope * len(semillas):.2f}.\n", flush=True)
    mundos = list(MUNDOS) if "todos" in a.mundo else list(dict.fromkeys(a.mundo))
    todos = []
    for mundo in mundos:
        rs = evaluar(a.jugadores, semillas, a.dias, not a.sin_perturbaciones, a.registro, a.procesos,
                     despertares_por_dia=a.despertares_por_dia, max_reglas=a.max_reglas, visor=a.visor,
                     criaturas=a.criaturas, mundo=mundo, tope_usd=a.tope_usd, esfuerzo=a.esfuerzo)
        todos += rs
        if len(mundos) > 1:
            print(f"\n== mundo: {MUNDOS[mundo]} ==")
        _imprimir(rs, a.detalle)
    if a.json:
        Path(a.json).write_text(json.dumps(todos, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"\nResultados guardados en {a.json}")
    return 0


def _imprimir(rs: list[dict], detalle: bool) -> None:
    if detalle:
        for r in rs:
            print(f"semilla {r['semilla']:>3}  {r['jugador']:<12} puntaje {r['puntaje']:+.3f}  "
                  f"tensión {r['tension_media']:.3f}  eco {r['termino_eco']:.2f}  "
                  f"acciones {r['acciones']:>4}  " + (
                      f"vivas {r['vivas']}  pob. media {r['poblacion_media']:.1f}  nacidas {r['nacidas']}  "
                      f"de efipio {r['nacidas_de_efipio']}  gen. {r['generacion_max']}  "
                      f"antes de tiempo {r['muertes_antes_de_tiempo']}" if "nacidas" in r
                      else f"vivas {r.get('vivas', int(r['sobrevivio']))}/{r.get('criaturas', 1)}"))
        print()
    print(tabla(rs))


if __name__ == "__main__":
    sys.exit(main())
