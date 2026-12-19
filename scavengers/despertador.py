"""Cuándo se despierta el agente.

La simulación corre sin LLM. El agente se despierta si:

- una variable del ambiente cambia de zona (con histéresis);
- la conducta cruza un umbral observable: giros más de 2× su promedio
  durante 1 h, quieta más de 3 h de día, no respondió a un toque, escapes
  repetidos;
- toca el chequeo periódico (cada 12 h de juego);
- llega la hora que el agente pidió con ``esperar(hasta)``.

Topes: como máximo un despertar por hora de juego (los motivos se juntan en
un mensaje) y un máximo por día (3 por defecto; ``maximo_por_dia``). Todos los
despertares cuentan para el tope, también el chequeo periódico. Cuando se
agota, los eventos no se pierden ni los atiende nadie más que las reglas
automáticas del agente: quedan esperando y llegan juntos en el primer
despertar del día siguiente, marcados con cuántas horas hace que pasaron.

Con una colonia, cada criatura tiene su propio seguimiento de conducta y el
motivo dice cuál fue ("criatura 2: gira mucho más que su promedio").

Regla importante: los disparadores de conducta usan solo lo observable
(``sim.conductas`` y las zonas), nunca el estado oculto. Si no, el disparo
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
    maximo_por_dia: int = 3
    factor_giros: float = 2.0
    minimo_giros_hora: int = 4      # para no despertar por 1 giro contra un promedio bajísimo
    horas_quieta: float = 3.0
    escapes_por_hora: int = 3


class _Seguimiento:
    """Sumas corridas de la conducta observable de una criatura."""

    def __init__(self):
        self.activo: dict[str, bool] = {}      # disparadores por flanco: avisan al empezar
        self.modo_previo: str | None = None
        self.hora: deque[tuple[int, int]] = deque(maxlen=TICKS_POR_HORA)
        self.giros_hora = 0
        self.escapes_hora = 0
        self.largo: deque[tuple[int, int]] = deque(maxlen=3 * TICKS_POR_DIA)
        self.giros_largo = 0
        self.vivos_largo = 0
        self.racha_quieta = 0

    def flanco(self, nombre: str, condicion: bool) -> bool:
        antes = self.activo.get(nombre, False)
        self.activo[nombre] = condicion
        return condicion and not antes

    def revisar(self, obs: dict, cfg: "ConfigDespertador", de_dia: bool) -> list[str]:
        vivo = obs["modo"] is not None
        giro = 1 if obs["giro"] else 0
        escape = 1 if (obs["modo"] == "escapar" and self.modo_previo != "escapar") else 0
        self.modo_previo = obs["modo"]

        if len(self.hora) == self.hora.maxlen:
            g, e = self.hora[0]
            self.giros_hora -= g
            self.escapes_hora -= e
        self.hora.append((giro, escape))
        self.giros_hora += giro
        self.escapes_hora += escape

        if len(self.largo) == self.largo.maxlen:
            g, v = self.largo[0]
            self.giros_largo -= g
            self.vivos_largo -= v
        self.largo.append((giro, int(vivo)))
        self.giros_largo += giro
        self.vivos_largo += int(vivo)

        self.racha_quieta = self.racha_quieta + 1 if obs["modo"] in QUIETOS else 0

        motivos = []
        if len(self.hora) < TICKS_POR_HORA:
            return motivos
        promedio = self.giros_largo / (self.vivos_largo / TICKS_POR_HORA) if self.vivos_largo else 0.0
        mucho_giro = (self.giros_hora >= cfg.minimo_giros_hora
                      and self.giros_hora > cfg.factor_giros * promedio)
        if self.flanco("giros", mucho_giro):
            motivos.append("gira mucho más que su promedio")
        quieta = self.racha_quieta >= cfg.horas_quieta * TICKS_POR_HORA and de_dia
        if self.flanco("quieta", quieta):
            motivos.append(f"quieta más de {cfg.horas_quieta:g} h de día")
        if self.flanco("escapes", self.escapes_hora >= cfg.escapes_por_hora):
            motivos.append("escapa una y otra vez")
        return motivos


class Despertador:
    def __init__(self, config: ConfigDespertador | None = None):
        self.cfg = config or ConfigDespertador()
        self.pedido: int | None = None          # tick pedido con esperar(hasta)
        self.ultimo: int | None = None          # tick del último despertar
        self.por_dia: dict[int, int] = {}
        self.pendientes: dict[str, int] = {}    # motivo → tick en que pasó, mientras hay tope
        self._toques_vistos = 0
        self._seguimientos: dict[int, _Seguimiento] = {}   # por número (id) de criatura

    # ------------------------------------------------------------------ disparadores
    def _conducta(self, sim: Simulacion) -> list[str]:
        """Solo mira lo observable del último tick de cada criatura y la hora.

        Lleva sumas corridas para no recorrer el historial en cada tick.
        """
        de_dia = sim.mundo.es_de_dia(sim.tick)
        varias = len(sim.criaturas) > 1 or getattr(sim.cfg, "reproduccion", False)
        motivos = []
        presentes = set()
        for c in sim.criaturas:
            presentes.add(c.id)
            if not c.conducta:
                continue
            seg = self._seguimientos.get(c.id)
            if seg is None:
                seg = self._seguimientos[c.id] = _Seguimiento()
            for m in seg.revisar(c.conducta[-1], self.cfg, de_dia):
                motivos.append(f"criatura {c.id}: {m}" if varias else m)
        if len(self._seguimientos) > len(presentes):
            self._seguimientos = {k: v for k, v in self._seguimientos.items() if k in presentes}
        return motivos

    def _toque(self, sim: Simulacion) -> list[str]:
        nuevas = sim.acciones[self._toques_vistos:]
        self._toques_vistos = len(sim.acciones)
        nuevos = [a for a in nuevas if a["accion"] == "tocar_suave"
                  and a.get("respuesta") in ("no responde", "casi no responde")]
        if not nuevos:
            return []
        if sim.n_criaturas == 1 and not getattr(sim.cfg, "reproduccion", False):
            return ["no respondió al toque"]
        return [f"criatura {a.get('id', a.get('criatura', 0) + 1)}: no respondió al toque" for a in nuevos]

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
