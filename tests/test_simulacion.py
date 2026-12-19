"""Pruebas de la etapa 1.

Los dos criterios del plan del MVP:
- sin intervenir y sin perturbaciones, la criatura vive varios días;
- con una ola de calor, muere si nadie actúa.
"""

import numpy as np
import pytest

from scavengers import TICKS_POR_DIA, TICKS_POR_HORA, Config, Nivel, Simulacion, ola_de_calor
from scavengers.config import Zona
from scavengers.mundo import media_3x3
from scavengers.zonas import SeguidorZona, clasificar

SEMILLAS = [0, 1, 2]


def ola_dia_1():
    return [ola_de_calor(TICKS_POR_DIA + 10 * TICKS_POR_HORA, horas=48, grados=9.0)]


def termostato(sim: Simulacion) -> None:
    """Estrategia fija mínima: una vez por hora, enfría si hace calor."""
    if sim.tick % TICKS_POR_HORA:
        return
    t = sim.mundo.temperatura
    if t > 22.5:
        sim.ajustar_temperatura(-2)
    elif t < 19.0 and sim.mundo.temp_ajuste < 0:
        sim.ajustar_temperatura(+1)


# ---------------------------------------------------------------- criterios del plan
@pytest.mark.parametrize("semilla", SEMILLAS)
def test_vive_varios_dias_sin_intervenir(semilla):
    sim = Simulacion(semilla, Config(perturbaciones=False))
    sim.correr_dias(7)
    assert sim.criatura.viva, sim.muertes
    assert sim.criatura.salud > 0.9
    assert all(n == Nivel.SEGURO for n in sim.niveles.values()), sim.zonas()


@pytest.mark.parametrize("semilla", SEMILLAS)
def test_ola_de_calor_la_mata_si_nadie_actua(semilla):
    # Sin reproducción: la colonia fija de antes (con reproducción, ver test_reproduccion).
    sim = Simulacion(semilla, Config(perturbaciones=False, reproduccion=False), extra=ola_dia_1())
    sim.correr_dias(5)
    assert not sim.hay_vida()
    assert len(sim.muertes) == sim.n_criaturas      # muere toda la colonia
    assert sim.acciones == []


@pytest.mark.parametrize("semilla", SEMILLAS)
def test_ola_de_calor_con_termostato_sobrevive(semilla):
    sim = Simulacion(semilla, Config(perturbaciones=False), extra=ola_dia_1())
    sim.correr_dias(5, termostato)
    assert sim.criatura.viva, sim.muertes
    assert sim.acciones, "el termostato tendría que haber actuado"


# ---------------------------------------------------------------- determinismo
def huella(sim: Simulacion):
    c = sim.criatura
    return (sim.tick, round(c.x, 9), round(c.y, 9), round(c.energia, 9), round(c.estres, 9),
            c.modo, float(sim.mundo.comida.sum()), float(sim.mundo.sal.sum()))


def test_misma_semilla_mismo_resultado():
    a, b = Simulacion(7), Simulacion(7)
    a.correr_dias(2)
    b.correr_dias(2)
    assert huella(a) == huella(b)
    assert np.array_equal(a.mundo.comida, b.mundo.comida)


def test_otra_semilla_otro_mundo():
    assert not np.array_equal(Simulacion(1).mundo.comida, Simulacion(2).mundo.comida)


def test_perturbaciones_iguales_para_todos():
    """Intervenir no cambia el calendario de perturbaciones de la semilla."""
    a, b = Simulacion(3), Simulacion(3)
    b.correr_dias(1, termostato)
    assert [vars(p) for p in a.perturbaciones] == [vars(p) for p in b.perturbaciones]
    assert len(a.perturbaciones) > 0


def test_guardar_y_retomar_da_lo_mismo(tmp_path):
    seguida = Simulacion(5)
    seguida.correr(900)
    ruta = tmp_path / "partida.pkl"
    seguida.guardar(ruta)
    seguida.correr(600)
    retomada = Simulacion.cargar(ruta)
    retomada.correr(600)
    assert huella(seguida) == huella(retomada)


