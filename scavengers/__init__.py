"""SCAVENGERS: un ecosistema simulado con una criatura de necesidades ocultas.

Etapa 1 del MVP: el simulador, sin LLM.
"""

from .config import TICKS_POR_DIA, TICKS_POR_HORA, Config
from .criatura import Criatura, Modo
from .mundo import Mundo
from .perturbaciones import Perturbacion, ola_de_calor
from .simulacion import Simulacion
from .zonas import Nivel

__all__ = [
    "Config", "Criatura", "Modo", "Mundo", "Nivel", "Perturbacion", "Simulacion",
    "TICKS_POR_DIA", "TICKS_POR_HORA", "ola_de_calor",
]
__version__ = "0.1.0"
