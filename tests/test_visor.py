"""Visor web: el emisor, el mundo perpetuo, el servidor y una prueba de humo del dibujo."""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import numpy as np
import pytest

from scavengers.config import TICKS_POR_DIA, TICKS_POR_HORA
from scavengers.emisor import Emisor, codificar, decodificar
from scavengers.jugadores import crear
from scavengers.partida import jugar
from scavengers.perpetuo import MundoPerpetuo, main as perpetuo_main
from scavengers.perpetuo import ControlesConCandado
from scavengers.servidor import Difusor, crear_servidor, en_hilo

RAIZ = Path(__file__).parent.parent


def leer(ruta: Path) -> list[dict]:
    return [json.loads(l) for l in ruta.read_text(encoding="utf-8").splitlines() if l.strip()]


@pytest.fixture(scope="module")
def partida_visor(tmp_path_factory) -> Path:
    """Una partida de 4 días con el agente simulado y una ola de calor (semilla 1)."""
    ruta = tmp_path_factory.mktemp("visor") / "simulado.visor.jsonl"
    jugar(1, crear("simulado"), dias=4, emisor=Emisor(ruta, nombre="prueba"))
    return ruta


def test_codificar_ida_y_vuelta():
    rng = np.random.default_rng(0)
    campo = rng.random((32, 32))
    texto = codificar(campo)
    assert len(texto) == 1024
    assert np.abs(decodificar(texto, 32) - campo).max() <= 0.5 / 63 + 1e-9


def test_emisor_escribe_todo(partida_visor):
    lineas = leer(partida_visor)
    tipos = {l["t"] for l in lineas}
    assert {"inicio", "mov", "est", "campo", "despertar", "regla", "fin", "ev", "accion"} <= tipos
    assert lineas[0]["t"] == "inicio" and lineas[0]["nombre"] == "prueba"
    assert lineas[-1]["t"] == "fin"
    # Un punto de movimiento por tick, sin huecos.
    movs = [l for l in lineas if l["t"] == "mov"]
    esperado = movs[0]["tick"]
    n = lineas[0]["criaturas"]
    assert n == 4
    rel = lineas[0]["relieve"]                       # el fondo va una vez, en la línea de inicio
    assert len(rel["valores"]) == 32 * 32 and rel["min_mm"] < 0 < rel["max_mm"]
    for m in movs:
        assert m["tick"] == esperado and m["n"] == n
        assert len(m["xy"]) == 2 * len(m["m"]) and len(m["m"]) % n == 0
        esperado += len(m["m"]) // n
    assert esperado == 4 * TICKS_POR_DIA
    # El estado oculto va al público, con la tensión.
    est = [l for l in lineas if l["t"] == "est"]
    assert {"energia", "sal", "cansancio", "estres", "salud"} <= set(est[1]["oc"])
    assert len(est[1]["ocs"]) == n and len(est[1]["ds"]) == n and len(est[1]["vivas"]) == n
    assert est[1]["D"] == pytest.approx(sum(est[1]["ds"]) / n, abs=2e-4)   # la tensión de la colonia
    assert all(0 <= e["D"] < 1 for e in est)
    # Las acciones de las reglas dicen de qué regla vienen; la ola de calor hace disparar la de enfriar.
    reglas = [l for l in lineas if l["t"] == "accion" and l["origen"].startswith("regla")]
    assert reglas and all("delta" in a for a in reglas if a["accion"] == "ajustar_temperatura")
    # El despertar lleva el mensaje que vio el agente (con ruido), no el estado oculto.
    d = next(l for l in lineas if l["t"] == "despertar")
    assert d["mensaje"].startswith("DESPERTAR") and "energia" not in d["mensaje"]


def test_lecturas_del_agente(tmp_path):
    """medir, leer y observar salen en el archivo del visor: la nube colapsa con medir."""
    from scavengers.jugadores import Jugador

    class Curioso(Jugador):
        nombre = "curioso"

        def despertar(self, obs, ctl):
            ctl.medir(*obs.sector_criatura)
            ctl.leer_ambiente(0, 0)
            ctl.observar(1)
            ctl.esperar()

    ruta = tmp_path / "c.jsonl"
    r = jugar(0, Curioso(), dias=1, emisor=Emisor(ruta))
    lecturas = [l for l in leer(ruta) if l["t"] == "lectura"]
    assert {l["tipo"] for l in lecturas} == {"medir", "leer", "observar"}
    assert sum(l["tipo"] == "medir" for l in lecturas) == r["despertares"]
    assert r["tokens"] >= 300 * r["despertares"]     # medir sigue cobrando sus tokens


