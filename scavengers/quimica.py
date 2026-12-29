"""Leyes físicas y químicas reales, a escala de laboratorio.

Todas las fórmulas son las publicadas, con su fuente al lado. Trabajan con
NumPy y aceptan escalares o grillas enteras. Unidades:

- temperatura en °C (las fórmulas pasan a kelvin adentro);
- salinidad en g/kg (‰, prácticamente igual a PSU);
- concentraciones de nitrógeno en mg N/L, oxígeno en mg O2/L;
- carbono inorgánico (DIC) y alcalinidad (TA) en mmol/kg.

Esto no simula moléculas: usa las leyes macroscópicas (difusión, Henry,
equilibrios ácido-base, Arrhenius) como un modelo de laboratorio.
"""

from __future__ import annotations

import numpy as np

KELVIN = 273.15
K_BOLTZMANN_EV = 8.617333e-5      # eV/K (CODATA 2018)
MG_POR_ML_O2 = 1.42905            # mg de O2 por mL de gas a 0 °C y 1 atm (Garcia y Gordon 1992)
MASA_N = 14.007                   # g/mol
MASA_O2 = 31.998                  # g/mol
CN_REDFIELD = 106.0 / 16.0        # mol C por mol N en biomasa (Redfield 1958)
OXICALORICO_J_POR_MG_O2 = 13.6    # J liberados por mg de O2 respirado (Gnaiger 1983)


# ---------------------------------------------------------------------- temperatura y metabolismo
def arrhenius(temp_c, energia_ev: float = 0.65, ref_c: float = 20.0):
    """Factor de velocidad de Boltzmann-Arrhenius respecto de ``ref_c``.

    exp(E/k · (1/T_ref − 1/T)). Con E = 0,65 eV es la "teoría metabólica"
    de Gillooly y otros (2001, Science 293:2248): Q10 ≈ 2,4 cerca de 20 °C.
    """
    t = np.asarray(temp_c, dtype=float) + KELVIN
    return np.exp(energia_ev / K_BOLTZMANN_EV * (1.0 / (ref_c + KELVIN) - 1.0 / t))


# ---------------------------------------------------------------------- oxígeno (ley de Henry)
def oxigeno_saturacion(temp_c, sal):
    """O2 disuelto en equilibrio con el aire (mg/L), a 1 atm y aire húmedo.

    Es la ley de Henry con su constante dependiente de temperatura y sal,
    en el ajuste de Weiss (1970, Deep-Sea Research 17:721), en mL/L:

        ln C = A1 + A2·(100/T) + A3·ln(T/100) + A4·(T/100)
               + S·[B1 + B2·(T/100) + B3·(T/100)²]

    20 °C, agua dulce → 9,09 mg/L; 30 °C → 7,56 mg/L: el calor baja el oxígeno.
    """
    t = (np.asarray(temp_c, dtype=float) + KELVIN) / 100.0
    s = np.asarray(sal, dtype=float)
    ln_c = (-173.4292 + 249.6339 / t + 143.3483 * np.log(t) - 21.8492 * t
            + s * (-0.033096 + 0.014259 * t - 0.0017000 * t * t))
    return np.exp(ln_c) * MG_POR_ML_O2


def schmidt_o2(temp_c):
    """Número de Schmidt del O2 en agua dulce (Wanninkhof 2014, L&O Methods 12:351)."""
    t = np.asarray(temp_c, dtype=float)
    return 1745.1 - 124.34 * t + 4.8055 * t**2 - 0.10115 * t**3 + 0.00086842 * t**4


def schmidt_co2(temp_c):
    """Número de Schmidt del CO2 en agua dulce (Wanninkhof 2014)."""
    t = np.asarray(temp_c, dtype=float)
    return 1923.6 - 125.06 * t + 4.3773 * t**2 - 0.085681 * t**3 + 0.00070284 * t**4


def velocidad_intercambio(k600_cm_h: float, schmidt):
    """Velocidad de intercambio de gas (m/s) a partir de k600: k = k600·(Sc/600)^−½
    (superficie lisa, Jähne y otros 1987)."""
    return k600_cm_h / 100.0 / 3600.0 * (np.asarray(schmidt) / 600.0) ** -0.5


