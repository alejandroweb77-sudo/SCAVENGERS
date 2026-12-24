"""El mundo de la colonia fija: hidras verdes (Hydra viridissima) con algas Chlorella adentro.

Un pólipo de agua dulce de ~1 cm, carnívoro: caza presas chicas con los tentáculos (aquí,
nauplios de Artemia que pone el cuidador). Vive pegado al fondo por el disco basal y se mueve
muy despacio, deslizándose o dando volteretas. En sus células del endodermo lleva miles de
algas Chlorella (la cepa A99, cercana a C. variabilis) que con luz le pasan maltosa; a cambio,
el alga toma el nitrógeno de la hidra y fuera de ella no crece (Hamada y otros 2018, eLife
7:e35122). Las hidras con simbiontes crecen más rápido que las que no los tienen.

Cómo entra en el modelo: con luz, las algas pagan una parte del gasto de la hidra (carbono que
no sale de su reserva: no suelta amonio ni gasta oxígeno del agua, porque el oxígeno de las
algas se usa adentro). La parte es ``hidra_foto`` del gasto con luz plena en el fondo: un
supuesto, porque la literatura muestra el efecto (más crecimiento, más aguante sin comer con
luz) pero no da un número para esta especie. Sin presas igual pasa hambre: la reserva baja más
despacio de día. Cuántas algas hay en el agua (las Chlorella libres) le quita luz.
"""

from __future__ import annotations

from .criatura import Criatura, Modo
from .mundo import Mundo


class Hidra(Criatura):
    @property
    def rasgos(self) -> dict[str, float]:
        r = dict(super().rasgos)
        # Casi quieta: se desliza unos milímetros por hora (los genes la hacen algo más o menos ágil).
        r["velocidad"] *= self.cfg.hidra_velocidad / self.cfg.velocidad
        r["metabolismo"] *= self.cfg.hidra_metabolismo     # un pólipo quieto gasta poco
        return r

    @property
    def ideal_sal(self) -> float:
        """El gen de la sal se pensó para agua salobre (g/kg sobre 10); en agua dulce corre su
        ideal en la misma proporción de su escala."""
        c = self.cfg
        return (c.sal_isosmotica + self.genoma["sal"] * c.sal_escala / 20.0) / c.sal_escala

    def luz_local(self, mundo: Mundo) -> float:
        """Luz que le llega en el fondo de su celda (relativa a la del agua de 2 cm), con la
        sombra de las Chlorella libres que tiene encima."""
        fila, col = self.celda()
        fondo = getattr(mundo, "_luz_fondo", None)
        fondo = float((fondo if fondo is not None else mundo.luz_fondo())[fila, col])
        algas = float(mundo.chlorella[:, fila, col].sum())
        return mundo.luz * min(1.0, fondo) / (1.0 + 0.6 * algas)

    def _ayuda_fotosintesis(self, mundo: Mundo, fila: int, col: int, gasto: float) -> float:
        if mundo.luz <= 0:
            return 0.0
        return min(gasto, self.cfg.hidra_foto * self.luz_local(mundo) * gasto)

    def paso(self, mundo: Mundo, tick: int, vecinas=None) -> dict:
        obs = super().paso(mundo, tick, vecinas)
        if self.viva and self.modo == Modo.AVANZAR:
            # Casi siempre queda pegada al fondo con los tentáculos extendidos, esperando presas;
            # con hambre se cambia de lugar más seguido.
            quieta = 0.97 if self.energia > 0.3 else 0.85
            if self.rng.random() < quieta:
                self.modo = Modo.PAUSA
                self.ticks_en_modo = int(self.rng.integers(60, 360))
                obs["modo"] = self.modo.value
        return obs
