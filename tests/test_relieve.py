"""El fondo con relieve: lomas, cuencas y lo que se junta en ellas."""

import math

import numpy as np
import pytest

from scavengers import TICKS_POR_DIA, TICKS_POR_HORA, Config, Simulacion
from scavengers.criatura import Modo
from scavengers.jugadores import Nunca
from scavengers.partida import Partida
from scavengers.quimica import difundir_con_profundidad

CALMA = Config(perturbaciones=False)


def test_cada_semilla_tiene_su_relieve():
    a, b = Simulacion(0, CALMA).mundo, Simulacion(1, CALMA).mundo
    assert not np.allclose(a.relieve, b.relieve)
    assert np.allclose(Simulacion(0, CALMA).mundo.relieve, a.relieve)          # la misma semilla, el mismo fondo
    assert abs(a.relieve.mean()) < 1e-12
    assert np.abs(a.relieve).max() == pytest.approx(CALMA.relieve_mm / 1000)
    h = a.prof() * 1000
    assert 11.5 <= h.min() < 15 and 25 < h.max() <= 28.5
    # El relieve no cambia el resto del mapa de la semilla.
    plano = Simulacion(0, Config(perturbaciones=False, relieve_mm=0.0)).mundo
    assert np.allclose(plano.comida, a.comida) and np.allclose(plano.sal, a.sal)
    assert np.allclose(plano.prof(), CALMA.profundidad_m)


def test_los_restos_se_deslizan_a_las_cuencas_y_el_nitrogeno_cierra():
    sim = Simulacion(3, CALMA)
    for c in sim.criaturas:
        c.viva = False
    m = sim.mundo
    m.comida[:] = 0.0                       # solo los restos, sin algas que los tomen
    m.rastro[:] = 0.5
    total = m.nitrogeno_total_mg()
    sim.correr_dias(1)
    bajo = m.relieve < np.quantile(m.relieve, 0.2)          # las cuencas
    alto = m.relieve > np.quantile(m.relieve, 0.8)          # las lomas
    fondo = m.rastro + m.sedimento
    assert fondo[bajo].mean() > 2 * fondo[alto].mean()
    assert m.nitrogeno_total_mg() == pytest.approx(total, rel=1e-9)


def test_lo_bajo_recibe_mas_luz_y_se_calienta_antes():
    sim = Simulacion(2, CALMA)
    m = sim.mundo
    h = m.prof()
    luz = m.luz_fondo()
    assert np.corrcoef(h.ravel(), luz.ravel())[0, 1] < -0.99           # Beer-Lambert
    m.temp[:] = 19.0
    m.luz = 1.0
    m._calor(3600.0)                                                   # una hora de lámpara
    assert m.temp[h < np.quantile(h, 0.2)].mean() > m.temp[h > np.quantile(h, 0.8)].mean() + 0.1


def test_el_gas_entra_antes_en_lo_bajo():
    m = Simulacion(2, CALMA).mundo
    h = m.prof()
    m.oxigeno[:] = 4.0
    m._gases(1800.0)
    assert m.oxigeno[h < np.quantile(h, 0.2)].mean() > m.oxigeno[h > np.quantile(h, 0.8)].mean() + 0.2


def test_una_cuenca_honda_se_mezcla_poco():
    n = 9
    plano = np.full((n, n), 0.02)
    cuenca = np.full((n, n), 0.01)
    cuenca[3:6, 3:6] = 0.04                                            # un pozo rodeado de lo bajo
    c = np.zeros((n, n))
    c[4, 4] = 1.0
    en_plano = difundir_con_profundidad(c, 1e-7, 3600, 0.01, plano)
    en_cuenca = difundir_con_profundidad(c, 1e-7, 3600, 0.01, cuenca)
    assert en_cuenca[4, 4] > en_plano[4, 4]
    assert (en_cuenca * cuenca).sum() == pytest.approx((c * cuenca).sum())


def test_estresada_evita_bajar_a_una_cuenca():
    def giros(estres: float) -> int:
        total = 0
        for k in range(60):
            sim = Simulacion(k, Config(perturbaciones=False, num_criaturas=1))
            m = sim.mundo
            m.relieve = np.tile(np.linspace(0.012, -0.012, 32), (32, 1))   # baja hacia la derecha
            m._prof_cache = None
            c = sim.criatura
            c.x, c.y, c.rumbo, c.modo, c.energia, c.estres = 10.0, 16.0, 0.0, Modo.AVANZAR, 0.75, estres
            m.luz = 1.0
            for _ in range(25):
                c.estres = estres
                total += c.paso(m, 0)["giro"]
        return total
    assert giros(0.55) > 1.5 * giros(0.05)


def test_el_agente_lee_la_profundidad():
    p = Partida(0, Nunca(), dias=1, config=CALMA)
    p.sim.correr(3 * TICKS_POR_HORA)
    r = p.controles.profundidad(5, 7)
    assert r["profundidad_mm"] == pytest.approx(p.sim.mundo.prof()[7, 5] * 1000, abs=0.05)
    assert r["sector_min_mm"] <= r["sector_media_mm"] <= r["sector_max_mm"]
    assert "mm de profundidad" in p.observar(["prueba"]).texto()
    with pytest.raises(ValueError):
        p.controles.profundidad(32, 0)


def test_retoma_un_mundo_guardado_sin_relieve():
    m = Simulacion(0, CALMA).mundo
    estado = dict(m.__dict__)
    del estado["relieve"]
    estado.pop("_prof_cache", None)
    nuevo = type(m).__new__(type(m))
    nuevo.__setstate__(estado)
    assert np.allclose(nuevo.prof(), m.profundidad)
