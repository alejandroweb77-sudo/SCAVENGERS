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
from .config import TICKS_POR_HORA, TICKS_POR_DIA, Config, completar_config
from .cianobacteria import Cianobacteria, Microcystis
from .hidra import Hidra
from .criatura import MODOS_DORMIDOS, Criatura, Modo, mezclar, mutar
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
        reaparecer: modo mundo perpetuo. Sin reproducción, si una criatura muere
            aparece otra en su lugar a las 24 h. Con reproducción, solo si se
            extingue la población (sin efipios que puedan eclosionar): a las 24 h
            llegan fundadoras nuevas.

        La colonia empieza con ``config.num_criaturas`` fundadoras (1 a 6). Con
        ``config.reproduccion`` son pulgas de agua (Daphnia magna) que se
        reproducen, crecen y envejecen; sin ella, la colonia es fija. ``criatura``
        y ``conducta`` son las de la primera, por compatibilidad.
        """
        self.cfg = config or Config()
        self.semilla = semilla
        ss = np.random.SeedSequence(semilla)
        rng_mundo, self._rng_criatura, rng_pert, rng_relieve = (np.random.default_rng(s) for s in ss.spawn(4))
        self.mundo = Mundo(self.cfg, rng_mundo, rng_relieve)
        # Fundadoras: generación 1 con reproducción (el linaje); sin ella, el contador de antes.
        self.criaturas = [self._clase(self.cfg, self._rng_criatura,
                                   generacion=1 if self.cfg.reproduccion else i + 1, indice=i)
                          for i in range(self.cfg.num_criaturas)]
        self._proximo_id = len(self.criaturas) + 1
        self.efipios: list[dict] = []     # huevos de resistencia en el fondo
        self.nacimientos: list[dict] = []
        self.perturbaciones = pert.calendario(self.cfg, rng_pert) + list(extra or [])
        self.reaparecer = reaparecer
        self.tick = 0
        self.generaciones = 1 if self.cfg.reproduccion else len(self.criaturas)
        self.muertes: list[dict] = []
        self.eventos: list[dict] = []
        self.acciones: list[dict] = []
        self._ticks_reaparicion: list[int | None] = [None] * len(self.criaturas)
        self._tick_refundar: int | None = None
        self.niveles, _ = self.mundo.actualizar_zonas()

    # ------------------------------------------------------------------ la colonia
    @property
    def _clase(self) -> type:
        """Qué vive en este mundo: filamentos de cianobacterias o pulgas de agua (o la colonia fija)."""
        m = getattr(self.cfg, "mundo", "")
        if getattr(self.cfg, "hidra", False):
            return Hidra
        return Cianobacteria if m == "cianobacterias" else Microcystis if m == "microcystis" else Criatura

    @property
    def es_ciano(self) -> bool:
        """Cianobacterias (Nodularia o Microcystis): se dividen y guardan células de resistencia."""
        return getattr(self.cfg, "mundo", "") in ("cianobacterias", "microcystis")

    @property
    def es_micro(self) -> bool:
        return getattr(self.cfg, "mundo", "") == "microcystis"

    @property
    def criatura(self) -> Criatura:
        """La primera criatura de la colonia."""
        return self.criaturas[0]

    @property
    def conductas(self) -> list[deque]:
        """Lo observable de cada criatura, en el orden de ``criaturas``."""
        return [c.conducta for c in self.criaturas]

    @property
    def ultimos_toques(self) -> list[str | None]:
        return [c.ultimo_toque for c in self.criaturas]

    @property
    def conducta(self) -> deque:
        return self.criaturas[0].conducta

    @property
    def ultimo_toque(self) -> str | None:
        return self.criaturas[0].ultimo_toque

    def indice_de(self, id_criatura: int) -> int:
        """Su lugar en ``criaturas`` a partir de su número (id)."""
        for i, c in enumerate(self.criaturas):
            if c.id == id_criatura:
                return i
        raise ValueError(f"no hay criatura {id_criatura}")

    def poblacion(self) -> dict:
        """Cuántas hay: vivas, crías (juveniles), machos, crías en las bolsas y efipios."""
        vivas = [c for c in self.criaturas if c.viva]
        p = {"vivas": len(vivas), "juveniles": sum(1 for c in vivas if not c.adulta),
             "machos": sum(1 for c in vivas if c.sexo == "macho"),
             "en_bolsas": sum(len(c.bolsa) for c in vivas), "efipios": len(self.efipios)}
        if self.es_ciano:
            p["fijando"] = sum(1 for c in vivas if getattr(c, "fijando", False))   # con heterocistos
        return p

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

    def _evento(self, tipo: str, detalle: str, datos: dict | None = None) -> None:
        e = {"tick": self.tick, "hora": self.hora_texto(), "tipo": tipo, "detalle": detalle}
        if datos:
            e["datos"] = datos
        self.eventos.append(e)

    # ------------------------------------------------------------------ vecindad
    def _cercanas(self) -> list[list[tuple[float, float, bool]]]:
        """Para cada criatura, las otras vivas a menos del radio de amontonamiento."""
        cs = self.criaturas
        xs = np.fromiter((c.x for c in cs), float, len(cs))
        ys = np.fromiter((c.y for c in cs), float, len(cs))
        viva = np.fromiter((c.viva for c in cs), bool, len(cs))
        duerme = [c.modo in MODOS_DORMIDOS for c in cs]
        d2 = (xs[:, None] - xs[None, :]) ** 2 + (ys[:, None] - ys[None, :]) ** 2
        cerca = (d2 <= self.cfg.radio_amontonamiento ** 2) & viva[None, :]
        np.fill_diagonal(cerca, False)
        filas = np.nonzero(cerca.any(axis=1))[0]
        salida: list[list] = [[] for _ in cs]
        for i in filas:
            salida[i] = [(float(xs[j]), float(ys[j]), duerme[j]) for j in np.nonzero(cerca[i])[0]]
        return salida

    # ------------------------------------------------------------------ reproducción (Daphnia)
    def _n_cria(self, genoma: dict, sexo: str) -> float:
        """Nitrógeno (mg) de una cría al nacer: su reserva en su cuerpo de recién nacida."""
        c = self.cfg
        cuerpo = c.neonato_cuerpo * genoma["tamano"] * (c.macho_cuerpo if sexo == "macho" else 1.0)
        base = c.asimilacion * c.n_algas_por_cobertura * self.mundo.litros_celda_ref() * c.escala_cuerpo
        return c.neonato_energia * base * cuerpo

    def _reproducir(self) -> None:
        """Mudas, puestas, nacimientos y efipios; saca a las muertas de la lista."""
        cfg = self.cfg
        if self.es_ciano:
            self._dividir_y_resistir()
        for madre in [c for c in self.criaturas if c.viva and c.sexo == "hembra" and c.adulta
                      and c.ciclo >= cfg.intervalo_cria_dias and not self.es_ciano]:
            madre.ciclo -= cfg.intervalo_cria_dias
            self._soltar_crias(madre)        # muda: salen las crías que llevaba
            self._poner(madre)               # y pone la siguiente puesta en la bolsa
        self._eclosionar()
        if any(not c.viva for c in self.criaturas):
            vivas = [c for c in self.criaturas if c.viva]
            if vivas:
                self.criaturas = vivas
        if not any(c.viva for c in self.criaturas) and not self.efipios and self.reaparecer:
            if self._tick_refundar is None:
                self._tick_refundar = self.tick + cfg.respawn_ticks
            elif self.tick >= self._tick_refundar:
                self._refundar()
        for c in self.criaturas:
            if c.generacion > self.generaciones:
                self.generaciones = c.generacion

    def _soltar_crias(self, madre: Criatura) -> None:
        if not madre.bolsa:
            return
        por_cria = madre.bolsa_mg / len(madre.bolsa)
        for cria in madre.bolsa:
            self._nacer(cria["genoma"], cria["sexo"], madre.x, madre.y, cria["generacion"], cria["padres"],
                        por_cria, sexual=False)
        madre.bolsa, madre.bolsa_mg = [], 0.0

    def _estres_cria(self, madre: Criatura) -> float:
        """Qué tan mal están las cosas para criar (0 a 1): lo que en Daphnia dispara machos y
        efipios. Hacinamiento (Kleiven y otros 1992), hambre, frío, amoníaco y poco oxígeno."""
        cfg, m = self.cfg, self.mundo
        fila, col = madre.celda()
        pob = self.poblacion()
        hacinamiento = (pob["vivas"] + pob["en_bolsas"]) / cfg.poblacion_maxima
        factores = (
            (hacinamiento - 0.5) / 0.4,
            (0.6 - madre.energia) / 0.2,
            (16.0 - float(m.temp[fila, col])) / 4.0,
            (float(m.nh3[fila, col]) - 0.03) / 0.07,
            (5.0 - float(m.oxigeno[fila, col])) / 2.0,
            (madre.estres - 0.3) / 0.3,
        )
        return min(1.0, max(0.0, max(factores)))

    def _poner(self, madre: Criatura) -> None:
        """La puesta después de la muda: clones si las cosas van bien; machos o un efipio si no."""
        cfg, rng = self.cfg, self._rng_criatura
        if madre.salud < 0.5:
            return
        n_por = madre.n_por_energia(self.mundo)
        if rng.random() < self._estres_cria(madre):
            macho = self._macho_cerca(madre)
            if macho is not None:
                # Un efipio: dos huevos sexuales de resistencia, con el genoma mezclado.
                genomas = [mezclar(madre.genoma, macho.genoma, rng, cfg.mutacion) for _ in range(2)]
                n_mg = 0.7 * sum(self._n_cria(g, "hembra") for g in genomas)   # huevos chicos, en reposo
                # El efipio es la apuesta para sobrevivir a lo malo: lo pone aunque le quede poco.
                if madre.energia - n_mg / n_por < 0.6 * cfg.reserva_min_cria:
                    return
                madre.energia -= n_mg / n_por
                self._proximo_efipio = getattr(self, "_proximo_efipio", 1) + 1
                ef = {"id": self._proximo_efipio - 1, "tick": self.tick,
                      "x": madre.x, "y": madre.y, "genomas": genomas, "n_mg": n_mg,
                      "padres": (madre.id, macho.id), "generacion": max(madre.generacion, macho.generacion) + 1}
                self.efipios.append(ef)
                self._evento("efipio", f"la criatura {madre.id} puso un efipio con el macho {macho.id}",
                             {"madre": madre.id, "padre": macho.id, "x": round(madre.x, 2), "y": round(madre.y, 2)})
                return
            pob = self.poblacion()
            adultas = sum(1 for c in self.criaturas if c.viva and c.adulta)
            if pob["machos"] >= max(1, 0.25 * adultas):
                return              # ya hay machos, solo que lejos: esta vez no pone
            sexo = "macho"          # sin machos: pare machos (chicos y baratos)
            n_max = 2
            reserva = 0.6 * cfg.reserva_min_cria
        else:
            sexo = "hembra"         # partenogénesis: hijas clonadas
            n_max = max(1, round(cfg.max_crias_por_puesta * madre.genoma["tamano"]))
            reserva = cfg.reserva_min_cria
        pob = self.poblacion()
        lugar = cfg.poblacion_maxima - pob["vivas"] - pob["en_bolsas"]
        cuantas = 0
        bolsa_mg = 0.0
        while cuantas < min(n_max, lugar):
            g = mutar(madre.genoma, rng, cfg.mutacion)
            n_mg = self._n_cria(g, sexo)
            if madre.energia - (bolsa_mg + n_mg) / n_por < reserva:
                break
            madre.bolsa.append({"genoma": g, "sexo": sexo, "generacion": madre.generacion + 1,
                                "padres": (madre.id,)})
            bolsa_mg += n_mg
            cuantas += 1
        madre.energia -= bolsa_mg / n_por
        madre.bolsa_mg += bolsa_mg

    def _macho_cerca(self, madre: Criatura) -> Criatura | None:
        r2 = self.cfg.radio_macho ** 2
        mejor, d_min = None, r2
        for c in self.criaturas:
            if c.viva and c.sexo == "macho" and c.adulta:
                d = (c.x - madre.x) ** 2 + (c.y - madre.y) ** 2
                if d <= d_min:
                    mejor, d_min = c, d
        return mejor

    def _eclosionar(self) -> None:
        """Los efipios esperan su diapausa en el fondo; después, con luz, 15–25 °C, oxígeno y
        lugar en la población, eclosionan: salen dos hembras."""
        if not self.efipios:
            return
        cfg, m, rng = self.cfg, self.mundo, self._rng_criatura
        pob = self.poblacion()
        if m.luz <= 0 or pob["vivas"] + pob["en_bolsas"] >= 0.75 * cfg.poblacion_maxima:
            return
        # Un acineto germina con luz, más de 15 °C y algo de oxígeno; un efipio pide además 15–25 °C.
        t_max, o2_min = (32.0, 2.0) if self.es_ciano else (25.0, 5.0)
        espera = cfg.diapausa_min_dias * TICKS_POR_DIA
        p = cfg.eclosion_por_dia / TICKS_POR_DIA
        quedan = []
        for ef in self.efipios:
            fila, col = min(cfg.lado - 1, int(ef["y"])), min(cfg.lado - 1, int(ef["x"]))
            t, o2 = float(m.temp[fila, col]), float(m.oxigeno[fila, col])
            if self.tick - ef["tick"] >= espera and 15.0 < t < t_max and o2 > o2_min and rng.random() < p:
                por = ef["n_mg"] / len(ef["genomas"])
                for g in ef["genomas"]:
                    self._nacer(g, "hembra", ef["x"], ef["y"], ef["generacion"], ef["padres"], por, sexual=True)
                self._evento("eclosion", "una colonia volvió del sedimento" if self.es_micro
                             else "germinó un acineto" if self.es_ciano else "eclosionó un efipio",
                             {"x": round(ef["x"], 2), "y": round(ef["y"], 2)})
            else:
                quedan.append(ef)
        self.efipios = quedan

    def _nacer(self, genoma: dict, sexo: str, x: float, y: float, generacion: int, padres: tuple,
               n_mg: float, sexual: bool, energia_ciano: float | None = None) -> Criatura:
        rng = self._rng_criatura
        n = self.cfg.lado
        cx = float(np.clip(x + rng.normal(0, 0.4), 0, n - 1e-6))
        cy = float(np.clip(y + rng.normal(0, 0.4), 0, n - 1e-6))
        cria = self._clase(self.cfg, rng, generacion=generacion, indice=len(self.criaturas), id=self._proximo_id,
                        genoma=genoma, sexo=sexo, x=cx, y=cy, neonato=True, padres=padres, nacimiento=self.tick)
        self._proximo_id += 1
        if self.es_ciano:
            # Un filamento: su nitrógeno es su tamaño; la reserva de carbono no lleva nitrógeno.
            cria.cuerpo = n_mg / cria.n_ref
            cria.energia = energia_ciano if energia_ciano is not None else 0.5
            cria.toxina_ug = cria.cuerpo * self.cfg.toxina_por_cuerpo_ug if cria.produce_toxina else 0.0
            n_por = None
        else:
            n_por = cria.n_por_energia(self.mundo)
            cria.energia = n_mg / n_por
        if n_por is not None and cria.energia > 1.0:          # lo que no le entra, al intestino (no se pierde nitrógeno)
            cria.intestino += (cria.energia - 1.0) * n_por
            cria.energia = 1.0
        self.criaturas.append(cria)
        datos = {"id": cria.id, "padres": list(padres), "sexo": sexo, "sexual": sexual,
                 "x": round(cx, 2), "y": round(cy, 2), "generacion": generacion,
                 "genoma": {k: round(v, 3) for k, v in genoma.items()}}
        self.nacimientos.append({"tick": self.tick, **datos})
        tipo = ("del sedimento" if self.es_micro and sexual else "acineto" if sexual else "división") if self.es_ciano else \
            "efipio" if sexual else ("macho" if sexo == "macho" else "clon")
        self._evento("nacimiento", f"nació la criatura {cria.id} ({tipo}, generación {generacion})", datos)
        return cria

    def _dividir_y_resistir(self) -> None:
        """Cianobacterias: un filamento que duplicó su tamaño se parte en dos (la hija hereda con
        mutación); con frío, oscuridad larga o hambre, parte del filamento se vuelve un acineto."""
        cfg, rng, m = self.cfg, self._rng_criatura, self.mundo
        # La floración enturbia el agua (se sombrea sola) y facilita el contagio de los virus.
        biomasa = sum(c.cuerpo for c in self.criaturas if c.viva)
        m.turbidez_ciano = biomasa / 30.0
        m.densidad_ciano = biomasa / 12.0
        for c in [c for c in self.criaturas if c.viva]:
            pob = self.poblacion()
            if c.cuerpo >= cfg.ciano_division * c.genoma["tamano"] and pob["vivas"] < cfg.poblacion_maxima:
                mitad = c.cuerpo / 2.0
                c.cuerpo = mitad
                hija = self._nacer(mutar(c.genoma, rng, cfg.mutacion), "hembra", c.x, c.y, c.generacion + 1, (c.id,),
                                   mitad * c.n_ref, sexual=False, energia_ciano=c.energia)
                hija.toxina_ug = c.toxina_ug = c.toxina_ug / 2.0     # la toxina se reparte con las células
                continue
            fila, col = c.celda()
            t = float(m.temp[fila, col])
            mal = max((14.0 - t) / 4.0, (0.3 - c.energia) / 0.2, (c.estres - 0.5) / 0.3)
            if mal > 0 and c.cuerpo > 0.8 and rng.random() < cfg.ciano_acineto_por_dia / TICKS_POR_DIA * min(1.0, mal):
                parte = 0.3 * c.cuerpo
                c.cuerpo -= parte
                self._proximo_efipio = getattr(self, "_proximo_efipio", 1) + 1
                self.efipios.append({"id": self._proximo_efipio - 1, "tick": self.tick, "x": c.x, "y": c.y,
                                     "genomas": [mutar(c.genoma, rng, cfg.mutacion)], "n_mg": parte * c.n_ref,
                                     "padres": (c.id,), "generacion": c.generacion + 1})
                self._evento("efipio", f"la colonia {c.id} bajó al sedimento" if self.es_micro
                             else f"el filamento {c.id} formó un acineto",
                             {"madre": c.id, "padre": None, "x": round(c.x, 2), "y": round(c.y, 2)})

    def _refundar(self) -> None:
        """Mundo perpetuo: la población se extinguió y no quedan efipios; llegan fundadoras nuevas."""
        self._tick_refundar = None
        nuevas = []
        for i in range(self.cfg.num_criaturas):
            c = self._clase(self.cfg, self._rng_criatura, generacion=1, indice=i, id=self._proximo_id)
            self._proximo_id += 1
            self.mundo.balance["n_entra_mg"] += c.nitrogeno_mg(self.mundo)
            nuevas.append(c)
        self.criaturas = nuevas
        self._evento("reaparicion", f"llegan {len(nuevas)} fundadoras nuevas")

    # ------------------------------------------------------------------ avanzar
    def paso(self) -> list[dict]:
        """Avanza un tick (1 minuto de juego). Devuelve los eventos de este tick."""
        antes = len(self.eventos)
        for d in pert.aplicar(self.perturbaciones, self.mundo, self.tick):
            self._evento("perturbacion", d)
        for d in self.mundo.paso(self.tick):
            self._evento("efecto_listo", d)

        # Cada una ve dónde están las demás al empezar el tick (y si duermen): solo las cercanas.
        varias = len(self.criaturas) > 1 or self.cfg.reproduccion
        cercanas = self._cercanas() if len(self.criaturas) > 1 else None
        for i, c in enumerate(self.criaturas):
            estaba_viva = c.viva
            vecinas = cercanas[i] if cercanas is not None else ([] if varias else None)
            obs = c.paso(self.mundo, self.tick, vecinas)
            obs["tick"] = self.tick
            c.conducta.append(obs)
            if estaba_viva and not c.viva:
                quien = f"{'colonia' if self.es_micro else 'filamento' if self.es_ciano else 'criatura'} {c.id}, " if varias else ""
                self.muertes.append({"tick": self.tick, "criatura": i, "id": c.id, "generacion": c.generacion,
                                     "causa": c.causa_muerte, "juvenil": not c.adulta,
                                     "vejez": any(k in (c.causa_muerte or "") for k in ("vejez", "lisis"))})
                self._evento("muerte", f"{quien}generación {c.generacion}: {c.causa_muerte}",
                             {"id": c.id, "x": round(c.x, 2), "y": round(c.y, 2)})
                if self.reaparecer and not self.cfg.reproduccion:
                    self._ticks_reaparicion[i] = self.tick + self.cfg.respawn_ticks
            if not self.cfg.reproduccion:
                t_rep = self._ticks_reaparicion[i]
                if t_rep is not None and self.tick >= t_rep:
                    self.generaciones += 1
                    nueva = Criatura(self.cfg, self._rng_criatura, generacion=self.generaciones, indice=i)
                    self.criaturas[i] = nueva
                    self.mundo.balance["n_entra_mg"] += nueva.nitrogeno_mg(self.mundo)  # trae su reserva
                    self._ticks_reaparicion[i] = None
                    quien = f"criatura {i + 1}, " if varias else ""
                    self._evento("reaparicion", f"{quien}generación {self.generaciones}")
        if self.cfg.reproduccion:
            self._reproducir()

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
        """Toca a la criatura ``i`` (su lugar en ``criaturas``; 0 = la primera)."""
        if not 0 <= i < len(self.criaturas):
            raise ValueError(f"no hay criatura {i + 1}")
        c = self.criaturas[i]
        respuesta = c.tocar_suave()
        c.ultimo_toque = respuesta
        return self._registrar({"accion": "tocar_suave", "tamano": 0.2, "listo_en_ticks": 1,
                                "respuesta": respuesta, "criatura": i, "id": c.id})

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
        hist = list(self.criaturas[i].conducta)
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
            "ultimo_toque": self.criaturas[i].ultimo_toque,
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
        return (self.mundo.nitrogeno_total_mg() + sum(c.nitrogeno_mg(self.mundo) for c in self.criaturas)
                + sum(ef["n_mg"] for ef in self.efipios))

    def __setstate__(self, estado: dict) -> None:
        """Retoma también partidas guardadas antes de la colonia (una sola criatura)."""
        cfg = estado["cfg"]
        if "criaturas" not in estado:
            estado["criaturas"] = [estado.pop("criatura")]
            estado["conductas"] = [estado.pop("conducta")]
            estado["ultimos_toques"] = [estado.pop("ultimo_toque", None)]
            estado["_ticks_reaparicion"] = [estado.pop("_tick_reaparicion", None)]
            if not hasattr(cfg, "num_criaturas"):
                cfg.num_criaturas = 1
        # Antes de la reproducción, la conducta y el último toque se guardaban aparte.
        conductas = estado.pop("conductas", None)
        toques = estado.pop("ultimos_toques", None)
        for i, c in enumerate(estado["criaturas"]):
            if conductas is not None:
                c.conducta = conductas[i]
            if toques is not None:
                c.ultimo_toque = toques[i]
        completar_config(cfg)          # un mundo de antes sigue como era: colonia fija
        estado.setdefault("_proximo_id", len(estado["criaturas"]) + 1)
        estado.setdefault("efipios", [])
        estado.setdefault("nacimientos", [])
        estado.setdefault("_tick_refundar", None)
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
