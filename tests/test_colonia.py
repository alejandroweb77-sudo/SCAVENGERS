"""La colonia: varias criaturas de la misma especie con un solo agente."""

import math

import numpy as np
import pytest

from scavengers import TICKS_POR_DIA, TICKS_POR_HORA, Config, Simulacion
from scavengers.criatura import Modo
from scavengers.despertador import Despertador
from scavengers.jugadores import Nunca
from scavengers.partida import Partida
from scavengers.puntaje import Contador

CALMA = Config(reproduccion=False, perturbaciones=False)


def test_la_colonia_tiene_cuatro_por_defecto_y_se_configura():
    sim = Simulacion(0, CALMA)
    assert sim.n_criaturas == 4
    assert sim.criatura is sim.criaturas[0]
    rasgos = [tuple(c.rasgos.values()) for c in sim.criaturas]
    assert len(set(rasgos)) == 4                               # cada una es distinta
    assert all(0.8 <= f <= 1.2 for r in rasgos for f in r)     # pero de la misma especie
    sola = Simulacion(0, Config(reproduccion=False, perturbaciones=False, num_criaturas=1))
    assert sola.n_criaturas == 1 and sola.criatura.rasgos == {"velocidad": 1.0, "apetito": 1.0,
                                                               "metabolismo": 1.0}
    assert Simulacion(0, Config(reproduccion=False, num_criaturas=6)).n_criaturas == 6
    for malo in (0, 7):
        with pytest.raises(ValueError):
            Config(reproduccion=False, num_criaturas=malo)


def test_cada_una_tiene_su_estado_y_su_conducta():
    sim = Simulacion(1, CALMA)
    sim.correr(3 * TICKS_POR_HORA)
    assert len(sim.conductas) == 4 and all(len(h) == 3 * TICKS_POR_HORA for h in sim.conductas)
    posiciones = {(round(c.x, 3), round(c.y, 3)) for c in sim.criaturas}
    assert len(posiciones) == 4
    energias = {round(c.energia, 6) for c in sim.criaturas}
    assert len(energias) > 1


def _dos_juntas(modo: Modo, cansancio: float) -> Simulacion:
    sim = Simulacion(3, Config(reproduccion=False, perturbaciones=False, num_criaturas=2))
    for c in sim.criaturas:
        c.x, c.y = 16.3, 16.3
        c.modo, c.cansancio, c.estres = modo, cansancio, 0.1
    return sim


def test_despiertas_y_amontonadas_se_estresan_y_se_apartan():
    sim = _dos_juntas(Modo.AVANZAR, 0.2)
    sim.mundo.modo_luz = "encendida"
    estres_antes = [c.estres for c in sim.criaturas]
    sim.correr(40)
    a, b = sim.criaturas
    assert math.hypot(a.x - b.x, a.y - b.y) > sim.cfg.radio_amontonamiento
    assert any(o["amontonada"] for o in sim.conductas[0])
    # Sola, en el mismo lugar, no suma ese estrés.
    sola = Simulacion(3, Config(reproduccion=False, perturbaciones=False, num_criaturas=1))
    sola.mundo.modo_luz = "encendida"
    c = sola.criatura
    c.x, c.y, c.modo, c.cansancio, c.estres = 16.3, 16.3, Modo.AVANZAR, 0.2, 0.1
    sola.correr(10)
    sim2 = _dos_juntas(Modo.AVANZAR, 0.2)
    sim2.mundo.modo_luz = "encendida"
    sim2.criaturas[1].genoma = dict(sim2.criaturas[0].genoma)
    sim2.correr(10)
    assert sim2.criaturas[0].estres > estres_antes[0]
    assert sim2.criaturas[0].estres > c.estres


def test_dormir_juntas_no_estresa():
    sim = _dos_juntas(Modo.DORMIR, 0.8)
    sim.mundo.modo_luz = "apagada"
    sim.correr(30)
    for c in sim.criaturas:
        assert c.modo == Modo.DORMIR
        assert c.estres < 0.1                       # dormidas, el estrés baja
    assert not any(o["amontonada"] for h in sim.conductas for o in h)


def test_cuatro_dejan_mas_rastro_que_una_y_el_nitrogeno_cierra():
    una = Simulacion(2, Config(reproduccion=False, perturbaciones=False, num_criaturas=1))
    cuatro = Simulacion(2, CALMA)
    total = cuatro.nitrogeno_total_mg()
    una.correr_dias(3)
    cuatro.correr_dias(3)
    rastro = lambda s: float((s.mundo.rastro + s.mundo.sedimento).sum())
    assert rastro(cuatro) > 2 * rastro(una)
    assert cuatro.nitrogeno_total_mg() == pytest.approx(total, rel=1e-9)


