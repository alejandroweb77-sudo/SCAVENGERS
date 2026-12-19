"""Pruebas de los tres mundos: colonia fija, pulgas de agua y cianobacterias."""

import json
import urllib.request

import pytest

from scavengers.cianobacteria import Cianobacteria
from scavengers.config import MUNDOS, Config, config_de_mundo
from scavengers.jugadores import Nunca
from scavengers.partida import Partida
from scavengers.servidor import crear_servidor, en_hilo
from scavengers.simulacion import Simulacion


def test_los_tres_mundos_se_eligen_por_nombre():
    assert set(MUNDOS) == {"fijo", "pulgas", "cianobacterias"}
    assert Config().mundo == "pulgas" and Config().reproduccion
    assert Config(reproduccion=False).mundo == "fijo"
    assert not config_de_mundo("fijo").reproduccion
    with pytest.raises(ValueError):
        Config(mundo="peces")
    assert isinstance(Simulacion(0, config_de_mundo("cianobacterias")).criatura, Cianobacteria)


@pytest.fixture(scope="module")
def ciano():
    sim = Simulacion(1, config_de_mundo("cianobacterias", perturbaciones=False))
    inicio = sim.nitrogeno_total_mg()
    o2 = []
    sim.correr_dias(8, lambda s: o2.append((s.mundo.es_de_dia(s.tick), float(s.mundo.oxigeno.mean())))
                    if s.tick % 60 == 0 else None)
    return sim, inicio, o2


def test_las_cianobacterias_se_dividen_y_conservan_el_nitrogeno(ciano):
    sim, inicio, _ = ciano
    assert len(sim.nacimientos) >= 4 and sim.generaciones >= 3
    assert all(not n["sexual"] for n in sim.nacimientos if n["padres"] and len(n["padres"]) == 1)
    b = sim.mundo.balance
    # Fijar N2 del aire suma nitrógeno nuevo, y la cuenta lo registra.
    assert sim.nitrogeno_total_mg() == pytest.approx(inicio + b["n_entra_mg"] - b["n_sale_mg"], rel=1e-9)


def test_hacen_fotosintesis_de_dia_y_fijan_nitrogeno_si_falta(ciano):
    sim, _, o2 = ciano
    dia = [v for d, v in o2 if d]
    noche = [v for d, v in o2 if not d]
    assert sum(dia) / len(dia) > sum(noche) / len(noche)        # el oxígeno sube de día
    pob = sim.poblacion()
    assert "fijando" in pob
    c = Cianobacteria(sim.cfg, sim._rng_criatura)
    sim.mundo.amonio[:] = 0.0
    sim.mundo.nitrato[:] = 0.0
    sim.mundo.luz = 1.0
    entra = sim.mundo.balance["n_entra_mg"]
    for _ in range(60):
        c.paso(sim.mundo, sim.tick)
    assert c.fijando and sim.mundo.balance["n_entra_mg"] > entra


def test_el_agente_ve_filamentos(ciano):
    p = Partida(0, Nunca(), dias=2, config=config_de_mundo("cianobacterias"))
    p.sim.correr_dias(1.5)
    texto = p.observar(["prueba"]).texto()
    assert "filamentos" in texto and "acinetos" in texto and "Filamento" in texto


def test_el_servidor_ofrece_un_menu_de_mundos(tmp_path):
    a, b = tmp_path / "a.visor.jsonl", tmp_path / "b.visor.jsonl"
    a.write_text('{"t":"inicio","mundo":"fijo"}\n')
    b.write_text('{"t":"inicio","mundo":"cianobacterias"}\n')
    srv = crear_servidor(0, "127.0.0.1", partida={"a": a, "b": b}, nombres={"a": "colonia fija", "b": "cianobacterias"})
    en_hilo(srv)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        info = json.loads(urllib.request.urlopen(base + "/mundos").read())
        assert [m["clave"] for m in info["mundos"]] == ["a", "b"] and not info["vivo"]
        assert b"cianobacterias" in urllib.request.urlopen(base + "/partida.jsonl?mundo=b").read()
        assert b"fijo" in urllib.request.urlopen(base + "/partida.jsonl").read()
    finally:
        srv.shutdown()
