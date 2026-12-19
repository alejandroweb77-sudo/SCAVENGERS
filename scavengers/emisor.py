"""Escribe una partida en el formato del visor web (``scavengers/visor``).

Es un JSONL: una línea por registro, ordenadas por tick. El mismo formato
sirve para repetir una partida guardada y para seguir el mundo perpetuo en
vivo. Tipos de línea (campo ``t``):

- ``inicio``: nombre del mundo, semilla, jugador, tamaño de la placa, bandas
  de cada zona y ritmo (minutos de juego por segundo real).
- ``mov``: posiciones de la criatura, un punto por tick, en lotes.
- ``est``: signos vitales cada pocos ticks (indicadores del ambiente, zonas,
  estado oculto de la criatura, tensión, luz, actividad).
- ``campo``: la placa entera, cada media hora de juego y cuando una
  intervención la cambia. Un campo por variable, cada celda en un carácter
  (64 niveles, fila por fila). La línea ``inicio`` trae en ``escalas`` el
  rango físico de cada campo: valor = min + nivel/63 × (max − min).
  Campos (ver ``ESCALAS_CAMPO``): comida (cobertura de algas, 0–1), sal
  (g/kg), desechos (N orgánico, mg N/L), temperatura (°C), oxigeno (mg/L),
  amoniaco (NH3 libre, mg N/L), amonio (NH4⁺+NH3, mg N/L), nitrito y nitrato
  (mg N/L) y ph. comida, sal y desechos conservan la escala 0–1 de la
  versión 1 (sal/20, desechos/10).
- ``ev``: eventos de la simulación (cambio de zona, perturbación, muerte...).
- ``accion``: una intervención, del agente o de una de sus reglas.
- ``pensando``: el agente empezó a pensar (solo en el mundo perpetuo, donde el
  mundo no lo espera).
- ``despertar``: el agente se despertó: motivos, lo que vio y lo que hizo.
- ``lectura``: el agente miró algo: ``medir`` (exacto, cuesta tokens), ``leer``
  (un sector con ruido) u ``observar`` (la conducta en otra ventana).
- ``regla``: las reglas activas cambiaron.
- ``fin``: el resultado de la partida.

El visor muestra el estado oculto (lo que siente la criatura): es para el
público, nunca se le pasa al agente.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Callable

import numpy as np

from .config import TICKS_POR_HORA, TICKS_POR_DIA
from .criatura import MODOS_QUIETOS
from .mundo import VARIABLES

if TYPE_CHECKING:
    from .partida import Partida

VERSION = 2
# Rango físico de cada campo de la línea ``campo`` (mínimo, máximo).
ESCALAS_CAMPO = {
    "comida": (0.0, 1.0), "sal": (0.0, 20.0), "desechos": (0.0, 10.0), "temperatura": (10.0, 35.0),
    "oxigeno": (0.0, 12.0), "amoniaco": (0.0, 0.5), "amonio": (0.0, 5.0), "nitrito": (0.0, 5.0),
    "nitrato": (0.0, 50.0), "ph": (6.0, 10.0),
}
# De qué atributo del mundo sale cada campo.
ATRIBUTO_CAMPO = {"temperatura": "temp", "amoniaco": "nh3"}
ALFABETO = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_"
CODIGO_MODO = {"avanzar": "a", "girar": "g", "escapar": "e", "pausa": "p",
               "dormir": "d", "dormir_estres": "s"}
QUIETOS = {m.value for m in MODOS_QUIETOS}
LETRA_ZONA = {"seguro": "s", "riesgo": "r", "colapso": "c"}
_TABLA = np.array(list(ALFABETO))


def codificar(campo: np.ndarray) -> str:
    """Una grilla de 0 a 1 en texto: un carácter por celda, 64 niveles, fila por fila."""
    niveles = np.clip(np.rint(np.asarray(campo) * 63), 0, 63).astype(int)
    return "".join(_TABLA[niveles.ravel()])


def decodificar(texto: str, lado: int) -> np.ndarray:
    return np.array([ALFABETO.index(c) / 63 for c in texto]).reshape(lado, lado)


def _r(v: float, dec: int = 3) -> float:
    return round(float(v), dec)


class Emisor:
    """Se engancha a una ``Partida`` y escribe lo que pasa, tick a tick.

    salida: ruta de un archivo JSONL (se crea la carpeta), o None.
    enviar: función que recibe cada línea ya armada (un dict); la usa el
        servidor del mundo perpetuo para mandarla en vivo.
    nombre: el nombre del mundo que muestra el visor.
    velocidad: minutos de juego por segundo real (solo informativo para el visor;
        en una repetición el visor elige su propio ritmo).
    """

    def __init__(
        self,
        salida: str | Path | None = None,
        enviar: Callable[[dict], None] | None = None,
        nombre: str | None = None,
        velocidad: float | None = None,
        lote: int = 5,
        cada_est: int = 5,
        cada_campo: int = 30,
    ):
        self.ruta = Path(salida) if salida else None
        self._f = None
        if self.ruta:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            self._f = open(self.ruta, "w", encoding="utf-8")
        self.enviar = enviar
        self.nombre = nombre
        self.velocidad = velocidad
        self.lote = lote
        self.cada_est = cada_est
        self.cada_campo = cada_campo
        self._mov: list = []
        self._mov_desde = 0
        self._eventos_vistos = 0
        self._acciones_vistas = 0
        self._campo_pendiente = False
        self._reglas_previas: list[str] | None = None
        self.linea_inicio: dict | None = None

    # ------------------------------------------------------------------ salida
    def escribir(self, linea: dict) -> None:
        if self._f:
            self._f.write(json.dumps(linea, ensure_ascii=False, separators=(",", ":")) + "\n")
        if self.enviar:
            self.enviar(linea)

    def rotar(self, salida: str | Path, partida: "Partida") -> None:
        """Cierra el archivo actual y sigue en otro, que arranca solo
        (con su línea de inicio y la placa), así cada archivo se puede ver suelto."""
        self._vaciar_mov()
        self.cerrar()
        self.ruta = Path(salida)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        # "a": al retomar un mundo, el día en curso sigue en su mismo archivo.
        self._f = open(self.ruta, "a", encoding="utf-8")
        enviar, self.enviar = self.enviar, None   # en vivo no hace falta repetir el inicio
        self._escribir_inicio(partida)
        self._estado(partida, None)
        self._campo(partida)
        self._reglas(partida, forzar=True)
        self.enviar = enviar

    def cerrar(self) -> None:
        if self._f:
            self._f.flush()
            self._f.close()
            self._f = None

    def vaciar(self, movimiento: bool = False) -> None:
        if movimiento:
            self._vaciar_mov()
        if self._f:
            self._f.flush()

    # ------------------------------------------------------------------ enganches de Partida
    def empezar(self, p: "Partida") -> None:
        self._eventos_vistos = len(p.sim.eventos)
        self._acciones_vistas = len(p.sim.acciones)
        self._escribir_inicio(p)
        self._estado(p, None)
        self._campo(p)

    def tick(self, p: "Partida", eventos: list[dict], d: float | None = None) -> None:
        """Llamar después de cada ``sim.paso()``."""
        sim = p.sim
        t = sim.tick - 1                     # el tick que acaba de correr
        c = sim.criatura
        if not self._mov:
            self._mov_desde = t
        modo = CODIGO_MODO.get(c.modo.value, "a") if c.viva else "x"
        self._mov.append((round(c.x, 2), round(c.y, 2), modo))
        if len(self._mov) >= self.lote:
            self._vaciar_mov()

        nuevos = sim.eventos[self._eventos_vistos:]
        self._eventos_vistos = len(sim.eventos)
        for e in nuevos:
            if e["tipo"] == "accion":
                continue                     # van aparte, con su origen
            self.escribir({"t": "ev", "tick": e["tick"], "tipo": e["tipo"], "detalle": e["detalle"]})
            if e["tipo"] in ("efecto_listo", "perturbacion", "reaparicion"):
                self._campo_pendiente = True

        acciones = sim.acciones[self._acciones_vistas:]
        self._acciones_vistas = len(sim.acciones)
        for a in acciones:
            self.escribir(self._accion(a))
            if a["accion"] in ("limpiar", "cambiar_agua"):
                self._campo_pendiente = True
        self._reglas(p)

        if sim.tick % self.cada_est == 0:
            self._estado(p, d)
        if self._campo_pendiente or sim.tick % self.cada_campo == 0:
            self._campo(p)
            self._campo_pendiente = False

    def despertar(self, p: "Partida", obs, acciones: list[dict]) -> None:
        self._vaciar_mov()
        self.escribir({
            "t": "despertar",
            "tick": obs.tick,
            "n": p.despertares,
            "motivos": obs.motivos,
            "mensaje": obs.texto(),
            "acciones": [self._accion(a) for a in acciones],
            "nota": p.bitacora,
            "quedan_hoy": p.despertador.restantes_hoy(obs.tick),
            "tokens": round(p.presupuesto.usados),
            "usd": round(p.dolares, 4),
        })
        self._reglas(p)

    def lectura(self, p: "Partida", tipo: str, sector=None) -> None:
        """Una lectura del agente: ``medir`` (exacta, cuesta tokens), ``leer`` (con ruido) u ``observar``."""
        linea = {"t": "lectura", "tick": p.sim.tick, "tipo": tipo}
        if tipo == "medir":
            self._campo_pendiente = True      # medir revuelve el sector: la placa cambió
        if sector is not None:
            linea["sector"] = [int(sector[0]), int(sector[1])]
        self.escribir(linea)

    def pensando(self, p: "Partida", obs) -> None:
        """El agente empezó a pensar (mundo perpetuo: el mundo sigue mientras tanto)."""
        self._vaciar_mov()
        self.escribir({"t": "pensando", "tick": obs.tick, "n": p.despertares, "motivos": obs.motivos})

    def terminar(self, p: "Partida", resultado: dict) -> None:
        self._vaciar_mov()
        self._estado(p, None)
        limpio = {k: (v if isinstance(v, (int, float, str, bool, type(None))) else str(v))
                  for k, v in resultado.items()}
        self.escribir({"t": "fin", "tick": p.sim.tick, **limpio})
        self.cerrar()

    # ------------------------------------------------------------------ piezas
    def _escribir_inicio(self, p: "Partida") -> None:
        cfg = p.sim.cfg
        zonas = {}
        for v in (*VARIABLES, "luz"):
            z = getattr(cfg, f"zona_{v}")
            zonas[v] = {"seguro": list(z.seguro), "limite": list(z.limite)}
        self.linea_inicio = {
            "t": "inicio",
            "version": VERSION,
            "tick": p.sim.tick,
            "nombre": self.nombre or f"semilla {p.sim.semilla}",
            "semilla": p.sim.semilla,
            "jugador": getattr(p.jugador, "nombre", "?"),
            "lado": cfg.lado,
            "lado_sector": cfg.lado_sector,
            "ticks_por_dia": TICKS_POR_DIA,
            "amanecer": cfg.hora_amanecer,
            "anochecer": cfg.hora_anochecer,
            "zonas": zonas,
            "escalas": {k: list(v) for k, v in ESCALAS_CAMPO.items()},
            "unidades": {"comida": "cobertura", "sal": "g/kg", "temperatura": "°C", "desechos": "mg N/L",
                         "oxigeno": "mg/L", "amoniaco": "mg N/L", "amonio": "mg N/L", "nitrito": "mg N/L",
                         "nitrato": "mg N/L", "ph": ""},
            "ideales": {"energia": cfg.ideal_energia, "sal": cfg.ideal_sal,
                        "cansancio": cfg.ideal_cansancio, "estres": cfg.ideal_estres},
            "d_max": _r(p.contador.d_max, 4),
            "despertares_por_dia": p.despertador.cfg.maximo_por_dia,
            "max_reglas": p.max_reglas,
            "velocidad": self.velocidad,
            "perpetuo": bool(p.sim.reaparecer),
        }
        self.escribir(self.linea_inicio)

    def _vaciar_mov(self) -> None:
        if not self._mov:
            return
        xy = [v for x, y, _ in self._mov for v in (x, y)]
        self.escribir({"t": "mov", "tick": self._mov_desde, "xy": xy, "m": "".join(m for _, _, m in self._mov)})
        self._mov = []

    def _estado(self, p: "Partida", d: float | None) -> None:
        sim = p.sim
        c = sim.criatura
        if d is None:
            from .puntaje import tension
            d = tension(c.estado_oculto(), p.contador.ideal, p.contador.p) if c.viva else p.contador.d_max
        hora = list(sim.conducta)[-TICKS_POR_HORA:]
        vivos = [o for o in hora if o["modo"] is not None]
        actividad = (sum(1 for o in vivos if o["modo"] not in QUIETOS) / len(vivos)) if vivos else 0.0
        giros = sum(1 for o in vivos if o["giro"]) * (TICKS_POR_HORA / len(vivos)) if vivos else 0.0
        ind = sim.mundo.ultimos_indicadores
        oc = c.estado_oculto()
        self.escribir({
            "t": "est",
            "tick": sim.tick,
            "ind": {k: _r(v) for k, v in ind.items()},
            "z": {k: LETRA_ZONA[str(v)] for k, v in sim.niveles.items()},
            "oc": {k: _r(v) for k, v in oc.items()},
            "viva": c.viva,
            "modo": c.modo.value if c.viva else None,
            "D": _r(d, 4),
            "luz": _r(sim.mundo.luz, 2),
            "modo_luz": sim.mundo.modo_luz,
            "ajuste_temp": _r(sim.mundo.temp_ajuste, 2),
            "aireador": sim.mundo.aireador,
            "nivel_mm": _r(sim.mundo.profundidad * 1000, 2),
            "rellenador": sim.mundo.rellenador,
            "act": _r(actividad, 3),
            "giros_h": _r(giros, 1),
            "gen": sim.generaciones,
            "despertares": p.despertares,
            "acciones": len(sim.acciones),
            "pendientes": len(sim.mundo.pendientes),
        })

    def _campo(self, p: "Partida") -> None:
        m = p.sim.mundo
        linea = {"t": "campo", "tick": p.sim.tick}
        for nombre, (lo, hi) in ESCALAS_CAMPO.items():
            campo = getattr(m, ATRIBUTO_CAMPO.get(nombre, nombre))
            linea[nombre] = codificar((campo - lo) / (hi - lo))
        self.escribir(linea)

    def _accion(self, a: dict) -> dict:
        linea = {"t": "accion", "tick": a.get("tick"), "accion": a["accion"],
                 "tamano": _r(a.get("tamano", 0), 3), "origen": a.get("origen", "agente")}
        for clave in ("x", "y", "sector", "delta", "modo", "respuesta", "fraccion", "encendido"):
            if clave in a:
                linea[clave] = a[clave]
        return linea

    def _reglas(self, p: "Partida", forzar: bool = False) -> None:
        reglas = [r.describir() for r in p.reglas]
        if forzar or reglas != self._reglas_previas:
            self._reglas_previas = reglas
            self.escribir({"t": "regla", "tick": p.sim.tick, "reglas": reglas})
