"""El ecosistema: una bandeja de agua salobre con algas, regida por leyes reales.

Cada celda de la grilla (1 cm²) tiene su temperatura, oxígeno, sal, comida
(biofilm de algas), desechos orgánicos, amonio, nitrito, nitrato, carbono
inorgánico, alcalinidad y pH. Cada 5 minutos de juego corre un paso físico:

- **calor**: la ecuación de difusión entre celdas, más el intercambio con la
  sala (ley de enfriamiento de Newton), la lámpara y el calefactor;
- **oxígeno**: fotosíntesis de día, respiración siempre, y el intercambio con
  el aire hacia la saturación de la ley de Henry, que baja con el calor;
- **ciclo del nitrógeno**: desechos → amonio → nitrito → nitrato, con
  bacterias que gastan oxígeno, y algas que vuelven a tomar el nitrógeno;
- **pH**: el sistema carbonato (CO2, bicarbonato, carbonato, borato) a partir
  del carbono inorgánico y la alcalinidad, que cambian con la fotosíntesis,
  la respiración, la nitrificación y el CO2 del aire;
- **evaporación**: la ley de Dalton baja el nivel del agua y concentra todo lo
  disuelto; un rellenador automático repone agua dulce;
- **relieve**: el fondo tiene lomas y cuencas. La profundidad de cada celda
  decide cuánto tarda en calentarse, cuánta luz llega al fondo (Beer-Lambert),
  cuánto le cambia el gas que entra por la superficie y por dónde se mezcla con
  sus vecinas; los restos se deslizan cuesta abajo y se juntan en las cuencas.

La masa se conserva: el nitrógeno pasa de una forma a otra pero no aparece ni
desaparece, salvo lo que entra o sale por las intervenciones (``balance``).
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import quimica as q
from .config import CHLORELLAS, TICKS_POR_HORA, TICKS_POR_DIA, Config
from .zonas import Nivel, SeguidorZona

MODOS_LUZ = ("normal", "encendida", "apagada")
SEGUNDOS_POR_TICK = 60.0
DIA_S = 86400.0
RHO_CP_AGUA = 1000.0 * 4186.0     # J/(m³·K) (CRC Handbook)

# Las variables del ambiente, en el orden en que se muestran.
VARIABLES = ("comida", "sal", "temperatura", "desechos", "oxigeno", "amoniaco", "nitrito", "nitrato", "ph")
# Campos disueltos que se mueven con el agua (difusión, evaporación, cambios de agua).
DISUELTOS = ("sal", "oxigeno", "amonio", "nitrito", "nitrato", "dic", "alcalinidad", "toxina")


def media_3x3(campo: np.ndarray) -> np.ndarray:
    """Promedio de cada celda con sus 8 vecinas. Bordes sin flujo hacia afuera."""
    v = campo.copy()
    v[1:] += campo[:-1]
    v[:-1] += campo[1:]
    v[0] += campo[0]
    v[-1] += campo[-1]
    h = v.copy()
    h[:, 1:] += v[:, :-1]
    h[:, :-1] += v[:, 1:]
    h[:, 0] += v[:, 0]
    h[:, -1] += v[:, -1]
    return h / 9.0


def ruido_suave(rng: np.random.Generator, lado: int, celdas: int = 4, pasadas: int = 6) -> np.ndarray:
    """Mapa suave entre 0 y 1: pocos valores al azar, agrandados y difuminados."""
    base = rng.random((celdas, celdas))
    rep = lado // celdas
    mapa = np.kron(base, np.ones((rep, rep)))
    for _ in range(pasadas):
        mapa = media_3x3(mapa)
    mapa -= mapa.min()
    rango = mapa.max()
    return mapa / rango if rango > 0 else np.full_like(mapa, 0.5)


def vecindad(n: int, fila: int, col: int) -> tuple[slice, slice]:
    return slice(max(0, fila - 1), min(n, fila + 2)), slice(max(0, col - 1), min(n, col + 2))


@dataclass
class EfectoPendiente:
    """Algo que el agente hizo y todavía no llegó (diseño: efectos pendientes)."""

    tick_listo: int
    tipo: str
    datos: dict

    def describir(self) -> str:
        return f"{self.tipo} {self.datos} listo en el tick {self.tick_listo}"


def generar_relieve(rng: np.random.Generator, lado: int, amplitud_m: float) -> np.ndarray:
    """Altura del fondo (m), media 0: lomas y cuencas grandes con detalle más chico.

    Dos escalas de ruido suave y una inclinación leve, normalizadas para que la
    loma más alta y la cuenca más honda queden a ``amplitud_m`` de la media."""
    grande = ruido_suave(rng, lado, celdas=4, pasadas=7)
    chico = ruido_suave(rng, lado, celdas=8, pasadas=3)
    ys, xs = np.mgrid[0:lado, 0:lado] / (lado - 1) - 0.5
    angulo = rng.uniform(0, 2 * np.pi)
    inclinacion = xs * np.cos(angulo) + ys * np.sin(angulo)
    z = grande + 0.3 * chico + 0.35 * inclinacion
    z -= z.mean()
    tope = np.abs(z).max()
    return z / tope * amplitud_m if tope > 0 and amplitud_m > 0 else np.zeros((lado, lado))


def generar_bahia(rng: np.random.Generator, lado: int, alto_costa_m: float, hondo_boca_m: float) -> np.ndarray:
    """Altura del fondo (m) de una bahía: una costa curva (en U) que abraza el agua, con playa
    baja contra la orilla y el fondo que baja hacia la boca, abierta en un borde. Como las bahías
    de la costa del Río de la Plata. Media 0, para que el volumen de agua sea el mismo.

    La boca queda en el borde de arriba (fila 0) y la cabecera de la bahía, en el de abajo."""
    ys, xs = np.mgrid[0:lado, 0:lado].astype(float) + 0.5
    # Distancia al centro de la boca, deformada para que la U sea un poco más larga que ancha.
    r = np.hypot((xs - lado / 2) / (0.52 * lado), (ys + 0.1 * lado) / (1.02 * lado))
    # De la boca (r ≈ 0) a la orilla (r ≈ 1): baja de a poco, y la playa sube rápido al final.
    perfil = np.clip(r, 0.0, 1.25)
    z = -hondo_boca_m + (alto_costa_m + hondo_boca_m) * perfil ** 2.2
    z = np.minimum(z, alto_costa_m)
    # Detalle: un poco de ondulación en el fondo y en la línea de costa.
    z += 0.08 * (alto_costa_m + hondo_boca_m) * (ruido_suave(rng, lado, celdas=8, pasadas=3) - 0.5)
    return z - z.mean()


class Mundo:
    def __init__(self, config: Config, rng: np.random.Generator, rng_relieve: np.random.Generator | None = None):
        self.cfg = c = config
        n = c.lado
        # El relieve sale de su propio generador: no cambia el resto del mapa de la semilla.
        rng_r = rng_relieve if rng_relieve is not None else np.random.default_rng(0)
        if getattr(c, "mundo", "") == "microcystis":
            # Una bahía: playa de unos 5 mm de agua contra la costa, hasta unos 40 mm en la boca.
            self.relieve = generar_bahia(rng_r, n, 0.024, 0.012)
        else:
            self.relieve = generar_relieve(rng_r, n, c.relieve_mm / 1000.0)
        self.fertilidad = ruido_suave(rng, n)
        capacidad = self.capacidad()
        self.comida = capacidad * (0.3 + 0.4 * rng.random((n, n)))
        # Mundo de la hidra: la comida son presas (nauplios de Artemia) que pone el cuidador, y las
        # algas libres son Chlorella de dos especies que crecen solas y compiten por luz y nitrógeno.
        self.chlorella = np.zeros((len(CHLORELLAS), n, n))
        if getattr(c, "hidra", False):
            self.chlorella[:] = self.comida / len(CHLORELLAS)
            self.comida = np.zeros((n, n))
        self.sal = c.zona_sal.seguro[0] + (c.zona_sal.seguro[1] - c.zona_sal.seguro[0]) * ruido_suave(rng, n)
        self.desechos = np.full((n, n), c.desechos_inicial)
        self.toxina = np.zeros((n, n))          # microcistina disuelta (µg/L), de Microcystis
        # Rastro, sedimento y plantas: en mg N/L a la profundidad de referencia (no se
        # concentran al evaporarse: están en el fondo).
        self.rastro = np.zeros((n, n))          # pellets frescos de la criatura
        self.sedimento = np.zeros((n, n))       # amonio en el agua de poro del sedimento
        self.planta = np.full((n, n), c.planta_semillas)
        self.amonio = np.full((n, n), c.amonio_inicial)
        self.nitrito = np.full((n, n), c.nitrito_inicial)
        self.nitrato = np.full((n, n), c.nitrato_inicial)
        self.temp = np.full((n, n), c.temp_aire)
        self.alcalinidad = np.full((n, n), c.alcalinidad_inicial)
        self.dic = q.dic_en_equilibrio(self.alcalinidad, self.temp, self.sal, c.pco2_aire_uatm)
        self.ph = q.ph_desde_dic_ta(self.dic, self.alcalinidad, self.temp, self.sal, 8.0, iteraciones=30)
        self.oxigeno = q.oxigeno_saturacion(self.temp, self.sal)
        self.nh3 = self.amonio * q.fraccion_nh3(self.ph, self.temp, self.sal)
        self._constantes = q.constantes_carbonato(self.temp, self.sal)
        self._indicadores_al_dia = False
        self.profundidad = c.profundidad_m
        self.rellenador = True            # reposición automática de agua (falla en una perturbación)
        self.aireador = False
        self.modo_luz = "normal"
        self.temp_ajuste = 0.0            # calefactor / enfriador del agente, en °C equivalentes
        self.temp_extra = np.zeros((n, n))  # calor extra del aire (ola de calor), por celda
        self.luz = 0.0
        self.ticks_sin_oscuridad = 0
        self.ticks_sin_luz = 0
        self.pendientes: list[EfectoPendiente] = []
        self.balance = {"n_entra_mg": 0.0, "n_sale_mg": 0.0}   # nitrógeno que entra o sale por acciones
        self._difusor = q.Difusor(n, c.dx_m)
        # La lámpara calienta más el centro (perfil suave, media 1).
        ys, xs = np.mgrid[0:n, 0:n] + 0.5
        r2 = ((xs - n / 2) ** 2 + (ys - n / 2) ** 2) / (0.45 * n) ** 2
        perfil = 0.5 + np.exp(-r2)
        self.perfil_lampara = perfil / perfil.mean()
        self.seguidores = {v: SeguidorZona(getattr(c, f"zona_{v}"), c.histeresis[v])
                           for v in (*VARIABLES, "luz")}

    # ------------------------------------------------------------------ helpers
    def capacidad(self) -> np.ndarray:
        c = self.cfg
        return c.comida_capacidad_min + (c.comida_capacidad_max - c.comida_capacidad_min) * self.fertilidad

    @property
    def temperatura(self) -> float:
        """Temperatura media del agua (°C)."""
        return float(self.temp.mean())

    def prof(self) -> np.ndarray:
        """Profundidad del agua en cada celda (m): el nivel menos la altura del fondo."""
        cache = getattr(self, "_prof_cache", None)
        if cache is None or cache[0] != self.profundidad:
            cache = self._prof_cache = (self.profundidad,
                                        np.maximum(self.profundidad - self.relieve, self.cfg.profundidad_minima_m))
        return cache[1]

    def __setstate__(self, estado: dict) -> None:
        """Retoma también mundos guardados antes del relieve (fondo plano)."""
        n = estado["cfg"].lado
        if "relieve" not in estado:
            estado["relieve"] = np.zeros((n, n))
        estado.setdefault("toxina", np.zeros((n, n)))
        estado.setdefault("chlorella", np.zeros((len(CHLORELLAS), n, n)))
        self.__dict__.update(estado)

    @property
    def es_hidra(self) -> bool:
        return bool(getattr(self.cfg, "hidra", False))

    @property
    def chlorella_vulgaris(self) -> np.ndarray:
        return self.chlorella[0]

    @property
    def chlorella_sorokiniana(self) -> np.ndarray:
        return self.chlorella[1]

    def algas_libres(self) -> list[np.ndarray]:
        """Las algas que crecen solas: la comida de las pulgas, o las Chlorella con la hidra."""
        return list(self.chlorella) if self.es_hidra else [self.comida]

    def litros_celda(self) -> np.ndarray:
        """Litros de agua en cada celda (cambia con el relieve y el nivel)."""
        return self.cfg.dx_m ** 2 * self.prof() * 1000.0

    def luz_fondo(self) -> np.ndarray:
        """Luz que llega al fondo, relativa a la de la profundidad de referencia (Beer-Lambert)."""
        return np.exp(-self.cfg.atenuacion_luz_m * (self.prof() - self.cfg.profundidad_m))

    def litros_celda_ref(self) -> float:
        return self.cfg.dx_m ** 2 * self.cfg.profundidad_m * 1000.0

    def es_de_dia(self, tick: int) -> bool:
        hora = (tick % TICKS_POR_DIA) / TICKS_POR_HORA
        return self.cfg.hora_amanecer <= hora < self.cfg.hora_anochecer

    def luz_en(self, tick: int) -> float:
        if self.modo_luz == "encendida":
            return 1.0
        if self.modo_luz == "apagada":
            return 0.0
        return 1.0 if self.es_de_dia(tick) else 0.0

    def sector_de(self, x: float, y: float) -> tuple[int, int]:
        s = self.cfg.lado_sector
        return int(x) // s, int(y) // s

    def rebanada_sector(self, sx: int, sy: int) -> tuple[slice, slice]:
        """Índices [fila, columna] = [y, x] de un sector."""
        s = self.cfg.lado_sector
        return slice(sy * s, (sy + 1) * s), slice(sx * s, (sx + 1) * s)

    def medias_por_sector(self, campo: np.ndarray) -> np.ndarray:
        s = self.cfg.lado_sector
        k = self.cfg.lado // s
        return campo.reshape(k, s, k, s).mean(axis=(1, 3))

    # Capas por celda para el visor (emisor.capas_del_mundo): nombre → (atributo, mín, máx, unidad).
    # Los nombres son los que el visor ya sabe dibujar. sal y desechos van en rangos que dan
    # los mismos valores de 0 a 1 que antes (sal/20, desechos/10).
    CAPAS_VISOR = {
        "comida": ("comida", 0.0, 1.0, ""), "desechos": ("desechos", 0.0, 10.0, "mg N/L"),
        "sal": ("sal", 0.0, 20.0, "g/kg"), "temperatura": ("temp", 10.0, 35.0, "°C"),
        "oxigeno": ("oxigeno", 0.0, 12.0, "mg/L"), "nh3": ("nh3", 0.0, 0.5, "mg N/L"),
        "no2": ("nitrito", 0.0, 5.0, "mg N/L"), "no3": ("nitrato", 0.0, 50.0, "mg N/L"),
        "ph": ("ph", 6.0, 10.0, ""),
        # El rastro de la criatura y lo que crece de él: el visor los dibuja como formas.
        "rastro": ("rastro", 0.0, 3.0, "mg N/L"), "sedimento": ("sedimento", 0.0, 2.0, "mg N/L"),
        "planta": ("planta", 0.0, 1.0, "mg N/L"),
    }
    # Con Microcystis, además la microcistina (la guía de la OMS para bañarse es 24 µg/L).
    CAPA_TOXINA = {"toxina": ("toxina", 0.0, 50.0, "µg/L")}
    # Con la hidra, las dos Chlorella libres, cada una por su lado.
    CAPAS_CHLORELLA = {"chlorella_vulgaris": ("chlorella_vulgaris", 0.0, 1.0, ""),
                       "chlorella_sorokiniana": ("chlorella_sorokiniana", 0.0, 1.0, "")}

    def _capas(self) -> dict:
        return {**self.CAPAS_VISOR, **(self.CAPA_TOXINA if getattr(self.cfg, "mundo", "") == "microcystis" else {}),
                **(self.CAPAS_CHLORELLA if self.es_hidra else {})}

    def capas_visor(self) -> dict[str, np.ndarray]:
        return {nombre: getattr(self, attr) for nombre, (attr, *_rest) in self._capas().items()}

    @property
    def rangos_capas(self) -> dict[str, tuple[float, float, str]]:
        return {nombre: (lo, hi, u) for nombre, (_a, lo, hi, u) in self._capas().items()}

    def desechos_totales(self) -> np.ndarray:
        """Materia orgánica (mg N/L): restos en el agua más los pellets de la criatura."""
        return self.desechos + self.rastro * (self.litros_celda_ref() / self.litros_celda())

    def nitrogeno_total_mg(self) -> float:
        """Todo el nitrógeno del agua y las algas, en mg (sin la criatura)."""
        disuelto = ((self.desechos + self.amonio + self.nitrito + self.nitrato) * self.litros_celda()).sum()
        algas = (self.comida.sum() + self.chlorella.sum()) * self.cfg.n_algas_por_cobertura * self.litros_celda_ref()
        fondo = (self.rastro + self.sedimento + self.planta).sum() * self.litros_celda_ref()
        return float(disuelto + algas + fondo)

    # ------------------------------------------------------------------ dinámica
    def paso(self, tick: int) -> list[str]:
        """Avanza un tick. Devuelve descripciones de efectos que llegaron."""
        self.luz = self.luz_en(tick)
        if self.luz > 0:
            self.ticks_sin_oscuridad += 1
            self.ticks_sin_luz = 0
        else:
            self.ticks_sin_luz += 1
            self.ticks_sin_oscuridad = 0

        if tick % self.cfg.ticks_por_paso_fisico == 0:
            self.paso_fisico(self.cfg.ticks_por_paso_fisico * SEGUNDOS_POR_TICK)

        llegaron = []
        quedan = []
        for ef in self.pendientes:
            if tick >= ef.tick_listo:
                self._aplicar_pendiente(ef)
                llegaron.append(ef.describir())
            else:
                quedan.append(ef)
        self.pendientes = quedan
        return llegaron

    def paso_fisico(self, dt: float) -> None:
        """Un paso de calor, química, gases, evaporación y difusión de ``dt`` segundos."""
        self._calor(dt)
        self._constantes = q.constantes_carbonato(self.temp, self.sal)
        self._biologia(dt)
        self._gases(dt)
        self._evaporacion(dt)
        self._difundir(dt)
        self._deslizar(dt)
        if self.toxina.any():
            # Las bacterias degradan la microcistina: vida media de unos 5 días (2 a 10 en la
            # literatura, después de un retraso; Jones y Orr 1994). La luz la degrada un poco más.
            k = (self.cfg.toxina_degradacion_dia + 0.05 * self.luz) / 86400.0
            self.toxina *= np.exp(-k * dt)
        self._actualizar_ph()

    def _actualizar_ph(self, constantes=None) -> None:
        self.ph = q.ph_desde_dic_ta(self.dic, self.alcalinidad, self.temp, self.sal, self.ph,
                                    constantes=constantes if constantes is not None else self._constantes)
        self.nh3 = self.amonio * q.fraccion_nh3(self.ph, self.temp, self.sal)
        self._indicadores_al_dia = False

    def _calor(self, dt: float) -> None:
        """Newton hacia el equilibrio con la sala, la lámpara y el calefactor (exacto en dt)."""
        c = self.cfg
        h = c.coef_calor_w_m2k
        t_aire = c.temp_aire + self.temp_extra
        flujo = c.calor_lampara_w_m2 * self.perfil_lampara * self.luz + h * self.temp_ajuste
        t_eq = t_aire + flujo / h
        tau = RHO_CP_AGUA * self.prof() / h          # lo bajo se calienta y se enfría antes
        self.temp = t_eq + (self.temp - t_eq) * np.exp(-dt / tau)

    def _biologia(self, dt: float) -> None:
        """Algas, desechos y bacterias. Estequiometría de Redfield (C:N = 106:16)."""
        c = self.cfg
        # mg N/L en el agua por cada unidad de cobertura de algas (con el nivel actual).
        n_a = c.n_algas_por_cobertura * self.litros_celda_ref() / self.litros_celda()
        f_t = q.arrhenius(self.temp, c.ea_bacterias_ev)
        f_o2 = self.oxigeno / (c.ks_o2_mg + self.oxigeno)
        cap = self.capacidad()
        f_t_alg = q.arrhenius(self.temp, c.ea_algas_ev)
        sombra = 1.0 - c.planta_sombra * np.minimum(1.0, self.planta / c.planta_maximo)
        self._luz_fondo = self.luz_fondo()
        if self.es_hidra:
            # Las presas no crecen: en agua dulce los nauplios mueren en unas horas y se pudren.
            muertas = self.comida * (1.0 - np.exp(-np.log(2.0) * dt / (c.presa_vida_h * 3600.0)))
            self.comida = self.comida - muertas
            self.desechos += muertas * n_a
            # Las dos Chlorella comparten el espacio (la capacidad) y el nitrógeno; cada una
            # crece según su curva de temperaturas cardinales.
            for i, esp in enumerate(CHLORELLAS):
                mu_max = esp["mu_dia"] / DIA_S * q.ctmi(self.temp, esp["tmin"], esp["topt"], esp["tmax"])
                total = self.chlorella.sum(axis=0)
                self.chlorella[i] = self._algas(self.chlorella[i], total, mu_max, cap, sombra, n_a, f_t, f_o2,
                                                dt, muerte_calor=False, brote=0.5 / len(CHLORELLAS))
        else:
            self.comida = self._algas(self.comida, None, c.comida_crecimiento / SEGUNDOS_POR_TICK * f_t_alg,
                                      cap, sombra, n_a, f_t, f_o2, dt)

        # --- Amonificación: desechos → NH4⁺, gasta O2 (Redfield) --------------
        am = np.minimum(c.amonificacion_dia / DIA_S * f_t * f_o2 * self.desechos * dt, self.desechos)
        self.desechos -= am
        self.amonio += am
        mmol_n = am / q.MASA_N
        self.dic += mmol_n * q.CN_REDFIELD
        self.oxigeno -= mmol_n * q.CN_REDFIELD * q.MASA_O2
        self.alcalinidad += mmol_n

        self._fondo(dt, f_t, f_o2, f_t_alg)

        # --- Nitrificación en dos pasos (4,57 g de O2 por g de N en total) ------
        # NH4⁺ + 1,5 O2 → NO2⁻ + 2 H⁺ + H2O ;  NO2⁻ + 0,5 O2 → NO3⁻
        # Se frena con pH bajo (las bacterias nitrificantes casi paran por debajo de 6,5).
        f_ph = 1.0 / (1.0 + 10.0 ** (6.5 - self.ph))
        n1 = np.minimum(c.nitrificacion1_dia / DIA_S * f_t * f_o2 * f_ph * self.amonio * dt, self.amonio)
        n2 = np.minimum(c.nitrificacion2_dia / DIA_S * f_t * f_o2 * self.nitrito * dt, self.nitrito)
        self.amonio -= n1
        self.nitrito += n1 - n2
        self.nitrato += n2
        self.oxigeno -= (1.5 * n1 + 0.5 * n2) / q.MASA_N * q.MASA_O2
        self.alcalinidad -= 2.0 * n1 / q.MASA_N
        np.maximum(self.oxigeno, 0.0, out=self.oxigeno)

    def _algas(self, a, total, mu_max, cap, sombra, n_a, f_t, f_o2, dt, muerte_calor=True, brote=1.0):
        """Algas de una especie: crecen con luz, temperatura, nitrógeno y espacio (``total`` es
        lo que ocupan todas; ``None`` si es la única), respiran, mueren y rebrotan de los bordes.
        Estequiometría de Redfield (C:N = 106:16). Devuelve la nueva cobertura."""
        c = self.cfg
        a = a.copy()
        sola = total is None
        if sola:
            total = a.copy()
        # --- Crecimiento: luz, temperatura, nitrógeno y espacio ----
        din = self.amonio + self.nitrato
        mu = (mu_max * self.luz * self._luz_fondo * sombra
              * din / (c.comida_ks_n + din) * np.maximum(0.0, 1.0 - total / cap))
        crece = np.minimum(mu * a * dt, 0.9 * din / n_a)          # cobertura nueva
        n_toma = crece * n_a                                     # mg N/L tomados del agua
        peso_nh4 = c.comida_preferencia_amonio * self.amonio
        de_nh4 = np.minimum(n_toma * peso_nh4 / (peso_nh4 + self.nitrato + 1e-12), self.amonio)
        de_no3 = n_toma - de_nh4
        self.amonio -= de_nh4
        self.nitrato -= de_no3
        mmol_nh4, mmol_no3 = de_nh4 / q.MASA_N, de_no3 / q.MASA_N
        mmol_c = (mmol_nh4 + mmol_no3) * q.CN_REDFIELD
        self.dic -= mmol_c
        # Fotosíntesis: 1 O2 por C; con nitrato 2 O2 más por N (138 O2 / 106 C, Redfield).
        self.oxigeno += (mmol_c + 2.0 * mmol_no3) * q.MASA_O2
        self.alcalinidad += mmol_no3 - mmol_nh4                  # Wolf-Gladrow y otros 2007

        # --- Respiración (día y noche): biomasa → CO2 + NH4⁺ ---------
        resp = np.minimum(c.comida_respiracion_dia / DIA_S * f_t * f_o2 * a * dt, a)
        a -= resp
        mmol_n = resp * n_a / q.MASA_N
        self.amonio += resp * n_a
        self.dic += mmol_n * q.CN_REDFIELD
        self.oxigeno -= mmol_n * q.CN_REDFIELD * q.MASA_O2
        self.alcalinidad += mmol_n

        # --- Muerte: recambio, calor y hacinamiento → desechos ----------------
        tasa = (c.comida_mortalidad_dia / DIA_S
                + c.comida_hacinamiento_dia / DIA_S * np.maximum(0.0, (a if sola else total) / cap - 1.0))
        if muerte_calor:
            tasa = tasa + c.comida_muerte_calor / SEGUNDOS_POR_TICK * np.maximum(0.0, self.temp - 25.0)
        muerta = a * np.minimum(1.0, tasa * dt)
        a += crece - muerta
        self.desechos += muerta * n_a
        # Rebrote desde los bordes si casi no queda (esporas): toma nitrógeno del agua.
        if self.luz > 0:
            borde = np.zeros_like(a, dtype=bool)
            borde[0, :] = borde[-1, :] = borde[:, 0] = borde[:, -1] = True
            rb = np.where(borde & (a < 0.05 * brote), brote * c.comida_brote_bordes * dt / SEGUNDOS_POR_TICK, 0.0)
            rb = np.minimum(rb, 0.9 * self.nitrato / n_a)
            a += rb
            self.nitrato -= rb * n_a
            self.dic -= rb * n_a / q.MASA_N * q.CN_REDFIELD
            self.oxigeno += rb * n_a / q.MASA_N * (q.CN_REDFIELD + 2.0) * q.MASA_O2
            self.alcalinidad += rb * n_a / q.MASA_N
        return np.clip(a, 0.0, 1.0)

    def _fondo(self, dt: float, f_t, f_o2, f_t_alg) -> None:
        """El rastro de la criatura se pudre en el sedimento y de ahí crecen plantas.

        pellets → amonio (parte al agua, parte al agua de poro del sedimento) →
        plantas enraizadas que lo toman y quedan como estructura. Lo que el
        sedimento no da a las plantas vuelve al agua despacio."""
        c = self.cfg
        al_agua = self.litros_celda_ref() / self.litros_celda()   # de unidades del fondo a concentración
        # Pellets: se pudren gastando O2 (Redfield), como los desechos.
        pudre = np.minimum(c.rastro_descomposicion_dia / DIA_S * f_t * f_o2 * self.rastro * dt, self.rastro)
        self.rastro -= pudre
        self.sedimento += c.rastro_a_sedimento * pudre
        agua = (1.0 - c.rastro_a_sedimento) * pudre * al_agua
        self.amonio += agua
        mmol = pudre * al_agua / q.MASA_N
        self.dic += mmol * q.CN_REDFIELD
        self.oxigeno -= mmol * q.CN_REDFIELD * q.MASA_O2
        self.alcalinidad += agua / q.MASA_N
        # El sedimento devuelve amonio al agua.
        libera = c.sedimento_liberacion_dia / DIA_S * f_t * self.sedimento * dt
        self.sedimento -= libera
        self.amonio += libera * al_agua
        self.alcalinidad += libera * al_agua / q.MASA_N
        # Plantas: echan raíz donde el sedimento está abonado y crecen con luz. Toman el
        # nitrógeno primero del sedimento (raíces) y el resto del agua (hojas), como las
        # plantas acuáticas enraizadas. Mueren muy despacio.
        p = self.planta
        mu = (c.planta_crecimiento_dia / DIA_S * self.luz * self._luz_fondo * f_t_alg
              * self.sedimento**2 / (c.planta_ks_n**2 + self.sedimento**2)   # echar raíz pide un fondo abonado
              * np.maximum(0.0, 1.0 - p / c.planta_maximo))
        pide = mu * p * dt
        de_sed = np.minimum(pide, 0.9 * self.sedimento)
        self.sedimento -= de_sed
        falta = (pide - de_sed) * al_agua                     # lo que falta, en concentración del agua
        de_nh4 = np.minimum(falta, 0.9 * self.amonio)
        de_no3 = np.minimum(falta - de_nh4, 0.9 * self.nitrato)
        self.amonio -= de_nh4
        self.nitrato -= de_no3
        crece = de_sed + (de_nh4 + de_no3) / al_agua
        mmol = crece * al_agua / q.MASA_N
        self.dic -= mmol * q.CN_REDFIELD                      # fotosíntesis: 1 O2 por C, 2 más por N de nitrato
        self.oxigeno += (mmol * q.CN_REDFIELD + 2.0 * de_no3 / q.MASA_N) * q.MASA_O2
        self.alcalinidad += (de_no3 - de_nh4) / q.MASA_N
        muere = c.planta_mortalidad_dia / DIA_S * np.maximum(p - c.planta_semillas, 0.0) * dt
        self.planta = p + crece - muere
        self.desechos += muere * al_agua

    def _gases(self, dt: float) -> None:
        """Intercambio de O2 y CO2 con el aire por la superficie."""
        c = self.cfg
        k600 = c.k600_aireado_cm_h if self.aireador else c.k600_quieto_cm_h
        k_o2 = q.velocidad_intercambio(k600, q.schmidt_o2(self.temp))
        sat = q.oxigeno_saturacion(self.temp, self.sal)
        h = self.prof()           # el gas entra por la superficie y se reparte en toda la columna
        self.oxigeno = sat + (self.oxigeno - sat) * np.exp(-k_o2 * dt / h)
        k_co2 = q.velocidad_intercambio(k600, q.schmidt_co2(self.temp))
        co2 = q.co2_disuelto(self.dic, self.ph, self.temp, self.sal, self._constantes)
        co2_sat = q.k0_co2(self.temp, self.sal) * c.pco2_aire_uatm * 1e-3     # mmol/kg
        self.dic += (co2_sat - co2) * (1.0 - np.exp(-k_co2 * dt / h))

    def _evaporacion(self, dt: float) -> None:
        """Dalton baja el nivel y concentra lo disuelto; el rellenador repone agua dulce."""
        c = self.cfg
        t_aire = c.temp_aire + float(self.temp_extra.mean())
        e = float(q.evaporacion_m_s(self.temperatura, t_aire, c.humedad_aire, c.evaporacion_mm_dia_kpa))
        nueva = self.profundidad - e * dt
        if self.rellenador:
            nueva = min(c.profundidad_m, max(nueva, self.profundidad) + c.reposicion_mm_min / 1000 * dt / 60)
        nueva = max(nueva, 0.25 * c.profundidad_m)
        self._cambiar_nivel(nueva)

    def _cambiar_nivel(self, nueva: float) -> None:
        if abs(self.profundidad / nueva - 1.0) < 1e-12:
            return
        antes = self.prof()
        self.profundidad = nueva
        factor = antes / self.prof()      # el nivel baja parejo: las lomas se concentran más
        for nombre in (*DISUELTOS, "desechos"):
            if nombre == "oxigeno":
                continue        # el gas se reequilibra con el aire, no se concentra
            setattr(self, nombre, getattr(self, nombre) * factor)

    def _difundir(self, dt: float) -> None:
        """El agua (calor y disueltos) se mezcla según la profundidad: una cuenca honda
        intercambia por caras del alto de su borde. Lo del fondo (algas, sedimento,
        plantas) se extiende por el área, con la base de cosenos exacta."""
        c = self.cfg
        d = self._difusor
        h = self.prof()
        self.temp = q.difundir_con_profundidad(self.temp, c.difusividad_termica + c.mezcla_m2_s, dt, c.dx_m, h)
        pila = np.stack([getattr(self, nombre) for nombre in (*DISUELTOS, "desechos")])
        pila[:-1] = q.difundir_con_profundidad(pila[:-1], c.difusion_solutos + c.mezcla_m2_s, dt, c.dx_m, h)
        pila[-1] = q.difundir_con_profundidad(pila[-1], c.difusion_algas, dt, c.dx_m, h)
        for nombre, campo in zip((*DISUELTOS, "desechos"), pila):
            setattr(self, nombre, np.maximum(campo, 0.0))
        self.comida = np.clip(d(self.comida, c.difusion_algas, dt), 0.0, 1.0)
        for i in range(len(self.chlorella)):
            if self.chlorella[i].any():
                self.chlorella[i] = np.clip(d(self.chlorella[i], c.difusion_algas, dt), 0.0, 1.0)
        self.sedimento = np.maximum(d(self.sedimento, c.difusion_sedimento, dt), 0.0)
        self.planta = np.maximum(d(self.planta, c.difusion_planta, dt), 0.0)

    def _tasas_deslizamiento(self) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        """Tasas (1/s) de cada celda hacia la vecina de la derecha, izquierda, abajo y arriba:
        proporcionales a la pendiente del fondo que pasa la de reposo, solo cuesta abajo."""
        t = getattr(self, "_tasas_cache", None)
        if t is None:
            c = self.cfg
            z = self.relieve
            sx = (z[:, :-1] - z[:, 1:]) / c.dx_m          # > 0: de la celda a su vecina de la derecha
            sy = (z[:-1, :] - z[1:, :]) / c.dx_m
            k, s0 = c.deslizamiento_s, c.pendiente_reposo
            t = self._tasas_cache = (k * np.maximum(sx - s0, 0.0), k * np.maximum(-sx - s0, 0.0),
                                     k * np.maximum(sy - s0, 0.0), k * np.maximum(-sy - s0, 0.0))
        return t

    def _deslizar(self, dt: float) -> None:
        """Los restos se corren cuesta abajo y se juntan en las cuencas (conserva la masa)."""
        if self.cfg.relieve_mm <= 0:
            return
        der, izq, aba, arr = self._tasas_deslizamiento()
        litros = self.litros_celda()
        for nombre, f in (("desechos", 1.0), ("rastro", 1.0), ("sedimento", self.cfg.deslizamiento_sedimento)):
            campo = getattr(self, nombre)
            masa = campo * litros if nombre == "desechos" else campo.copy()   # el fondo ya va por área
            sale = np.zeros_like(masa)
            sale[:, :-1] += der
            sale[:, 1:] += izq
            sale[:-1, :] += aba
            sale[1:, :] += arr
            total = sale * f * dt
            escala = np.where(total > 0.5, 0.5 / np.maximum(total, 1e-30), 1.0) * f * dt
            m = masa * escala
            nueva = masa - m * sale
            nueva[:, 1:] += m[:, :-1] * der
            nueva[:, :-1] += m[:, 1:] * izq
            nueva[1:, :] += m[:-1, :] * aba
            nueva[:-1, :] += m[1:, :] * arr
            nueva = np.maximum(nueva, 0.0)
            setattr(self, nombre, nueva / litros if nombre == "desechos" else nueva)

    # ------------------------------------------------------------------ la criatura en el agua
    def criatura_come(self, fila: int, col: int, cobertura: float) -> float:
        """La criatura pasta ``cobertura`` de algas de su celda. Devuelve el nitrógeno
        comido (mg); ella lo reparte entre su reserva y el intestino."""
        cobertura = min(cobertura, float(self.comida[fila, col]))
        self.comida[fila, col] -= cobertura
        return cobertura * self.cfg.n_algas_por_cobertura * self.litros_celda_ref()

    def criatura_deposita(self, fila: int, col: int, n_mg: float) -> None:
        """Un pellet de heces (o su cuerpo, si muere) cae al fondo en su celda."""
        self.rastro[fila, col] += n_mg / self.litros_celda_ref()
        self._indicadores_al_dia = False

    def criatura_libera(self, fila: int, col: int, n_mg: float, respira: bool = True) -> None:
        """La criatura quema reserva: el nitrógeno sale como amonio y, si ``respira``,
        el carbono como CO2 gastando O2 (Redfield). Se reparte en su vecindad 3×3."""
        if n_mg <= 0:
            return
        ys, xs = vecindad(self.cfg.lado, fila, col)
        celdas = (ys.stop - ys.start) * (xs.stop - xs.start)
        conc = n_mg / self.litros_celda()[ys, xs] / celdas        # mg N/L en cada celda
        self.amonio[ys, xs] += conc
        mmol_n = conc / q.MASA_N
        self.alcalinidad[ys, xs] += mmol_n
        if respira:
            self.dic[ys, xs] += mmol_n * q.CN_REDFIELD
            self.oxigeno[ys, xs] = np.maximum(0.0, self.oxigeno[ys, xs] - mmol_n * q.CN_REDFIELD * q.MASA_O2)

    # ------------------------------------------------------------------ cianobacterias
    def ciano_fotosintesis(self, fila: int, col: int, mmol_c: float) -> None:
        """Fija ``mmol_c`` de carbono en su celda: toma CO2 (DIC) y suelta O2 (1 O2 por C)."""
        if mmol_c <= 0:
            return
        litros = float(self.litros_celda()[fila, col])
        dic = float(self.dic[fila, col]) * litros
        mmol_c = min(mmol_c, 0.5 * dic)          # sin CO2 en el agua, no hay fotosíntesis
        self.dic[fila, col] -= mmol_c / litros
        self.oxigeno[fila, col] += mmol_c * q.MASA_O2 / litros
        self._indicadores_al_dia = False

    def ciano_respira(self, fila: int, col: int, mmol_c: float) -> float:
        """Quema ``mmol_c`` de su reserva: gasta O2 y suelta CO2. Devuelve la fracción que pudo
        respirar (sin oxígeno no puede)."""
        if mmol_c <= 0:
            return 1.0
        litros = float(self.litros_celda()[fila, col])
        o2 = float(self.oxigeno[fila, col]) * litros / q.MASA_O2      # mmol
        hecho = min(mmol_c, o2)
        self.oxigeno[fila, col] = max(0.0, float(self.oxigeno[fila, col]) - hecho * q.MASA_O2 / litros)
        self.dic[fila, col] += hecho / litros
        return hecho / mmol_c

    def ciano_toma_n(self, fila: int, col: int, n_mg: float) -> float:
        """Toma nitrógeno disuelto de su vecindad 3×3, primero amonio y después nitrato (como las
        algas, con la misma química). Devuelve los mg que consiguió."""
        if n_mg <= 0:
            return 0.0
        ys, xs = vecindad(self.cfg.lado, fila, col)
        litros = self.litros_celda()[ys, xs]
        hay_nh4 = float((self.amonio[ys, xs] * litros).sum())
        hay_no3 = float((self.nitrato[ys, xs] * litros).sum())
        de_nh4 = min(n_mg, 0.9 * hay_nh4)
        de_no3 = min(n_mg - de_nh4, 0.9 * hay_no3)
        for campo, mg, hay in ((self.amonio, de_nh4, hay_nh4), (self.nitrato, de_no3, hay_no3)):
            if mg > 0:
                campo[ys, xs] *= 1.0 - mg / hay       # parejo en la vecindad
        mmol_nh4 = de_nh4 / q.MASA_N
        mmol_no3 = de_no3 / q.MASA_N
        total_l = float(litros.sum())
        # Asimilar nitrato reduce: 2 O2 por N; la alcalinidad cambia como con las algas.
        self.oxigeno[ys, xs] += 2.0 * mmol_no3 * q.MASA_O2 / total_l
        self.alcalinidad[ys, xs] += (mmol_no3 - mmol_nh4) / total_l
        self._indicadores_al_dia = False
        return de_nh4 + de_no3

    # ------------------------------------------------------------------ efectos pendientes
    def _aplicar_pendiente(self, ef: EfectoPendiente) -> None:
        self._indicadores_al_dia = False
        if ef.tipo == "comida":
            x, y, cantidad = ef.datos["x"], ef.datos["y"], ef.datos["cantidad"]
            ys, xs = vecindad(self.cfg.lado, y, x)
            antes = self.comida[ys, xs].copy()
            self.comida[ys, xs] = np.clip(self.comida[ys, xs] + cantidad, 0.0, 1.0)
            puesta = float((self.comida[ys, xs] - antes).sum())
            self.balance["n_entra_mg"] += puesta * self.cfg.n_algas_por_cobertura * self.litros_celda_ref()
        elif ef.tipo == "sal":
            ys, xs = self.rebanada_sector(ef.datos["sx"], ef.datos["sy"])
            delta = ef.datos["delta"]
            if delta >= 0:
                self.sal[ys, xs] += delta                 # sal sólida disuelta
            else:
                # Diluir es cambiar parte del agua del sector por agua dulce.
                frac = float(np.clip(-delta / max(float(self.sal[ys, xs].mean()), 1e-6), 0.0, 0.5))
                self._renovar((ys, xs), frac, sal_nueva=0.0)

    # ------------------------------------------------------------------ zonas
    def indicadores(self) -> dict[str, float]:
        """Un número por variable, el que se compara con las bandas de zona.

        - comida: el sector cuya media queda más cerca de la banda segura. Si no
          queda comida en ninguna celda, vale 0.
        - sal, nitrato y pH: media de la placa.
        - temperatura: el sector más lejos de la banda segura (o la media si
          todos están adentro): una ola de calor entra por un lado.
        - desechos, amoníaco libre y nitrito: el peor sector.
        - oxígeno: el sector con menos.
        - luz: horas seguidas sin oscuridad o sin luz, la mayor.
        """
        cfg = self.cfg
        lo, hi = cfg.zona_comida.seguro
        medias = self.medias_por_sector(self.comida).ravel()
        if self.comida.max() < 0.01:
            comida = 0.0
        else:
            distancia = np.maximum(lo - medias, 0) + np.maximum(medias - hi, 0)
            comida = float(medias[int(np.argmin(distancia))])
        tlo, thi = cfg.zona_temperatura.seguro
        tsec = self.medias_por_sector(self.temp).ravel()
        fuera = np.maximum(tlo - tsec, 0) + np.maximum(tsec - thi, 0)
        temperatura = float(tsec[int(np.argmax(fuera))]) if fuera.max() > 0 else self.temperatura
        return {
            "comida": comida,
            "sal": float(self.sal.mean()),
            "temperatura": temperatura,
            "desechos": float(self.medias_por_sector(self.desechos_totales()).max()),
            "oxigeno": float(self.medias_por_sector(self.oxigeno).min()),
            "amoniaco": float(self.medias_por_sector(self.nh3).max()),
            "nitrito": float(self.medias_por_sector(self.nitrito).max()),
            "nitrato": float(self.nitrato.mean()),
            "ph": float(self.ph.mean()),
            "luz": max(self.ticks_sin_oscuridad, self.ticks_sin_luz) / TICKS_POR_HORA,
        }

    def actualizar_zonas(self) -> tuple[dict[str, Nivel], list[str]]:
        """Devuelve el nivel de cada variable y cuáles cambiaron de zona.

        Los indicadores del agua se recalculan después de cada paso físico o
        de una intervención; la luz, en cada tick."""
        niveles, cambios = {}, []
        if not self._indicadores_al_dia:
            self.ultimos_indicadores = self.indicadores()
            self._indicadores_al_dia = True
        else:
            self.ultimos_indicadores["luz"] = max(self.ticks_sin_oscuridad, self.ticks_sin_luz) / TICKS_POR_HORA
        for nombre, valor in self.ultimos_indicadores.items():
            nivel, cambio = self.seguidores[nombre].actualizar(valor)
            niveles[nombre] = nivel
            if cambio:
                cambios.append(nombre)
        return niveles, cambios

    def valores_sector(self, sx: int, sy: int) -> dict[str, float]:
        """Medias exactas de un sector, en unidades físicas."""
        k = self.cfg.lado // self.cfg.lado_sector
        if not (0 <= sx < k and 0 <= sy < k):
            raise ValueError(f"sector fuera de la placa: ({sx}, {sy})")
        ys, xs = self.rebanada_sector(sx, sy)
        return {"comida": float(self.comida[ys, xs].mean()), "sal": float(self.sal[ys, xs].mean()),
                "temperatura": float(self.temp[ys, xs].mean()), "desechos": float(self.desechos_totales()[ys, xs].mean()),
                "oxigeno": float(self.oxigeno[ys, xs].mean()), "amoniaco": float(self.nh3[ys, xs].mean()),
                "nitrito": float(self.nitrito[ys, xs].mean()), "nitrato": float(self.nitrato[ys, xs].mean()),
                "ph": float(self.ph[ys, xs].mean())}

    # ------------------------------------------------------------------ agua nueva
    def _agua_nueva(self, sal_nueva: float, forma) -> dict[str, np.ndarray]:
        """Lo que trae el agua nueva, con la temperatura del agua actual."""
        c = self.cfg
        t = self.temp[forma] if forma is not None else self.temp
        sal = np.full_like(t, sal_nueva)
        ta = np.full_like(t, c.alcalinidad_inicial)
        return {"sal": sal, "oxigeno": q.oxigeno_saturacion(t, sal),
                "amonio": np.zeros_like(t), "nitrito": np.zeros_like(t), "nitrato": np.zeros_like(t),
                "alcalinidad": ta, "dic": q.dic_en_equilibrio(ta, t, sal, c.pco2_aire_uatm),
                "toxina": np.zeros_like(t)}

    def _renovar(self, forma, fraccion: float, sal_nueva: float) -> None:
        """Cambia ``fraccion`` del agua (de ``forma`` o de toda la placa si es None)."""
        if fraccion <= 0:
            return
        nueva = self._agua_nueva(sal_nueva, forma)
        litros = self.litros_celda()
        litros = litros[forma] if forma is not None else litros
        sale = 0.0
        for nombre in DISUELTOS:
            campo = getattr(self, nombre)
            vista = campo[forma] if forma is not None else campo
            if nombre in ("amonio", "nitrito", "nitrato"):
                sale += float((vista * litros).sum()) * fraccion
            vista = vista * (1.0 - fraccion) + nueva[nombre] * fraccion
            if forma is not None:
                campo[forma] = vista
            else:
                setattr(self, nombre, vista)
        self.balance["n_sale_mg"] += sale
        self._constantes = q.constantes_carbonato(self.temp, self.sal)
        self._actualizar_ph()

    def mezclar_sector(self, sx: int, sy: int) -> None:
        """Revolver un sector para tomar una muestra: cada campo disuelto queda en su media.

        Es la perturbación de la medición exacta (conserva la cantidad total)."""
        ys, xs = self.rebanada_sector(sx, sy)
        h = self.prof()[ys, xs]
        for nombre in (*DISUELTOS, "temp", "desechos"):
            campo = getattr(self, nombre)
            campo[ys, xs] = (campo[ys, xs] * h).sum() / h.sum()   # media pesada por el agua de cada celda
        self._constantes = q.constantes_carbonato(self.temp, self.sal)
        self._actualizar_ph()

    # ------------------------------------------------------------------ intervenciones
    def poner_comida(self, tick: int, x: int, y: int, cantidad: float) -> dict:
        """Siembra algas en (x, y) y alrededor. Máximo 0,3; madura en 2 h."""
        n = self.cfg.lado
        if not (0 <= x < n and 0 <= y < n):
            raise ValueError(f"celda fuera de la placa: ({x}, {y})")
        cantidad = float(np.clip(cantidad, 0.0, 0.3))
        ef = EfectoPendiente(tick + 2 * TICKS_POR_HORA, "comida", {"x": x, "y": y, "cantidad": cantidad})
        self.pendientes.append(ef)
        return {"accion": "poner_comida", "tamano": cantidad, "listo_en_ticks": 2 * TICKS_POR_HORA}

    def ajustar_sal(self, tick: int, sx: int, sy: int, delta: float) -> dict:
        """Disuelve sal (delta > 0) o cambia agua por agua dulce (delta < 0) en un sector.
        Máximo ±2 g/kg; llega en 30 min."""
        k = self.cfg.lado // self.cfg.lado_sector
        if not (0 <= sx < k and 0 <= sy < k):
            raise ValueError(f"sector fuera de la placa: ({sx}, {sy})")
        delta = float(np.clip(delta, -2.0, 2.0))
        ef = EfectoPendiente(tick + 30, "sal", {"sx": sx, "sy": sy, "delta": delta})
        self.pendientes.append(ef)
        return {"accion": "ajustar_sal", "tamano": abs(delta) / 20.0, "listo_en_ticks": 30}

    def ajustar_temperatura(self, delta: float) -> dict:
        """Calefactor o enfriador bajo la bandeja. Máximo ±2 °C por acción; tarda en llegar.

        Es un flujo de calor: 1 °C equivale a coef_calor × área ≈ 1,2 W para esta bandeja."""
        delta = float(np.clip(delta, -2.0, 2.0))
        tope = self.cfg.temp_max_ajuste_total
        antes = self.temp_ajuste
        self.temp_ajuste = float(np.clip(self.temp_ajuste + delta, -tope, tope))
        real = self.temp_ajuste - antes
        tau = RHO_CP_AGUA * self.profundidad / self.cfg.coef_calor_w_m2k / SEGUNDOS_POR_TICK
        return {"accion": "ajustar_temperatura", "tamano": abs(real) / 2.0, "listo_en_ticks": int(tau * 3)}

    def poner_luz(self, modo: str) -> dict:
        if modo not in MODOS_LUZ:
            raise ValueError(f"modo de luz desconocido: {modo!r} (opciones: {MODOS_LUZ})")
        cambio = modo != self.modo_luz
        self.modo_luz = modo
        return {"accion": "luz", "tamano": 1.0 if cambio else 0.0, "listo_en_ticks": 0}

    def poner_aireador(self, encendido: bool) -> dict:
        """Aireador de burbujas: el gas se intercambia unas 6 veces más rápido. Sube el O2,
        pero también saca CO2 y sube el pH (más amoníaco libre)."""
        cambio = bool(encendido) != self.aireador
        self.aireador = bool(encendido)
        return {"accion": "aireador", "tamano": 0.5 if cambio else 0.0, "listo_en_ticks": 0}

    def limpiar(self, sx: int, sy: int) -> dict:
        """Sifón: saca el 80 % de los desechos de un sector y renueva el 20 % de su agua."""
        self._indicadores_al_dia = False
        k = self.cfg.lado // self.cfg.lado_sector
        if not (0 <= sx < k and 0 <= sy < k):
            raise ValueError(f"sector fuera de la placa: ({sx}, {sy})")
        ys, xs = self.rebanada_sector(sx, sy)
        sacado = float(self.desechos_totales()[ys, xs].sum() * 0.8)
        self.balance["n_sale_mg"] += float((self.desechos_totales()[ys, xs] * self.litros_celda()[ys, xs]).sum() * 0.8)
        self.desechos[ys, xs] *= 0.2
        self.rastro[ys, xs] *= 0.2
        self._renovar((ys, xs), 0.2, self.cfg.sal_agua_nueva)
        # Tamaño: igual que antes, con los desechos en la escala de 0 a 1 (mg N/L / 10).
        return {"accion": "limpiar", "tamano": min(1.0, sacado / 100.0), "listo_en_ticks": 0}

    def cambiar_agua(self, fraccion: float) -> dict:
        """Cambio parcial de agua de toda la bandeja (hasta 30 %), como lo hace un acuarista:
        primero completa con agua dulce lo que se evaporó (la sal no se evapora) y después
        cambia ``fraccion`` del agua por agua salobre nueva."""
        fraccion = float(np.clip(fraccion, 0.0, 0.3))
        self._cambiar_nivel(self.cfg.profundidad_m)
        self._renovar(None, fraccion, self.cfg.sal_agua_nueva)
        return {"accion": "cambiar_agua", "tamano": fraccion / 0.3, "listo_en_ticks": 0}
