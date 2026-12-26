"""Qué opina el agente: un diario por día y, cada 30 días, una reflexión de Haiku.

El mundo perpetuo anota cada día de juego una línea en ``diario.jsonl`` (en la carpeta del mundo):
quiénes viven, quién nació y quién murió, qué hizo el agente, cuántas horas estuvo cada variable
fuera de la zona segura y la nota que dejó el agente. Cada ``cada`` días (30 por defecto) le pasa
ese diario a Haiku en una sola consulta y le pide una reflexión en primera persona: qué vio, qué
decidió, qué aprendió y qué haría distinto. La guarda en ``reflexiones/dia-00030.md`` y la manda al
visor, que la muestra como una tarjeta.

La clave de la API se lee de la variable de entorno ANTHROPIC_API_KEY, como hace el SDK de
Anthropic; este programa no la pide ni la guarda. Sin clave (o sin el SDK, o si la consulta falla)
la reflexión es un resumen armado con los datos del diario, sin API.

Para escribir la reflexión ahora, sin esperar al día 30:

    python -m scavengers.reflexion --carpeta tele/fijo
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from pathlib import Path

from .config import MUNDOS

MODELO = "claude-haiku-5-5"
MAX_TOKENS = 700
VARIABLES_ZONA = ("comida", "sal", "temperatura", "desechos", "oxigeno", "amoniaco", "nitrito", "nitrato", "ph", "luz")
NOMBRE_SER = {"fijo": "hidra", "pulgas": "pulga de agua", "cianobacterias": "filamento", "microcystis": "colonia"}


class Diario:
    """Lo que pasó cada día de juego, en ``carpeta/diario.jsonl``."""

    def __init__(self, carpeta: str | Path):
        self.ruta = Path(carpeta) / "diario.jsonl"
        self._fuera: Counter = Counter()      # horas fuera de zona segura, por variable
        self._eventos: Counter = Counter()
        self._muertes: list[str] = []
        self._acciones_antes = 0

    # ---------------------------------------------------------------- durante el día
    def hora(self, sim) -> None:
        for var, zona in sim.zonas().items():
            if str(zona) != "seguro":
                self._fuera[var] += 1

    def eventos(self, eventos: list[dict]) -> None:
        for e in eventos:
            self._eventos[e.get("tipo", "")] += 1
            if e.get("tipo") == "muerte":
                self._muertes.append(str(e.get("detalle", ""))[:80])

    def cerrar_dia(self, dia: int, p) -> dict:
        """Escribe la entrada del día ``dia`` y empieza la siguiente."""
        sim = p.sim
        acciones = [a for a in sim.acciones[self._acciones_antes:] if not str(a.get("origen", "")).startswith("regla")]
        por_reglas = len(sim.acciones) - self._acciones_antes - len(acciones)
        self._acciones_antes = len(sim.acciones)
        vivas = sum(1 for c in sim.criaturas if c.viva)
        entrada = {
            "dia": dia,
            "vivas": vivas,
            "total": len(sim.criaturas),
            "nacimientos": self._eventos.get("nacimiento", 0),
            "muertes": self._muertes[:6],
            "acciones_agente": dict(Counter(a.get("accion", "?") for a in acciones)),
            "acciones_reglas": por_reglas,
            "horas_fuera_de_zona": dict(self._fuera),
            "nota_del_agente": (p.bitacora or "")[:300],
            "linea": sim.linea()[:400],
        }
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        with open(self.ruta, "a", encoding="utf-8") as f:
            f.write(json.dumps(entrada, ensure_ascii=False) + "\n")
        self._fuera.clear(); self._eventos.clear(); self._muertes = []
        return entrada

    def ultimos(self, n: int) -> list[dict]:
        if not self.ruta.exists():
            return []
        lineas = self.ruta.read_text(encoding="utf-8").splitlines()
        return [json.loads(l) for l in lineas[-n:] if l.strip()]


# ------------------------------------------------------------------ la reflexión
def _texto_diario(entradas: list[dict]) -> str:
    filas = []
    for e in entradas:
        fuera = ", ".join(f"{k} {v} h" for k, v in sorted(e["horas_fuera_de_zona"].items(), key=lambda kv: -kv[1])[:4])
        acc = ", ".join(f"{k} ×{v}" for k, v in e["acciones_agente"].items()) or "ninguna"
        filas.append(
            f"Día {e['dia']}: {e['vivas']} de {e['total']} vivas; nacieron {e['nacimientos']}; "
            f"murieron {len(e['muertes'])}" + (f" ({'; '.join(e['muertes'][:3])})" if e["muertes"] else "")
            + f". Acciones del agente: {acc}; actuaron reglas {e['acciones_reglas']} veces. "
            + (f"Fuera de zona segura: {fuera}. " if fuera else "Todo en zona segura. ")
            + (f"Nota del agente: \"{e['nota_del_agente']}\"" if e["nota_del_agente"] else ""))
    return "\n".join(filas)


def _prompt(entradas: list[dict], mundo: str, jugador: str) -> tuple[str, str]:
    nombre = MUNDOS.get(mundo, mundo)
    if jugador == "haiku":
        quien = ("Fuiste el cuidador de este ecosistema de SCAVENGERS, un terrario simulado con química y física "
                 f"reales: {nombre}. Abajo está tu diario de esos días.")
    else:
        quien = ("Estás leyendo el diario de un cuidador automático (un agente de prueba, no vos) que cuidó este "
                 f"ecosistema de SCAVENGERS, un terrario simulado con química y física reales: {nombre}. "
                 "Hablá como quien observó el ecosistema todo ese tiempo.")
    sistema = (quien + " Escribís en español rioplatense, en primera persona, con calidez y precisión de biólogo. "
               "No inventes datos que no estén en el diario.")
    usuario = (f"Diario de {len(entradas)} días:\n\n{_texto_diario(entradas)}\n\n"
               "Escribí una reflexión de 150 a 200 palabras: qué viste en el ecosistema, qué decisiones se "
               "tomaron y por qué, qué aprendiste de cómo funciona, y qué harías distinto los próximos 30 días. "
               "Sin títulos ni listas: dos o tres párrafos cortos.")
    return sistema, usuario


def resumen_sin_api(entradas: list[dict], mundo: str) -> str:
    """La reflexión sin API: un resumen armado con los datos del diario."""
    if not entradas:
        return "Todavía no hay días en el diario."
    ser = NOMBRE_SER.get(mundo, "criatura")
    dias = len(entradas)
    muertes = sum(len(e["muertes"]) for e in entradas)
    nacimientos = sum(e["nacimientos"] for e in entradas)
    acciones = Counter()
    fuera = Counter()
    for e in entradas:
        acciones.update(e["acciones_agente"])
        fuera.update(e["horas_fuera_de_zona"])
    reglas = sum(e["acciones_reglas"] for e in entradas)
    ultimo = entradas[-1]
    peor = ", ".join(f"{k} ({v} h)" for k, v in fuera.most_common(3)) or "ninguna"
    acc = ", ".join(f"{k} {v} veces" for k, v in acciones.most_common(4)) or "ninguna intervención directa"
    return (f"Resumen de {dias} días en {MUNDOS.get(mundo, mundo)} (sin API: armado con los datos).\n\n"
            f"Al final quedan {ultimo['vivas']} de {ultimo['total']} con vida. En estos días nacieron "
            f"{nacimientos} y murieron {muertes}. Lo que más tiempo estuvo fuera de la zona segura: {peor}.\n\n"
            f"El cuidador intervino así: {acc}; sus reglas actuaron {reglas} veces solas. "
            + (f"Su última nota: \"{ultimo['nota_del_agente']}\"." if ultimo["nota_del_agente"] else
               f"No dejó notas sobre la {ser}."))


def cliente_desde_entorno():
    """Un cliente de Anthropic si hay ANTHROPIC_API_KEY y el SDK; si no, None."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    try:
        import anthropic
    except ImportError:
        return None
    return anthropic.Anthropic()


