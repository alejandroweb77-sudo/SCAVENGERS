"""Escribe una partida en el formato del visor web (``scavengers/visor``).

Es un JSONL: una línea por registro, ordenadas por tick. El mismo formato
sirve para repetir una partida guardada y para seguir el mundo perpetuo en
vivo. Tipos de línea (campo ``t``):

- ``inicio``: nombre del mundo, semilla, jugador, tamaño de la placa, bandas
  de cada zona, ritmo (minutos de juego por segundo real) y el relieve del
  fondo (``relieve``: altura en mm sobre la media, un carácter por celda entre
  ``min_mm`` y ``max_mm``, y la profundidad media ``profundidad_mm``).
- ``mov``: posiciones de las criaturas, en lotes. Por cada tick, ``n`` pares
  (x, y) seguidos en ``xy`` (uno por criatura) y ``n`` letras de modo en ``m``.
  Sin ``n`` es una sola criatura (archivos de la versión 1).
- ``est``: signos vitales cada pocos ticks (indicadores del ambiente, zonas,
  estado oculto de cada criatura en ``ocs``, tensión de la colonia y de cada
  una, luz, actividad). ``oc``, ``modo``, ``act`` y ``giros_h`` son los de la
  primera criatura, por compatibilidad; ``viva`` dice si queda alguna.
- ``campo``: la placa entera, capa por capa (comida, desechos, sal,
  temperatura y cualquier otra variable por celda que tenga el mundo), cada
  media hora de juego y cuando una intervención la cambia. Cada valor va
  normalizado entre el mínimo y el máximo de su capa (los dice ``inicio``) en un
  carácter (64 niveles).
- ``ev``: eventos de la simulación (cambio de zona, perturbación, muerte,
  nacimiento, efipio, eclosión...), con ``datos`` cuando hacen falta (el
  nacimiento trae id, padres, sexo, generación y genoma de la cría).
- ``efipios``: dónde están los huevos de resistencia del fondo, cuando cambian.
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

from .config import ESPECIES, MUNDOS, TICKS_POR_HORA, TICKS_POR_DIA
from .criatura import MODOS_QUIETOS
from .mundo import VARIABLES

if TYPE_CHECKING:
    from .partida import Partida

VERSION = 2
ALFABETO = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_"
CODIGO_MODO = {"avanzar": "a", "girar": "g", "escapar": "e", "pausa": "p",
               "dormir": "d", "dormir_estres": "s"}
QUIETOS = {m.value for m in MODOS_QUIETOS}
LETRA_ZONA = {"seguro": "s", "riesgo": "r", "colapso": "c"}

# Capas por celda que el visor conoce: rango y unidad. Cualquier otra grilla del
# mundo (por ejemplo O2, NH3, NO2, NO3 o pH, cuando lleguen) entra sola, con un
# rango sacado de sus valores al empezar, o del que dé ``Mundo.rangos_capas``.
CAPAS_CONOCIDAS = {
    "comida": (0.0, 1.0, ""), "desechos": (0.0, 1.0, ""), "sal": (0.0, 1.0, ""),
    "temperatura": (10.0, 35.0, "°C"),
}
# Grillas del mundo que no cambian: no vale la pena mandarlas.
CAPAS_FIJAS = {"fertilidad", "sal_base"}


def capas_del_mundo(mundo) -> dict[str, np.ndarray]:
    """Las variables por celda del mundo, por nombre.

    Si el mundo tiene ``capas_visor()``, usa eso. Si no, toma toda grilla
    ``lado × lado`` del mundo (salvo las fijas). La temperatura, si es una sola
    para toda la placa, se manda como una grilla pareja.
    """
    if hasattr(mundo, "capas_visor"):
        return dict(mundo.capas_visor())
    n = mundo.cfg.lado
    capas = {k: v for k, v in vars(mundo).items()
             if not k.startswith("_") and k not in CAPAS_FIJAS
             and isinstance(v, np.ndarray) and v.shape == (n, n)}
    if "temperatura" not in capas:
        capas["temperatura"] = np.full((n, n), float(mundo.temperatura))
    return capas


def rango_de(nombre: str, valores: np.ndarray, mundo=None) -> tuple[float, float, str]:
    rangos = getattr(mundo, "rangos_capas", None) or {}
    if nombre in rangos:
        r = rangos[nombre]
        return float(r[0]), float(r[1]), (r[2] if len(r) > 2 else "")
    if nombre in CAPAS_CONOCIDAS:
        return CAPAS_CONOCIDAS[nombre]
    lo, hi = float(np.min(valores)), float(np.max(valores))
    if lo >= 0 and hi <= 1:
        return 0.0, 1.0, ""
    margen = max(1e-6, 0.25 * (hi - lo) or 0.25 * abs(hi) or 1.0)
    return lo - margen, hi + margen, ""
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
        self._mov_ids: list[int] = []
        self._efipios_previos: list | None = None
        self._eventos_vistos = 0
        self._acciones_vistas = 0
        self._campo_pendiente = False
        self._reglas_previas: list[str] | None = None
        self.linea_inicio: dict | None = None
        self.rangos: dict[str, tuple[float, float, str]] = {}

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
        self._efipios_previos = None              # el archivo nuevo arranca con su lista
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
        ids = [c.id for c in sim.criaturas]
        if self._mov and ids != self._mov_ids:
            self._vaciar_mov()           # nació o se fue alguna: el lote sigue con la lista nueva
        if not self._mov:
            self._mov_desde = t
            self._mov_ids = ids
        self._mov.append([(round(c.x, 2), round(c.y, 2), CODIGO_MODO.get(c.modo.value, "a") if c.viva else "x")
                          for c in sim.criaturas])
        if len(self._mov) >= self.lote:
            self._vaciar_mov()

        nuevos = sim.eventos[self._eventos_vistos:]
        self._eventos_vistos = len(sim.eventos)
        for e in nuevos:
            if e["tipo"] == "accion":
                continue                     # van aparte, con su origen
            linea = {"t": "ev", "tick": e["tick"], "tipo": e["tipo"], "detalle": e["detalle"]}
            if "datos" in e:
                linea["datos"] = e["datos"]
            self.escribir(linea)
            if e["tipo"] in ("efecto_listo", "perturbacion", "reaparicion"):
                self._campo_pendiente = True

        acciones = sim.acciones[self._acciones_vistas:]
        self._acciones_vistas = len(sim.acciones)
        for a in acciones:
            self.escribir(self._accion(a))
            if a["accion"] in ("limpiar", "cambiar_agua"):
                self._campo_pendiente = True
        self._reglas(p)

        if sim.cfg.reproduccion:
            efipios = [[_r(e["x"], 2), _r(e["y"], 2)] for e in sim.efipios]
            if efipios != self._efipios_previos:
                self._efipios_previos = efipios
                self.escribir({"t": "efipios", "tick": sim.tick, "lista": efipios})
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
            **({"frase": p.frase} if getattr(p, "frase", "") else {}),
            "quedan_hoy": p.restantes_hoy(obs.tick),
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

    def reflexion(self, tick: int, dia: int, texto: str, autor: str) -> None:
        """Lo que opina el agente después de unos días (scavengers/reflexion.py)."""
        self.escribir({"t": "reflexion", "tick": tick, "dia": dia, "texto": texto, "autor": autor})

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
        capas = capas_del_mundo(p.sim.mundo)
        if not self.rangos:
            self.rangos = {k: rango_de(k, v, p.sim.mundo) for k, v in capas.items()}
        self.linea_inicio = {
            "t": "inicio",
            "capas": [{"nombre": k, "min": lo, "max": hi, "unidad": u} for k, (lo, hi, u) in self.rangos.items()],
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
            "ideales": {"energia": cfg.ideal_energia, "sal": cfg.ideal_sal,
                        "cansancio": cfg.ideal_cansancio, "estres": cfg.ideal_estres},
            "d_max": _r(p.contador.d_max, 4),
            "despertares_por_dia": p.despertador.cfg.maximo_por_dia,
            "max_reglas": p.max_reglas,
            "velocidad": self.velocidad,
            "perpetuo": bool(p.sim.reaparecer),
            "criaturas": p.sim.n_criaturas,
            "relieve": self._relieve(p.sim.mundo),
            "reproduccion": bool(getattr(cfg, "reproduccion", False)),
            "mundo": getattr(cfg, "mundo", "pulgas"),
            "nombre_mundo": ("colonia fija" if getattr(cfg, "mundo", "") == "fijo" and not getattr(cfg, "hidra", False)
                             else MUNDOS.get(getattr(cfg, "mundo", "pulgas"), "")),
            "especie": (ESPECIES["fijo"] if getattr(cfg, "hidra", False) else
                        "Daphnia magna" if getattr(cfg, "mundo", "pulgas") == "fijo" else
                        ESPECIES.get(getattr(cfg, "mundo", "pulgas"), "")),
            "hidra": bool(getattr(cfg, "hidra", False)),
            "fundadoras": [{"id": c.id, "sexo": c.sexo, "generacion": c.generacion,
                            "genoma": {k: _r(v, 3) for k, v in c.genoma.items()}} for c in p.sim.criaturas],
        }
        self.escribir(self.linea_inicio)

    @staticmethod
    def _relieve(mundo) -> dict | None:
        """La altura del fondo (mm sobre la media) en un carácter por celda, y el nivel del agua."""
        z = getattr(mundo, "relieve", None)
        if z is None:
            return None
        mm = np.asarray(z, dtype=float) * 1000.0
        lo, hi = float(mm.min()), float(mm.max())
        if hi - lo < 1e-9:
            return {"min_mm": lo, "max_mm": hi, "valores": None,
                    "profundidad_mm": _r(mundo.cfg.profundidad_m * 1000, 2)}
        return {"min_mm": _r(lo, 3), "max_mm": _r(hi, 3), "valores": codificar((mm - lo) / (hi - lo)),
                "profundidad_mm": _r(mundo.cfg.profundidad_m * 1000, 2)}

    def _vaciar_mov(self) -> None:
        if not self._mov:
            return
        xy = [v for fila in self._mov for x, y, _ in fila for v in (x, y)]
        modos = "".join(m for fila in self._mov for _, _, m in fila)
        self.escribir({"t": "mov", "tick": self._mov_desde, "n": len(self._mov[0]), "ids": self._mov_ids,
                       "xy": xy, "m": modos})
        self._mov = []

    def _estado(self, p: "Partida", d: float | None) -> None:
        from .puntaje import tension
        sim = p.sim
        c = sim.criatura
        ds = [p.contador._tension(x) if x.viva else p.contador.d_max for x in sim.criaturas]
        if d is None:
            vivas = [v for v, x in zip(ds, sim.criaturas) if x.viva]
            d = (sum(vivas) / len(vivas) if vivas else p.contador.d_max) if sim.cfg.reproduccion else sum(ds) / len(ds)
        acts, giros_h = [], []
        for hist in sim.conductas:
            hora = list(hist)[-TICKS_POR_HORA:]
            vivos = [o for o in hora if o["modo"] is not None]
            acts.append((sum(1 for o in vivos if o["modo"] not in QUIETOS) / len(vivos)) if vivos else 0.0)
            giros_h.append(sum(1 for o in vivos if o["giro"]) * (TICKS_POR_HORA / len(vivos)) if vivos else 0.0)
        actividad, giros = acts[0], giros_h[0]
        ind = sim.mundo.ultimos_indicadores
        oc = c.estado_oculto()
        self.escribir({
            "t": "est",
            "tick": sim.tick,
            "ind": {k: _r(v) for k, v in ind.items()},
            "z": {k: LETRA_ZONA[str(v)] for k, v in sim.niveles.items()},
            "oc": {k: _r(v) for k, v in oc.items()},
            "viva": sim.hay_vida(),
            "modo": c.modo.value if c.viva else None,
            "D": _r(d, 4),
            # Por criatura, en el orden de ``ids``: energía, sal, cansancio, estrés y salud.
            "ocs": [[_r(v, 2) for v in x.estado_oculto().values()] for x in sim.criaturas],
            "vivas": [x.viva for x in sim.criaturas],
            "ds": [_r(v, 3) for v in ds],
            "acts": [_r(v, 2) for v in acts],
            "ids": [x.id for x in sim.criaturas],
            "cuerpos": [_r(x.cuerpo, 2) for x in sim.criaturas],
            **({"het": [bool(getattr(x, "fijando", False)) for x in sim.criaturas],
                "foto": [_r(getattr(x, "fotosintesis", 0.0) * 1000, 2) for x in sim.criaturas]}
               if getattr(sim, "es_ciano", False) else {}),
            **({"tox": [_r(float(sim.mundo.toxina.mean()), 2),
                        _r(float(sim.mundo.medias_por_sector(sim.mundo.toxina).max()), 1)]}
               if getattr(sim, "es_micro", False) else {}),
            **({"pob": sim.poblacion(), "nac": len(sim.nacimientos), "mue": len(sim.muertes)}
               if sim.cfg.reproduccion else {}),
            "luz": _r(sim.mundo.luz, 2),
            "modo_luz": sim.mundo.modo_luz,
            "ajuste_temp": _r(sim.mundo.temp_ajuste, 2),
            "aireador": getattr(sim.mundo, "aireador", False),
            "nivel_mm": _r(getattr(sim.mundo, "profundidad", 0.0) * 1000, 2),
            "rellenador": getattr(sim.mundo, "rellenador", True),
            "act": _r(actividad, 3),
            "giros_h": _r(giros, 1),
            "gen": sim.generaciones,
            "despertares": p.despertares,
            "acciones": len(sim.acciones),
            "pendientes": len(sim.mundo.pendientes),
        })

    def _campo(self, p: "Partida") -> None:
        capas = {}
        for nombre, valores in capas_del_mundo(p.sim.mundo).items():
            if nombre not in self.rangos:     # una capa nueva a mitad de camino: se ignora
                continue
            lo, hi, _ = self.rangos[nombre]
            capas[nombre] = codificar((np.asarray(valores, dtype=float) - lo) / (hi - lo))
        self.escribir({"t": "campo", "tick": p.sim.tick, "capas": capas})

    def _accion(self, a: dict) -> dict:
        linea = {"t": "accion", "tick": a.get("tick"), "accion": a["accion"],
                 "tamano": _r(a.get("tamano", 0), 3), "origen": a.get("origen", "agente")}
        for clave in ("x", "y", "sector", "delta", "modo", "respuesta", "fraccion", "encendido", "criatura"):
            if clave in a:
                linea[clave] = a[clave]
        return linea

    def _reglas(self, p: "Partida", forzar: bool = False) -> None:
        reglas = [r.describir() for r in p.reglas]
        if forzar or reglas != self._reglas_previas:
            self._reglas_previas = reglas
            detalle = [{"id": r.id, "variable": r.variable, "comparador": r.comparador, "umbral": r.umbral,
                        "accion": r.accion, "args": json.loads(json.dumps(r.args, default=list))}
                       for r in p.reglas]
            self.escribir({"t": "regla", "tick": p.sim.tick, "reglas": reglas, "detalle": detalle})
