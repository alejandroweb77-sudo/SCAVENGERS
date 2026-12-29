"""La criatura: una pulga de agua, Daphnia magna, con la conducta de un modelo simple.

Es un crustáceo de unos milímetros que filtra algas del agua. Se reproduce por
partenogénesis cíclica: con buenas condiciones, las hembras paren clones; con
estrés, paren machos y ponen efipios (huevos de resistencia sexuales). Cada una
lleva un genoma chico (tolerancia al calor y a la sal, metabolismo, tamaño,
profundidad preferida y tono) que hereda su cría: copiado con mutación en los
clones, mezclado entre madre y padre en los efipios. Crece, envejece y muere.

Tiene un estado oculto (energía, sal interna, cansancio, estrés, salud) y una
conducta observable de seis modos. Vive en el agua del ecosistema: siente la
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
from .config import Config, completar_config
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

# Genes: (media de la especie, desvío entre fundadoras, desvío de una mutación, mínimo, máximo).
# - calor: °C que corre su umbral de estrés por calor (cuesta un poco de metabolismo);
# - sal: g/kg que corre su punto isosmótico;
# - metabolismo: factor de su gasto y de la velocidad de su desarrollo (vive más rápido);
# - tamano: factor de su masa adulta (come más, pare más crías, nada más rápido);
# - prof: mm que corre su profundidad preferida.
# El tono (grados de color, solo para el visor) se hereda igual, con su propia deriva.
GENES = {
    "calor": (0.0, 0.5, 0.15, -3.0, 3.0),
    "sal": (0.0, 0.8, 0.2, -4.0, 4.0),
    "metabolismo": (1.0, 0.06, 0.02, 0.8, 1.25),
    "tamano": (1.0, 0.06, 0.02, 0.8, 1.25),
    "prof": (0.0, 2.0, 0.4, -5.0, 5.0),
}
DERIVA_TONO = 6.0   # grados por generación


def genoma_fundador(cfg: Config, rng: np.random.Generator, indice: int, total: int) -> dict:
    """El genoma de una de las fundadoras. Con una sola, la de la especie."""
    if total <= 1:
        g = {k: v[0] for k, v in GENES.items()}
        g["tono"] = 200.0
        return g
    g = {k: float(np.clip(rng.normal(m, sd), lo, hi)) for k, (m, sd, _mu, lo, hi) in GENES.items()}
    g["tono"] = float((360.0 * indice / total + rng.normal(0, 10)) % 360)
    return g


def mutar(genoma: dict, rng: np.random.Generator, escala: float) -> dict:
    """Copia con mutación: cada gen se corre un poco, dentro de sus límites."""
    g = {}
    for k, (_m, _sd, mu, lo, hi) in GENES.items():
        g[k] = float(np.clip(genoma[k] + rng.normal(0, mu * escala), lo, hi)) if escala > 0 else genoma[k]
    g["tono"] = float((genoma["tono"] + (rng.normal(0, DERIVA_TONO * escala) if escala > 0 else 0.0)) % 360)
    return g


def mezclar(madre: dict, padre: dict, rng: np.random.Generator, escala: float) -> dict:
    """Reproducción sexual: cada gen, un promedio de los dos con algo de azar, y mutación.
    El tono es el promedio circular de los dos."""
    g = {}
    for k in GENES:
        w = rng.uniform(0.3, 0.7)
        g[k] = w * madre[k] + (1 - w) * padre[k]
    a, b = math.radians(madre["tono"]), math.radians(padre["tono"])
    g["tono"] = math.degrees(math.atan2(math.sin(a) + math.sin(b), math.cos(a) + math.cos(b))) % 360
    return mutar(g, rng, escala)
MODOS_DORMIDOS = (Modo.DORMIR, Modo.DORMIR_ESTRES)


class Criatura:
    def __init__(self, cfg: Config, rng: np.random.Generator, generacion: int = 1, indice: int = 0,
                 id: int | None = None, genoma: dict | None = None, sexo: str = "hembra",
                 x: float | None = None, y: float | None = None, neonato: bool = False,
                 padres: tuple = (), nacimiento: int = 0):
        """Una fundadora (adulta, con genoma de fundadora) o, con ``neonato``, una cría
        recién nacida en (x, y) con el genoma que heredó."""
        self.cfg = cfg
        self.rng = rng
        self.generacion = generacion   # linaje: las fundadoras son la 1, sus crías la 2...
        self.indice = indice           # su lugar en la colonia al nacer (0 = la primera)
        self.id = indice + 1 if id is None else id
        self.sexo = sexo
        self.padres = tuple(padres)
        self.nacimiento = nacimiento
        n = cfg.lado
        self.x = float(rng.uniform(0.25 * n, 0.75 * n)) if x is None else float(x)
        self.y = float(rng.uniform(0.25 * n, 0.75 * n)) if y is None else float(y)
        self.rumbo = float(rng.uniform(0, 2 * math.pi))
        self.genoma = genoma if genoma is not None else genoma_fundador(cfg, rng, indice, cfg.num_criaturas)
        # Edad fisiológica en días equivalentes a 20 °C: la temperatura la acelera.
        if neonato:
            self.desarrollo = 0.0
            self.ciclo = 0.0
        else:
            # Las fundadoras llegan adultas, con edades y puestas desfasadas.
            self.desarrollo = cfg.madurez_dias + (float(rng.uniform(0, 4)) if cfg.reproduccion else 0.0)
            self.ciclo = float(rng.uniform(0, cfg.intervalo_cria_dias)) if cfg.reproduccion else 0.0
        self.vejez = self.desarrollo
        self.vida_dias = float(np.clip(rng.normal(cfg.vida_media_dias, cfg.vida_sd_dias),
                                       0.5 * cfg.vida_media_dias, 1.5 * cfg.vida_media_dias))
        if sexo == "macho":
            self.vida_dias *= 0.7      # los machos viven menos
        self.bolsa: list[dict] = []    # crías en la cámara incubatriz: {genoma, sexo, generacion, padres}
        self.bolsa_mg = 0.0            # nitrógeno de esas crías
        self.cuerpo = self._cuerpo()
        # Estado oculto: el agente nunca lo ve.
        self.energia = cfg.neonato_energia if neonato else cfg.ideal_energia
        self.sal = self.ideal_sal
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
        self.conducta: deque[dict] = deque(maxlen=cfg.historial_conducta_ticks)   # lo observable
        self.ultimo_toque: str | None = None

    # ------------------------------------------------------------------ genes y cuerpo
    @property
    def rasgos(self) -> dict[str, float]:
        """Lo que los genes le dan: nadar más rápido si es más grande, gastar según su metabolismo."""
        g = self.genoma
        return {"velocidad": g["tamano"] ** 0.5, "apetito": 1.0, "metabolismo": g["metabolismo"]}

    @property
    def prof_preferida(self) -> float:
        return self.cfg.profundidad_preferida_m + self.genoma["prof"] / 1000.0

    @property
    def ideal_sal(self) -> float:
        """Su sal interna ideal: la isosmótica, corrida por su gen de tolerancia a la sal."""
        return (self.cfg.sal_isosmotica + self.genoma["sal"]) / self.cfg.sal_escala

    @property
    def madurez(self) -> float:
        """Días (a 20 °C) hasta ser adulta. Los machos, más chicos, maduran antes."""
        return self.cfg.madurez_dias * (0.7 if self.sexo == "macho" else 1.0)

    @property
    def adulta(self) -> bool:
        return self.desarrollo >= self.madurez

    def _cuerpo(self) -> float:
        """Masa relativa a una adulta de la especie: crece de cría a adulta, según su gen de tamaño."""
        c = self.cfg
        f = c.neonato_cuerpo + (1.0 - c.neonato_cuerpo) * min(1.0, self.desarrollo / self.madurez)
        return f * self.genoma["tamano"] * (c.macho_cuerpo if self.sexo == "macho" else 1.0)

    def __setstate__(self, estado: dict) -> None:
        """Retoma criaturas guardadas antes de los genes y la reproducción."""
        cfg = completar_config(estado["cfg"])
        estado.setdefault("indice", 0)
        estado.setdefault("id", estado["indice"] + 1)
        estado.setdefault("sexo", "hembra")
        estado.setdefault("padres", ())
        estado.setdefault("nacimiento", 0)
        if "genoma" not in estado:
            viejos = estado.pop("rasgos", {"velocidad": 1.0, "metabolismo": 1.0})
            g = {k: v[0] for k, v in GENES.items()}
            g["metabolismo"] = viejos.get("metabolismo", 1.0)
            g["tamano"] = viejos.get("velocidad", 1.0) ** 2
            g["tono"] = 200.0
            estado["genoma"] = g
        estado.pop("prof_preferida", None)
        for k, v in (("desarrollo", getattr(cfg, "madurez_dias", 7.0)), ("ciclo", 0.0), ("vida_dias", 30.0),
                     ("bolsa_mg", 0.0)):
            estado.setdefault(k, v)
        estado.setdefault("vejez", estado["desarrollo"])
        estado.setdefault("bolsa", [])
        estado.setdefault("_recuerdo_prof", deque(maxlen=cfg.ventana_gradiente))
        estado.setdefault("conducta", deque(maxlen=cfg.historial_conducta_ticks))
        estado.setdefault("ultimo_toque", None)
        self.__dict__.update(estado)
        if "cuerpo" not in estado:
            self.cuerpo = self._cuerpo()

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
        if abs(self.sal - self.ideal_sal) > 0.3:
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
        return c.asimilacion * c.n_algas_por_cobertura * mundo.litros_celda_ref() * c.escala_cuerpo * self.cuerpo

    def nitrogeno_mg(self, mundo: Mundo) -> float:
        """El nitrógeno de su reserva, su intestino y las crías que lleva (para la cuenta de conservación)."""
        return self.energia * self.n_por_energia(mundo) + self.intestino + self.bolsa_mg if self.viva else 0.0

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
        t_calor = 25.0 + self.genoma["calor"]          # su umbral de calor, según su gen
        if temp > t_calor and rng.random() < 0.03:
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
            nec_sal = abs(self.ideal_sal - self.sal)
            busca_sal = 1.0 if self.sal < self.ideal_sal else -1.0  # el signo: buscar o evitar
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
            vel = ((cfg.velocidad_lenta if self.energia > 0.85 else cfg.velocidad) * self.rasgos["velocidad"]
                   * self.cuerpo ** 0.25)                  # las crías nadan más despacio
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
        # Por unidad de masa, un cuerpo chico gasta y come más (Kleiber: masa^-1/4). Aguantar
        # más calor cuesta un poco de metabolismo.
        iso = cfg.sal_isosmotica + self.genoma["sal"]
        k = self.cuerpo
        gasto = ((0.0006 if se_mueve else 0.0002) * f_met * self.rasgos["metabolismo"]
                 * (1.0 + 0.04 * max(0.0, self.genoma["calor"])) * k ** -0.25
                 * (1.0 + cfg.costo_osmotico * abs(sal_gkg - iso)))
        # Con algas simbiontes (la hidra verde), la luz paga parte del gasto sin quemar reserva.
        gasto -= self._ayuda_fotosintesis(mundo, fila, col, gasto)
        if not duerme and self.modo != Modo.ESCAPAR:
            # Con comida muy densa sigue comiendo aunque esté llena: así
            # sobrealimentar la empacha (energía > 0,85 la pone lenta).
            umbral = 0.9 + 0.4 * max(0.0, comida_aca - 0.6)
            apetito = _acotar((umbral - self.energia) / 0.3)
            comido = cfg.tasa_comer * self.rasgos["apetito"] * comida_aca * apetito * k ** 0.75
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
        self.estres += 0.002 * max(0.0, temp - t_calor) + 0.002 * max(0.0, 15.0 - temp)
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

        # --- Crecer y envejecer (días equivalentes a 20 °C: la temperatura los acelera) ---
        if cfg.reproduccion:
            dias = f_met * self.rasgos["metabolismo"] / 1440.0
            self.desarrollo += dias
            self.vejez += dias
            if self.adulta and self.sexo == "hembra":
                self.ciclo += dias
            nuevo = self._cuerpo()
            if nuevo != self.cuerpo:
                # Crecer reparte la misma reserva en un cuerpo más grande: el nitrógeno se conserva.
                self.energia *= self.cuerpo / nuevo
                self.cuerpo = nuevo

        self.energia = _acotar(self.energia)
        self.sal = _acotar(self.sal)
        self.cansancio = _acotar(self.cansancio)
        self.estres = _acotar(self.estres)

        extremos = self.extremos(local)
        if cfg.reproduccion and self.vejez > self.vida_dias:
            extremos.append("vejez")       # senescencia: se apaga en un día o dos
        if extremos:
            self.salud -= 0.001 * len(extremos)
        elif self.modo == Modo.DORMIR:
            self.salud += 0.0005
        self.salud = _acotar(self.salud)
        if self.salud <= 0.0:
            self.viva = False
            self.causa_muerte = ", ".join(extremos)
            # Su cuerpo (y las crías que llevaba) se descompone: vuelve al fondo como restos.
            mundo.criatura_deposita(fila, col, self.energia * self.n_por_energia(mundo) + self.intestino
                                    + self.bolsa_mg)
            self.intestino = 0.0
            self.bolsa, self.bolsa_mg = [], 0.0

        return {
            "modo": self.modo.value,
            "x": self.x,
            "y": self.y,
            "giro": giro,
            "sobre_comida": comida_aca > 0.1,
            "amontonada": bool(cerca_despiertas),
        }

    def _ayuda_fotosintesis(self, mundo: Mundo, fila: int, col: int, gasto: float) -> float:
        """Parte del gasto que pagan algas simbiontes con luz. Una pulga de agua no tiene."""
        return 0.0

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
