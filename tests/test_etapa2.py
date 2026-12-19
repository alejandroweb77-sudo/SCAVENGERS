"""Pruebas de la etapa 2: puntaje, despertadores, registro y estrategias de base."""

import json

import pytest

from scavengers import TICKS_POR_DIA, TICKS_POR_HORA, Config, ola_de_calor
from scavengers.jugadores import Jugador, Nunca, Sobreactuar, Termostato, crear
from scavengers.partida import Partida, jugar
from scavengers.puntaje import ParametrosPuntaje, tension, tension_maxima

CALMA = Config(perturbaciones=False)
IDEAL = {"energia": 0.7, "sal": 0.5, "cansancio": 0.2, "estres": 0.1}


def ola():
    return [ola_de_calor(TICKS_POR_DIA + 10 * TICKS_POR_HORA, horas=48, grados=9.0)]


# ---------------------------------------------------------------- tensión
def test_tension_cero_en_el_ideal():
    assert tension(IDEAL, IDEAL, ParametrosPuntaje()) == 0.0


def test_pasarse_del_ideal_tambien_suma_tension():
    p = ParametrosPuntaje()
    lleno = {**IDEAL, "energia": 0.95}
    assert tension(lleno, IDEAL, p) > 0


def test_la_misma_ayuda_vale_mas_con_mas_carencia():
    """Con n > m > 1, bajar 0,1 de carencia rinde más cuanto mayor es la carencia."""
    p = ParametrosPuntaje()
    d = lambda e: tension({**IDEAL, "energia": e}, IDEAL, p)
    assert d(0.2) - d(0.3) > d(0.5) - d(0.6)


def test_el_paper_pide_n_mayor_que_m_mayor_que_1():
    with pytest.raises(ValueError):
        ParametrosPuntaje(n=2, m=3)


def test_tension_maxima_supera_a_cualquier_estado_vivo_tipico():
    p = ParametrosPuntaje()
    assert tension_maxima(IDEAL, p) > tension({**IDEAL, "energia": 0.2, "estres": 0.7}, IDEAL, p)


# ---------------------------------------------------------------- despertador
class Espia(Jugador):
    """Anota cuándo y por qué lo despertaron."""
    nombre = "espia"

    def __init__(self, accion=None):
        self.visto = []
        self.accion = accion

    def despertar(self, obs, ctl):
        self.visto.append(obs)
        if self.accion:
            self.accion(obs, ctl)


def test_despertares_periodicos_y_topes():
    espia = Espia()
    # Sin el tope diario (los despertares por conducta podrían agotarlo antes del chequeo).
    p = Partida(0, espia, dias=2, config=CALMA, despertares_por_dia=24)
    p.jugar()
    ticks = [o.tick for o in espia.visto]
    assert ticks[0] == 0 and "inicio de la partida" in espia.visto[0].motivos
    for t in (12 * TICKS_POR_HORA, 24 * TICKS_POR_HORA, 36 * TICKS_POR_HORA):
        assert any(t <= x < t + TICKS_POR_HORA for x in ticks), f"falta el chequeo de {t}"
    assert all(b - a >= TICKS_POR_HORA for a, b in zip(ticks, ticks[1:])), "más de un despertar por hora"


def test_esperar_hasta_una_hora():
    def pedir(obs, ctl):
        if obs.tick == 0:
            ctl.esperar(horas=5)
    espia = Espia(pedir)
    # Sin el tope diario: con la colonia, los despertares por conducta podrían agotarlo antes.
    Partida(0, espia, dias=0.5, config=CALMA, despertares_por_dia=24).jugar()
    pedidos = [o for o in espia.visto if "la hora que pediste" in o.motivos]
    # Llega a las 5 h, o apenas después si otro despertar fue hace menos de 1 h (mínimo entre despertares).
    assert pedidos and 5 * TICKS_POR_HORA <= pedidos[0].tick <= 6 * TICKS_POR_HORA


def test_tope_diario():
    p = Partida(0, Sobreactuar(), dias=1, config=CALMA)
    r = p.jugar()
    assert r["despertares"] <= p.despertador.cfg.maximo_por_dia


def test_la_ola_de_calor_despierta_por_cambio_de_zona():
    espia = Espia()
    Partida(0, espia, dias=2, config=CALMA, extra=ola(), despertares_por_dia=24).jugar()
    assert any(m.startswith("cambió de zona: temperatura") for o in espia.visto for m in o.motivos)


# ---------------------------------------------------------------- lo que ve el agente
def test_la_observacion_no_trae_el_estado_oculto():
    espia = Espia()
    Partida(0, espia, dias=0.2, config=CALMA).jugar()
    obs = espia.visto[0]
    texto = obs.texto().lower()
    for oculto in ("energ", "cansancio", "salud"):
        assert oculto not in texto
    assert "DESPERTAR" in obs.texto() and "Ambiente:" in obs.texto()


