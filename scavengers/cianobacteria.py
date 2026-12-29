"""El mundo de las cianobacterias: filamentos de Nodularia spumigena.

Es la cianobacteria de las floraciones de verano del mar Báltico, de agua salobre como la de
la bandeja. Cada "criatura" es un filamento: una cadena de células que

- **hace fotosíntesis:** con luz fija carbono (lo guarda como reserva de glucógeno) y suelta
  oxígeno al agua; de noche lo respira (Redfield: 1 O2 por C). Mucha luz con la reserva llena
  la daña (fotoinhibición), y se repara a oscuras;
- **toma nitrógeno** del agua (primero amonio, después nitrato) para crecer, y cuando falta
  forma **heterocistos**: células que fijan N2 del aire. Fijar cuesta mucho carbono y crece
  más lento, pero agrega nitrógeno nuevo al ecosistema;
- **flota** con vesículas de gas: de día sube hacia el agua baja, donde hay más luz; de noche,
  cargada de carbohidratos, se hunde un poco (Walsby 1994). Se mueve despacio, sin nadar;
- **se divide:** cuando duplica su tamaño se parte en dos (hormogonios). La hija hereda el
  genoma con alguna mutación: no hay sexo;
- **resiste** con acinetos: con frío, oscuridad o hambre, parte del filamento se vuelve una
  célula de resistencia que espera en el fondo y germina cuando vuelven la luz y el calor;
- **le gusta el calor:** crece mejor que las algas arriba de 25 °C (Paerl y Huisman 2008), y
  tolera más amoníaco y pH alto que una pulga de agua. Una floración densa sombrea el agua, y
  de noche su respiración puede dejarla sin oxígeno.

El estado oculto es el mismo que el de las otras criaturas: energía (la reserva de carbono),
sal interna, cansancio (el daño por luz), estrés y salud.
"""

from __future__ import annotations

import math

import numpy as np

from . import quimica as q
from .config import Config
from .criatura import Criatura, Modo, _acotar
from .mundo import Mundo


