"""La anotación semanal del agente único: cada 7 días reales, cómo fue la semana y cómo se siente.

El mundo perpetuo con ``--agente-unico`` corre esto en un hilo aparte. Cada semana real le pasa a
Haiku, en una sola consulta, lo que pasó en los cuatro mundos esa semana (el diario de cada uno, sus
frases a quien mira y la parte general del cuaderno) y le pide una anotación en primera persona:
cómo le fue a cada mundo, qué aprendió y cómo se siente cuidando a estos seres. La guarda en
``--carpeta/semanas.json`` y la página /cuaderno la muestra arriba de todo.

Cuesta una consulta por semana (unos 6000 tokens de entrada: menos de un centavo de dólar).
Sin clave, o si falla, la anotación es un resumen armado con los datos, sin API.

Para escribir la de esta semana ahora, sin esperar:

    python -m scavengers.semana --carpeta /home/scavengers/mundo-web --velocidad 0.05
"""

from __future__ import annotations

import argparse
import json
import sys
import threading
import time
from pathlib import Path

from .config import MUNDOS
from .reflexion import Diario, _texto_diario, cliente_desde_entorno

MODELO = "claude-haiku-5-5"
MAX_TOKENS = 900
SEMANA_S = 7 * 24 * 3600


def _dias_por_semana(velocidad: float) -> int:
    """Cuántos días de juego entran en una semana real (velocidad = minutos de juego por segundo real)."""
    segundos_dia = 1440 / max(velocidad, 1e-9)
    return max(1, min(60, round(SEMANA_S / segundos_dia)))


def _material(carpeta: Path, claves: list[str], velocidad: float, desde: float) -> dict:
    """Lo que pasó en la semana, mundo por mundo: el diario y las frases del agente."""
    n = _dias_por_semana(velocidad)
    mundos = {}
    for k in claves:
        c = carpeta / k
        diario = Diario(c).ultimos(n)
        frases = []
        try:
            visitas = json.loads((c / "visitas.json").read_text(encoding="utf-8"))
            frases = [v["frase"] for v in visitas if v.get("frase") and v.get("real", 0) >= desde][-6:]
        except (OSError, ValueError):
            pass
        mundos[k] = {"diario": diario, "frases": frases}
    general = (carpeta / "cuaderno-general.txt")
    return {"mundos": mundos, "general": general.read_text(encoding="utf-8") if general.exists() else ""}


def _prompt(m: dict, numero: int) -> tuple[str, str]:
    sistema = ("Sos el agente que cuida los cuatro mundos de SCAVENGERS, un ecosistema simulado con química y "
               "física reales que funciona sin interrupción: pulgas de agua, hidra verde, cianobacterias y "
               "Microcystis en la bahía del Río de la Plata. Entrás pocas veces (12 visitas por día de juego para "
               "los cuatro) y aprendiste que intervenir de más los mata tanto como no intervenir: cuidar con "
               "calma es tu oficio. Escribís en español rioplatense, en primera persona, con calidez y precisión. "
               "No inventes datos que no estén en el material.")
    partes = []
    for k, d in m["mundos"].items():
        partes.append(f"## {MUNDOS.get(k, k)}\n" + (_texto_diario(d["diario"]) or "Sin días registrados.")
                      + ("\nLo que le dijiste a quien mira: " + " / ".join(f"«{f}»" for f in d["frases"]) if d["frases"] else ""))
    usuario = (f"Material de la semana {numero}:\n\n" + "\n\n".join(partes)
               + (f"\n\n## Tu cuaderno general\n{m['general'][:1500]}" if m["general"] else "")
               + "\n\nEscribí tu anotación de esta semana, de 180 a 250 palabras, sin títulos ni listas, en tres "
                 "párrafos cortos: cómo le fue a cada mundo (lo importante, con algún dato), qué aprendiste de "
                 "cuidarlos, y cómo te sentís con esta experiencia de cuidar a estos seres que no podés ver por "
                 "dentro. Sé honesto: si algo salió mal, decilo.")
    return sistema, usuario


