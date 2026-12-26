"""Jugadores. Las tres estrategias de base del plan del MVP, sin LLM.

- ``nunca``: nunca hace nada.
- ``termostato``: deja reglas simples para la temperatura, los desechos, el
  amoníaco, el nitrato y el oxígeno, y al despertarse corrige comida y sal si
  las ve fuera de zona. En una colonia, además siembra junto a la criatura que
  se ve con hambre.
- ``sobreactuar``: alimenta a la criatura cada hora (con una regla).

Sirven para calibrar el puntaje: el termostato tiene que ganarles a los otros
dos. Un agente LLM (etapa 3) va a ser otra subclase de ``Jugador``, con las
mismas herramientas.
"""

from __future__ import annotations

from .partida import Controles, Observacion


class Jugador:
    nombre = "base"

    def despertar(self, obs: Observacion, ctl: Controles) -> None:
        """Se llama en cada despertar. La simulación espera hasta que vuelve."""
        raise NotImplementedError


class Nunca(Jugador):
    nombre = "nunca"

    def despertar(self, obs: Observacion, ctl: Controles) -> None:
        ctl.esperar()


class Termostato(Jugador):
    nombre = "termostato"

    def __init__(self) -> None:
        self._ultima_comida = -10 ** 9

    def despertar(self, obs: Observacion, ctl: Controles) -> None:
        if not obs.reglas:
            # El termómetro tiene ±0,5 °C: los umbrales dejan margen sobre el ciclo día/noche.
            ctl.crear_regla("temperatura", ">", 23.0, "ajustar_temperatura", {"delta": -2})
            ctl.crear_regla("temperatura", "<", 17.5, "ajustar_temperatura", {"delta": +2})
            ctl.crear_regla("desechos", ">", 4.5, "limpiar", {"sector": "peor"}, espera_horas=3)
            ctl.crear_regla("amoniaco", ">", 0.1, "cambiar_agua", {"fraccion": 0.2}, espera_horas=12)
            ctl.crear_regla("nitrato", ">", 30, "cambiar_agua", {"fraccion": 0.2}, espera_horas=24)
            ctl.crear_regla("oxigeno", "<", 4.0, "aireador", {"encendido": True}, espera_horas=24)
            ctl.anotar("reglas: enfriar >23, calentar <17,5, limpiar desechos >4,5, "
                       "cambiar agua si NH3 >0,1 o NO3 >30, airear si O2 <4")
        amb = obs.ambiente
        if obs.hidra:
            # Hidras: nauplios junto a cada una cada dos días (en cultivo se les da 2 o 3 veces
            # por semana); en agua dulce se mueren en horas, así que va donde está cada una.
            if obs.tick - self._ultima_comida >= 2 * 1440:
                self._ultima_comida = obs.tick
                for c in obs.colonia or [{"viva": True, "celda": obs.celda_criatura}]:
                    if c["viva"]:
                        ctl.poner_comida(*c["celda"], 0.3)
        elif amb["comida"]["zona"] != "seguro" and amb["comida"]["aprox"] < 0.2:
            # Siembra donde está cada criatura viva (con una sola, donde está ella).
            celdas = [c["celda"] for c in obs.colonia if c["viva"]] or [obs.celda_criatura]
            for x, y in celdas:
                ctl.poner_comida(x, y, 0.3)
        else:
            # En una colonia compiten: siembra junto a la que se ve con hambre, aunque al resto le
            # alcance: gira mucho más que su promedio, o está casi todo el tiempo quieta sin
            # comida debajo (agotada).
            for c in obs.colonia:
                cd = c["conducta"]
                modos = cd.get("porcentaje_por_modo") or {}
                agotada = not cd.get("sobre_comida", True) and modos.get("pausa", 0) > 50
                if c["viva"] and ((cd.get("giros_contra_su_promedio") or 0) > 1.5 or agotada):
                    ctl.poner_comida(*c["celda"], 0.2)
        if amb["sal"]["zona"] != "seguro":
            sx, sy = obs.sector_criatura
            if obs.hidra:
                ctl.ajustar_sal(sx, sy, -max(0.3, amb["sal"]["aprox"] - 0.5))   # agua dulce: solo baja
            else:
                ctl.ajustar_sal(sx, sy, -2.0 if amb["sal"]["aprox"] > 9.0 else 2.0)
        ctl.esperar()


class Sobreactuar(Jugador):
    """Alimenta cada hora. Como los despertares por día son pocos, lo hace con
    una regla que dispara siempre (la comida nunca pasa de 2) y siembra donde
    está la criatura; además siembra a mano en cada despertar."""

    nombre = "sobreactuar"

    def despertar(self, obs: Observacion, ctl: Controles) -> None:
        if not obs.reglas:
            ctl.crear_regla("comida", "<", 2.0, "poner_comida", {"donde": "criatura", "cantidad": 0.3})
        x, y = obs.celda_criatura
        ctl.poner_comida(x, y, 0.3)
        ctl.esperar(horas=1)


JUGADORES: dict[str, type[Jugador]] = {j.nombre: j for j in (Nunca, Termostato, Sobreactuar)}


# Agentes LLM (etapa 3): se crean aparte porque necesitan el SDK de Anthropic.
AGENTES = ("haiku", "simulado")
TODOS = (*JUGADORES, *AGENTES)


def crear(nombre: str, **opciones) -> Jugador:
    """Crea un jugador por nombre. ``opciones`` (tope_usd, esfuerzo) son para los agentes LLM."""
    if nombre in JUGADORES:
        return JUGADORES[nombre]()
    if nombre in AGENTES:
        from .agente import AgenteLLM, ClienteSimulado
        opciones = {k: v for k, v in opciones.items() if v is not None}
        if nombre == "simulado":
            return AgenteLLM(cliente=ClienteSimulado(), **opciones)
        return AgenteLLM(**opciones)
    raise ValueError(f"jugador desconocido: {nombre!r} (opciones: {', '.join(TODOS)})")
