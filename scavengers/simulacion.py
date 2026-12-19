"""La simulación completa: mundo + criatura + perturbaciones, sin LLM.

Determinista con semilla. Cada parte usa su propio generador al azar
(derivado de la semilla), así el calendario de perturbaciones y el mapa
inicial son los mismos para cualquier agente, intervenga o no.
"""

from __future__ import annotations

import pickle
from collections import deque
from pathlib import Path
from typing import Callable

import numpy as np

from . import perturbaciones as pert
from .config import TICKS_POR_HORA, TICKS_POR_DIA, Config
from .criatura import Criatura, Modo
from .mundo import Mundo
from .zonas import Nivel


class Simulacion:
    def __init__(
        self,
        semilla: int = 0,
        config: Config | None = None,
        extra: list[pert.Perturbacion] | None = None,
        reaparecer: bool = False,
    ):
        """
        semilla: fija el mapa, la criatura y el calendario de perturbaciones.
        extra: perturbaciones agregadas a mano (por ejemplo una ola de calor
            para una prueba), además de las del calendario.
        reaparecer: modo mundo perpetuo. Si la criatura muere, a las 24 h de
            juego aparece otra y sube el contador de generaciones.
        """
        self.cfg = config or Config()
        self.semilla = semilla
        ss = np.random.SeedSequence(semilla)
        rng_mundo, self._rng_criatura, rng_pert = (np.random.default_rng(s) for s in ss.spawn(3))
        self.mundo = Mundo(self.cfg, rng_mundo)
        self.criatura = Criatura(self.cfg, self._rng_criatura)
        self.perturbaciones = pert.calendario(self.cfg, rng_pert) + list(extra or [])
        self.reaparecer = reaparecer
        self.tick = 0
        self.generaciones = 1
        self.muertes: list[dict] = []
        self.eventos: list[dict] = []
        self.acciones: list[dict] = []
        self.conducta: deque[dict] = deque(maxlen=self.cfg.historial_conducta_ticks)
        self.ultimo_toque: str | None = None
        self._tick_reaparicion: int | None = None
        self.niveles, _ = self.mundo.actualizar_zonas()

    # ------------------------------------------------------------------ reloj
    @property
    def dia(self) -> int:
        return self.tick // TICKS_POR_DIA

    def hora_texto(self, tick: int | None = None) -> str:
        t = self.tick if tick is None else tick
        dia, resto = divmod(t, TICKS_POR_DIA)
        return f"día {dia} {resto // TICKS_POR_HORA:02d}:{resto % TICKS_POR_HORA:02d}"

    def _evento(self, tipo: str, detalle: str) -> None:
        self.eventos.append({"tick": self.tick, "hora": self.hora_texto(), "tipo": tipo, "detalle": detalle})

    # ------------------------------------------------------------------ avanzar
    def paso(self) -> list[dict]:
        """Avanza un tick (1 minuto de juego). Devuelve los eventos de este tick."""
        antes = len(self.eventos)
        for d in pert.aplicar(self.perturbaciones, self.mundo, self.tick):
            self._evento("perturbacion", d)
        for d in self.mundo.paso(self.tick):
            self._evento("efecto_listo", d)

        estaba_viva = self.criatura.viva
        obs = self.criatura.paso(self.mundo, self.tick)
        obs["tick"] = self.tick
        self.conducta.append(obs)
        if estaba_viva and not self.criatura.viva:
            self.muertes.append({"tick": self.tick, "generacion": self.criatura.generacion,
                                 "causa": self.criatura.causa_muerte})
            self._evento("muerte", f"generación {self.criatura.generacion}: {self.criatura.causa_muerte}")
            if self.reaparecer:
                self._tick_reaparicion = self.tick + self.cfg.respawn_ticks
        if self._tick_reaparicion is not None and self.tick >= self._tick_reaparicion:
            self.generaciones += 1
            self.criatura = Criatura(self.cfg, self._rng_criatura, generacion=self.generaciones)
            self.mundo.balance["n_entra_mg"] += self.criatura.nitrogeno_mg(self.mundo)  # trae su reserva
            self._tick_reaparicion = None
            self._evento("reaparicion", f"generación {self.generaciones}")

        self.niveles, cambios = self.mundo.actualizar_zonas()
        for nombre in cambios:
            self._evento("cambio_de_zona", f"{nombre}: {self.niveles[nombre]}")

        self.tick += 1
        return self.eventos[antes:]

    def correr(self, ticks: int, cada_tick: Callable[["Simulacion"], None] | None = None) -> None:
        """Corre ``ticks`` ticks. ``cada_tick`` se llama antes de cada uno
        (sirve para pruebas y estrategias fijas)."""
        for _ in range(ticks):
            if cada_tick is not None:
                cada_tick(self)
            self.paso()

    def correr_dias(self, dias: float, cada_tick: Callable[["Simulacion"], None] | None = None) -> None:
        self.correr(int(dias * TICKS_POR_DIA), cada_tick)

    # ------------------------------------------------------------------ intervenciones
    def _registrar(self, resultado: dict) -> dict:
        resultado = {"tick": self.tick, **resultado}
        self.acciones.append(resultado)
        self._evento("accion", f"{resultado['accion']} (tamaño {resultado['tamano']:.2f})")
        return resultado

    def poner_comida(self, x: int, y: int, cantidad: float) -> dict:
        return self._registrar({**self.mundo.poner_comida(self.tick, x, y, cantidad), "x": int(x), "y": int(y)})

    def ajustar_sal(self, sx: int, sy: int, delta: float) -> dict:
        return self._registrar({**self.mundo.ajustar_sal(self.tick, sx, sy, delta), "sector": [int(sx), int(sy)],
                                "delta": round(float(delta), 3)})

    def ajustar_temperatura(self, delta: float) -> dict:
        return self._registrar({**self.mundo.ajustar_temperatura(delta), "delta": round(float(delta), 2)})

    def luz(self, modo: str) -> dict:
        return self._registrar({**self.mundo.poner_luz(modo), "modo": modo})

    def limpiar(self, sx: int, sy: int) -> dict:
        resultado = {**self.mundo.limpiar(sx, sy), "sector": [int(sx), int(sy)]}
        if self.criatura.viva and self.mundo.sector_de(self.criatura.x, self.criatura.y) == (sx, sy):
            self.criatura.estres = min(1.0, self.criatura.estres + 0.1)  # limpiar cerca estresa
        return self._registrar(resultado)

    def cambiar_agua(self, fraccion: float) -> dict:
        return self._registrar({**self.mundo.cambiar_agua(fraccion), "fraccion": round(float(fraccion), 3)})

    def aireador(self, encendido: bool) -> dict:
        return self._registrar({**self.mundo.poner_aireador(encendido), "encendido": bool(encendido)})

    def tocar_suave(self) -> dict:
        respuesta = self.criatura.tocar_suave()
        self.ultimo_toque = respuesta
        return self._registrar({"accion": "tocar_suave", "tamano": 0.2, "listo_en_ticks": 1,
                                "respuesta": respuesta})

    # ------------------------------------------------------------------ lo que se ve
    def estado_oculto(self) -> dict:
        """Lo que ve el público, nunca el agente."""
        return {**self.criatura.estado_oculto(), "viva": self.criatura.viva,
                "modo": self.criatura.modo.value}

    def resumen_conducta(self, ventana_ticks: int = 2 * TICKS_POR_HORA) -> dict:
        """Lo observable de la criatura en una ventana: sin números ocultos.

        Porcentaje de tiempo en cada modo, giros por hora contra su propio
        promedio, distancia recorrida, si está sobre comida y cómo respondió
        al último toque.
        """
        hist = list(self.conducta)
        reciente = hist[-ventana_ticks:]
        vivos = [o for o in reciente if o["modo"] is not None]
        if not vivos:
            return {"ventana_horas": ventana_ticks / TICKS_POR_HORA, "sin_movimiento_visible": True}
        porcentajes = {m.value: 0.0 for m in Modo}
        for o in vivos:
            porcentajes[o["modo"]] += 100.0 / len(vivos)
        horas = len(vivos) / TICKS_POR_HORA
        giros_hora = sum(o["giro"] for o in vivos) / horas
        todos_vivos = [o for o in hist if o["modo"] is not None]
        promedio = sum(o["giro"] for o in todos_vivos) / (len(todos_vivos) / TICKS_POR_HORA)
        distancia = sum(
            float(np.hypot(b["x"] - a["x"], b["y"] - a["y"])) for a, b in zip(vivos, vivos[1:]))
        return {
            "ventana_horas": round(horas, 2),
            "porcentaje_por_modo": {k: round(v, 1) for k, v in porcentajes.items()},
            "giros_por_hora": round(giros_hora, 2),
            "giros_contra_su_promedio": round(giros_hora / promedio, 2) if promedio > 0 else None,
            "distancia_celdas": round(distancia, 2),
            "sobre_comida": vivos[-1]["sobre_comida"],
            "ultimo_toque": self.ultimo_toque,
        }

    def zonas(self) -> dict[str, str]:
        return {k: str(v) for k, v in self.niveles.items()}

    def linea(self) -> str:
        """Una línea de texto con el estado, para la consola."""
        ind = self.mundo.indicadores()
        c = self.criatura
        z = self.niveles

        def fmt(nombre: str, valor: float, dec: int = 2) -> str:
            marca = {Nivel.SEGURO: " ", Nivel.RIESGO: "!", Nivel.COLAPSO: "X"}[z[nombre]]
            return f"{nombre[:4]} {valor:.{dec}f}{marca}"

        amb = "  ".join([
            fmt("comida", ind["comida"]), fmt("sal", ind["sal"], 1),
            fmt("temperatura", ind["temperatura"], 1), fmt("desechos", ind["desechos"], 1),
            fmt("oxigeno", ind["oxigeno"], 1), fmt("amoniaco", ind["amoniaco"], 3), fmt("ph", ind["ph"], 2),
        ])
        if c.viva:
            cri = (f"{c.modo.value:<13} E {c.energia:.2f} S {c.sal:.2f} "
                   f"C {c.cansancio:.2f} Es {c.estres:.2f} salud {c.salud:.2f}")
        else:
            cri = f"muerta ({c.causa_muerte})"
        return f"{self.hora_texto():<15} {amb}  |  {cri}"

    def nitrogeno_total_mg(self) -> float:
        """Nitrógeno del agua, las algas y la reserva de la criatura (mg)."""
        return self.mundo.nitrogeno_total_mg() + self.criatura.nitrogeno_mg(self.mundo)

    # ------------------------------------------------------------------ guardar
    def guardar(self, ruta: str | Path) -> None:
        """Guarda todo el estado, incluidos los generadores al azar."""
        with open(ruta, "wb") as f:
            pickle.dump(self, f)

    @staticmethod
    def cargar(ruta: str | Path) -> "Simulacion":
        """Carga una partida guardada con ``guardar``. Usar solo con archivos propios:
        pickle puede ejecutar código al cargar."""
        with open(ruta, "rb") as f:
            return pickle.load(f)