def test_el_puntaje_promedia_la_colonia_y_castiga_cada_muerte():
    sim = Simulacion(0, CALMA)
    cont = Contador(sim)
    d_viva = cont.registrar(sim)
    sim.criaturas[2].viva = False
    sim.muertes.append({"tick": sim.tick, "criatura": 2, "generacion": 3, "causa": "prueba"})
    d_una_muerta = cont.registrar(sim)
    assert d_una_muerta > d_viva
    assert d_una_muerta == pytest.approx(d_viva + (cont.d_max - d_viva) / 4, rel=0.05)
    r = cont.resultado([])
    assert r["muertes"] == 1 and r["vivas"] == 3 and r["criaturas"] == 4
    assert not r["sobrevivio"]
    penal = r["tension_media"] + cont.p.castigo_muerte / 4
    assert -r["puntaje"] == pytest.approx(penal + cont.p.lambda_eco * r["termino_eco"])


def test_el_agente_ve_a_cada_criatura_y_puede_tocar_a_una():
    p = Partida(0, Nunca(), dias=1, config=CALMA)
    p.sim.correr(3 * TICKS_POR_HORA)
    obs = p.observar(["prueba"])
    texto = obs.texto()
    assert "Colonia: 4 de 4 vivas" in texto
    for i in range(1, 5):
        assert f"Criatura {i} (últimas 2 h)" in texto
    assert "energia" not in texto and "estres" not in texto
    ctl = p.controles
    antes = p.sim.criaturas[2].estres
    r = ctl.tocar_suave(criatura=3)
    assert r["criatura"] == 2 and p.sim.criaturas[2].estres > antes
    assert len(ctl.observar(2)["colonia"]) == 4
    assert ctl.observar(2, criatura=4)["criatura"] == 4
    with pytest.raises(ValueError):
        ctl.tocar_suave(criatura=5)


def test_con_una_sola_el_mensaje_no_cambia():
    p = Partida(0, Nunca(), dias=1, config=Config(reproduccion=False, perturbaciones=False, num_criaturas=1))
    p.sim.correr(3 * TICKS_POR_HORA)
    texto = p.observar(["prueba"]).texto()
    assert "Criatura (últimas 2 h)" in texto and "Colonia" not in texto


def test_los_despertares_dicen_que_criatura_fue():
    sim = Simulacion(0, CALMA)
    d = Despertador()
    sim.correr(TICKS_POR_HORA)
    sim.tocar_suave(1)
    sim.criaturas[1].modo = Modo.DORMIR_ESTRES
    sim.tocar_suave(1)
    assert "criatura 2: no respondió al toque" in d.revisar(sim, [])


def test_las_reglas_con_criatura_rotan_entre_las_vivas():
    p = Partida(0, Nunca(), dias=1, config=CALMA)
    p.sim.criaturas[1].viva = False
    ctl = p.controles
    celdas = []
    for _ in range(3):
        ctl._ejecutar("poner_comida", {"donde": "criatura", "cantidad": 0.1})
        celdas.append((p.sim.acciones[-1]["x"], p.sim.acciones[-1]["y"]))
    esperadas = [(int(p.sim.criaturas[i].x), int(p.sim.criaturas[i].y)) for i in (0, 2, 3)]
    assert celdas == esperadas


def test_las_herramientas_del_agente_llegan_a_cada_criatura():
    from scavengers.agente import HERRAMIENTAS, _llamar_herramienta
    p = Partida(0, Nunca(), dias=1, config=CALMA)
    p.sim.correr(TICKS_POR_HORA)
    ctl = p.controles
    assert _llamar_herramienta("tocar_suave", {"criatura": 2}, ctl)["criatura"] == 1
    assert _llamar_herramienta("observar", {"ventana_horas": 1, "criatura": 3}, ctl)["criatura"] == 3
    assert len(_llamar_herramienta("observar", {"ventana_horas": 1}, ctl)["colonia"]) == 4
    esquemas = {h["name"]: h["input_schema"]["properties"] for h in HERRAMIENTAS}
    assert "criatura" in esquemas["tocar_suave"] and "criatura" in esquemas["observar"]


def test_retoma_una_partida_guardada_antes_de_la_colonia():
    vieja = Simulacion(0, Config(reproduccion=False, perturbaciones=False, num_criaturas=1))
    vieja.correr(30)
    estado = dict(vieja.__dict__)
    c = estado.pop("criaturas")[0]
    estado["criatura"] = c                                    # así guardaba antes
    estado["conducta"] = c.__dict__.pop("conducta")
    estado["ultimo_toque"] = c.__dict__.pop("ultimo_toque")
    estado["_tick_reaparicion"] = estado.pop("_ticks_reaparicion")[0]
    for k in ("_proximo_id", "efipios", "nacimientos", "_tick_refundar"):
        estado.pop(k)
    for k in ("genoma", "indice", "id", "sexo", "padres", "nacimiento", "desarrollo", "ciclo", "vejez",
              "vida_dias", "bolsa", "bolsa_mg", "cuerpo"):
        c.__dict__.pop(k)
    sim = Simulacion.__new__(Simulacion)
    sim.__setstate__(estado)
    sim.criatura.__setstate__(dict(sim.criatura.__dict__))
    sim.correr(30)
    assert sim.n_criaturas == 1 and sim.criatura.viva and len(sim.conducta) == 60