def test_capas_por_celda_de_la_quimica(tmp_path):
    """El emisor manda las capas físicas del mundo, con su rango y su unidad."""
    from scavengers.partida import Partida

    p = Partida(0, crear("termostato"), dias=0.1, emisor=Emisor(tmp_path / "q.jsonl"))
    o2_inicial = p.sim.mundo.oxigeno.copy()
    p.jugar()
    lineas = leer(tmp_path / "q.jsonl")
    capas = {c["nombre"]: c for c in lineas[0]["capas"]}
    assert set(capas) == {"comida", "sal", "desechos", "temperatura", "oxigeno", "nh3", "no2", "no3", "ph",
                           "rastro", "sedimento", "planta"}
    assert "fertilidad" not in capas and capas["temperatura"]["unidad"] == "°C"
    assert capas["sal"]["unidad"] == "g/kg" and capas["oxigeno"]["unidad"] == "mg/L"
    campo = next(l for l in lineas if l["t"] == "campo")
    c = capas["oxigeno"]
    o2 = decodificar(campo["capas"]["oxigeno"], 32) * (c["max"] - c["min"]) + c["min"]
    assert np.abs(o2 - o2_inicial).max() < (c["max"] - c["min"]) / 63
    # Y las reglas van con su detalle, para dibujarlas como líneas.
    regla = [l for l in lineas if l["t"] == "regla"][-1]
    assert regla["detalle"] and {"id", "variable", "accion", "args"} <= set(regla["detalle"][0])


def test_emisor_no_cambia_la_partida():
    sin = jugar(1, crear("termostato"), dias=2)
    con = jugar(1, crear("termostato"), dias=2, emisor=Emisor(enviar=lambda l: None))
    assert sin["puntaje"] == con["puntaje"] and sin["acciones"] == con["acciones"]


def test_perpetuo_sin_reloj_y_retomar(tmp_path):
    m = MundoPerpetuo(semilla=1, jugador="simulado", carpeta=tmp_path)
    m.correr(dias=1.25, reloj=False)
    assert m.p.sim.tick == int(1.25 * TICKS_POR_DIA)
    assert (tmp_path / "estado.pickle").exists()
    assert {p.name for p in tmp_path.glob("dia-*.jsonl")} == {"dia-00000.jsonl", "dia-00001.jsonl"}
    assert m.p.despertares <= 3 * 2

    otro = MundoPerpetuo(semilla=1, jugador="simulado", carpeta=tmp_path)
    assert otro.retomar()
    assert otro.p.sim.tick == m.p.sim.tick and len(otro.p.reglas) == len(m.p.reglas)
    otro.correr(dias=1, reloj=False)
    # El día 1 sigue en el mismo archivo, sin huecos en el movimiento.
    movs = [l for l in leer(tmp_path / "dia-00001.jsonl") if l["t"] == "mov"]
    for a, b in zip(movs, movs[1:]):
        assert b["tick"] == a["tick"] + len(a["m"]) // a.get("n", 1)


def test_perpetuo_no_pisa_un_mundo_guardado(tmp_path, capsys):
    MundoPerpetuo(carpeta=tmp_path).correr(dias=0.1, reloj=False)
    assert perpetuo_main(["--carpeta", str(tmp_path), "--sin-visor", "--sin-reloj", "--dias", "0.1"]) == 1
    assert "--retomar" in capsys.readouterr().err


def test_perpetuo_a_reloj_no_espera_al_agente(tmp_path):
    """Mientras el agente piensa (en otro hilo), el mundo sigue."""
    m = MundoPerpetuo(semilla=0, jugador="termostato", carpeta=tmp_path, velocidad=600)
    lento = threading.Event()

    class Lento:
        nombre = "lento"

        def despertar(self, obs, ctl):
            time.sleep(0.3)               # 0,3 s a 600 min/s son ~3 h de juego
            ctl.anotar("pensé despacio")
            lento.set()
            ctl.esperar()

    m.jugador = m.p.jugador = Lento()
    m.correr(dias=0.5, reloj=True)
    assert lento.is_set()
    assert m.p.bitacora == "pensé despacio"
    assert m.p.sim.tick == TICKS_POR_DIA // 2


def test_controles_con_candado():
    candado = threading.Lock()

    class Falsos:
        _p = "partida"

        def esperar(self):
            assert candado.locked()
            return {"ok": True}

    c = ControlesConCandado(Falsos(), candado)
    assert c._p == "partida" and c.esperar() == {"ok": True} and not candado.locked()


def test_servidor(tmp_path, partida_visor):
    difusor = Difusor(ventana_ticks=60)
    difusor.enviar({"t": "inicio", "tick": 0, "nombre": "x"})
    for t in range(0, 200, 5):
        difusor.enviar({"t": "est", "tick": t, "D": 0.1})
    difusor.enviar({"t": "campo", "tick": 10, "comida": "0"})
    servidor = crear_servidor(0, partida=partida_visor, difusor=difusor)
    en_hilo(servidor)
    base = f"http://127.0.0.1:{servidor.server_address[1]}"
    try:
        html = urllib.request.urlopen(base + "/?vivo").read().decode()
        assert "<canvas" in html and "dibujo.js" in html
        assert b"SCV.dibujar" not in urllib.request.urlopen(base + "/datos.js").read()
        assert urllib.request.urlopen(base + "/partida.jsonl").read() == partida_visor.read_bytes()
        historia = [json.loads(l) for l in urllib.request.urlopen(base + "/historia").read().decode().splitlines()]
        assert historia[0]["t"] == "inicio"
        ticks = [l["tick"] for l in historia if l["t"] == "est"]
        assert max(ticks) == 195 and min(ticks) < 195 - 60 <= sorted(ticks)[1]   # ventana + el último que salió
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(base + "/..%2F..%2Fpyproject.toml")
        # En vivo: lo que se envía llega por /vivo.
        r = urllib.request.urlopen(base + "/vivo", timeout=5)
        assert r.readline().startswith(b": hola")
        r.readline()
        difusor.enviar({"t": "est", "tick": 300, "D": 0.2})
        assert json.loads(r.readline().decode()[len("data: "):])["tick"] == 300
        r.close()
    finally:
        servidor.shutdown()
        servidor.server_close()