def k0_co2(temp_c, sal):
    """Solubilidad del CO2, mol/(kg·atm): Weiss (1974, Marine Chemistry 2:203)."""
    t = (np.asarray(temp_c, dtype=float) + KELVIN) / 100.0
    s = np.asarray(sal, dtype=float)
    return np.exp(-60.2409 + 93.4517 / t + 23.3585 * np.log(t)
                  + s * (0.023517 - 0.023656 * t + 0.0047036 * t * t))


# ---------------------------------------------------------------------- sistema carbonato y pH
def ctmi(temp_c, tmin, topt, tmax):
    """Crecimiento relativo (0 a 1) con el modelo de temperaturas cardinales de Rosso y otros
    (1993, Journal of Theoretical Biology 162:447), el de Bernard y Rémond (2012) para microalgas:
    0 fuera de (tmin, tmax) y 1 en la óptima."""
    t = np.asarray(temp_c, dtype=float)
    num = (t - tmax) * (t - tmin) ** 2
    den = (topt - tmin) * ((topt - tmin) * (t - topt) - (topt - tmax) * (topt + tmin - 2.0 * t))
    f = np.where((t > tmin) & (t < tmax), num / np.where(den == 0, 1.0, den), 0.0)
    return np.clip(f, 0.0, 1.0)


def constantes_carbonato(temp_c, sal):
    """K1, K2 del ácido carbónico, Kw del agua y KB del ácido bórico (mol/kg).

    - K1, K2: Millero (2010, Marine and Freshwater Research 61:139), válidas
      de 0 a 50 g/kg de sal: sirven del agua dulce al agua de mar.
    - Kw: Millero (1995, Geochimica et Cosmochimica Acta 59:661).
    - KB: Dickson (1990, Deep-Sea Research 37:755).
    """
    tk = np.asarray(temp_c, dtype=float) + KELVIN
    s = np.asarray(sal, dtype=float)
    rs = np.sqrt(s)
    ln_t = np.log(tk)
    pk1 = (-126.34048 + 6320.813 / tk + 19.568224 * ln_t
           + 13.4038 * rs + 0.03206 * s - 5.242e-5 * s * s
           + (-530.659 * rs - 5.8210 * s) / tk - 2.0664 * rs * ln_t)
    pk2 = (-90.18333 + 5143.692 / tk + 14.613358 * ln_t
           + 21.3728 * rs + 0.1218 * s - 3.688e-4 * s * s
           + (-788.289 * rs - 19.189 * s) / tk - 3.374 * rs * ln_t)
    ln_kw = (148.9802 - 13847.26 / tk - 23.6521 * ln_t
             + (-5.977 + 118.67 / tk + 1.0495 * ln_t) * rs - 0.01615 * s)
    ln_kb = ((-8966.90 - 2890.53 * rs - 77.942 * s + 1.728 * s * rs - 0.0996 * s * s) / tk
             + 148.0248 + 137.1942 * rs + 1.62142 * s
             + (-24.4344 - 25.085 * rs - 0.2474 * s) * ln_t + 0.053105 * rs * tk)
    return 10.0 ** -pk1, 10.0 ** -pk2, np.exp(ln_kw), np.exp(ln_kb)


def boro_total(sal):
    """Boro total (mol/kg), proporcional a la sal: Uppström (1974)."""
    return 4.16e-4 * np.asarray(sal, dtype=float) / 35.0