def reflexionar(entradas: list[dict], mundo: str, jugador: str = "simulado", cliente=None) -> dict:
    """La reflexión de los días del diario. Con ``cliente`` (o la clave en el entorno), de Haiku;
    si no, o si falla, el resumen sin API. Devuelve {texto, autor, costo_usd}."""
    cliente = cliente if cliente is not None else cliente_desde_entorno()
    if cliente is not None and entradas:
        sistema, usuario = _prompt(entradas, mundo, jugador)
        try:
            r = cliente.messages.create(model=MODELO, max_tokens=MAX_TOKENS, system=sistema,
                                        messages=[{"role": "user", "content": usuario}])
            texto = "".join(getattr(b, "text", "") for b in r.content).strip()
            if texto:
                from .agente import costo_usd
                return {"texto": texto, "autor": "haiku", "costo_usd": round(costo_usd(MODELO, r.usage), 6)}
        except Exception as e:  # noqa: BLE001 - sin red o sin crédito: queda el resumen
            print(f"  ! la reflexión con Haiku falló ({type(e).__name__}); uso el resumen sin API", file=sys.stderr)
    return {"texto": resumen_sin_api(entradas, mundo), "autor": "resumen", "costo_usd": 0.0}


def guardar(carpeta: str | Path, dia: int, mundo: str, r: dict) -> Path:
    ruta = Path(carpeta) / "reflexiones" / f"dia-{dia:05d}.md"
    ruta.parent.mkdir(parents=True, exist_ok=True)
    quien = "Haiku" if r["autor"] == "haiku" else "resumen sin API"
    ruta.write_text(f"# {MUNDOS.get(mundo, mundo)} · día {dia}\n\n_{quien}_\n\n{r['texto']}\n", encoding="utf-8")
    return ruta


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(prog="python -m scavengers.reflexion",
                                description="Escribe ahora la reflexión del agente con el diario de un mundo.")
    a.add_argument("--carpeta", required=True, help="la carpeta del mundo (la que tiene diario.jsonl)")
    a.add_argument("--dias", type=int, default=30, help="cuántos días del diario lee (los últimos)")
    a.add_argument("--mundo", choices=list(MUNDOS), help="qué ecosistema es (por defecto, el nombre de la carpeta)")
    a.add_argument("--jugador", default="simulado", help="quién cuidó el mundo (haiku o simulado)")
    args = a.parse_args(argv)
    carpeta = Path(args.carpeta)
    mundo = args.mundo or (carpeta.name if carpeta.name in MUNDOS else "pulgas")
    entradas = Diario(carpeta).ultimos(args.dias)
    if not entradas:
        print(f"No hay diario en {carpeta}/ todavía: se escribe al terminar cada día de juego.", file=sys.stderr)
        return 1
    r = reflexionar(entradas, mundo, args.jugador)
    ruta = guardar(carpeta, entradas[-1]["dia"], mundo, r)
    print(r["texto"])
    print(f"\n({'Haiku' if r['autor'] == 'haiku' else 'resumen sin API'}"
          + (f", US$ {r['costo_usd']:.4f}" if r["costo_usd"] else "") + f") → {ruta}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