@pytest.mark.skipif(shutil.which("node") is None, reason="hace falta Node para probar el dibujo")
def test_visor_dibuja_sin_errores(partida_visor, tmp_path):
    # Además de la partida, un día del mundo perpetuo (con 'pensando' y rotación de archivos),
    # y una partida con una capa extra por celda, como las de la química.
    m = MundoPerpetuo(semilla=1, carpeta=tmp_path)
    m.correr(dias=1.1, reloj=False)
    from scavengers.partida import Partida
    extra = Partida(1, crear("simulado"), dias=1, emisor=Emisor(tmp_path / "extra.jsonl"))
    extra.sim.mundo.nh3 = np.linspace(0, 0.3, 32 * 32).reshape(32, 32)
    extra.jugar()
    # Un registro de antes de la colonia (versión 1: una criatura, sin "n" en el movimiento).
    viejo = tmp_path / "viejo.jsonl"
    with open(viejo, "w", encoding="utf-8") as f:
        for l in leer(partida_visor):
            if l["t"] == "inicio":
                l.pop("criaturas")
                l.pop("relieve")
            elif l["t"] == "mov":
                n = l.pop("n")
                l["xy"] = [v for k in range(len(l["m"]) // n) for v in l["xy"][2 * n * k: 2 * n * k + 2]]
                l["m"] = l["m"][::n]
            elif l["t"] == "est":
                for k in ("ocs", "vivas", "modos", "ds", "acts", "rasgos"):
                    l.pop(k, None)
            f.write(json.dumps(l) + "\n")
    for archivo in (partida_visor, tmp_path / "dia-00001.jsonl", tmp_path / "extra.jsonl", viejo):
        r = subprocess.run(["node", str(RAIZ / "tests" / "visor_humo.js"), str(archivo)],
                           capture_output=True, text=True, timeout=120)
        assert r.returncode == 0, r.stderr
        salida = json.loads(r.stdout)
        assert salida["cuadros"] > 0
        assert salida["criaturas"] == (1 if archivo == viejo else 4)


@pytest.mark.skipif(shutil.which("node") is None, reason="hace falta Node para probar la música")
def test_la_musica_suena_en_afinacion_justa():
    r = subprocess.run(["node", str(RAIZ / "tests" / "sonido_humo.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    salida = json.loads(r.stdout)
    assert salida["pads"] > 100 and salida["alturas"] >= 10
    assert 70 <= salida["bpm"][0] < salida["bpm"][1] <= 105


@pytest.mark.skipif(shutil.which("node") is None, reason="hace falta Node para probar el dibujo")
def test_visor_cambia_de_mundo_sin_trabarse(tmp_path):
    from scavengers.config import config_de_mundo
    from scavengers.partida import Partida
    archivos = []
    for mundo in ("fijo", "pulgas", "microcystis"):
        a = tmp_path / f"{mundo}.jsonl"
        Partida(1, crear("nunca"), dias=0.3, emisor=Emisor(a),
                config=config_de_mundo(mundo, perturbaciones=False)).jugar()
        archivos.append(str(a))
    r = subprocess.run(["node", str(RAIZ / "tests" / "visor_cambio_humo.js"), *archivos],
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr


def test_canal_cambia_de_ecosistema_cada_24_horas(tmp_path):
    from scavengers.perpetuo import Canal
    reloj = [1000.0]
    c = Canal(tmp_path, 24, ["pulgas", "fijo", "cianobacterias", "microcystis"], reloj=lambda: reloj[0])
    assert c.ahora()["mundo"] == "pulgas" and c.ahora()["cambia_en_s"] == 24 * 3600
    reloj[0] += 24 * 3600 + 5
    assert c.ahora()["mundo"] == "fijo"
    reloj[0] += 3 * 24 * 3600
    assert c.ahora()["mundo"] == "pulgas"          # dio la vuelta
    # Al reiniciar sigue la cuenta (el comienzo queda en canal.json).
    otro = Canal(tmp_path, 24, ["pulgas", "fijo", "cianobacterias", "microcystis"], reloj=lambda: reloj[0])
    assert otro.inicio == c.inicio and otro.ahora() == c.ahora()
    # El servidor dice qué ecosistema va.
    import urllib.request
    from scavengers.servidor import crear_servidor, en_hilo
    srv = crear_servidor(0, en_pantalla=c.ahora)
    en_hilo(srv)
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{srv.server_address[1]}/en-pantalla") as r:
            assert json.loads(r.read())["mundo"] == "pulgas"
    finally:
        srv.shutdown()
