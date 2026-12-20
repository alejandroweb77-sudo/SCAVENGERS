"""Qué opina el agente: el diario por día y la reflexión cada tantos días (sin API en las pruebas)."""

import json
from types import SimpleNamespace

from scavengers.perpetuo import MundoPerpetuo
from scavengers.reflexion import Diario, guardar, main, reflexionar, resumen_sin_api


def test_diario_y_reflexion_sin_clave(tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    m = MundoPerpetuo(semilla=2, carpeta=tmp_path, mundo="fijo", reflexion_cada=2)
    m.correr(dias=2.05, reloj=False)
    entradas = Diario(tmp_path).ultimos(30)
    assert [e["dia"] for e in entradas] == [0, 1]
    assert entradas[0]["total"] == 4 and "horas_fuera_de_zona" in entradas[0]
    ruta = tmp_path / "reflexiones" / "dia-00002.md"
    assert ruta.exists() and "sin API" in ruta.read_text(encoding="utf-8")
    # La reflexión llegó al visor, y queda en la historia del mundo en vivo.
    lineas = [json.loads(l) for f in sorted(tmp_path.glob("dia-*.jsonl")) for l in f.read_text().splitlines()]
    r = [l for l in lineas if l["t"] == "reflexion"]
    assert r and r[0]["dia"] == 2 and r[0]["autor"] == "resumen"


def test_reflexion_con_haiku_falso():
    pedido = {}

    class Falso:
        def __init__(self):
            self.messages = self

        def create(self, **kw):
            pedido.update(kw)
            return SimpleNamespace(content=[SimpleNamespace(text="Vi a las hidras quietas al sol.")],
                                   usage=SimpleNamespace(input_tokens=3000, output_tokens=300,
                                                         cache_creation_input_tokens=0, cache_read_input_tokens=0))

    entradas = [{"dia": d, "vivas": 4, "total": 4, "nacimientos": 0, "muertes": [], "acciones_agente": {"poner_comida": 2},
                 "acciones_reglas": 1, "horas_fuera_de_zona": {"temperatura": 3}, "nota_del_agente": "todo bien",
                 "linea": ""} for d in range(30)]
    r = reflexionar(entradas, "fijo", "simulado", cliente=Falso())
    assert r["autor"] == "haiku" and "hidras" in r["texto"] and 0 < r["costo_usd"] < 0.01
    assert pedido["model"] == "claude-haiku-5-5" and "Día 29" in pedido["messages"][0]["content"]
    assert "no vos" in pedido["system"]          # con el agente simulado, Haiku opina como observador


def test_si_haiku_falla_queda_el_resumen():
    class Roto:
        messages = None

    entradas = [{"dia": 0, "vivas": 3, "total": 4, "nacimientos": 0, "muertes": ["hidra 2: hambre"],
                 "acciones_agente": {}, "acciones_reglas": 0, "horas_fuera_de_zona": {}, "nota_del_agente": "",
                 "linea": ""}]
    r = reflexionar(entradas, "fijo", cliente=Roto())
    assert r["autor"] == "resumen" and "3 de 4" in r["texto"]
    assert resumen_sin_api([], "fijo").startswith("Todavía")


def test_reflexion_a_mano(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert main(["--carpeta", str(tmp_path)]) == 1          # sin diario todavía
    m = MundoPerpetuo(semilla=1, carpeta=tmp_path / "pulgas", mundo="pulgas", reflexion_cada=0)
    m.correr(dias=1.05, reloj=False)
    assert main(["--carpeta", str(tmp_path / "pulgas")]) == 0
    assert (tmp_path / "pulgas" / "reflexiones" / "dia-00000.md").exists()
    assert guardar(tmp_path, 5, "fijo", {"texto": "x", "autor": "haiku"}).read_text().startswith("# hidra verde")
