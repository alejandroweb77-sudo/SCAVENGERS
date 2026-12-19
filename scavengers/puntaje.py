"""Puntaje de una partida.

Tensión con la forma de Keramati y Gutkin (2014, eLife):

    D(H) = ( Σ_i  w_i · |h*_i − h_i|^n )^(1/m)     con  n > m > 1

H es el estado oculto de cada criatura (energía, sal, cansancio, estrés). Pasarse
del ideal también sube la tensión, así que sobrealimentar se castiga solo. Con
una colonia, D es la media de las criaturas en cada tick (una muerta cuenta con
la tensión máxima).

Sumar la recompensa r_t = D(H_t) − D(H_t+1) sin descuento da solo
D(inicio) − D(final), así que el puntaje usa la tensión media a lo largo del
tiempo:

    Puntaje = − media(D)
              − λ_eco · (fracción del tiempo en riesgo + 3 × fracción en colapso)
              − λ_acc · Σ |tamaño de cada acción| por día   (las reglas cuentan)
              − castigo × (muertes / criaturas de la colonia)

Los λ se calibraron con las tres estrategias de base (ver README y
``python -m scavengers.evaluar``).
"""

from __future__ import annotations

from dataclasses import dataclass, field

from .config import TICKS_POR_DIA, Config
from .simulacion import Simulacion
from .zonas import Nivel

VARIABLES = ("energia", "sal", "cansancio", "estres")


@dataclass
class ParametrosPuntaje:
    n: float = 3.0
    m: float = 2.0
    pesos: dict[str, float] = field(default_factory=lambda: {v: 0.25 for v in VARIABLES})
    lambda_eco: float = 0.1
    lambda_acc: float = 0.01
    castigo_muerte: float = 0.25

    def __post_init__(self):
        if not self.n > self.m > 1:
            raise ValueError("el paper pide n > m > 1")


def ideales(cfg: Config) -> dict[str, float]:
    return {"energia": cfg.ideal_energia, "sal": cfg.ideal_sal,
            "cansancio": cfg.ideal_cansancio, "estres": cfg.ideal_estres}


def tension(estado: dict[str, float], ideal: dict[str, float], p: ParametrosPuntaje) -> float:
    total = sum(p.pesos[v] * abs(ideal[v] - estado[v]) ** p.n for v in VARIABLES)
    return total ** (1.0 / p.m)


def tension_maxima(ideal: dict[str, float], p: ParametrosPuntaje) -> float:
    """La tensión de una criatura muerta: cada variable en su peor extremo."""
    peor = {v: (0.0 if ideal[v] >= 0.5 else 1.0) for v in VARIABLES}
    return tension(peor, ideal, p)


class Contador:
    """Acumula tick a tick lo que hace falta para el puntaje."""

    def __init__(self, sim: Simulacion, params: ParametrosPuntaje | None = None):
        self.p = params or ParametrosPuntaje()
        self.ideal = ideales(sim.cfg)
        self.d_max = tension_maxima(self.ideal, self.p)
        self.ticks = 0
        self.suma_tension = 0.0
        self.ticks_seguro = 0
        self.ticks_riesgo = 0
        self.ticks_colapso = 0
        self.tick_muerte: int | None = None
        self.n_criaturas = sim.n_criaturas
        self.muertes = 0
        self.vivas = sim.n_criaturas

    def registrar(self, sim: Simulacion) -> float:
        """Llamar una vez por tick, después de ``sim.paso()``. Devuelve D de este tick
        (la media de la colonia)."""
        ds = [tension(c.estado_oculto(), self.ideal, self.p) if c.viva else self.d_max
              for c in sim.criaturas]
        d = sum(ds) / len(ds)
        self.muertes = len(sim.muertes)
        self.vivas = len(sim.vivas())
        if self.muertes and self.tick_muerte is None:
            self.tick_muerte = sim.muertes[0]["tick"]
        self.suma_tension += d
        peor = max(sim.niveles.values())
        if peor == Nivel.COLAPSO:
            self.ticks_colapso += 1
        elif peor == Nivel.RIESGO:
            self.ticks_riesgo += 1
        else:
            self.ticks_seguro += 1
        self.ticks += 1
        return d

    def resultado(self, acciones: list[dict]) -> dict:
        t = max(1, self.ticks)
        dias = t / TICKS_POR_DIA
        tension_media = self.suma_tension / t
        eco = (self.ticks_riesgo + 3 * self.ticks_colapso) / t
        tamano = sum(a["tamano"] for a in acciones)
        murio = self.muertes > 0
        puntaje = (-tension_media
                   - self.p.lambda_eco * eco
                   - self.p.lambda_acc * tamano / dias
                   - self.p.castigo_muerte * min(1.0, self.muertes / self.n_criaturas))
        return {
            "puntaje": puntaje,
            "tension_media": tension_media,
            "termino_eco": eco,
            "pct_seguro": 100.0 * self.ticks_seguro / t,
            "acciones": len(acciones),
            "tamano_acciones": tamano,
            "sobrevivio": not murio,
            "tick_muerte": self.tick_muerte,
            "criaturas": self.n_criaturas,
            "muertes": self.muertes,
            "vivas": self.vivas,
        }
