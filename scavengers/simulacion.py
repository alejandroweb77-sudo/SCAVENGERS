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
from .criatura import MODOS_DORMIDOS, Criatura, Modo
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
        reaparecer: modo mundo perpetuo. Si una criatura muere, a las 24 h de
            juego aparece otra en su lugar y sube el contador de generaciones.

        La colonia tiene ``config.num_criaturas`` criaturas (1 a 6). ``criatura``
        y ``conducta`` son las de la primera, por compatibilidad.
        """
        self.cfg = config or Config()
        self.semilla = semilla
        ss = np.random.SeedSequence(semilla)
        rng_mundo, self._rng_criatura, rng_pert, rng_relieve = (np.random.default_rng(s) for s in ss.spawn(4))
        self.mundo = Mundo(self.cfg, rng_mundo, rng_relieve)
        self.criaturas = [Criatura(self.cfg, self._rng_criatura, generacion=i + 1, indice=i)
                          for i in range(self.cfg.num_criaturas)]
        self.perturbaciones = pert.calendario(self.cfg, rng_pert) + list(extra or [])
        self.reaparecer = reaparecer
        self.tick = 0
        self.generaciones = len(self.criaturas)
        self.muertes: list[dict] = []
        self.eventos: list[dict] = []
        self.acciones: list[dict] = []
        self.conductas: list[deque[dict]] = [deque(maxlen=self.cfg.historial_conducta_ticks)
                                             for _ in self.criaturas]
        self.ultimos_toques: list[str | None] = [None] * len(self.criaturas)
        self._ticks_reaparicion: list[int | None] = [None] * len(self.criaturas)
        self.niveles, _ = self.mundo.actualizar_zonas()

    # ------------------------------------------------------------------ la colonia
    @property
    def criatura(self) -> Criatura:
        """La primera criatura de la colonia."""
        return self.criaturas[0]

    @property
    def conducta(self) -> deque:
        return self.conductas[0]

    @property
    def ultimo_toque(self) -> str | None:
        return self.ultimos_toques[0]

    @property
    def n_criaturas(self) -> int:
        return len(self.criaturas)

    def vivas(self) -> list[int]:
        """Índices de las criaturas vivas."""
        return [i for i, c in enumerate(self.criaturas) if c.viva]

    def hay_vida(self) -> bool:
        return any(c.viva for c in self.criaturas)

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

        # Cada una ve dónde están las demás al empezar el tick (y si duermen).
        posiciones = [(c.x, c.y, c.modo in MODOS_DORMIDOS) if c.viva else None for c in self.criaturas]
        varias = len(self.criaturas) > 1
        for i, c in enumerate(self.criaturas):
            estaba_viva = c.viva
            vecinas = [p for j, p in enumerate(posiciones) if j != i and p is not None] if varias else None
            obs = c.paso(self.mundo, self.tick, vecinas)
            obs["tick"] = self.tick
            self.conductas[i].append(obs)
            if estaba_viva and not c.viva:
                quien = f"criatura {i + 1}, " if varias else ""
                self.muertes.append({"tick": self.tick, "criatura": i, "generacion": c.generacion,
                                     "causa": c.causa_muerte})
                self._evento("muerte", f"{quien}generación {c.generacion}: {c.causa_muerte}")
                if self.reaparecer:
                    self._ticks_reaparicion[i] = self.tick + self.cfg.respawn_ticks
            t_rep = self._ticks_reaparicion[i]
            if t_rep is not None and self.tick >= t_rep:
                self.generaciones += 1
                nueva = Criatura(self.cfg, self._rng_criatura, generacion=self.generaciones, indice=i)
                self.criaturas[i] = nueva
                self.mundo.balance["n_entra_mg"] += nueva.nitrogeno_mg(self.mundo)  # trae su reserva
                self._ticks_reaparicion[i] = None
                quien = f"criatura {i + 1}, " if varias else ""
                self._evento("reaparicion", f"{quien}generación {self.generaciones}")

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
        for c in self.criaturas:
            if c.viva and self.mundo.sector_de(c.x, c.y) == (sx, sy):
                c.estres = min(1.0, c.estres + 0.1)  # limpiar cerca estresa
        return self._registrar(resultado)

    def cambiar_agua(self, fraccion: float) -> dict:
        return self._registrar({**self.mundo.cambiar_agua(fraccion), "fraccion": round(float(fraccion), 3)})

    def aireador(self, encendido: bool) -> dict:
        return self._registrar({**self.mundo.poner_aireador(encendido), "encendido": bool(encendido)})

    def tocar_suave(self, i: int = 0) -> dict:
        """Toca a la criatura ``i`` (0 = la primera)."""
        if not 0 <= i < len(self.criaturas):
            raise ValueError(f"no hay criatura {i + 1}")
        respuesta = self.criaturas[i].tocar_suave()
        self.ultimos_toques[i] = respuesta
        return self._registrar({"accion": "tocar_suave", "tamano": 0.2, "listo_en_ticks": 1,
                                "respuesta": respuesta, "criatura": i})

    # ------------------------------------------------------------------ lo que se ve
    def estado_oculto(self, i: int = 0) -> dict:
        """Lo que ve el público, nunca el agente."""
        c = self.criaturas[i]
        return {**c.estado_oculto(), "viva": c.viva, "modo": c.modo.value}

    def estados_ocultos(self) -> list[dict]:
        return [self.estado_oculto(i) for i in range(len(self.criaturas))]

    def resumen_conducta(self, ventana_ticks: int = 2 * TICKS_POR_HORA, i: int = 0) -> dict:
        """Lo observable de la criatura en una ventana: sin números ocultos.

        Porcentaje de tiempo en cada modo, giros por hora contra su propio
        promedio, distancia recorrida, si está sobre comida y cómo respondió
        al último toque.
        """
        hist = list(self.conductas[i])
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
            "amontonada_pct": round(100.0 * sum(o.get("amontonada", False) for o in vivos) / len(vivos), 1),
            "ultimo_toque": self.ultimos_toques[i],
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
        if len(self.criaturas) == 1:
            if c.viva:
                cri = (f"{c.modo.value:<13} E {c.energia:.2f} S {c.sal:.2f} "
                       f"C {c.cansancio:.2f} Es {c.estres:.2f} salud {c.salud:.2f}")
            else:
                cri = f"muerta ({c.causa_muerte})"
        else:
            vivas = [x for x in self.criaturas if x.viva]
            if vivas:
                e = sum(x.energia for x in vivas) / len(vivas)
                es = sum(x.estres for x in vivas) / len(vivas)
                modos = " ".join((x.modo.value[:3] if x.viva else "---") for x in self.criaturas)
                cri = f"vivas {len(vivas)}/{len(self.criaturas)} E {e:.2f} Es {es:.2f} [{modos}]"
            else:
                cri = "colonia muerta"
        return f"{self.hora_texto():<15} {amb}  |  {cri}"

    def nitrogeno_total_mg(self) -> float:
        """Nitrógeno del agua, las algas y la reserva de la criatura (mg)."""
        return self.mundo.nitrogeno_total_mg() + sum(c.nitrogeno_mg(self.mundo) for c in self.criaturas)

    def __setstate__(self, estado: dict) -> None:
        """Retoma también partidas guardadas antes de la colonia (una sola criatura)."""
        if "criaturas" not in estado:
            estado["criaturas"] = [estado.pop("criatura")]
            estado["conductas"] = [estado.pop("conducta")]
            estado["ultimos_toques"] = [estado.pop("ultimo_toque", None)]
            estado["_ticks_reaparicion"] = [estado.pop("_tick_reaparicion", None)]
            cfg = estado["cfg"]
            if not hasattr(cfg, "num_criaturas"):
                cfg.num_criaturas = 1
        self.__dict__.update(estado)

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