def ph_desde_dic_ta(dic_mmol, ta_mmol, temp_c, sal, ph_inicial=8.0, iteraciones: int = 4, constantes=None):
    """pH a partir de DIC y alcalinidad total, resolviendo el balance de cargas.

    TA = [HCO3⁻] + 2[CO3²⁻] + [B(OH)4⁻] + [OH⁻] − [H⁺]   (Dickson 1981)

    Newton sobre [H⁺], arrancando del pH anterior (cambia poco entre pasos).
    ``constantes``: las de ``constantes_carbonato``, si ya se calcularon.
    """
    k1, k2, kw, kb = constantes if constantes is not None else constantes_carbonato(temp_c, sal)
    dic = np.asarray(dic_mmol, dtype=float) * 1e-3
    ta = np.asarray(ta_mmol, dtype=float) * 1e-3
    bt = boro_total(sal)
    h = 10.0 ** -np.asarray(ph_inicial, dtype=float)
    for _ in range(iteraciones):
        den = h * h + k1 * h + k1 * k2
        hco3 = dic * k1 * h / den
        co3 = dic * k1 * k2 / den
        borato = bt * kb / (kb + h)
        oh = kw / h
        f = hco3 + 2 * co3 + borato + oh - h - ta
        # Derivadas respecto de h.
        dden = 2 * h + k1
        dhco3 = dic * k1 * (den - h * dden) / den**2
        dco3 = -dic * k1 * k2 * dden / den**2
        dborato = -bt * kb / (kb + h) ** 2
        df = dhco3 + 2 * dco3 + dborato - kw / h**2 - 1.0
        h = np.clip(h - f / df, 1e-11, 1e-4)      # pH entre 4 y 11
    return -np.log10(h)


def co2_disuelto(dic_mmol, ph, temp_c, sal, constantes=None):
    """[CO2*] en mmol/kg, a partir de DIC y pH."""
    k1, k2, _, _ = constantes if constantes is not None else constantes_carbonato(temp_c, sal)
    h = 10.0 ** -np.asarray(ph, dtype=float)
    return np.asarray(dic_mmol) * h * h / (h * h + k1 * h + k1 * k2)


def dic_en_equilibrio(ta_mmol, temp_c, sal, pco2_uatm: float):
    """DIC (mmol/kg) del agua con alcalinidad ``ta_mmol`` en equilibrio con el aire.

    Busca el pH cuyo CO2 disuelto es K0·pCO2 (bisección sobre el pH).
    """
    k1, k2, kw, kb = constantes_carbonato(temp_c, sal)
    co2 = k0_co2(temp_c, sal) * pco2_uatm * 1e-6           # mol/kg
    bt = boro_total(sal)
    ta = np.asarray(ta_mmol, dtype=float) * 1e-3
    lo, hi = np.full_like(ta, 4.0), np.full_like(ta, 11.0)
    for _ in range(50):
        ph = 0.5 * (lo + hi)
        h = 10.0 ** -ph
        dic = co2 * (h * h + k1 * h + k1 * k2) / (h * h)
        den = h * h + k1 * h + k1 * k2
        ta_calc = dic * (k1 * h + 2 * k1 * k2) / den + bt * kb / (kb + h) + kw / h - h
        alto = ta_calc > ta
        hi = np.where(alto, ph, hi)
        lo = np.where(alto, lo, ph)
    h = 10.0 ** -(0.5 * (lo + hi))
    return co2 * (h * h + k1 * h + k1 * k2) / (h * h) * 1e3


# ---------------------------------------------------------------------- amoníaco
def fraccion_nh3(ph, temp_c, sal):
    """Fracción del amonio total (NH4⁺ + NH3) que está como NH3 libre, el tóxico.

    pKa = 0,09018 + 2729,92/T (Emerson y otros 1975, J. Fish. Res. Board Can.
    32:2379), corregido por fuerza iónica con la sal (Bower y Bidwell 1978):
    pKa_s = pKa + (0,1552 − 0,0003142·t)·I, con I = 19,9273·S/(1000 − 1,005109·S).
    A pH 8 y 20 °C hay ~4 % de NH3; a pH 8,5 y 30 °C, más del 20 %.
    """
    t = np.asarray(temp_c, dtype=float)
    s = np.asarray(sal, dtype=float)
    pka = 0.09018 + 2729.92 / (t + KELVIN)
    fuerza_ionica = 19.9273 * s / (1000.0 - 1.005109 * s)
    pka = pka + (0.1552 - 0.0003142 * t) * fuerza_ionica
    return 1.0 / (1.0 + 10.0 ** (pka - np.asarray(ph, dtype=float)))


