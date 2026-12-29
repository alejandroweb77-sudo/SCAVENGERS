"""Pruebas de la física y la química del ecosistema.

Que las leyes den los valores publicados, que se conserve lo que se tiene que
conservar y que los ciclos vayan en el orden real.
"""

import numpy as np
import pytest

from scavengers import TICKS_POR_DIA, TICKS_POR_HORA, Config, Perturbacion, Simulacion
from scavengers import quimica as q
from scavengers.jugadores import Nunca
from scavengers.partida import COSTO_MEDIR, DECIMALES, INCERTIDUMBRE_KIT, INCERTIDUMBRE_LAB, Partida

CALMA = Config(perturbaciones=False)


# ---------------------------------------------------------------- leyes sueltas
def test_henry_oxigeno_de_saturacion_publicado():
    # Weiss 1970 / tablas de APHA: 9,09 mg/L a 20 °C, 7,56 a 30 °C, en agua dulce.
    assert q.oxigeno_saturacion(20.0, 0.0) == pytest.approx(9.09, abs=0.03)
    assert q.oxigeno_saturacion(30.0, 0.0) == pytest.approx(7.56, abs=0.03)
    # La sal también baja la solubilidad.
    assert q.oxigeno_saturacion(20.0, 10.0) < q.oxigeno_saturacion(20.0, 0.0)


def test_constantes_del_carbonato_conocidas():
    k1, k2, kw, kb = q.constantes_carbonato(25.0, 0.0)
    assert -np.log10(k1) == pytest.approx(6.35, abs=0.01)     # agua dulce, 25 °C
    assert -np.log10(k2) == pytest.approx(10.33, abs=0.01)
    assert -np.log10(kw) == pytest.approx(14.0, abs=0.02)
    k1, k2, _, kb = q.constantes_carbonato(25.0, 35.0)
    assert -np.log10(k1) == pytest.approx(5.85, abs=0.02)     # agua de mar (Lueker 2000)
    assert -np.log10(k2) == pytest.approx(8.97, abs=0.02)
    assert -np.log10(kb) == pytest.approx(8.60, abs=0.01)


def test_ph_de_equilibrio_con_el_aire_y_fotosintesis():
    dic = q.dic_en_equilibrio(2.0, 20.0, 10.0, 420.0)
    ph = q.ph_desde_dic_ta(dic, 2.0, 20.0, 10.0, 8.0, iteraciones=30)
    assert 8.0 < ph < 8.4
    # El balance de cargas se cumple: recalcular el CO2 da el del aire.
    co2 = q.co2_disuelto(dic, ph, 20.0, 10.0)
    assert co2 == pytest.approx(q.k0_co2(20.0, 10.0) * 420e-3, rel=1e-3)
    # Sacar carbono (fotosíntesis) sube el pH; agregarlo (respiración) lo baja.
    assert q.ph_desde_dic_ta(dic - 0.2, 2.0, 20.0, 10.0, ph, 30) > ph
    assert q.ph_desde_dic_ta(dic + 0.2, 2.0, 20.0, 10.0, ph, 30) < ph


def test_amoniaco_libre_sube_con_ph_y_temperatura():
    # Emerson y otros 1975: a 20 °C, pH 7 → 0,4 %; pH 8 → 3,8 %; a 25 °C, pH 9 → 36 %.
    assert q.fraccion_nh3(7.0, 20.0, 0.0) == pytest.approx(0.0040, abs=0.0005)
    assert q.fraccion_nh3(8.0, 20.0, 0.0) == pytest.approx(0.038, abs=0.002)
    assert q.fraccion_nh3(9.0, 25.0, 0.0) == pytest.approx(0.36, abs=0.02)
    assert q.fraccion_nh3(8.0, 30.0, 10.0) > q.fraccion_nh3(8.0, 20.0, 10.0)


def test_arrhenius_da_q10_de_la_teoria_metabolica():
    q10 = q.arrhenius(25.0) / q.arrhenius(15.0)
    assert 2.2 < q10 < 2.7
    assert q.arrhenius(20.0) == pytest.approx(1.0)


def test_evaporacion_de_dalton_razonable():
    mm_dia = q.evaporacion_m_s(20.0, 20.0, 0.6, 2.67) * 1000 * 86400
    assert 2.0 < mm_dia < 3.0
    assert q.evaporacion_m_s(30.0, 30.0, 0.6, 2.67) > q.evaporacion_m_s(20.0, 20.0, 0.6, 2.67)


