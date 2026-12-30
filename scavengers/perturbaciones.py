"""Perturbaciones con semilla: ola de calor, plaga, evaporación, contaminación.

- ola de calor: un frente de aire caliente que entra por un lado de la bandeja
  y la cruza en unas 3 h; el agua lo sigue con su inercia y el calor se difunde;
- plaga: mata algas en una zona (lo muerto pasa a desechos);
- evaporación: el rellenador automático se queda sin agua por uno o dos días,
  el nivel baja y todo lo disuelto se concentra (sal, amonio, nitrato...);
- contaminación: cae materia orgánica en un sector (desechos).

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
            # La intensidad elige cuánto dura sin agua el rellenador: 32 a 60 h.
            intensidad = float(rng.uniform(0.08, 0.15))
            p = Perturbacion(tipo, inicio, int(400 * intensidad * TICKS_POR_HORA), intensidad)
        else:  # contaminacion
            p = Perturbacion(tipo, inicio, 2 * TICKS_POR_HORA, float(rng.uniform(0.5, 0.8)), sector)
        lista.append(p)
        t += rng.uniform(lo, hi) * TICKS_POR_DIA
    return lista


# Por dónde entra el frente de la ola de calor, según el sector sorteado.
LADOS = ("oeste", "este", "norte", "sur")
HORAS_CRUCE_FRENTE = 3.0


def frente(mundo: Mundo, p: Perturbacion) -> np.ndarray:
    """Retraso (ticks) con el que el frente de la ola llega a cada celda."""
    n = mundo.cfg.lado
    ys, xs = np.mgrid[0:n, 0:n] + 0.5
    lado = LADOS[(p.sector[0] + p.sector[1]) % 4]
    distancia = {"oeste": xs, "este": n - xs, "norte": ys, "sur": n - ys}[lado]
    return distancia / n * HORAS_CRUCE_FRENTE * TICKS_POR_HORA


def aplicar(perturbaciones: list[Perturbacion], mundo: Mundo, tick: int) -> list[str]:
    """Aplica lo que toque en este tick. Devuelve las que empiezan ahora."""
    empiezan = []
    calor = None
    rellenador = True
    cfg = mundo.cfg
    for p in perturbaciones:
        if p.tipo == "ola_de_calor":
            fin = p.tick_fin + HORAS_CRUCE_FRENTE * TICKS_POR_HORA
            if tick < p.tick_inicio or tick >= fin:
                continue
        elif tick < p.tick_inicio or tick >= p.tick_fin:
            continue
        if tick == p.tick_inicio:
            empiezan.append(p.describir())
        fraccion = 1.0 / p.duracion  # las que se reparten en el tiempo
        if p.tipo == "ola_de_calor":
            # En cada celda sube en 6 h, se sostiene y baja en 6 h, con el retraso del frente.
            if tick % cfg.ticks_por_paso_fisico:
                continue        # el aire solo importa en los pasos físicos
            rampa = 6 * TICKS_POR_HORA
            local = tick - p.tick_inicio - frente(mundo, p)
            avance = np.clip(np.minimum(local, p.duracion - local) / rampa, 0.0, 1.0)
            calor = (calor if calor is not None else 0.0) + p.intensidad * avance
        elif p.tipo == "plaga":
            # Mata una fracción de la comida de un sector y sus vecinos.
            ys, xs = _zona_ampliada(mundo, p.sector)
            matar = 1.0 - (1.0 - p.intensidad) ** fraccion
            for algas in mundo.algas_libres():      # con la hidra, las dos Chlorella
                muerta = algas[ys, xs] * matar
                algas[ys, xs] -= muerta
                mundo.desechos[ys, xs] += (muerta * cfg.n_algas_por_cobertura
                                           * mundo.litros_celda_ref() / mundo.litros_celda()[ys, xs])
        elif p.tipo == "evaporacion":
            rellenador = False
        elif p.tipo == "contaminacion":
            # Materia orgánica: intensidad 0,5 a 0,8 → 5 a 8 mg N/L de desechos en el sector.
            ys, xs = mundo.rebanada_sector(*p.sector)
            agregado = 10.0 * p.intensidad * fraccion
            mundo.desechos[ys, xs] += agregado
            mundo.balance["n_entra_mg"] += agregado * float(mundo.litros_celda()[ys, xs].sum())
    if tick % cfg.ticks_por_paso_fisico == 0:
        if calor is None:
            mundo.temp_extra.fill(0.0)
        else:
            mundo.temp_extra = np.broadcast_to(calor, mundo.temp_extra.shape).astype(float)
    mundo.rellenador = rellenador
    return empiezan


def _zona_ampliada(mundo: Mundo, sector: tuple[int, int]) -> tuple[slice, slice]:
    s = mundo.cfg.lado_sector
    n = mundo.cfg.lado
    sx, sy = sector
    return (slice(max(0, (sy - 1) * s), min(n, (sy + 2) * s)),
            slice(max(0, (sx - 1) * s), min(n, (sx + 2) * s)))
