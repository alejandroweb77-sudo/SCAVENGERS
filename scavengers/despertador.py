"""Cuándo se despierta el agente.

La simulación corre sin LLM. El agente se despierta si:

- una variable del ambiente cambia de zona (con histéresis);
- la conducta cruza un umbral observable: giros más de 2× su promedio
  durante 1 h, quieta más de 3 h de día, no respondió a un toque, escapes
  repetidos;
- toca el chequeo periódico (cada 12 h de juego);
- llega la hora que el agente pidió con ``esperar(hasta)``.

Topes: como máximo un despertar por hora de juego (los motivos se juntan en
un mensaje) y un máximo por día (16 por defecto; ``maximo_por_dia``). Todos los
despertares cuentan para el tope, también el chequeo periódico. Cuando se
agota, los eventos no se pierden ni los atiende nadie más que las reglas
automáticas del agente: quedan esperando y llegan juntos en el primer
despertar del día siguiente, marcados con cuántas horas hace que pasaron.

Regla importante: los disparadores de conducta usan solo lo observable
(``sim.conducta`` y las zonas), nunca el estado oculto. Si no, el disparo
mismo le contaría al agente lo que tiene que adivinar.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from .config import TICKS_POR_HORA, TICKS_POR_DIA
from .criatura import MODOS_QUIETOS
from .simulacion import Simulacion

QUIETOS = {m.value for m in MODOS_QUIETOS} | {None}


@dataclass
class ConfigDespertador:
    periodo: int = 12 * TICKS_POR_HORA
    minimo_entre: int = TICKS_POR_HORA
    maximo_por_dia: int = 16
    factor_giros: float = 2.0
    minimo_giros_hora: int = 4      # para no despertar por 1 giro contra un promedio bajísimo
    horas_quieta: float = 3.0
    escapes_por_hora: int = 3


class Despertador:
    def __init__(self, config: ConfigDespertador | None = None):
        self.cfg = config or ConfigDespertador()
        self.pedido: int | None = None          # tick pedido con esperar(hasta)
        self.ultimo: int | None = None          # tick del último despertar
        self.por_dia: dict[int, int] = {}
        self.pendientes: dict[str, int] = {}    # motivo → tick en que pasó, mientras hay tope
        self._activo: dict[str, bool] = {}      # disparadores por flanco: avisan al empezar
        self._toques_vistos = 0
        self._modo_previo: str | None = None
        self._hora: deque[tuple[int, int]] = deque(maxlen=TICKS_POR_HORA)
        self._giros_hora = 0
        self._escapes_hora = 0
        self._largo: deque[tuple[int, int]] = deque(maxlen=3 * TICKS_POR_DIA)
        self._giros_largo = 0
        self._vivos_largo = 0
        self._racha_quieta = 0

    # ------------------------------------------------------------------ disparadores
    def _flanco(self, nombre: str, condicion: bool) -> bool:
        antes = self._activo.get(nombre, False)
        self._activo[nombre] = condicion
        return condicion and not antes

    def _conducta(self, sim: Simulacion) -> list[str]:
        """Solo mira lo observable del último tick (``sim.conducta[-1]``) y la hora.

        Lleva sumas corridas para no recorrer el historial en cada tick.
        """
        if not sim.conducta:
            return []
        obs = sim.conducta[-1]
        vivo = obs["modo"] is not None
        giro = 1 if obs["giro"] else 0
        escape = 1 if (obs["modo"] == "escapar" and self._modo_previo != "escapar") else 0
        self._modo_previo = obs["modo"]

        if len(self._hora) == self._hora.maxlen:
            g, e = self._hora[0]
            self._giros_hora -= g
            self._escapes_hora -= e
        self._hora.append((giro, escape))
        self._giros_hora += giro
        self._escapes_hora += escape

        if len(self._largo) == self._largo.maxlen:
            g, v = self._largo[0]
            self._giros_largo -= g
            self._vivos_largo -= v
        self._largo.append((giro, int(vivo)))
        self._giros_largo += giro
        self._vivos_largo += int(vivo)

        self._racha_quieta = self._racha_quieta + 1 if obs["modo"] in QUIETOS else 0

        motivos = []
        if len(self._hora) < TICKS_POR_HORA:
            return motivos
        promedio = self._giros_largo / (self._vivos_largo / TICKS_POR_HORA) if self._vivos_largo else 0.0
        mucho_giro = (self._giros_hora >= self.cfg.minimo_giros_hora
                      and self._giros_hora > self.cfg.factor_giros * promedio)
        if self._flanco("giros", mucho_giro):
            motivos.append("gira mucho más que su promedio")
        quieta = (self._racha_quieta >= self.cfg.horas_quieta * TICKS_POR_HORA
                  and sim.mundo.es_de_dia(sim.tick))
        if self._flanco("quieta", quieta):
            motivos.append(f"quieta más de {self.cfg.horas_quieta:g} h de día")
        if self._flanco("escapes", self._escapes_hora >= self.cfg.escapes_por_hora):
            motivos.append("escapa una y otra vez")
        return motivos

    def _toque(self, sim: Simulacion) -> list[str]:
        nuevas = sim.acciones[self._toques_vistos:]
        self._toques_vistos = len(sim.acciones)
        nuevos = [a for a in nuevas if a["accion"] == "tocar_suave"]
        if any(t.get("respuesta") in ("no responde", "casi no responde") for t in nuevos):
            return ["no respondió al toque"]
        return []

    # ------------------------------------------------------------------ revisar
    def revisar(self, sim: Simulacion, eventos: list[dict]) -> list[str] | None:
        """Llamar una vez por tick con los eventos de ese tick.

        Devuelve la lista de motivos si el agente se despierta ahora, o None.
        """
        t = sim.tick
        motivos: list[str] = []
        if t == 0:
            motivos.append("inicio de la partida")
        motivos += [f"cambió de zona: {e['detalle']}" for e in eventos if e["tipo"] == "cambio_de_zona"]
        motivos += self._conducta(sim)
        motivos += self._toque(sim)
        if t > 0 and t % self.cfg.periodo == 0:
            motivos.append("chequeo periódico")
        if self.pedido is not None and t >= self.pedido:
            motivos.append("la hora que pediste")
            self.pedido = None

        for m in motivos:
            self.pendientes.setdefault(m, t)   # se guarda cuándo pasó por primera vez
        if not self.pendientes:
            return None
        if self.ultimo is not None and t - self.ultimo < self.cfg.minimo_entre:
            return None
        if self.restantes_hoy(t) <= 0:
            return None   # tope del día: los motivos esperan al primer despertar de mañana
        dia = t // TICKS_POR_DIA
        self.ultimo = t
        self.por_dia[dia] = self.por_dia.get(dia, 0) + 1
        salida = [m if t - desde < TICKS_POR_HORA else f"{m} (hace {(t - desde) / TICKS_POR_HORA:.0f} h)"
                  for m, desde in self.pendientes.items()]
        self.pendientes = {}
        return salida

    def restantes_hoy(self, tick: int) -> int:
        """Despertares que quedan en el día de juego de ``tick``."""
        return max(0, self.cfg.maximo_por_dia - self.por_dia.get(tick // TICKS_POR_DIA, 0))

    def pedir(self, tick: int) -> None:
        self.pedido = tick