class Cianobacteria(Criatura):
    especie = "cianobacteria"
    fija_nitrogeno = True            # Nodularia tiene heterocistos
    flotacion = (-0.004, 0.004)      # m que corre su profundidad preferida de día y de noche
    produce_toxina = False

    def __init__(self, cfg: Config, rng: np.random.Generator, generacion: int = 1, indice: int = 0,
                 id: int | None = None, genoma: dict | None = None, sexo: str = "hembra",
                 x: float | None = None, y: float | None = None, neonato: bool = False,
                 padres: tuple = (), nacimiento: int = 0):
        super().__init__(cfg, rng, generacion, indice, id, genoma, "hembra", x, y, neonato, padres, nacimiento)
        # Un filamento nuevo (hormogonio) mide la mitad de uno listo para dividirse.
        self.cuerpo = (1.0 if neonato else float(rng.uniform(1.0, 1.8))) * self.genoma["tamano"]
        self.energia = 0.6
        self.fijando = False            # ¿tiene heterocistos?
        self.vida_dias = float("inf")   # un filamento no envejece: se divide
        self.desarrollo = self.madurez
        self.fotosintesis = 0.0         # carbono fijado en el último tick (para el visor)
        self.toxina_ug = self.cuerpo * cfg.toxina_por_cuerpo_ug if self.produce_toxina else 0.0

    def __setstate__(self, estado: dict) -> None:
        # Estados guardados antes de que existiera la toxina (o el visor de la fotosíntesis): sin
        # estos campos, el primer filamento que muere tira abajo el hilo del mundo y lo congela.
        super().__setstate__(estado)
        if "toxina_ug" not in self.__dict__:
            self.toxina_ug = self.cuerpo * self.cfg.toxina_por_cuerpo_ug if self.produce_toxina else 0.0
        self.__dict__.setdefault("fotosintesis", 0.0)
        self.__dict__.setdefault("fijando", False)

    @property
    def adulta(self) -> bool:
        return True

    @property
    def _t_optima(self) -> float:
        return self.cfg.ciano_t_optima

    @property
    def _mu_dia(self) -> float:
        return self.cfg.ciano_mu_dia

    @staticmethod
    def _soltar_toxina(mundo: Mundo, fila: int, col: int, ug: float) -> None:
        if ug > 0:
            mundo.toxina[fila, col] += ug / float(mundo.litros_celda()[fila, col])

    def _cuerpo(self) -> float:
        return getattr(self, "cuerpo", 1.0)

    @property
    def n_ref(self) -> float:
        """mg de nitrógeno en un filamento de tamaño 1."""
        c = self.cfg
        return c.asimilacion * c.n_algas_por_cobertura * c.dx_m ** 2 * c.profundidad_m * 1000.0 * c.escala_cuerpo

    def n_por_energia(self, mundo: Mundo) -> float:
        # La reserva es carbono: no lleva nitrógeno. (Se usa solo para repartir al nacer.)
        return self.n_ref * self.cuerpo

    def _mmol_c(self, energia: float) -> float:
        """mmol de carbono en ``energia`` unidades de reserva (la mitad del carbono de su biomasa)."""
        return energia * self.cuerpo * self.n_ref / q.MASA_N * q.CN_REDFIELD

    def nitrogeno_mg(self, mundo: Mundo) -> float:
        return self.cuerpo * self.n_ref if self.viva else 0.0

    def extremos(self, local: dict[str, float]) -> list[str]:
        e = []
        if self.energia < 0.08:
            e.append("hambre")
        if abs(self.sal - self.ideal_sal) > 0.35:
            e.append("sal")
        if self.cansancio > 0.9:
            e.append("fotoinhibicion")
        if self.estres > 0.85:
            e.append("estres")
        if local.get("oxigeno", 9.0) < 0.3:
            e.append("anoxia")          # respiran de noche: sin nada de oxígeno se mueren
        if local.get("amoniaco", 0.0) > 1.0:
            e.append("amoniaco")        # toleran mucho más que un crustáceo
        ph = local.get("ph", 8.0)
        if ph < 6.0 or ph > 10.5:
            e.append("ph")
        if local.get("temperatura", 20.0) > 36.0 + self.genoma["calor"]:
            e.append("calor")
        return e

    # ------------------------------------------------------------------ un tick
    def paso(self, mundo: Mundo, tick: int,
             vecinas: list[tuple[float, float, bool]] | None = None) -> dict:
        if not self.viva:
            return {"modo": None, "x": self.x, "y": self.y, "giro": False, "sobre_comida": False,
                    "amontonada": False}
        cfg, rng = self.cfg, self.rng
        fila, col = self.celda()
        temp = float(mundo.temp[fila, col])
        sal_gkg = float(mundo.sal[fila, col])
        o2 = float(mundo.oxigeno[fila, col])
        nh3 = float(mundo.nh3[fila, col])
        ph = float(mundo.ph[fila, col])
        din = float(mundo.amonio[fila, col] + mundo.nitrato[fila, col])
        local = {"oxigeno": o2, "amoniaco": nh3, "ph": ph, "temperatura": temp}
        # Luz en su celda: la de la lámpara, la profundidad (Beer-Lambert) y la sombra de las
        # algas y de los otros filamentos cerca (una floración densa se sombrea sola).
        r2 = cfg.radio_amontonamiento ** 2
        cerca = sum(1 for vx, vy, _ in vecinas or () if (vx - self.x) ** 2 + (vy - self.y) ** 2 <= r2)
        sombra = 1.0 / (1.0 + 0.6 * float(mundo.comida[fila, col]) + 0.25 * cerca + getattr(mundo, "turbidez_ciano", 0.0))
        fondo = getattr(mundo, "_luz_fondo", None)
        if fondo is None:
            fondo = mundo.luz_fondo()
        luz = float(mundo.luz) * float(fondo[fila, col]) * sombra
        de_noche = mundo.luz == 0
        # Temperatura: Arrhenius hasta su óptimo y una caída fuerte por encima.
        f_t = float(q.arrhenius(temp, cfg.ciano_ea_ev))
        t_opt = self._t_optima + self.genoma["calor"]
        if temp > t_opt:
            f_t *= max(0.0, 1.0 - ((temp - t_opt) / 7.0) ** 2)

        # --- Moverse: flota hacia el agua baja de día y se hunde un poco de noche -------
        prof_aca = float(mundo.prof()[fila, col])
        antes = self._recuerdo_prof[0] if self._recuerdo_prof else prof_aca
        self._recuerdo_prof.append(prof_aca)
        preferida = self.prof_preferida + self.flotacion[1 if de_noche else 0]
        empeora = max(0.0, abs(prof_aca - preferida) - abs(antes - preferida)) / cfg.profundidad_m
        anterior, giro = self.modo, False
        malo = self._toque_pendiente or (luz > 0.9 and self.cansancio > 0.6 and rng.random() < 0.05) \
            or (nh3 > 0.5 and rng.random() < 0.1)
        self._toque_pendiente = False
        if malo:
            self.modo, self.ticks_en_modo = Modo.ESCAPAR, 5        # se repliega (fotofobia, toque)
            self.rumbo += math.pi + rng.normal(0, 0.6)
            self.estres = min(1.0, self.estres + 0.03)
            giro = True
        elif self.modo in (Modo.ESCAPAR, Modo.GIRAR) and self.ticks_en_modo > 0:
            self.ticks_en_modo -= 1
        elif self.estres > 0.6:
            self.modo = Modo.DORMIR_ESTRES     # quieta, encogida
        elif de_noche:
            self.modo = Modo.DORMIR            # a oscuras: respira y se hunde despacio
        elif rng.random() < 0.01 + 1.5 * empeora + 0.004 * cerca:
            self.modo, self.ticks_en_modo = Modo.GIRAR, 3
            self.rumbo = float(rng.uniform(0, 2 * math.pi))
            giro = True
        elif self.energia > 0.85:
            self.modo = Modo.PAUSA             # reserva llena: flota quieta al sol
        else:
            self.modo = Modo.AVANZAR
        if self.modo in (Modo.AVANZAR, Modo.ESCAPAR, Modo.GIRAR):
            vel = cfg.ciano_velocidad * (2.0 if self.modo == Modo.ESCAPAR else 1.0)
            self.rumbo += float(rng.normal(0, 0.2))
            self._mover(vel)
        elif self.modo == Modo.DORMIR:
            self.rumbo += float(rng.normal(0, 0.3))
            self._mover(0.3 * cfg.ciano_velocidad)

        # --- Fotosíntesis y respiración ---------------------------------------------
        llena = _acotar((self.energia - 0.85) / 0.15)
        foto = cfg.ciano_fotosintesis * f_t * luz / (luz + cfg.ciano_ik) * (1.0 - 0.7 * self.cansancio) \
            * (1.0 - 0.8 * llena)
        self.fotosintesis = foto
        if foto > 0:
            mundo.ciano_fotosintesis(fila, col, self._mmol_c(foto))
            self.energia += foto
        resp = cfg.ciano_respiracion * f_t * self.genoma["metabolismo"] \
            * (1.0 + 0.3 * abs(sal_gkg - cfg.sal_isosmotica - self.genoma["sal"]) / 10.0)
        hecho = mundo.ciano_respira(fila, col, self._mmol_c(resp))
        self.energia -= resp * hecho
        if hecho < 1.0:
            self.estres += 0.002 * (1.0 - hecho)   # sin oxígeno para respirar
        # Luz de más con la reserva llena: daño fotoquímico. A oscuras se repara.
        self.cansancio += 0.0012 * max(0.0, luz - 0.5) * (0.3 + llena)
        self.cansancio -= 0.0015 if de_noche or luz < 0.2 else 0.0002

        # --- Crecer: carbono más nitrógeno; si falta nitrógeno, heterocistos ---------
        self.fijando = self.fija_nitrogeno and din < cfg.ciano_umbral_fijar
        if self.energia > 0.25 and f_t > 0 and self.cuerpo < 2.4 * self.genoma["tamano"]:
            mu = self._mu_dia / 1440.0 * f_t / float(q.arrhenius(25.0, cfg.ciano_ea_ev))
            d_cuerpo = mu * self.cuerpo * _acotar((self.energia - 0.25) / 0.3)
            necesita = d_cuerpo * self.n_ref
            tomado = mundo.ciano_toma_n(fila, col, necesita)
            fijado = 0.0
            if tomado < necesita and self.fija_nitrogeno:
                # Heterocistos: fija el resto del aire, más lento y más caro.
                fijado = 0.5 * (necesita - tomado)
                mundo.balance["n_entra_mg"] += fijado
            crece = (tomado + fijado) / self.n_ref
            costo = crece * (0.5 + cfg.ciano_costo_fijar * fijado / max(tomado + fijado, 1e-12)) / self.cuerpo
            nuevo = self.cuerpo + crece
            # La reserva se reparte en el filamento más grande.
            self.energia = max(0.0, (self.energia - costo) * self.cuerpo / nuevo)
            self.cuerpo = nuevo
            if self.produce_toxina:
                self.toxina_ug += crece * cfg.toxina_por_cuerpo_ug   # la toxina se hace al crecer
        self.sal += 0.002 * (sal_gkg / cfg.sal_escala - self.sal)
        self.estres *= 0.995
        if temp < 12.0:
            self.estres += 0.0008 * (12.0 - temp) / 4.0
        if cerca > 3:
            self.estres += 0.0003 * (cerca - 3)

        self.energia = _acotar(self.energia)
        self.sal = _acotar(self.sal)
        self.cansancio = _acotar(self.cansancio)
        self.estres = _acotar(self.estres)
        extremos = self.extremos(local)
        if extremos:
            self.salud -= 0.0012 * len(extremos)
        else:
            self.salud += 0.0005
        self.salud = _acotar(self.salud)
        # Cianófagos: un virus que lisa el filamento de golpe. Es la muerte natural.
        # Los virus se contagian más cuanto más densa es la floración (Suttle 2005).
        lisis = rng.random() < cfg.ciano_lisis_dia / 1440.0 * (1.0 + getattr(mundo, "densidad_ciano", 0.0))
        if self.salud <= 0.0 or lisis:
            self.viva = False
            self.causa_muerte = "lisis por virus" if lisis and self.salud > 0 else ", ".join(extremos)
            # Su biomasa se descompone en el fondo.
            mundo.criatura_deposita(fila, col, self.cuerpo * self.n_ref)
            self._soltar_toxina(mundo, fila, col, self.toxina_ug)    # las células rotas la liberan
            self.toxina_ug = 0.0
        if self.produce_toxina and self.viva:
            fuga = self.toxina_ug * cfg.toxina_fuga_dia / 1440.0
            self.toxina_ug -= fuga
            self._soltar_toxina(mundo, fila, col, fuga)
        del anterior
        return {"modo": self.modo.value, "x": self.x, "y": self.y, "giro": giro,
                "sobre_comida": luz > 0.3, "amontonada": cerca > 0}


