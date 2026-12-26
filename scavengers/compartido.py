"""Un solo agente para todos los mundos: el cupo de despertares y el cuaderno compartido.

Con ``--agente-unico`` el mundo perpetuo crea un agente y lo comparte entre los
cuatro ecosistemas. El agente atiende un mundo por vez y:

- tiene un **cupo** de despertares por día de juego para repartir entre todos
  (12 por defecto), con al menos uno reservado para cada mundo;
- tiene un **tope de dólares** por día de juego para todos juntos;
- escribe en un **cuaderno**: una parte general (lo que sirve en cualquier
  mundo) más la bitácora de cada mundo, que es la de siempre.

"Día de juego" se cuenta en ticks desde que arrancó el proceso: los mundos
avanzan al mismo ritmo, así que el día es el mismo para todos aunque cada
ecosistema vaya por otro número de día.
"""

from __future__ import annotations

import threading
from collections import deque
from pathlib import Path

from .config import TICKS_POR_DIA

LARGO_CUADERNO = 1500


class Cupo:
    """Reparte los despertares del agente único entre los mundos."""

    def __init__(self, mundos: list[str], por_dia: int = 12, tope_usd_dia: float = 0.10,
                 ventana: int = TICKS_POR_DIA):
        if por_dia < len(mundos):
            raise ValueError(f"el cupo ({por_dia}) tiene que alcanzar para un despertar por mundo ({len(mundos)})")
        self.mundos = list(mundos)
        self.por_dia = int(por_dia)
        self.tope_usd_dia = float(tope_usd_dia)
        self.ventana = int(ventana)
        self._candado = threading.Lock()
        self._dados: deque[tuple[int, str, float]] = deque()   # (tick común, mundo, gasto antes)
        self.ocupado: str | None = None                          # qué mundo está atendiendo

    def _limpiar(self, tick: int) -> None:
        while self._dados and self._dados[0][0] <= tick - self.ventana:
            self._dados.popleft()

    def pedir(self, mundo: str, tick: int, gasto_usd: float) -> str:
        """``"si"`` (despierta y queda ocupado), ``"ocupado"`` (está con otro mundo: que espere)
        o ``"no"`` (sin cupo o sin plata en este día de juego)."""
        with self._candado:
            if self.ocupado is not None:
                return "ocupado"
            self._limpiar(tick)
            if self._dados and gasto_usd - self._dados[0][2] >= self.tope_usd_dia:
                return "no"
            atendidos = {m for _, m, _ in self._dados}
            # Lugares guardados para los mundos que todavía no tuvieron su despertar del día.
            reservados = sum(1 for m in self.mundos if m != mundo and m not in atendidos)
            if len(self._dados) + reservados >= self.por_dia:
                return "no"
            self._dados.append((tick, mundo, gasto_usd))
            self.ocupado = mundo
            return "si"

    def liberar(self) -> None:
        with self._candado:
            self.ocupado = None

    def restantes(self, mundo: str, tick: int) -> int:
        """Cuántos despertares puede tener todavía ``mundo`` en este día de juego."""
        with self._candado:
            self._limpiar(tick)
            atendidos = {m for _, m, _ in self._dados}
            reservados = sum(1 for m in self.mundos if m != mundo and m not in atendidos)
            return max(0, self.por_dia - len(self._dados) - reservados)

    def estado(self, tick: int) -> dict:
        with self._candado:
            self._limpiar(tick)
            usados = [m for _, m, _ in self._dados]
            return {"usados": len(usados), "cupo": self.por_dia,
                    "por_mundo": {m: usados.count(m) for m in self.mundos}}


class Cuaderno:
    """La parte general del cuaderno del agente único, guardada en un archivo de texto."""

    def __init__(self, carpeta: str | Path):
        self.ruta = Path(carpeta) / "cuaderno-general.txt"
        self.texto = self.ruta.read_text(encoding="utf-8") if self.ruta.exists() else ""

    def escribir(self, texto: str) -> dict:
        self.texto = str(texto)[:LARGO_CUADERNO]
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.ruta.with_suffix(".tmp")
        tmp.write_text(self.texto, encoding="utf-8")
        tmp.replace(self.ruta)
        return {"ok": True, "caracteres": len(self.texto)}
