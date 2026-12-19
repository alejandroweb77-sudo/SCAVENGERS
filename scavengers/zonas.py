"""Zonas seguro / riesgo / colapso, con histéresis."""

from __future__ import annotations

from enum import IntEnum

from .config import Zona


class Nivel(IntEnum):
    SEGURO = 0
    RIESGO = 1
    COLAPSO = 2

    def __str__(self) -> str:  # "seguro", "riesgo", "colapso"
        return self.name.lower()


def clasificar(valor: float, zona: Zona, margen: float = 0.0) -> Nivel:
    """Clasifica ``valor``. Con ``margen`` > 0 las bandas buenas se achican."""
    s_lo, s_hi = zona.seguro
    l_lo, l_hi = zona.limite
    if s_lo + margen <= valor <= s_hi - margen:
        return Nivel.SEGURO
    if l_lo + margen <= valor <= l_hi - margen:
        return Nivel.RIESGO
    return Nivel.COLAPSO


class SeguidorZona:
    """Recuerda la zona de una variable y aplica histéresis.

    Empeorar es inmediato. Para mejorar de zona, el valor tiene que entrar
    en la banda mejor por al menos ``margen``. Así no salta de zona en zona
    cuando el valor anda cerca de un límite.
    """

    def __init__(self, zona: Zona, margen: float):
        self.zona = zona
        self.margen = margen
        self.nivel: Nivel | None = None

    def actualizar(self, valor: float) -> tuple[Nivel, bool]:
        """Devuelve (nivel actual, si cambió)."""
        crudo = clasificar(valor, self.zona)
        if self.nivel is None:
            self.nivel = crudo
            return crudo, False
        anterior = self.nivel
        if crudo > anterior:
            self.nivel = crudo
        elif crudo < anterior:
            ajustado = clasificar(valor, self.zona, self.margen)
            if ajustado < anterior:
                self.nivel = ajustado
        return self.nivel, self.nivel != anterior