class Microcystis(Cianobacteria):
    """Microcystis aeruginosa: la cianobacteria de las floraciones del Río de la Plata.

    Colonias de células en mucílago, sin heterocistos: no fijan nitrógeno del aire, así que la
    floración depende del amonio y el nitrato del agua (la eutrofización). Con vesículas de gas
    flotan: de día, con calma, suben y el viento las junta contra la orilla de la bahía, donde se
    forma la espuma verde; de noche, cargadas de carbohidratos, se hunden un poco. Con frío o
    hambre bajan al sedimento y pasan ahí el invierno (Reynolds 2006). Hacen microcistina, que
    queda dentro de las células y sale al agua cuando mueren: por eso la toxina se junta donde se
    juntan las colonias, en la orilla.
    """

    especie = "microcystis"
    fija_nitrogeno = False
    flotacion = (-0.014, 0.006)      # de día, a la playa (unos 3 mm de agua); de noche, más hondo
    produce_toxina = True

    @property
    def _t_optima(self) -> float:
        return self.cfg.micro_t_optima

    def paso(self, mundo: Mundo, tick: int, vecinas=None) -> dict:
        obs = super().paso(mundo, tick, vecinas)
        if self.viva and mundo.luz > 0 and self.estres < 0.6:
            # De día flotan en la superficie y la brisa las empuja hacia la costa: derivan hacia
            # el agua más baja, aunque estén quietas. Así se forma la espuma contra la orilla.
            p = mundo.prof()
            n = self.cfg.lado
            f, c = self.celda()
            gx = float(p[f, min(n - 1, c + 1)] - p[f, max(0, c - 1)])
            gy = float(p[min(n - 1, f + 1), c] - p[max(0, f - 1), c])
            g = math.hypot(gx, gy)
            if g > 1e-6 and float(p[f, c]) > 0.004:
                deriva = self.cfg.micro_deriva
                self.x = min(max(self.x - deriva * gx / g, 0.0), n - 1e-6)
                self.y = min(max(self.y - deriva * gy / g, 0.0), n - 1e-6)
                obs["x"], obs["y"] = self.x, self.y
        return obs

    @property
    def _mu_dia(self) -> float:
        return self.cfg.micro_mu_dia