# ---------------------------------------------------------------- difusión
def test_difusion_conserva_y_sigue_la_ley_de_fick():
    n, dx, d = 64, 0.01, 1e-6
    dif = q.Difusor(n, dx)
    campo = np.zeros((n, n))
    campo[n // 2, n // 2] = 1.0
    t = 3600.0
    fin = dif(campo, d, t)
    assert fin.sum() == pytest.approx(1.0, abs=1e-12)            # conserva
    assert fin.min() > -1e-12
    # Varianza de una fuente puntual: σ² = 2·D·t por eje (más el tamaño de la celda).
    xs = (np.arange(n) - n // 2) * dx
    var_x = float((fin.sum(axis=0) * xs**2).sum())
    assert var_x == pytest.approx(2 * d * t + dx**2 / 12, rel=0.05)
    # Mucho tiempo: todo parejo.
    assert np.allclose(dif(campo, d, 1e7), 1.0 / n**2)


def test_el_calor_se_difunde_entre_celdas():
    sim = Simulacion(0, CALMA)
    m = sim.mundo
    m.temp[:, :16] += 5.0                                         # mitad caliente
    salto = m.temp[:, 15].mean() - m.temp[:, 16].mean()
    total = (m.temp * m.prof()).sum()
    m._difundir(1800.0)
    assert (m.temp * m.prof()).sum() == pytest.approx(total)     # la difusión conserva el calor
    assert m.temp[:, 15].mean() - m.temp[:, 16].mean() < 0.5 * salto


# ---------------------------------------------------------------- el mundo
def test_el_nitrogeno_se_conserva_en_un_mundo_cerrado():
    sim = Simulacion(3, CALMA)
    inicio = sim.nitrogeno_total_mg()
    sim.correr_dias(3)
    assert sim.criatura.viva
    assert sim.nitrogeno_total_mg() == pytest.approx(inicio, rel=1e-9)


def test_el_nitrogeno_se_conserva_con_perturbaciones_y_rastro():
    """Ola de calor, muerte, plaga, contaminación y fallas del rellenador (semilla 1)."""
    sim = Simulacion(1)
    inicio = sim.nitrogeno_total_mg()
    sim.correr_dias(30)
    b = sim.mundo.balance
    assert sim.mundo.planta.max() > sim.cfg.planta_semillas
    assert sim.nitrogeno_total_mg() == pytest.approx(inicio + b["n_entra_mg"] - b["n_sale_mg"], rel=1e-9)


def test_las_intervenciones_llevan_la_cuenta_del_nitrogeno():
    sim = Simulacion(4, CALMA)
    inicio = sim.nitrogeno_total_mg()
    sim.poner_comida(10, 10, 0.3)
    sim.correr(3 * TICKS_POR_HORA)
    sim.limpiar(1, 1)
    sim.cambiar_agua(0.2)
    sim.correr(TICKS_POR_HORA)
    b = sim.mundo.balance
    assert b["n_entra_mg"] > 0 and b["n_sale_mg"] > 0
    assert sim.nitrogeno_total_mg() == pytest.approx(inicio + b["n_entra_mg"] - b["n_sale_mg"], rel=1e-9)


def test_el_calor_baja_el_oxigeno():
    fria, caliente = Simulacion(0, CALMA), Simulacion(0, CALMA)
    caliente.ajustar_temperatura(2)
    caliente.ajustar_temperatura(2)
    caliente.ajustar_temperatura(2)
    fria.correr(12 * TICKS_POR_HORA)
    caliente.correr(12 * TICKS_POR_HORA)
    assert caliente.mundo.temperatura > fria.mundo.temperatura + 4
    assert caliente.mundo.oxigeno.mean() < fria.mundo.oxigeno.mean() - 0.3


def test_el_oxigeno_sube_de_dia_y_baja_de_noche():
    sim = Simulacion(1, CALMA)
    sim.correr_dias(1)                      # medianoche
    noche = sim.mundo.oxigeno.mean()
    sim.correr(15 * TICKS_POR_HORA)         # 15:00
    tarde = sim.mundo.oxigeno.mean()
    assert tarde > noche                    # fotosíntesis
    assert sim.mundo.ph.mean() > 7.9


def test_ciclo_del_amonio_en_orden():
    """Amonio → nitrito → nitrato, gastando oxígeno, sin algas que lo tomen."""
    sim = Simulacion(2, CALMA)
    m = sim.mundo
    m.comida[:] = 0.0
    m.desechos[:] = 0.0
    m.amonio[:] = 3.0
    m.nitrito[:] = 0.0
    m.nitrato[:] = 0.0
    m.modo_luz = "apagada"
    for c in sim.criaturas:
        c.viva = False
    total = m.nitrogeno_total_mg()
    pasos = []
    for _ in range(6):
        sim.correr(12 * TICKS_POR_HORA)
        pasos.append((m.amonio.mean(), m.nitrito.mean(), m.nitrato.mean()))
    amonio, nitrito, nitrato = zip(*pasos)
    assert amonio[0] < 3.0 and all(a > b for a, b in zip(amonio, amonio[1:]))
    assert nitrito[0] > 0.3                                       # el nitrito aparece primero
    assert max(nitrito) > nitrito[-1]                             # y después baja
    assert nitrato[-1] > 2.0                                      # termina como nitrato
    assert m.nitrogeno_total_mg() == pytest.approx(total, rel=1e-9)
    assert m.alcalinidad.mean() < sim.cfg.alcalinidad_inicial     # la nitrificación acidifica


def test_la_evaporacion_concentra_y_el_rellenador_repone():
    falla = Perturbacion("evaporacion", 0, TICKS_POR_DIA, 0.06)     # el rellenador sin agua 24 h
    sim = Simulacion(0, CALMA, extra=[falla])
    m = sim.mundo
    sal_total = (m.sal * m.prof()).sum()
    sal_media = m.sal.mean()
    sim.correr(TICKS_POR_DIA)
    assert m.profundidad < sim.cfg.profundidad_m * 0.92
    assert m.sal.mean() > sal_media * 1.08
    assert (m.sal * m.prof()).sum() == pytest.approx(sal_total, rel=1e-9)   # la sal no se evapora
    sim.correr(3 * TICKS_POR_HORA)       # vuelve el rellenador
    assert m.profundidad == pytest.approx(sim.cfg.profundidad_m)
    assert (m.sal * m.prof()).sum() == pytest.approx(sal_total, rel=1e-9)   # misma agua, misma sal


def test_sobrealimentar_pudre_comida_y_sube_el_amonio():
    sola, cebada = Simulacion(5, CALMA), Simulacion(5, CALMA)
    for i in range(24):
        cebada.poner_comida(8 + (i % 4) * 4, 16, 0.3)
        cebada.correr(TICKS_POR_HORA)
        sola.correr(TICKS_POR_HORA)
    sola.correr_dias(1)
    cebada.correr_dias(1)
    assert cebada.mundo.desechos.sum() > sola.mundo.desechos.sum() * 1.5
    assert cebada.mundo.amonio.sum() > sola.mundo.amonio.sum()


# ---------------------------------------------------------------- medir: costo, incertidumbre, perturbación
def test_medir_es_fino_cuesta_y_perturba():
    p = Partida(0, Nunca(), dias=1, config=CALMA)
    p.sim.correr(6 * TICKS_POR_HORA)
    m = p.sim.mundo
    ys, xs = m.rebanada_sector(1, 1)
    sal_total = (m.sal * m.prof()).sum()
    assert m.comida[ys, xs].std() > 0
    antes = m.valores_sector(1, 1)
    usados = p.presupuesto.usados
    r = p.controles.medir(1, 1)
    assert p.presupuesto.usados - usados == COSTO_MEDIR
    for k, v in antes.items():
        rel, ab = INCERTIDUMBRE_LAB[k]
        redondeo = 0.5 * 10 ** -(DECIMALES[k] + 1)
        assert abs(r[k] - v) <= rel * abs(v) + ab + redondeo
        assert r["incertidumbre"][k] < INCERTIDUMBRE_KIT[k][0] * abs(v) + INCERTIDUMBRE_KIT[k][1]
    # Revolver el sector lo deja parejo, sin crear ni perder nada.
    assert m.sal[ys, xs].std() == pytest.approx(0.0, abs=1e-12)
    assert (m.sal * m.prof()).sum() == pytest.approx(sal_total)     # la cantidad de sal no cambia


def test_leer_con_el_kit_no_toca_nada():
    p = Partida(0, Nunca(), dias=1, config=CALMA)
    m = p.sim.mundo
    copia = m.sal.copy()
    r = p.controles.leer_ambiente(2, 2)
    assert np.array_equal(m.sal, copia)
    v = m.valores_sector(2, 2)
    assert abs(r["temperatura"] - v["temperatura"]) <= 0.5 + 0.05


# ---------------------------------------------------------------- el rastro de la criatura
def test_el_rastro_se_pudre_en_un_halo_y_hace_crecer_plantas():
    sim = Simulacion(0, Config(perturbaciones=False, relieve_mm=0.0))   # fondo plano: el halo queda en su lugar
    m = sim.mundo
    for c in sim.criaturas:
        c.viva = False                  # solo el pellet, sin la criatura
    total = m.nitrogeno_total_mg()
    m.criatura_deposita(8, 8, 0.01)            # una pila de pellets en (8, 8)
    semillas = sim.cfg.planta_semillas
    sim.correr_dias(1)
    assert 0 < m.rastro[8, 8] < 0.01 / m.litros_celda_ref()       # se está pudriendo
    assert m.sedimento[8, 8] > m.sedimento[8, 10] > m.sedimento[8, 14]   # un halo alrededor
    sim.correr_dias(10)
    assert m.planta[8, 8] > 1.4 * semillas                       # crecieron plantas ahí
    assert m.planta[24, 24] < 1.3 * semillas                     # y no lejos
    assert m.nitrogeno_total_mg() == pytest.approx(total + 0.01, rel=1e-9)


def test_la_criatura_deja_pellets_al_despertar():
    sim = Simulacion(2, CALMA)
    sim.correr_dias(2)
    assert (sim.mundo.rastro > 0).sum() >= 3
