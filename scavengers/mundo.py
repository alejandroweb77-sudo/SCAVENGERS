"""El terrario: una placa 2D con comida, sal, desechos, temperatura y luz.

El mundo evoluciona solo. Las intervenciones (poner comida, ajustar sal o
temperatura, cambiar la luz, limpiar) están acá porque cambian el mundo, pero
sus límites de uso por agente, el costo en tokens y las reglas automáticas
llegan en etapas siguientes.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .config import TICKS_POR_HORA, TICKS_POR_DIA, Config
from .zonas import Nivel, SeguidorZona

MODOS_LUZ = ("normal", "encendida", "apagada")


def media_3x3(campo: np.ndarray) -> np.ndarray:
    """Promedio de cada celda con sus 8 vecinas. Bordes sin flujo hacia afuera."""
    # Suma separable (filas y después columnas), repitiendo el borde.
    v = campo.copy()
    v[1:] += campo[:-1]
    v[:-1] += campo[1:]
    v[0] += campo[0]
    v[-1] += campo[-1]
    h = v.copy()
    h[:, 1:] += v[:, :-1]
    h[:, :-1] += v[:, 1:]
    h[:, 0] += v[:, 0]
    h[:, -1] += v[:, -1]
    return h / 9.0


def difundir(campo: np.ndarray, tasa: float) -> np.ndarray:
    return campo + tasa * (media_3x3(campo) - campo)


def ruido_suave(rng: np.random.Generator, lado: int, celdas: int = 4, pasadas: int = 6) -> np.ndarray:
    """Mapa suave entre 0 y 1: pocos valores al azar, agrandados y difuminados."""
    base = rng.random((celdas, celdas))
    rep = lado // celdas
    mapa = np.kron(base, np.ones((rep, rep)))
    for _ in range(pasadas):
        mapa = media_3x3(mapa)
    mapa -= mapa.min()
    rango = mapa.max()
    return mapa / rango if rango > 0 else np.full_like(mapa, 0.5)


@dataclass
class EfectoPendiente:
    """Algo que el agente hizo y todavía no llegó (diseño: efectos pendientes)."""

    tick_listo: int
    tipo: str
    datos: dict

    def describir(self) -> str:
        return f"{self.tipo} {self.datos} listo en el tick {self.tick_listo}"


class Mundo:
    def __init__(self, config: Config, rng: np.random.Generator):
        self.cfg = config
        n = config.lado
        self.fertilidad = ruido_suave(rng, n)
        capacidad = self.capacidad()
        self.comida = capacidad * (0.3 + 0.4 * rng.random((n, n)))
        self.sal_base = 0.3 + 0.3 * ruido_suave(rng, n)
        self.sal = self.sal_base.copy()
        self.desechos = np.zeros((n, n))
        self.modo_luz = "normal"
        self.temp_ajuste = 0.0       # lo que puso el agente (calefacción / frío)
        self.temp_extra = 0.0        # lo que suman las perturbaciones (ola de calor)
        self.temperatura = config.temp_noche
        self.luz = 0.0
        self.ticks_sin_oscuridad = 0
        self.ticks_sin_luz = 0
        self.pendientes: list[EfectoPendiente] = []
        self.seguidores = {
            "comida": SeguidorZona(config.zona_comida, config.histeresis),
            "sal": SeguidorZona(config.zona_sal, config.histeresis),
            "temperatura": SeguidorZona(config.zona_temperatura, config.histeresis_temperatura),
            "desechos": SeguidorZona(config.zona_desechos, config.histeresis),
            "luz": SeguidorZona(config.zona_luz, 0.5),
        }

    # ------------------------------------------------------------------ helpers
    def capacidad(self) -> np.ndarray:
        c = self.cfg
        return c.comida_capacidad_min + (c.comida_capacidad_max - c.comida_capacidad_min) * self.fertilidad

    def es_de_dia(self, tick: int) -> bool:
        hora = (tick % TICKS_POR_DIA) / TICKS_POR_HORA
        return self.cfg.hora_amanecer <= hora < self.cfg.hora_anochecer

    def luz_en(self, tick: int) -> float:
        if self.modo_luz == "encendida":
            return 1.0
        if self.modo_luz == "apagada":
            return 0.0
        return 1.0 if self.es_de_dia(tick) else 0.0

    def sector_de(self, x: float, y: float) -> tuple[int, int]:
        s = self.cfg.lado_sector
        return int(x) // s, int(y) // s

    def rebanada_sector(self, sx: int, sy: int) -> tuple[slice, slice]:
        """Índices [fila, columna] = [y, x] de un sector."""
        s = self.cfg.lado_sector
        return slice(sy * s, (sy + 1) * s), slice(sx * s, (sx + 1) * s)

    def medias_por_sector(self, campo: np.ndarray) -> np.ndarray:
        s = self.cfg.lado_sector
        k = self.cfg.lado // s
        return campo.reshape(k, s, k, s).mean(axis=(1, 3))

    # ------------------------------------------------------------------ dinámica
    def paso(self, tick: int) -> list[str]:
        """Avanza un tick. Devuelve descripciones de efectos que llegaron."""
        c = self.cfg
        self.luz = self.luz_en(tick)

        # Contadores para la zona de luz: horas seguidas sin oscuridad o sin luz.
        if self.luz > 0:
            self.ticks_sin_oscuridad += 1
            self.ticks_sin_luz = 0
        else:
            self.ticks_sin_luz += 1
            self.ticks_sin_oscuridad = 0

        # Temperatura: sigue a la luz con retraso, más ajustes y olas de calor.
        objetivo = (c.temp_dia if self.luz > 0 else c.temp_noche) + self.temp_ajuste + self.temp_extra
        self.temperatura += (objetivo - self.temperatura) / c.temp_inercia

        # Comida: crecimiento logístico con luz, muerte por calor, rebrote desde bordes.
        cap = self.capacidad()
        crec = c.comida_crecimiento * self.luz * self.comida * (1.0 - self.comida / cap)
        self.comida += crec
        if self.temperatura > 25.0:
            muerta = self.comida * min(1.0, c.comida_muerte_calor * (self.temperatura - 25.0))
            self.comida -= muerta
            self.desechos += c.comida_muerta_a_desecho * muerta
        if self.luz > 0:
            borde = np.zeros_like(self.comida, dtype=bool)
            borde[0, :] = borde[-1, :] = borde[:, 0] = borde[:, -1] = True
            casi_vacio = borde & (self.comida < 0.05)
            self.comida[casi_vacio] += c.comida_brote_bordes
        self.comida = np.clip(difundir(self.comida, c.comida_difusion), 0.0, 1.0)

        # Sal: se difunde; sube con el calor (evaporación); vuelve lento a su base.
        if self.temperatura > 22.0:
            self.sal *= 1.0 + c.sal_evaporacion * (self.temperatura - 22.0)
        self.sal += c.sal_retorno * (self.sal_base - self.sal)
        self.sal = np.clip(difundir(self.sal, c.sal_difusion), 0.0, 1.0)

        # Desechos: se degradan lento.
        self.desechos = np.clip(self.desechos * (1.0 - c.desecho_degradacion), 0.0, 1.0)

        # Efectos pendientes de intervenciones.
        llegaron = []
        quedan = []
        for ef in self.pendientes:
            if tick >= ef.tick_listo:
                self._aplicar_pendiente(ef)
                llegaron.append(ef.describir())
            else:
                quedan.append(ef)
        self.pendientes = quedan
        return llegaron

    def _aplicar_pendiente(self, ef: EfectoPendiente) -> None:
        if ef.tipo == "comida":
            x, y, cantidad = ef.datos["x"], ef.datos["y"], ef.datos["cantidad"]
            n = self.cfg.lado
            ys = slice(max(0, y - 1), min(n, y + 2))
            xs = slice(max(0, x - 1), min(n, x + 2))
            self.comida[ys, xs] = np.clip(self.comida[ys, xs] + cantidad, 0.0, 1.0)
        elif ef.tipo == "sal":
            ys, xs = self.rebanada_sector(ef.datos["sx"], ef.datos["sy"])
            self.sal[ys, xs] = np.clip(self.sal[ys, xs] + ef.datos["delta"], 0.0, 1.0)

    # ------------------------------------------------------------------ zonas
    def indicadores(self) -> dict[str, float]:
        """Un número por variable, el que se compara con las bandas de zona.

        - comida: el sector cuya media queda más cerca de la banda segura
          (la tabla del diseño dice "0,2 a 0,8 en algún sector"). Si no queda
          comida en ninguna celda, vale 0.
        - sal: media de la placa.
        - temperatura: global.
        - desechos: el peor sector.
        - luz: horas seguidas sin oscuridad o sin luz, la mayor.
        """
        lo, hi = self.cfg.zona_comida.seguro
        medias = self.medias_por_sector(self.comida).ravel()
        if self.comida.max() < 0.01:
            comida = 0.0
        else:
            distancia = np.maximum(lo - medias, 0) + np.maximum(medias - hi, 0)
            comida = float(medias[int(np.argmin(distancia))])
        return {
            "comida": comida,
            "sal": float(self.sal.mean()),
            "temperatura": float(self.temperatura),
            "desechos": float(self.medias_por_sector(self.desechos).max()),
            "luz": max(self.ticks_sin_oscuridad, self.ticks_sin_luz) / TICKS_POR_HORA,
        }

    def actualizar_zonas(self) -> tuple[dict[str, Nivel], list[str]]:
        """Devuelve el nivel de cada variable y cuáles cambiaron de zona."""
        niveles, cambios = {}, []
        self.ultimos_indicadores = self.indicadores()
        for nombre, valor in self.ultimos_indicadores.items():
            nivel, cambio = self.seguidores[nombre].actualizar(valor)
            niveles[nombre] = nivel
            if cambio:
                cambios.append(nombre)
        return niveles, cambios

    # ------------------------------------------------------------------ intervenciones
    def poner_comida(self, tick: int, x: int, y: int, cantidad: float) -> dict:
        """Siembra bacterias en (x, y) y alrededor. Máximo 0,3; madura en 2 h."""
        n = self.cfg.lado
        if not (0 <= x < n and 0 <= y < n):
            raise ValueError(f"celda fuera de la placa: ({x}, {y})")
        cantidad = float(np.clip(cantidad, 0.0, 0.3))
        ef = EfectoPendiente(tick + 2 * TICKS_POR_HORA, "comida", {"x": x, "y": y, "cantidad": cantidad})
        self.pendientes.append(ef)
        return {"accion": "poner_comida", "tamano": cantidad, "listo_en_ticks": 2 * TICKS_POR_HORA}

    def ajustar_sal(self, tick: int, sx: int, sy: int, delta: float) -> dict:
        """Agrega o diluye sal en un sector. Máximo ±0,1; llega en 30 min."""
        k = self.cfg.lado // self.cfg.lado_sector
        if not (0 <= sx < k and 0 <= sy < k):
            raise ValueError(f"sector fuera de la placa: ({sx}, {sy})")
        delta = float(np.clip(delta, -0.1, 0.1))
        ef = EfectoPendiente(tick + 30, "sal", {"sx": sx, "sy": sy, "delta": delta})
        self.pendientes.append(ef)
        return {"accion": "ajustar_sal", "tamano": abs(delta), "listo_en_ticks": 30}

    def ajustar_temperatura(self, delta: float) -> dict:
        """Calefacción o frío. Máximo ±2 °C por acción; tarda en llegar."""
        delta = float(np.clip(delta, -2.0, 2.0))
        tope = self.cfg.temp_max_ajuste_total
        antes = self.temp_ajuste
        self.temp_ajuste = float(np.clip(self.temp_ajuste + delta, -tope, tope))
        real = self.temp_ajuste - antes
        # La temperatura recorre ~63 % del cambio en `temp_inercia` ticks.
        return {"accion": "ajustar_temperatura", "tamano": abs(real) / 2.0,
                "listo_en_ticks": int(self.cfg.temp_inercia * 3)}

    def poner_luz(self, modo: str) -> dict:
        if modo not in MODOS_LUZ:
            raise ValueError(f"modo de luz desconocido: {modo!r} (opciones: {MODOS_LUZ})")
        cambio = modo != self.modo_luz
        self.modo_luz = modo
        return {"accion": "luz", "tamano": 1.0 if cambio else 0.0, "listo_en_ticks": 0}

    def limpiar(self, sx: int, sy: int) -> dict:
        """Saca el 80 % de los desechos de un sector."""
        k = self.cfg.lado // self.cfg.lado_sector
        if not (0 <= sx < k and 0 <= sy < k):
            raise ValueError(f"sector fuera de la placa: ({sx}, {sy})")
        ys, xs = self.rebanada_sector(sx, sy)
        sacado = float(self.desechos[ys, xs].sum() * 0.8)
        self.desechos[ys, xs] *= 0.2
        return {"accion": "limpiar", "tamano": min(1.0, sacado / 10.0), "listo_en_ticks": 0}
