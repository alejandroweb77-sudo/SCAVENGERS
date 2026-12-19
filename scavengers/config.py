"""Parámetros del simulador.

Todos los números son valores de arranque para ajustar, no datos biológicos
(ver el documento de diseño). Están juntos acá para poder calibrarlos sin
tocar la lógica.
"""

from __future__ import annotations

from dataclasses import dataclass, field

TICKS_POR_HORA = 60          # 1 tick = 1 minuto de juego
TICKS_POR_DIA = 24 * TICKS_POR_HORA  # 1.440


@dataclass(frozen=True)
class Zona:
    """Bandas de una variable del ambiente.

    ``seguro`` es el intervalo cómodo. Fuera de ``limite`` hay colapso.
    Entre los dos hay riesgo.
    """

    seguro: tuple[float, float]
    limite: tuple[float, float]


@dataclass
class Config:
    # --- Grilla -----------------------------------------------------------
    lado: int = 32                 # grilla de 32×32 celdas
    lado_sector: int = 8           # sectores de 8×8 → 4×4 = 16 sectores

    # --- Luz ----------------------------------------------------------------
    hora_amanecer: int = 6
    hora_anochecer: int = 18

    # --- Temperatura (global, °C) -------------------------------------------
    temp_noche: float = 19.0
    temp_dia: float = 21.0
    temp_inercia: float = 120.0    # ticks: cuánto tarda en seguir a su objetivo
    temp_max_ajuste_total: float = 8.0  # tope del ajuste acumulado del agente

    # --- Comida (bacterias) ---------------------------------------------------
    comida_crecimiento: float = 0.0015  # tasa logística por tick con luz plena
    comida_capacidad_min: float = 0.1  # capacidad de carga en zonas pobres
    comida_capacidad_max: float = 0.75  # capacidad de carga en zonas fértiles
    comida_difusion: float = 0.01
    comida_brote_bordes: float = 0.0004  # rebrote desde los bordes si casi no hay
    comida_muerte_calor: float = 0.0015  # por tick y por °C sobre 25
    comida_muerta_a_desecho: float = 0.5

    # --- Sal ---------------------------------------------------------------------
    sal_difusion: float = 0.02
    sal_evaporacion: float = 0.00001   # por tick y por °C sobre 22, proporcional a la sal
    sal_retorno: float = 0.0002        # vuelve sola hacia su mapa de base (vida media ≈ 58 h)

    # --- Desechos ------------------------------------------------------------------
    desecho_degradacion: float = 0.0006  # vida media ≈ 19 h
    desecho_por_comida: float = 0.15     # fracción de lo comido que vuelve como desecho

    # --- Zonas (umbrales de la tabla del diseño) -----------------------------------
    # Comida: colapso solo si no queda nada en toda la placa (el indicador vale 0).
    zona_comida: Zona = field(default_factory=lambda: Zona((0.2, 0.8), (0.005, 1.01)))
    zona_sal: Zona = field(default_factory=lambda: Zona((0.3, 0.6), (0.15, 0.8)))
    zona_temperatura: Zona = field(default_factory=lambda: Zona((18.0, 22.0), (15.0, 25.0)))
    zona_desechos: Zona = field(default_factory=lambda: Zona((-1.0, 0.3), (-1.0, 0.6)))
    # Luz: horas seguidas sin oscuridad (o sin luz). Seguro < 24 h, riesgo < 48 h.
    zona_luz: Zona = field(default_factory=lambda: Zona((-1.0, 24.0), (-1.0, 48.0)))
    histeresis: float = 0.02
    histeresis_temperatura: float = 0.3

    # --- Perturbaciones -------------------------------------------------------------
    perturbaciones: bool = True
    dias_entre_perturbaciones: tuple[float, float] = (2.5, 5.0)

    # --- Criatura ---------------------------------------------------------------------
    velocidad: float = 0.12          # celdas por tick al avanzar
    velocidad_lenta: float = 0.06    # con energía > 0.85 (sobrealimentada)
    tasa_comer: float = 0.003        # energía por tick = tasa × comida de la celda × apetito
    ideal_energia: float = 0.7
    ideal_sal: float = 0.5
    ideal_cansancio: float = 0.2
    ideal_estres: float = 0.1
    ganancia_quimiotaxis: float = 25.0  # cuánto pesa el gradiente en la prob. de girar
    ventana_gradiente: int = 8          # ticks hacia atrás para medir la tasa de cambio
    respawn_ticks: int = TICKS_POR_DIA  # mundo perpetuo: otra criatura a las 24 h

    # --- Registro de conducta observable ------------------------------------------------
    historial_conducta_ticks: int = 3 * TICKS_POR_DIA
