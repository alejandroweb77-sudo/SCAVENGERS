"""La criatura: un gusano simple inspirado en C. elegans, sin conectoma.

Tiene un estado oculto (energía, sal interna, cansancio, estrés, salud) y una
conducta observable de seis modos. La regla central viene de la biología
real: el gusano se orienta con piruetas, y la probabilidad de girar sigue a
la tasa de cambio de lo que necesita (Pierce-Shimomura y otros, 1999). Con
hambre y alejándose de la comida gira mucho; saciado casi no gira.
"""

from __future__ import annotations

import math
from collections import deque
from enum import Enum

import numpy as np

from .config import Config
from .mundo import Mundo


class Modo(str, Enum):
    AVANZAR = "avanzar"
    GIRAR = "girar"
    ESCAPAR = "escapar"
    PAUSA = "pausa"
    DORMIR = "dormir"
    DORMIR_ESTRES = "dormir_estres"


def _acotar(v: float) -> float:
    return 0.0 if v < 0.0 else 1.0 if v > 1.0 else float(v)


MODOS_QUIETOS = (Modo.PAUSA, Modo.DORMIR, Modo.DORMIR_ESTRES)
MODOS_DORMIDOS = (Modo.DORMIR, Modo.DORMIR_ESTRES)


class Criatura:
    def __init__(self, cfg: Config, rng: np.random.Generator, generacion: int = 1):
        self.cfg = cfg
        self.rng = rng
        self.generacion = generacion
        n = cfg.lado
        self.x = float(rng.uniform(0.25 * n, 0.75 * n))
        self.y = float(rng.uniform(0.25 * n, 0.75 * n))
        self.rumbo = float(rng.uniform(0, 2 * math.pi))
        # Estado oculto: el agente nunca lo ve.
        self.energia = cfg.ideal_energia
        self.sal = cfg.ideal_sal
        self.cansancio = cfg.ideal_cansancio
        self.estres = cfg.ideal_estres
        self.salud = 1.0
        self.viva = True
        self.causa_muerte: str | None = None
        # Conducta.
        self.modo = Modo.AVANZAR
        self.ticks_en_modo = 0       # cuánto le queda a un modo con duración
        self._toque_pendiente = False
        self._recuerdo_comida: deque[float] = deque(maxlen=cfg.ventana_gradiente)
        self._recuerdo_sal: deque[float] = deque(maxlen=cfg.ventana_gradiente)

    # ------------------------------------------------------------------ utilidades
    def celda(self) -> tuple[int, int]:
        """(fila, columna) = (y, x) de la celda donde está."""
        n = self.cfg.lado
        return min(n - 1, int(self.y)), min(n - 1, int(self.x))

    def estado_oculto(self) -> dict[str, float]:
        return {
            "energia": self.energia,
            "sal": self.sal,
            "cansancio": self.cansancio,
            "estres": self.estres,
            "salud": self.salud,
        }

    def extremos(self, desecho_celda: float) -> list[str]:
        """Necesidades en extremo: cada una resta salud mientras dure."""
        e = []
        if self.energia < 0.15:
            e.append("hambre")
        if self.energia > 0.95:
            e.append("empacho")
        if abs(self.sal - self.cfg.ideal_sal) > 0.3:
            e.append("sal")
        if self.cansancio > 0.9:
            e.append("agotamiento")
        if self.estres > 0.8:
            e.append("estres")
        if desecho_celda > 0.6:
            e.append("desechos")
        return e

    # ------------------------------------------------------------------ toque
    def tocar_suave(self) -> str:
        """Prueba si responde. Informa, pero sube el estrés 0,05."""
        if not self.viva:
            return "no responde"
        self.estres = min(1.0, self.estres + 0.05)
        if self.modo == Modo.DORMIR_ESTRES:
            return "casi no responde"
        if self.energia < 0.1 or self.salud < 0.3:
            return "responde débil"
        self._toque_pendiente = True
        return "responde"

    # ------------------------------------------------------------------ un tick
    def paso(self, mundo: Mundo, tick: int) -> dict:
        """Avanza un tick. Devuelve lo observable de este tick."""
        if not self.viva:
            return {"modo": None, "x": self.x, "y": self.y, "giro": False, "sobre_comida": False}

        cfg = self.cfg
        rng = self.rng
        fila, col = self.celda()
        comida_aca = float(mundo.comida[fila, col])
        sal_aca = float(mundo.sal[fila, col])
        desecho_aca = float(mundo.desechos[fila, col])
        temp = mundo.temperatura
        de_noche = mundo.luz == 0

        # Tasa de cambio de lo que siente (contra hace unos ticks).
        d_comida = comida_aca - self._recuerdo_comida[0] if self._recuerdo_comida else 0.0
        d_sal = sal_aca - self._recuerdo_sal[0] if self._recuerdo_sal else 0.0
        self._recuerdo_comida.append(comida_aca)
        self._recuerdo_sal.append(sal_aca)

        # --- Elegir modo ------------------------------------------------------
        estimulo_malo = self._toque_pendiente
        self._toque_pendiente = False
        if temp > 25.0 and rng.random() < 0.03:
            estimulo_malo = True
        if desecho_aca > 0.5 and rng.random() < 0.2:
            estimulo_malo = True

        anterior = self.modo
        giro = False
        if estimulo_malo and self.modo != Modo.DORMIR_ESTRES:
            self.modo = Modo.ESCAPAR
            self.ticks_en_modo = 5
            self.estres = min(1.0, self.estres + 0.05)
            self.rumbo += math.pi + rng.normal(0, 0.6)
            giro = True
        elif self.modo == Modo.DORMIR_ESTRES and self.estres > 0.3:
            pass  # duerme profundo hasta calmarse
        elif self.modo == Modo.DORMIR and self.cansancio > 0.1:
            pass  # duerme hasta descansar
        elif self.modo in (Modo.GIRAR, Modo.ESCAPAR, Modo.PAUSA) and self.ticks_en_modo > 0:
            self.ticks_en_modo -= 1
        else:
            nec_comida = max(0.0, cfg.ideal_energia - self.energia)
            nec_sal = abs(cfg.ideal_sal - self.sal)
            busca_sal = 1.0 if self.sal < cfg.ideal_sal else -1.0  # el signo: buscar o evitar
            d_sal_deseada = busca_sal * d_sal
            p_girar = 0.01 + cfg.ganancia_quimiotaxis * (
                nec_comida * max(0.0, -d_comida) + nec_sal * max(0.0, -d_sal_deseada))
            if self.estres > 0.6:
                self.modo = Modo.DORMIR_ESTRES
            elif self.cansancio > 0.7 or (de_noche and self.cansancio > 0.4):
                self.modo = Modo.DORMIR
            elif self.energia < 0.08:
                self.modo, self.ticks_en_modo = Modo.PAUSA, 30   # agotada por hambre
            elif rng.random() < p_girar:
                self.modo, self.ticks_en_modo = Modo.GIRAR, 3
                self.rumbo = float(rng.uniform(0, 2 * math.pi))
                giro = True
            elif rng.random() < 0.02 * self.energia:
                self.modo, self.ticks_en_modo = Modo.PAUSA, int(rng.integers(5, 30))
            else:
                self.modo = Modo.AVANZAR

        # --- Moverse ------------------------------------------------------------
        se_mueve = self.modo in (Modo.AVANZAR, Modo.ESCAPAR, Modo.GIRAR)
        if self.modo in (Modo.AVANZAR, Modo.ESCAPAR):
            vel = cfg.velocidad_lenta if self.energia > 0.85 else cfg.velocidad
            if self.modo == Modo.ESCAPAR:
                vel *= 1.5
            self.rumbo += float(rng.normal(0, 0.15))
            self._mover(vel)

        # --- Fisiología -----------------------------------------------------------
        duerme = self.modo in MODOS_DORMIDOS
        self.energia -= 0.0006 if se_mueve else 0.0002
        if not duerme and self.modo != Modo.ESCAPAR:
            # Con comida muy densa sigue comiendo aunque esté llena: así
            # sobrealimentar la empacha (energía > 0,85 la pone lenta).
            umbral = 0.9 + 0.4 * max(0.0, comida_aca - 0.6)
            apetito = _acotar((umbral - self.energia) / 0.3)
            comido = cfg.tasa_comer * comida_aca * apetito
            mundo.comida[fila, col] -= comido
            mundo.desechos[fila, col] += cfg.desecho_por_comida * comido
            self.energia += comido
        self.sal += 0.002 * (sal_aca - self.sal)
        if se_mueve:
            self.cansancio += 0.0008
        elif duerme:
            self.cansancio -= 0.002
        self.cansancio += 0.0003 * self.estres
        self.estres *= 0.99 if duerme else 0.995
        self.estres += 0.002 * max(0.0, temp - 25.0) + 0.002 * max(0.0, 15.0 - temp)
        if desecho_aca > 0.3:
            self.estres += 0.001 * (desecho_aca - 0.3) / 0.3
        if anterior != self.modo and anterior in MODOS_QUIETOS and self.modo == Modo.ESCAPAR:
            self.estres += 0.02  # despertar de golpe estresa

        self.energia = _acotar(self.energia)
        self.sal = _acotar(self.sal)
        self.cansancio = _acotar(self.cansancio)
        self.estres = _acotar(self.estres)

        extremos = self.extremos(desecho_aca)
        if extremos:
            self.salud -= 0.001 * len(extremos)
        elif self.modo == Modo.DORMIR:
            self.salud += 0.0005
        self.salud = _acotar(self.salud)
        if self.salud <= 0.0:
            self.viva = False
            self.causa_muerte = ", ".join(extremos)

        return {
            "modo": self.modo.value,
            "x": self.x,
            "y": self.y,
            "giro": giro,
            "sobre_comida": comida_aca > 0.1,
        }

    def _mover(self, vel: float) -> None:
        n = self.cfg.lado
        lim = n - 1e-6
        nx = self.x + vel * math.cos(self.rumbo)
        ny = self.y + vel * math.sin(self.rumbo)
        if nx < 0 or nx > lim:
            self.rumbo = math.pi - self.rumbo
            nx = min(max(nx, 0.0), lim)
        if ny < 0 or ny > lim:
            self.rumbo = -self.rumbo
            ny = min(max(ny, 0.0), lim)
        self.x, self.y = nx, ny
