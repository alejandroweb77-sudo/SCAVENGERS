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
    # Con una sola criatura y sin crías: en una colonia el termostato además siembra junto a la que tiene hambre.
    una = Config(num_criaturas=1, reproduccion=False)
    r_sim = jugar(0, crear("simulado"), dias=3, config=una)
    r_ter = jugar(0, Termostato(), dias=3, config=una)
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


# ---------------------------------------------------------------- tope de despertares por día
from collections import Counter  # noqa: E402

from scavengers import TICKS_POR_DIA, TICKS_POR_HORA, ola_de_calor  # noqa: E402
from scavengers.jugadores import Jugador  # noqa: E402


class Espia(Jugador):
    nombre = "espia"

    def __init__(self):
        self.visto = []

    def despertar(self, obs, ctl):
        self.visto.append(obs)
        ctl.esperar()


def ola_dia_1():
    return [ola_de_calor(TICKS_POR_DIA + 10 * TICKS_POR_HORA, horas=48, grados=9.0)]


@pytest.mark.parametrize("tope", [3, 2])
def test_tope_de_despertares_por_dia(tope):
    espia = Espia()
    Partida(0, espia, dias=4, config=CALMA, extra=ola_dia_1(), despertares_por_dia=tope).jugar()
    por_dia = Counter(o.tick // TICKS_POR_DIA for o in espia.visto)
    assert max(por_dia.values()) <= tope
    assert set(por_dia) == {0, 1, 2, 3}


def test_lo_que_pasa_despues_del_tope_llega_al_dia_siguiente():
    espia = Espia()
    Partida(0, espia, dias=3, config=CALMA, extra=ola_dia_1(), despertares_por_dia=1).jugar()
    dia2 = next(o for o in espia.visto if o.tick // TICKS_POR_DIA == 2)
    atrasados = [m for m in dia2.motivos if "(hace" in m]
    assert any(m.startswith("cambió de zona: temperatura") for m in atrasados), dia2.motivos


def test_la_observacion_dice_cuantos_despertares_quedan():
    espia = Espia()
    Partida(0, espia, dias=0.1, config=CALMA, despertares_por_dia=3).jugar()
    assert espia.visto[0].despertares_restantes_hoy == 2
    assert "despertares que te quedan hoy: 2" in espia.visto[0].texto()


def test_tope_invalido():
    with pytest.raises(ValueError):
        Partida(0, Espia(), dias=1, despertares_por_dia=0)


def test_con_2_despertares_las_reglas_sostienen_la_ola_de_calor():
    """El agente simulado deja termostatos: con pocos despertares, las reglas cubren el calor."""
    r = jugar(0, crear("simulado"), dias=6, config=CALMA, extra=ola_dia_1(), despertares_por_dia=2)
    assert r["sobrevivio"]
    assert r["despertares"] <= 12
    assert r["acciones_de_reglas"] > 0


def test_las_instrucciones_premian_la_calma_sin_dar_la_receta():
    from scavengers.agente import INSTRUCCIONES
    texto = INSTRUCCIONES.lower()
    assert "calma" in texto and "paciencia" in texto and "regla" in texto
    assert "hasta 3" not in texto
    assert "24" not in texto  # no le dicta umbrales de reglas


def test_sobreactuar_alimenta_con_una_regla_aunque_tenga_pocos_despertares():
    r = jugar(0, crear("sobreactuar"), dias=2, config=CALMA)
    assert r["despertares"] <= 6
    assert r["acciones_de_reglas"] >= 40   # cada hora, sin despertar


def test_el_simulador_alimenta_a_las_hidras():
    # Las hidras solo comen lo que pone el cuidador: sin presas se mueren de hambre y reaparecen.
    from scavengers.config import config_de_mundo
    p = Partida(1, AgenteLLM(cliente=ClienteSimulado()), dias=10, config=config_de_mundo("fijo"),
                perpetuo=True, presupuesto_tokens=10**12)
    p.jugar()
    assert all(c.viva and c.energia > 0.4 for c in p.sim.criaturas)


# ---------------------------------------------------------------- agente único
def test_cupo_reserva_un_despertar_para_cada_mundo():
    from scavengers.compartido import Cupo
    c = Cupo(["a", "b", "c"], por_dia=5, tope_usd_dia=1.0, ventana=100)
    dados = []
    for _ in range(10):                      # el mundo "a" pide todo lo que puede
        r = c.pedir("a", 0, 0.0)
        if r == "si":
            dados.append("a")
            c.liberar()
    assert dados == ["a"] * 3                 # 5 menos uno guardado para b y otro para c
    assert c.pedir("b", 0, 0.0) == "si"
    assert c.pedir("c", 0, 0.0) == "ocupado"  # uno por vez
    c.liberar()
    assert c.pedir("c", 0, 0.0) == "si"
    c.liberar()
    assert c.pedir("b", 0, 0.0) == "no"       # cupo lleno
    assert c.pedir("b", 100, 0.0) == "si"     # pasó un día de juego


def test_cupo_corta_por_dolares():
    from scavengers.compartido import Cupo
    c = Cupo(["a", "b"], por_dia=12, tope_usd_dia=0.05, ventana=100)
    assert c.pedir("a", 0, 0.00) == "si"; c.liberar()
    assert c.pedir("b", 1, 0.06) == "no"      # ya gastó más que el tope en este día


def test_agente_unico_cuida_dos_mundos_con_cuaderno(tmp_path):
    from scavengers.compartido import Cuaderno, Cupo
    from scavengers.jugadores import crear
    from scavengers.perpetuo import MundoPerpetuo
    cupo = Cupo(["pulgas", "fijo"], por_dia=12)
    agente = crear("simulado", tope_usd=float("inf"), cuaderno=Cuaderno(tmp_path))
    mundos = [MundoPerpetuo(semilla=1, carpeta=tmp_path / m, mundo=m, reflexion_cada=0,
                            despertares_por_dia=12, agente=agente, cupo=cupo) for m in ("pulgas", "fijo")]
    for _ in range(2 * 1440):                 # dos días de juego, los dos mundos a la par
        for m in mundos:
            m.paso()
            if m._pensando is not None:
                m._pensando.join()
    assert all(m.p.despertares >= 1 for m in mundos)
    assert sum(m.p.despertares for m in mundos) <= 2 * 12 + 2
    assert set(agente._recuerdos) == {"pulgas", "hidra"}
    pedido = agente._cliente.pedidos[-1]
    assert any(h["name"] == "anotar_general" for h in pedido["tools"])
    assert "Un solo cuidador para cuatro mundos" in pedido["system"][0]["text"]
    assert "Cupo compartido" in pedido["messages"][0]["content"]
    assert agente._ejecutar("anotar_general", {"texto": "la comida madura en 2 h"}, None)[1] is False
    assert (tmp_path / "cuaderno-general.txt").read_text(encoding="utf-8") == "la comida madura en 2 h"
    obs = mundos[0].p.observar(["prueba"])
    assert obs.despertares_restantes_hoy == cupo.restantes("pulgas", mundos[0].tick_comun)


def test_si_falla_la_clave_entra_el_simulado(tmp_path):
    anthropic = pytest.importorskip("anthropic")
    try:
        import httpx2
    except ImportError:          # el SDK de antes de la 1.0
        import httpx as httpx2
    from scavengers.config import config_de_mundo

    class ClaveVencida:
        def __init__(self):
            self.messages = self
        def create(self, **kw):
            pedido = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
            raise anthropic.AuthenticationError("clave vencida", response=httpx2.Response(401, request=pedido),
                                                body=None)

    agente = AgenteLLM(cliente=ClaveVencida(), respaldo_simulado=True)
    p = Partida(semilla=3, jugador=agente, dias=1, config=config_de_mundo("fijo"))
    p.jugar()
    assert agente.en_respaldo and p.despertares >= 1
    assert agente.gasto_usd == 0.0
    assert any(a["accion"] == "poner_comida" for a in p.sim.acciones)   # las hidras comen igual


def test_agente_unico_cuenta_una_frase_y_el_cuaderno_se_publica(tmp_path):
    import json, urllib.request
    from scavengers.compartido import Cuaderno, Cupo
    from scavengers.jugadores import crear
    from scavengers.perpetuo import MundoPerpetuo
    from scavengers.servidor import crear_servidor, en_hilo
    cupo = Cupo(["pulgas"], por_dia=12)
    agente = crear("simulado", tope_usd=float("inf"), cuaderno=Cuaderno(tmp_path))
    m = MundoPerpetuo(semilla=1, carpeta=tmp_path / "pulgas", mundo="pulgas", reflexion_cada=0,
                      despertares_por_dia=12, agente=agente, cupo=cupo)
    m.correr(dias=1, reloj=False)
    assert m.visitas and all(v["frase"] for v in m.visitas)
    assert (tmp_path / "pulgas" / "visitas.json").exists()
    assert MundoPerpetuo(semilla=1, carpeta=tmp_path / "pulgas", mundo="pulgas", reflexion_cada=0).visitas
    servidor = crear_servidor(0, cuaderno=lambda: {"unico": True, "general": agente.cuaderno.texto, "cupo": None,
                                                   "mundos": [{"clave": "pulgas", "nombre": "pulgas",
                                                               **m.resumen_cuaderno()}]})
    en_hilo(servidor)
    base = f"http://127.0.0.1:{servidor.server_address[1]}"
    d = json.loads(urllib.request.urlopen(base + "/cuaderno.json").read())
    assert d["mundos"][0]["visitas"][0]["frase"]
    assert b"El cuaderno del agente" in urllib.request.urlopen(base + "/cuaderno").read()
    servidor.shutdown()
