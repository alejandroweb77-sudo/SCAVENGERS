"""Correr el simulador desde la consola: ``python -m scavengers --help``."""

from __future__ import annotations

import argparse
import sys

from .config import MUNDOS, config_de_mundo, TICKS_POR_HORA, TICKS_POR_DIA, Config
from .perturbaciones import ola_de_calor
from .simulacion import Simulacion

NIVELES_COMIDA = " .:-=+*#"


def mapa(sim: Simulacion) -> str:
    """La placa en texto: densidad de comida, desechos (x) y las criaturas (1 a 6, † si murió)."""
    m = sim.mundo
    n = m.cfg.lado
    donde = {c.celda(): (str(i + 1) if sim.n_criaturas > 1 else "@") if c.viva else "†"
             for i, c in reversed(list(enumerate(sim.criaturas)))}
    lineas = []
    for y in range(n):
        fila = []
        for x in range(n):
            if (y, x) in donde:
                fila.append(donde[(y, x)])
            elif m.desechos[y, x] > sim.cfg.zona_desechos.seguro[1]:
                fila.append("x")
            else:
                i = min(len(NIVELES_COMIDA) - 1, int(m.comida[y, x] * len(NIVELES_COMIDA)))
                fila.append(NIVELES_COMIDA[i])
        lineas.append(" ".join(fila))
    return "\n".join(lineas)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="python -m scavengers",
        description="SCAVENGERS etapa 1: corre el ecosistema sin agente y muestra lo que pasa.",
    )
    p.add_argument("--dias", type=float, default=3, help="días de juego a correr (por defecto 3)")
    p.add_argument("--semilla", type=int, default=0, help="semilla de la partida (por defecto 0)")
    p.add_argument("--sin-perturbaciones", action="store_true", help="apaga el calendario de perturbaciones")
    p.add_argument("--ola-de-calor", type=int, metavar="DIA",
                   help="agrega una ola de calor de 48 h que empieza ese día a las 10:00")
    p.add_argument("--perpetuo", action="store_true",
                   help="si la criatura muere, aparece otra a las 24 h (mundo perpetuo)")
    p.add_argument("--criaturas", type=int, default=Config.num_criaturas, choices=range(1, 7), metavar="N",
                   help=f"criaturas de la colonia, de 1 a 6 (por defecto {Config.num_criaturas})")
    p.add_argument("--mundo", default="pulgas", choices=list(MUNDOS),
                   help="fijo (sin reproducción), pulgas (Daphnia, por defecto) o cianobacterias")
    p.add_argument("--cada", type=float, default=6, metavar="HORAS",
                   help="cada cuántas horas de juego imprimir una línea (por defecto 6)")
    p.add_argument("--eventos", action="store_true", help="imprime los eventos (zonas, perturbaciones, muertes)")
    p.add_argument("--mapa", action="store_true", help="dibuja la placa al final")
    p.add_argument("--guardar", metavar="ARCHIVO", help="guarda el estado al final")
    p.add_argument("--cargar", metavar="ARCHIVO", help="retoma una partida guardada")
    a = p.parse_args(argv)

    if a.cargar:
        sim = Simulacion.cargar(a.cargar)
        print(f"Retomo la partida de semilla {sim.semilla} en {sim.hora_texto()}")
    else:
        extra = [ola_de_calor(a.ola_de_calor * TICKS_POR_DIA + 10 * TICKS_POR_HORA)] if a.ola_de_calor is not None else []
        sim = Simulacion(a.semilla, config_de_mundo(a.mundo, perturbaciones=not a.sin_perturbaciones, num_criaturas=a.criaturas),
                         extra=extra, reaparecer=a.perpetuo)

    print("Leyenda: comi/sal/temp/dese = ambiente; ! = riesgo, X = colapso.")
    print("E S C Es = energía, sal interna, cansancio, estrés (estado oculto: el agente no lo ve).\n")
    cada = max(1, int(a.cada * TICKS_POR_HORA))
    total = int(a.dias * TICKS_POR_DIA)
    print(sim.linea())
    for i in range(total):
        eventos = sim.paso()
        if a.eventos:
            for e in eventos:
                if e["tipo"] != "accion":
                    print(f"  · {e['hora']}  {e['tipo']}: {e['detalle']}")
        if (i + 1) % cada == 0:
            print(sim.linea())

    print()
    if sim.muertes:
        for m in sim.muertes:
            quien = f"la criatura {m.get('criatura', 0) + 1}, " if sim.n_criaturas > 1 else ""
            print(f"Murió {quien}generación {m['generacion']}, en {sim.hora_texto(m['tick'])} ({m['causa']}).")
    else:
        print("La criatura sigue viva." if sim.n_criaturas == 1 else "Las criaturas siguen vivas.")
    print("Conducta observable de las últimas 2 h (lo que vería el agente):")
    for i in range(sim.n_criaturas):
        if sim.n_criaturas > 1:
            print(f" criatura {i + 1}:")
        for k, v in sim.resumen_conducta(i=i).items():
            print(f"  {k}: {v}")
    if a.mapa:
        print("\n" + mapa(sim))
    if a.guardar:
        sim.guardar(a.guardar)
        print(f"\nGuardado en {a.guardar}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
