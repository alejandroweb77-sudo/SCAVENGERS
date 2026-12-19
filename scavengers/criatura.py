"""La criatura: un gusano simple inspirado en C. elegans, sin conectoma.

Tiene un estado oculto (energía, sal interna, cansancio, estrés, salud) y una
conducta observable de seis modos. Vive en el agua del terrario: siente la
temperatura, el oxígeno, el amoníaco libre, el nitrito y el pH de su celda.
Su metabolismo sigue a Arrhenius, respira O2 y excreta amonio; lo que come y
lo que quema conserva la energía y el nitrógeno. La regla central viene de la biología
real: el gusano se orienta con piruetas, y la probabilidad de girar sigue a
la tasa de cambio de lo que necesita (Pierce-Shimomura y otros, 1999). Con
hambre y alejándose de la comida gira mucho; saciado casi no gira.
"""

from __future__ import annotations

import math
from collections import deque
from enum import Enum

import numpy as np

from . import quimica as q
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
    def __init__(self, cfg: Config, rng: np.random.Generator, generacion: int = 1, indice: int = 0):
        self.cfg = cfg
        self.rng = rng
        self.generacion = generacion
        self.indice = indice      # su lugar en la colonia (0 = la primera)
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
        self.intestino = 0.0      # mg N de heces que todavía no dejó
        self.viva = True
        self.causa_muerte: str | None = None
        # Conducta.
        self.modo = Modo.AVANZAR
        self.ticks_en_modo = 0       # cuánto le queda a un modo con duración
        self._toque_pendiente = False
        self._recuerdo_comida: deque[float] = deque(maxlen=cfg.ventana_gradiente)
        self._recuerdo_sal: deque[float] = deque(maxlen=cfg.ventana_gradiente)
        self._recuerdo_planta: deque[float] = deque(maxlen=cfg.ventana_gradiente)
        self._recuerdo_prof: deque[float] = deque(maxlen=cfg.ventana_gradiente)
        # Variación individual: misma especie, cada una un poco distinta.
        sd = cfg.variacion_individual
        if cfg.num_criaturas > 1 and sd > 0:
            f = np.clip(rng.normal(1.0, sd, size=3), 1.0 - 2 * sd, 1.0 + 2 * sd)
        else:
            f = np.ones(3)
        self.rasgos = {"velocidad": float(f[0]), "apetito": float(f[1]), "metabolismo": float(f[2])}
        # Cada una prefiere una profundidad un poco distinta (±2 mm alrededor de la de la especie).
        variacion_prof = float(np.clip(rng.normal(0.0, 0.002), -0.004, 0.004)) if cfg.num_criaturas > 1 else 0.0
        self.prof_preferida = cfg.profundidad_preferida_m + variacion_prof

    def __setstate__(self, estado: dict) -> None:
        estado.setdefault("indice", 0)
        estado.setdefault("rasgos", {"velocidad": 1.0, "apetito": 1.0, "metabolismo": 1.0})
        estado.setdefault("prof_preferida", estado["cfg"].profundidad_preferida_m)
        estado.setdefault("_recuerdo_prof", deque(maxlen=estado["cfg"].ventana_gradiente))
        self.__dict__.update(estado)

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

    def extremos(self, local: dict[str, float]) -> list[str]:
        """Necesidades en extremo: cada una resta salud mientras dure.

        ``local`` es el agua de su celda: oxígeno, amoníaco libre, nitrito
        efectivo y pH."""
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
        if local.get("oxigeno", 9.0) < 2.0:
            e.append("hipoxia")
        if local.get("amoniaco", 0.0) > 0.3:
            e.append("amoniaco")
        if local.get("nitrito", 0.0) > 5.0:
            e.append("nitrito")
        ph = local.get("ph", 8.0)
        if ph < 6.0 or ph > 9.5:
            e.append("ph")
        return e

    def n_por_energia(self, mundo: Mundo) -> float:
        """mg de nitrógeno que hay en una unidad de energía de reserva.

        Una unidad de energía es lo que asimila de comer una celda entera de
        algas: la energía y el nitrógeno van juntos (la reserva es biomasa)."""
        c = self.cfg
        return c.asimilacion * c.n_algas_por_cobertura * mundo.litros_celda_ref() * c.escala_cuerpo

    def nitrogeno_mg(self, mundo: Mundo) -> float:
        """El nitrógeno de su reserva y su intestino (para la cuenta de conservación)."""
        return self.energia * self.n_por_energia(mundo) + self.intestino if self.viva else 0.0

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
    def paso(self, mundo: Mundo, tick: int,
             vecinas: list[tuple[float, float, bool]] | None = None) -> dict:
        """Avanza un tick. Devuelve lo observable de este tick.

        ``vecinas``: (x, y, duerme) de las otras criaturas vivas de la colonia.
        Despiertas y cerca la estresan y la empujan a alejarse; dormidas cerca
        son un dormidero compartido."""
        if not self.viva:
            return {"modo": None, "x": self.x, "y": self.y, "giro": False, "sobre_comida": False,
                    "amontonada": False}

        cfg = self.cfg
        rng = self.rng
        fila, col = self.celda()
        comida_aca = float(mundo.comida[fila, col])
        sal_gkg = float(mundo.sal[fila, col])
        sal_aca = sal_gkg / cfg.sal_escala             # en la escala de su sal interna
        desecho_aca = float(mundo.desechos[fila, col])
        temp = float(mundo.temp[fila, col])
        o2 = float(mundo.oxigeno[fila, col])
        nh3 = float(mundo.nh3[fila, col])
        # El cloruro compite con el nitrito en las branquias y lo hace menos tóxico
        # (Russo y Thurston 1977): con 10 g/kg de sal, el nitrito pesa la mitad.
        nitrito = float(mundo.nitrito[fila, col]) / (1.0 + sal_gkg / 10.0)
        ph = float(mundo.ph[fila, col])
        local = {"oxigeno": o2, "amoniaco": nh3, "nitrito": nitrito, "ph": ph}
        de_noche = mundo.luz == 0
        f_met = float(q.arrhenius(temp, cfg.ea_criatura_ev))

        # Tasa de cambio de lo que siente (contra hace unos ticks).
        d_comida = comida_aca - self._recuerdo_comida[0] if self._recuerdo_comida else 0.0
        d_sal = sal_aca - self._recuerdo_sal[0] if self._recuerdo_sal else 0.0
        self._recuerdo_comida.append(comida_aca)
        self._recuerdo_sal.append(sal_aca)
        # Refugio: entre plantas se esconde para dormir (tigmotaxis). Mira el cambio relativo.
        planta_aca = float(mundo.planta[fila, col])
        antes_pl = self._recuerdo_planta[0] if self._recuerdo_planta else planta_aca
        d_planta = (planta_aca - antes_pl) / max(antes_pl, cfg.planta_semillas)
        self._recuerdo_planta.append(planta_aca)
        refugio = planta_aca > cfg.refugio_umbral
        # Profundidad: siente si baja o sube (la presión y la luz cambian con el fondo).
        prof_aca = float(mundo.prof()[fila, col])
        antes_prof = self._recuerdo_prof[0] if self._recuerdo_prof else prof_aca
        d_prof = (prof_aca - antes_prof) / cfg.profundidad_m        # > 0: va hacia lo hondo
        self._recuerdo_prof.append(prof_aca)
        # Las vecinas: cuántas despiertas están encima y dónde, y si alguna duerme cerca.
        r2 = cfg.radio_amontonamiento ** 2
        cerca_despiertas: list[tuple[float, float]] = []
        dormidero = False
        for vx, vy, vduerme in vecinas or ():
            if (vx - self.x) ** 2 + (vy - self.y) ** 2 <= r2:
                if vduerme:
                    dormidero = True
                else:
                    cerca_despiertas.append((vx, vy))
        refugio = refugio or (dormidero and de_noche)

        # --- Elegir modo ------------------------------------------------------
        estimulo_malo = self._toque_pendiente
        self._toque_pendiente = False
        if temp > 25.0 and rng.random() < 0.03:
            estimulo_malo = True
        if (desecho_aca > 5.0 or nh3 > 0.1) and rng.random() < 0.2:
            estimulo_malo = True      # evita el amoníaco y la materia en descomposición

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
            # Se aleja de su profundidad preferida: gira más. Estresada, además evita bajar
            # a las cuencas, donde el agua se estanca (menos oxígeno, más amoníaco).
            # Con hambre, buscar comida va primero.
            saciada = _acotar((self.energia - 0.35) / 0.3)
            lejos_antes = abs(antes_prof - self.prof_preferida)
            lejos_ahora = abs(prof_aca - self.prof_preferida)
            p_girar += (cfg.ganancia_profundidad * saciada
                        * max(0.0, lejos_ahora - lejos_antes) / cfg.profundidad_m)
            p_girar += cfg.ganancia_cuenca * max(0.0, self.estres - 0.3) * max(0.0, d_prof)
            if de_noche or self.cansancio > 0.4:
                # Cansada, busca refugio: gira si se aleja de las plantas.
                p_girar += cfg.ganancia_refugio * self.cansancio * saciada * max(0.0, -d_planta)
            if self.estres > 0.6:
                self.modo = Modo.DORMIR_ESTRES
            elif self.cansancio > 0.7 or (de_noche and self.cansancio > (0.4 if refugio or saciada < 0.5 else 0.55)):
                self.modo = Modo.DORMIR
            elif self.energia < 0.08:
                self.modo, self.ticks_en_modo = Modo.PAUSA, 30   # agotada por hambre
            elif rng.random() < p_girar:
                self.modo, self.ticks_en_modo = Modo.GIRAR, 3
                self.rumbo = float(rng.uniform(0, 2 * math.pi))
                giro = True
            elif cerca_despiertas and rng.random() < cfg.evitar_amontonamiento:
                # Amontonada: se da vuelta, lejos del centro de las vecinas.
                cx = sum(v[0] for v in cerca_despiertas) / len(cerca_despiertas)
                cy = sum(v[1] for v in cerca_despiertas) / len(cerca_despiertas)
                self.modo, self.ticks_en_modo = Modo.GIRAR, 3
                self.rumbo = math.atan2(self.y - cy, self.x - cx) + float(rng.normal(0, 0.5))
                giro = True
            elif rng.random() < 0.02 * self.energia:
                self.modo, self.ticks_en_modo = Modo.PAUSA, int(rng.integers(5, 30))
            else:
                self.modo = Modo.AVANZAR

        # --- Moverse ------------------------------------------------------------
        se_mueve = self.modo in (Modo.AVANZAR, Modo.ESCAPAR, Modo.GIRAR)
        if self.modo in (Modo.AVANZAR, Modo.ESCAPAR):
            vel = (cfg.velocidad_lenta if self.energia > 0.85 else cfg.velocidad) * self.rasgos["velocidad"]
            if self.modo == Modo.ESCAPAR:
                vel *= 1.5
            if o2 < cfg.o2_hipoxia:
                vel *= max(0.3, o2 / cfg.o2_hipoxia)   # sin oxígeno no le da el cuerpo
            self.rumbo += float(rng.normal(0, 0.15))
            self._mover(vel)

        # --- Fisiología -----------------------------------------------------------
        # Metabolismo: Arrhenius con la temperatura de su celda, más el costo de
        # regular su sal interna cuando el agua no es isosmótica.
        duerme = self.modo in MODOS_DORMIDOS
        iso = cfg.sal_isosmotica
        gasto = ((0.0006 if se_mueve else 0.0002) * f_met * self.rasgos["metabolismo"]
                 * (1.0 + cfg.costo_osmotico * abs(sal_gkg - iso)))
        if not duerme and self.modo != Modo.ESCAPAR:
            # Con comida muy densa sigue comiendo aunque esté llena: así
            # sobrealimentar la empacha (energía > 0,85 la pone lenta).
            umbral = 0.9 + 0.4 * max(0.0, comida_aca - 0.6)
            apetito = _acotar((umbral - self.energia) / 0.3)
            comido = cfg.tasa_comer * self.rasgos["apetito"] * comida_aca * apetito
            if comido > 0:
                # Pasta escala_cuerpo veces más algas que energía gana: deja surcos.
                n_mg = mundo.criatura_come(fila, col, comido * cfg.escala_cuerpo)
                self.energia += n_mg * cfg.asimilacion / self.n_por_energia(mundo)
                self.intestino += n_mg * (1.0 - cfg.asimilacion)
        quema = min(gasto, max(self.energia, 0.0))
        self.energia -= quema
        # Quemar reserva respira O2 y suelta CO2 y amonio (excreción amoniotélica).
        mundo.criatura_libera(fila, col, quema * self.n_por_energia(mundo))
        if self.energia > 1.0:
            # Lo que no le entra sale como heces (no se pierde nitrógeno).
            self.intestino += (self.energia - 1.0) * self.n_por_energia(mundo)
            self.energia = 1.0
        recien_despierta = anterior in MODOS_DORMIDOS and not duerme
        if (self.intestino >= cfg.heces_por_deposito_mg and recien_despierta) or \
                self.intestino >= 4 * cfg.heces_por_deposito_mg:
            # Defeca al despertar (donde durmió) o cuando ya no aguanta.
            mundo.criatura_deposita(fila, col, self.intestino)   # un pellet: el rastro
            self.intestino = 0.0
        self.sal += 0.002 * (sal_aca - self.sal)
        if se_mueve:
            self.cansancio += 0.0008
        elif duerme:
            self.cansancio -= 0.002
        self.cansancio += 0.0003 * self.estres
        self.estres *= 0.99 if duerme else 0.995
        self.estres += 0.002 * max(0.0, temp - 25.0) + 0.002 * max(0.0, 15.0 - temp)
        if nh3 > 0.05:
            self.estres += 0.001 * (nh3 - 0.05) / 0.05
        if nitrito > 1.0:
            self.estres += 0.0005 * (nitrito - 1.0)
        if o2 < cfg.o2_hipoxia:
            falta = (cfg.o2_hipoxia - o2) / cfg.o2_hipoxia
            self.estres += 0.002 * falta
            self.cansancio += 0.001 * falta
        if ph < 6.5 or ph > 9.0:
            self.estres += 0.001 * (max(6.5 - ph, ph - 9.0)) / 0.5
        if cerca_despiertas and not duerme:
            self.estres += cfg.estres_amontonamiento * len(cerca_despiertas)   # se pisan y compiten
        if anterior != self.modo and anterior in MODOS_QUIETOS and self.modo == Modo.ESCAPAR:
            self.estres += 0.02  # despertar de golpe estresa

        self.energia = _acotar(self.energia)
        self.sal = _acotar(self.sal)
        self.cansancio = _acotar(self.cansancio)
        self.estres = _acotar(self.estres)

        extremos = self.extremos(local)
        if extremos:
            self.salud -= 0.001 * len(extremos)
        elif self.modo == Modo.DORMIR:
            self.salud += 0.0005
        self.salud = _acotar(self.salud)
        if self.salud <= 0.0:
            self.viva = False
            self.causa_muerte = ", ".join(extremos)
            # Su cuerpo se descompone: la reserva vuelve al agua como desechos.
            mundo.criatura_deposita(fila, col, self.energia * self.n_por_energia(mundo) + self.intestino)
            self.intestino = 0.0

        return {
            "modo": self.modo.value,
            "x": self.x,
            "y": self.y,
            "giro": giro,
            "sobre_comida": comida_aca > 0.1,
            "amontonada": bool(cerca_despiertas),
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
