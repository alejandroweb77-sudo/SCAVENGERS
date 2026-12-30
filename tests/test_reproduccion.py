"""Pruebas de la reproducción (Daphnia magna): herencia, efipios, vejez, población y puntaje."""

import math

import numpy as np
import pytest

from scavengers import Config
from scavengers.criatura import GENES, mezclar, mutar
from scavengers.jugadores import Nunca
from scavengers.partida import Partida
from scavengers.puntaje import Contador
from scavengers.simulacion import TICKS_POR_DIA, Simulacion

CALMA = Config(perturbaciones=False)


@pytest.fixture(scope="module")
def doce_dias():
    sim = Simulacion(0, CALMA)
    inicio = sim.nitrogeno_total_mg()
    tope = 0

    def mirar(s):
        nonlocal tope
        p = s.poblacion()
        tope = max(tope, p["vivas"] + p["en_bolsas"])

    sim.correr_dias(12, mirar)
    return sim, inicio, tope


def test_los_genes_mutan_dentro_de_sus_limites_y_el_tono_es_circular():
    rng = np.random.default_rng(0)
    g = {k: v[0] for k, v in GENES.items()} | {"tono": 355.0}
    assert mutar(g, rng, 0.0) == g                         # sin mutación: un clon exacto
    for _ in range(200):
        g = mutar(g, rng, 5.0)
        assert all(lo <= g[k] <= hi for k, (_m, _sd, _mu, lo, hi) in GENES.items())
        assert 0 <= g["tono"] < 360
    madre = {k: v[3] for k, v in GENES.items()} | {"tono": 350.0}
    padre = {k: v[4] for k, v in GENES.items()} | {"tono": 10.0}
    hija = mezclar(madre, padre, rng, 0.0)
    for k, (_m, _sd, _mu, lo, hi) in GENES.items():
        assert lo + 0.3 * (hi - lo) - 1e-9 <= hija[k] <= lo + 0.7 * (hi - lo) + 1e-9
    assert min(hija["tono"], 360 - hija["tono"]) < 1e-6    # entre 350° y 10°, el promedio es 0°


def test_la_colonia_se_clona_hereda_y_respeta_el_tope(doce_dias):
    sim, _, tope = doce_dias
    assert len(sim.nacimientos) >= 4
    assert sim.generaciones >= 2
    assert tope <= sim.cfg.poblacion_maxima
    ids = [n["id"] for n in sim.nacimientos]
    assert ids == sorted(ids) and len(set(ids)) == len(ids) and min(ids) > sim.cfg.num_criaturas
    # Un clon se parece a su madre: mismo tono salvo una deriva chica.
    clones = [n for n in sim.nacimientos if not n["sexual"] and n["sexo"] == "hembra"]
    assert clones
    tonos = {n["id"]: n["genoma"]["tono"] for n in sim.nacimientos}
    for n in clones:
        madre = n["padres"][0]
        if madre in tonos:
            d = abs(tonos[madre] - n["genoma"]["tono"]) % 360
            assert min(d, 360 - d) < 30


def test_el_nitrogeno_se_conserva_con_nacimientos(doce_dias):
    sim, inicio, _ = doce_dias
    b = sim.mundo.balance
    assert sim.nitrogeno_total_mg() == pytest.approx(inicio + b["n_entra_mg"] - b["n_sale_mg"], rel=1e-9)


def test_con_calor_se_desarrollan_antes():
    def avance(temp):
        sim = Simulacion(1, Config(perturbaciones=False, num_criaturas=1))
        c = sim.criatura
        antes = c.desarrollo
        for _ in range(6 * 60):
            sim.mundo.temp[:] = temp
            sim.paso()
        return c.desarrollo - antes

    frio, templado, calido = avance(15.0), avance(20.0), avance(25.0)
    assert frio < templado < calido
    assert templado == pytest.approx(0.25, rel=0.15)        # 6 h a 20 °C: un cuarto de día de desarrollo


def test_con_estres_y_un_macho_cerca_pone_un_efipio_que_despues_eclosiona():
    cfg = Config(perturbaciones=False, num_criaturas=2, eclosion_por_dia=1e9)
    sim = Simulacion(2, cfg)
    madre, macho = sim.criaturas
    madre.sexo, macho.sexo = "hembra", "macho"
    madre.energia, madre.salud = 1.0, 1.0
    macho.x, macho.y = madre.x + 1, madre.y
    sim._estres_cria = lambda m: 1.0
    inicio = sim.nitrogeno_total_mg()
    sim._poner(madre)
    assert len(sim.efipios) == 1
    ef = sim.efipios[0]
    assert ef["padres"] == (madre.id, macho.id) and len(ef["genomas"]) == 2
    assert sim.nitrogeno_total_mg() == pytest.approx(inicio, rel=1e-9)
    assert any(e["tipo"] == "efipio" for e in sim.eventos)
    # En diapausa no eclosiona; pasada la espera, con luz y agua templada, sí: dos hijas sexuales.
    sim._eclosionar()
    assert sim.efipios
    sim.tick += int(cfg.diapausa_min_dias * TICKS_POR_DIA) + 1
    sim.mundo.luz = 1.0
    sim.mundo.temp[:] = 20.0
    sim.mundo.oxigeno[:] = 8.0
    sim._eclosionar()
    assert not sim.efipios
    hijas = [n for n in sim.nacimientos if n["sexual"]]
    assert len(hijas) == 2 and all(h["padres"] == [madre.id, macho.id] for h in hijas)
    assert sim.nitrogeno_total_mg() == pytest.approx(inicio, rel=1e-9)


def test_mueren_de_viejas_y_eso_no_se_castiga():
    sim = Simulacion(0, Config(perturbaciones=False, num_criaturas=2))
    cont = Contador(sim)
    vieja = sim.criaturas[0]
    vieja.vejez = vieja.vida_dias + 3
    for _ in range(3 * TICKS_POR_DIA):
        sim.paso()
        cont.registrar(sim)
        if not any(m["id"] == vieja.id for m in sim.muertes):
            continue
        break
    muerte = next(m for m in sim.muertes if m["id"] == vieja.id)
    assert muerte["vejez"]
    assert cont.resultado([])["muertes_antes_de_tiempo"] == 0


def test_si_se_extinguen_la_tension_es_la_maxima():
    sim = Simulacion(0, CALMA)
    cont = Contador(sim)
    for c in sim.criaturas:
        c.viva = False
        sim.muertes.append({"tick": 0, "id": c.id, "criatura": 0, "generacion": 1, "causa": "prueba",
                            "juvenil": False, "vejez": False})
    assert cont.registrar(sim) == pytest.approx(cont.d_max)
    r = cont.resultado([])
    assert math.isfinite(r["puntaje"]) and r["vivas"] == 0 and r["muertes_antes_de_tiempo"] == 4


def test_el_agente_ve_la_poblacion_y_los_numeros_nuevos():
    p = Partida(0, Nunca(), dias=10, config=CALMA)
    p.sim.correr_dias(9)
    obs = p.observar(["prueba"])
    texto = obs.texto()
    assert "Población:" in texto and "nacieron" in texto
    nuevo = max(c.id for c in p.sim.criaturas if c.viva)
    assert nuevo > 4
    assert p.controles.observar(2, criatura=nuevo)["criatura"] == nuevo
    assert p.controles.tocar_suave(criatura=nuevo)["criatura"] == p.sim.indice_de(nuevo)