# ---------------------------------------------------------------------- evaporación
def presion_vapor_saturacion(temp_c):
    """kPa. Fórmula de Tetens en la forma de FAO-56 (Allen y otros 1998)."""
    t = np.asarray(temp_c, dtype=float)
    return 0.6108 * np.exp(17.27 * t / (t + 237.3))


def evaporacion_m_s(temp_agua_c, temp_aire_c, humedad: float, coef_mm_dia_kpa: float):
    """Tasa de evaporación (m/s) por la ley de Dalton: E = f·(e_s(T_agua) − HR·e_s(T_aire))."""
    deficit = presion_vapor_saturacion(temp_agua_c) - humedad * presion_vapor_saturacion(temp_aire_c)
    return np.maximum(deficit, 0.0) * coef_mm_dia_kpa / 1000.0 / 86400.0


# ---------------------------------------------------------------------- difusión exacta
class Difusor:
    """Resuelve la ecuación de difusión ∂c/∂t = D·∇²c en la grilla, exacta en el tiempo.

    Usa la base de cosenos (DCT-II ortonormal), que diagonaliza el laplaciano
    discreto con bordes sin flujo (el agua no sale del ecosistema): cada modo
    decae como exp(−D·λ·dt). Es estable para cualquier paso de tiempo y
    conserva exactamente la cantidad total (el modo constante no decae).
    """

    def __init__(self, lado: int, dx_m: float):
        n = lado
        k = np.arange(n)
        c = np.sqrt(2.0 / n) * np.cos(np.pi * (np.arange(n)[None, :] + 0.5) * k[:, None] / n)
        c[0] /= np.sqrt(2.0)
        self.c = c                                     # fila k = modo k
        lam = (2.0 - 2.0 * np.cos(np.pi * k / n)) / dx_m**2
        self.lam2d = lam[:, None] + lam[None, :]
        self._cache: dict[tuple[float, float], np.ndarray] = {}

    def __call__(self, campo: np.ndarray, d_m2_s: float, dt_s: float) -> np.ndarray:
        clave = (d_m2_s, dt_s)
        e = self._cache.get(clave)
        if e is None:
            e = self._cache[clave] = np.exp(-d_m2_s * self.lam2d * dt_s)
        c = self.c
        return c.T @ ((c @ campo @ c.T) * e) @ c


def difundir_con_profundidad(campo: np.ndarray, d_m2_s: float, dt_s: float, dx_m: float,
                             h: np.ndarray, paso_max: float = 0.2) -> np.ndarray:
    """Difusión de una concentración en agua de profundidad variable (volúmenes finitos).

    Cada celda tiene una columna de agua de alto ``h``; entre dos celdas el agua
    pasa por una cara del alto de la más baja de las dos (el fondo más alto tapa
    el resto). Así una cuenca profunda se mezcla poco con lo que la rodea:

        h_i · dc_i/dt = (D / dx²) · Σ_j min(h_i, h_j) · (c_j − c_i)

    Conserva exactamente Σ h_i·c_i (la masa). Euler explícito con los subpasos
    que pide la estabilidad (D·dt/dx² ≤ ``paso_max`` por subpaso). ``campo``
    puede traer varias capas apiladas en el primer eje. Con fondo plano es la
    difusión de siempre.
    """
    r = d_m2_s * dt_s / dx_m**2
    if r <= 0:
        return campo
    m = max(1, int(np.ceil(r / paso_max)))
    r /= m
    hx = np.minimum(h[:, :-1], h[:, 1:])
    hy = np.minimum(h[:-1, :], h[1:, :])
    c = np.array(campo, dtype=float, copy=True)
    for _ in range(m):
        fx = hx * (c[..., :, 1:] - c[..., :, :-1])
        fy = hy * (c[..., 1:, :] - c[..., :-1, :])
        d = np.zeros_like(c)
        d[..., :, :-1] += fx
        d[..., :, 1:] -= fx
        d[..., :-1, :] += fy
        d[..., 1:, :] -= fy
        c += r * d / h
    return c
