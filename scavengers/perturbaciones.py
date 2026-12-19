"""Perturbaciones con semilla: ola de calor, plaga, evaporación, contaminación.

El calendario completo se arma al crear la simulación, con su propio
generador de números al azar. Por eso es idéntico para todos los agentes que
jueguen la misma semilla, hagan lo que hagan.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .config import TICKS_POR_HORA, TICKS_POR_DIA, Config
from .mundo import Mundo

TIPOS = ("ola_de_calor", "plaga", "evaporacion", "contaminacion")


@dataclass
class Perturbacion:
    tipo: str
    tick_inicio: int
    duracion: int            # ticks
    intensidad: float
    sector: tuple[int, int] = (0, 0)

    @property
    def tick_fin(self) -> int:
        return self.tick_inicio + self.duracion

    def describir(self) -> str:
        dia, resto = divmod(self.tick_inicio, TICKS_POR_DIA)
        hora = resto // TICKS_POR_HORA
        return (f"{self.tipo} día {dia} {hora:02d}:00, "
                f"{self.duracion // TICKS_POR_HORA} h, intensidad {self.intensidad:.2f}")


def ola_de_calor(tick_inicio: int, horas: int = 48, grados: float = 9.0) -> Perturbacion:
    return Perturbacion("ola_de_calor", tick_inicio, horas * TICKS_POR_HORA, grados)


def calendario(cfg: Config, rng: np.random.Generator, dias: int = 400) -> list[Perturbacion]:
    """Arma las perturbaciones de los próximos ``dias`` días de juego."""
    if not cfg.perturbaciones:
        return []
    k = cfg.lado // cfg.lado_sector
    lista: list[Perturbacion] = []
    lo, hi = cfg.dias_entre_perturbaciones
    t = rng.uniform(lo, hi) * TICKS_POR_DIA
    while t < dias * TICKS_POR_DIA:
        tipo = TIPOS[int(rng.integers(len(TIPOS)))]
        inicio = int(t)
        sector = (int(rng.integers(k)), int(rng.integers(k)))
        if tipo == "ola_de_calor":
            p = Perturbacion(tipo, inicio, int(rng.uniform(30, 60) * TICKS_POR_HORA),
                             float(rng.uniform(7.0, 10.0)))
        elif tipo == "plaga":
            p = Perturbacion(tipo, inicio, 3 * TICKS_POR_HORA, float(rng.uniform(0.6, 0.9)), sector)
        elif tipo == "evaporacion":
            p = Perturbacion(tipo, inicio, 6 * TICKS_POR_HORA, float(rng.uniform(0.08, 0.15)))
        else:  # contaminacion
            p = Perturbacion(tipo, inicio, 2 * TICKS_POR_HORA, float(rng.uniform(0.5, 0.8)), sector)
        lista.append(p)
        t += rng.uniform(lo, hi) * TICKS_POR_DIA
    return lista


def aplicar(perturbaciones: list[Perturbacion], mundo: Mundo, tick: int) -> list[str]:
    """Aplica lo que toque en este tick. Devuelve las que empiezan ahora."""
    mundo.temp_extra = 0.0
    empiezan = []
    for p in perturbaciones:
        if tick < p.tick_inicio or tick >= p.tick_fin:
            continue
        if tick == p.tick_inicio:
            empiezan.append(p.describir())
        fraccion = 1.0 / p.duracion  # las que se reparten en el tiempo
        if p.tipo == "ola_de_calor":
            # Sube en las primeras 6 h, se sostiene y baja en las últimas 6 h.
            rampa = 6 * TICKS_POR_HORA
            avance = min(tick - p.tick_inicio, p.tick_fin - tick) / rampa
            mundo.temp_extra += p.intensidad * min(1.0, avance)
        elif p.tipo == "plaga":
            # Mata una fracción de la comida de un sector y sus vecinos.
            ys, xs = _zona_ampliada(mundo, p.sector)
            matar = 1.0 - (1.0 - p.intensidad) ** fraccion
            muerta = mundo.comida[ys, xs] * matar
            mundo.comida[ys, xs] -= muerta
            mundo.desechos[ys, xs] += mundo.cfg.comida_muerta_a_desecho * muerta
        elif p.tipo == "evaporacion":
            mundo.sal = np.clip(mundo.sal + p.intensidad * fraccion, 0.0, 1.0)
        elif p.tipo == "contaminacion":
            ys, xs = mundo.rebanada_sector(*p.sector)
            mundo.desechos[ys, xs] = np.clip(mundo.desechos[ys, xs] + p.intensidad * fraccion, 0.0, 1.0)
    return empiezan


def _zona_ampliada(mundo: Mundo, sector: tuple[int, int]) -> tuple[slice, slice]:
    s = mundo.cfg.lado_sector
    n = mundo.cfg.lado
    sx, sy = sector
    return (slice(max(0, (sy - 1) * s), min(n, (sy + 2) * s)),
            slice(max(0, (sx - 1) * s), min(n, (sx + 2) * s)))