# ---------------------------------------------------------------- zonas
def test_clasificar():
    z = Zona((18.0, 22.0), (15.0, 25.0))
    assert clasificar(20, z) == Nivel.SEGURO
    assert clasificar(23, z) == Nivel.RIESGO
    assert clasificar(26, z) == Nivel.COLAPSO


def test_histeresis_no_salta_de_zona():
    s = SeguidorZona(Zona((0.3, 0.6), (0.15, 0.8)), margen=0.02)
    s.actualizar(0.5)
    nivel, cambio = s.actualizar(0.61)        # empeorar es inmediato
    assert nivel == Nivel.RIESGO and cambio
    nivel, cambio = s.actualizar(0.595)       # apenas adentro: sigue en riesgo
    assert nivel == Nivel.RIESGO and not cambio
    nivel, cambio = s.actualizar(0.57)        # adentro por más que el margen
    assert nivel == Nivel.SEGURO and cambio


def test_luz_siempre_encendida_rompe_el_ciclo():
    sim = Simulacion(0, Config(perturbaciones=False))
    sim.luz("encendida")
    sim.correr_dias(1.1)
    assert sim.niveles["luz"] == Nivel.RIESGO
    sim.correr_dias(1.1)
    assert sim.niveles["luz"] == Nivel.COLAPSO


# ---------------------------------------------------------------- intervenciones
def test_limites_de_las_intervenciones():
    sim = Simulacion(0, Config(perturbaciones=False))
    assert sim.poner_comida(3, 3, 5.0)["tamano"] == pytest.approx(0.3)
    assert sim.ajustar_sal(0, 0, -5.0)["tamano"] == pytest.approx(0.1)   # tope ±2 g/kg
    sim.ajustar_temperatura(-10)
    assert sim.mundo.temp_ajuste == pytest.approx(-2.0)
    with pytest.raises(ValueError):
        sim.poner_comida(99, 0, 0.1)
    with pytest.raises(ValueError):
        sim.luz("disco")


def test_la_comida_sembrada_madura_despues():
    sim = Simulacion(0, Config(perturbaciones=False))
    antes = sim.mundo.comida[10, 12]
    r = sim.poner_comida(12, 10, 0.3)
    sim.correr(r["listo_en_ticks"] - 5)
    assert sim.mundo.pendientes, "todavía no tendría que haber llegado"
    sim.correr(10)
    assert not sim.mundo.pendientes
    assert sim.mundo.comida[10, 12] > antes
    assert any(e["tipo"] == "efecto_listo" for e in sim.eventos)


def test_tocar_suave_informa_y_estresa():
    sim = Simulacion(0, Config(perturbaciones=False))
    estres = sim.criatura.estres
    r = sim.tocar_suave()
    assert r["respuesta"] in ("responde", "responde débil", "casi no responde")
    assert sim.criatura.estres == pytest.approx(estres + 0.05)


# ---------------------------------------------------------------- lo observable
def test_el_resumen_de_conducta_no_filtra_el_estado_oculto():
    sim = Simulacion(0, Config(perturbaciones=False))
    sim.correr(3 * TICKS_POR_HORA)
    resumen = sim.resumen_conducta()
    assert set(resumen) == {
        "ventana_horas", "porcentaje_por_modo", "giros_por_hora", "giros_contra_su_promedio",
        "distancia_celdas", "sobre_comida", "amontonada_pct", "ultimo_toque",
    }
    assert sum(resumen["porcentaje_por_modo"].values()) == pytest.approx(100, abs=0.5)


def test_mundo_perpetuo_hace_reaparecer_a_la_criatura():
    sim = Simulacion(0, Config(perturbaciones=False, reproduccion=False), extra=ola_dia_1(), reaparecer=True)
    sim.correr_dias(5)
    n = sim.n_criaturas
    assert len(sim.muertes) == n
    assert sim.generaciones == 2 * n
    assert all(c.viva for c in sim.criaturas)
    assert sorted(m["criatura"] for m in sim.muertes) == list(range(n))


def test_media_3x3_conserva_un_campo_uniforme():
    campo = np.full((8, 8), 0.4)
    assert np.allclose(media_3x3(campo), 0.4)
