"""Pruebas de la etapa 3, sin red ni clave: el agente LLM con un cliente simulado."""

from types import SimpleNamespace

import pytest

from scavengers import Config
from scavengers.agente import (HERRAMIENTAS, MODELO_POR_DEFECTO, AgenteLLM, ClienteSimulado, _respuesta,
                               _uso, costo_usd)
from scavengers.jugadores import Termostato, crear
from scavengers.partida import Partida, jugar

CALMA = Config(perturbaciones=False)


def partida(agente, dias=0.5, **kw):
    return Partida(0, agente, dias=dias, config=CALMA, **kw)


def test_el_simulado_juega_como_el_termostato():
    r_sim = jugar(0, crear("simulado"), dias=3)
    r_ter = jugar(0, Termostato(), dias=3)
    assert r_sim["puntaje"] == pytest.approx(r_ter["puntaje"])
    assert r_sim["tokens"] > 0 and r_sim["dolares"] > 0
    assert r_ter["tokens"] == 0


def test_pedido_a_la_api():
    cliente = ClienteSimulado()
    partida(AgenteLLM(cliente=cliente)).jugar()
    pedido = cliente.pedidos[0]
    assert pedido["model"] == MODELO_POR_DEFECTO == "claude-haiku-5-5"
    assert pedido["output_config"] == {"effort": "low"}
    assert pedido["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "temperature" not in pedido
    assert {t["name"] for t in pedido["tools"]} == {t["name"] for t in HERRAMIENTAS}
    assert pedido["messages"][0]["role"] == "user"


def test_bucle_de_herramientas_dentro_de_un_despertar():
    cliente = ClienteSimulado(guion=[
        {"content": [_uso("observar", {"ventana_horas": 6}), _uso("poner_comida", {"x": 3, "y": 4, "cantidad": 0.2})]},
        {"content": [_uso("esperar", {"horas": 3})]},
    ])
    p = partida(AgenteLLM(cliente=cliente))
    p.jugar()
    assert len(p.sim.acciones) == 1 and p.sim.acciones[0]["accion"] == "poner_comida"
    resultados = cliente.pedidos[1]["messages"][-1]["content"]
    assert [r["type"] for r in resultados] == ["tool_result", "tool_result"]
    assert not any(r.get("is_error") for r in resultados)


def test_entrada_invalida_vuelve_como_error():
    cliente = ClienteSimulado(guion=[
        {"content": [_uso("poner_comida", {"x": 99, "y": 0, "cantidad": 0.1}), _uso("volar", {})]},
        {"content": [_uso("esperar", {})]},
    ])
    p = partida(AgenteLLM(cliente=cliente))
    p.jugar()
    resultados = cliente.pedidos[1]["messages"][-1]["content"]
    assert all(r["is_error"] for r in resultados)
    assert p.sim.acciones == []


def test_rechazo_termina_el_despertar():
    agente = AgenteLLM(cliente=ClienteSimulado(guion=[{"stop_reason": "refusal", "content": []}]))
    partida(agente, dias=0.02).jugar()
    assert agente.rechazos == 1


def test_max_tokens_no_ejecuta_herramientas_cortadas():
    cliente = ClienteSimulado(guion=[
        {"stop_reason": "max_tokens", "content": [_uso("poner_comida", {"x": 1, "y": 1, "cantidad": 0.3})]},
    ])
    p = partida(AgenteLLM(cliente=cliente), dias=0.02)
    p.jugar()
    assert p.sim.acciones == []


def test_tope_de_rondas_por_despertar():
    guion = [{"content": [_uso("observar", {"ventana_horas": 1})]} for _ in range(20)]
    cliente = ClienteSimulado(guion=guion)
    partida(AgenteLLM(cliente=cliente, max_rondas=4), dias=0.02).jugar()
    assert len(cliente.pedidos) == 4


def test_tope_de_gasto_por_partida():
    caro = SimpleNamespace(input_tokens=1_000_000, output_tokens=0,
                           cache_creation_input_tokens=0, cache_read_input_tokens=0)   # US$ 0,10 por llamada
    guion = [{"content": [_uso("esperar", {})], "usage": caro} for _ in range(50)]
    agente = AgenteLLM(cliente=ClienteSimulado(guion=guion), tope_usd=0.25)
    r = Partida(0, agente, dias=3, config=CALMA, presupuesto_tokens=10**9).jugar()
    assert agente.llamadas == 3
    assert r["dolares"] == pytest.approx(0.30)
    assert r["despertares"] == 3


def test_costo_en_dolares():
    uso = SimpleNamespace(input_tokens=1_000_000, output_tokens=1_000_000,
                          cache_creation_input_tokens=1_000_000, cache_read_input_tokens=1_000_000)
    # Haiku 5.5: 0,10 entrada + 0,50 salida + 0,125 escritura de caché + 0,01 lectura de caché
    assert costo_usd("claude-haiku-5-5", uso) == pytest.approx(0.735)


def test_presupuesto_cuenta_la_cache_al_10_por_ciento():
    p = partida(AgenteLLM(cliente=ClienteSimulado(guion=[{"content": [_uso("esperar", {})]}])), dias=0.02)
    p.jugar()
    assert p.presupuesto.usados == pytest.approx(700 + 150 + 0.1 * 2500)


def test_recuerda_los_ultimos_despertares():
    cliente = ClienteSimulado()
    partida(AgenteLLM(cliente=cliente), dias=1).jugar()
    primeros = [x["messages"][0]["content"] for x in cliente.pedidos if isinstance(x["messages"][0]["content"], str)]
    assert "Tus últimos despertares" not in primeros[0]
    assert "Tus últimos despertares" in primeros[-1]
    assert "crear_regla" in primeros[-1]


def test_crear_un_jugador_desconocido_falla():
    with pytest.raises(ValueError):
        crear("pulpo")