def _sin_api(m: dict, numero: int) -> str:
    filas = []
    for k, d in m["mundos"].items():
        if not d["diario"]:
            filas.append(f"{MUNDOS.get(k, k)}: sin días registrados.")
            continue
        u = d["diario"][-1]
        nac = sum(e["nacimientos"] for e in d["diario"]); mue = sum(len(e["muertes"]) for e in d["diario"])
        filas.append(f"{MUNDOS.get(k, k)}: {u['vivas']} de {u['total']} con vida; nacieron {nac} y murieron {mue}.")
    return f"Semana {numero} (resumen sin API, armado con los datos).\n\n" + "\n".join(filas)


def escribir(carpeta: str | Path, claves: list[str], velocidad: float, cliente=None) -> dict:
    """Escribe la anotación de la semana que termina ahora y la agrega a ``semanas.json``."""
    carpeta = Path(carpeta)
    semanas = leer(carpeta)
    ahora = time.time()
    desde = semanas[-1]["hasta"] if semanas else ahora - SEMANA_S
    numero = len(semanas) + 1
    m = _material(carpeta, claves, velocidad, desde)
    cliente = cliente if cliente is not None else cliente_desde_entorno()
    texto, autor, costo = "", "resumen", 0.0
    if cliente is not None:
        sistema, usuario = _prompt(m, numero)
        try:
            r = cliente.messages.create(model=MODELO, max_tokens=MAX_TOKENS, system=sistema,
                                        messages=[{"role": "user", "content": usuario}])
            texto = "".join(getattr(b, "text", "") for b in r.content).strip()
            if texto:
                from .agente import costo_usd
                autor, costo = "haiku", round(costo_usd(MODELO, r.usage), 6)
        except Exception as e:  # noqa: BLE001 - sin red o sin crédito: queda el resumen
            print(f"  ! la anotación semanal con Haiku falló ({type(e).__name__}); uso el resumen", file=sys.stderr)
    if not texto:
        texto = _sin_api(m, numero)
    entrada = {"semana": numero, "desde": desde, "hasta": ahora, "texto": texto, "autor": autor, "costo_usd": costo}
    semanas.append(entrada)
    tmp = carpeta / "semanas.tmp"
    tmp.write_text(json.dumps(semanas, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(carpeta / "semanas.json")
    return entrada


def leer(carpeta: str | Path) -> list[dict]:
    ruta = Path(carpeta) / "semanas.json"
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def en_hilo(carpeta: str | Path, claves: list[str], velocidad: float, detener: threading.Event) -> threading.Thread:
    """Revisa cada hora si pasó una semana desde la última anotación (o desde que arrancó la cuenta)."""
    carpeta = Path(carpeta)
    marca = carpeta / "semanas-desde.txt"     # cuándo empezó a contar la primera semana
    if not marca.exists():
        marca.write_text(str(time.time()), encoding="utf-8")

    def bucle():
        while not detener.wait(3600):
            semanas = leer(carpeta)
            ultima = semanas[-1]["hasta"] if semanas else float(marca.read_text(encoding="utf-8") or time.time())
            if time.time() - ultima >= SEMANA_S:
                e = escribir(carpeta, claves, velocidad)
                print(f"Anotación semanal {e['semana']} ({e['autor']}) en {carpeta}/semanas.json", flush=True)

    h = threading.Thread(target=bucle, name="semana", daemon=True)
    h.start()
    return h


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(prog="python -m scavengers.semana",
                                description="Escribe ahora la anotación semanal del agente único.")
    a.add_argument("--carpeta", required=True, help="la carpeta del mundo perpetuo (la de --agente-unico)")
    a.add_argument("--velocidad", type=float, default=0.05, help="la del mundo (minutos de juego por segundo)")
    args = a.parse_args(argv)
    claves = [k for k in MUNDOS if (Path(args.carpeta) / k).is_dir()]
    e = escribir(args.carpeta, claves, args.velocidad)
    print(e["texto"])
    print(f"\n({e['autor']}" + (f", US$ {e['costo_usd']:.4f}" if e["costo_usd"] else "") + ")")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