def test_medir_cuesta_tokens_y_es_exacto():
    datos = {}

    def medir(obs, ctl):
        if obs.tick == 0:
            datos["exacto"] = ctl.medir(1, 1)
            datos["ruido"] = ctl.leer_ambiente(1, 1)
    p = Partida(0, Espia(medir), dias=0.01, config=CALMA)
    p.jugar()
    assert p.presupuesto.cargos == 300
    assert datos["exacto"]["sector"] == (1, 1)
    assert datos["ruido"]["comida"] != datos["exacto"]["comida"]


def test_sin_tokens_no_se_despierta():
    p = Partida(0, Espia(), dias=1, config=CALMA, presupuesto_tokens=0)
    assert p.jugar()["despertares"] == 0


# ---------------------------------------------------------------- reglas
@pytest.mark.parametrize("tope", [6, 3])
def test_tope_de_reglas_y_actuan_sin_despertar(tope):
    respuestas = []

    def reglas(obs, ctl):
        if obs.tick == 0:
            for _ in range(tope + 1):
                respuestas.append(ctl.crear_regla("temperatura", ">", 0, "ajustar_temperatura", {"delta": 0.1}))
    p = Partida(0, Espia(reglas), dias=0.5, config=CALMA, max_reglas=tope)
    r = p.jugar()
    assert [x["ok"] for x in respuestas] == [True] * tope + [False]
    assert r["acciones_de_reglas"] > 0
    assert all(str(a["origen"]).startswith("regla") for a in p.sim.acciones)
    # Cada regla espera 1 h entre disparos: 12 h → como mucho 12 disparos por regla.
    assert all(x.disparos <= 12 for x in p.reglas)


def test_por_defecto_6_reglas_y_3_despertares_por_dia():
    p = Partida(0, Nunca(), dias=1, config=CALMA)
    assert p.max_reglas == 6
    assert p.despertador.cfg.maximo_por_dia == 3


def test_el_agente_ve_cuantas_reglas_usa_y_cuanto_dispararon():
    def una_regla(obs, ctl):
        if obs.tick == 0:
            ctl.crear_regla("temperatura", ">", 0, "ajustar_temperatura", {"delta": 0.1})
    espia = Espia(una_regla)
    Partida(0, espia, dias=1, config=CALMA).jugar()
    assert "Reglas activas (0 de 6): ninguna" in espia.visto[0].texto()
    ultimo = espia.visto[-1].texto()
    assert "Reglas activas (1 de 6)" in ultimo and "disparó" in ultimo


def test_regla_invalida():
    p = Partida(0, Nunca(), dias=0.01, config=CALMA)
    with pytest.raises(ValueError):
        p.controles.crear_regla("felicidad", ">", 1, "luz", {"modo": "normal"})


# ---------------------------------------------------------------- registro
def test_registro_jsonl(tmp_path):
    ruta = tmp_path / "partida.jsonl"
    jugar(0, Termostato(), dias=1, config=CALMA, registro=ruta)
    lineas = [json.loads(x) for x in ruta.read_text(encoding="utf-8").splitlines()]
    tipos = [x["tipo"] for x in lineas]
    assert tipos.count("hora") == 24
    assert tipos.count("despertar") >= 2
    assert tipos[-1] == "fin"
    despertar = next(x for x in lineas if x["tipo"] == "despertar")
    assert {"mensaje", "acciones", "tokens", "costo_usd", "motivos"} <= set(despertar)


# ---------------------------------------------------------------- estrategias de base
@pytest.fixture(scope="module")
def con_ola():
    return {n: jugar(0, crear(n), dias=6, config=CALMA, extra=ola())
            for n in ("nunca", "termostato", "sobreactuar")}


def test_termostato_gana_a_los_otros_dos(con_ola):
    assert con_ola["termostato"]["puntaje"] > con_ola["nunca"]["puntaje"]
    assert con_ola["termostato"]["puntaje"] > con_ola["sobreactuar"]["puntaje"]
    assert con_ola["termostato"]["sobrevivio"]
    assert not con_ola["nunca"]["sobrevivio"]


def test_en_calma_sobreactuar_pierde_contra_no_hacer_nada():
    nunca = jugar(1, Nunca(), dias=3, config=CALMA)
    sobre = jugar(1, Sobreactuar(), dias=3, config=CALMA)
    assert nunca["puntaje"] > sobre["puntaje"]


def test_partida_determinista():
    a = jugar(2, Termostato(), dias=2)
    b = jugar(2, Termostato(), dias=2)
    assert a == b
