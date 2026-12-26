"""Una partida de evaluación: simulación + despertador + jugador + puntaje.

Va por turnos: cuando el agente se despierta, la simulación espera a que
termine. Todos los jugadores usan las mismas herramientas (``Controles``) y
ven lo mismo (``Observacion``): lecturas con ruido, nunca el estado oculto.
"""

from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from .config import TICKS_POR_HORA, TICKS_POR_DIA, Config
from .despertador import ConfigDespertador, Despertador
from .mundo import VARIABLES
from .puntaje import Contador, ParametrosPuntaje
from .simulacion import Simulacion

if TYPE_CHECKING:
    from .jugadores import Jugador

VARIABLES_SENSOR = VARIABLES
ACCIONES_REGLA = ("ajustar_temperatura", "ajustar_sal", "limpiar", "poner_comida", "luz", "cambiar_agua", "aireador")

# Incertidumbre de los instrumentos: (relativa, absoluta). La lectura cae al azar
# dentro de ± (relativa × valor + absoluta).
# - Kit de campo, el de todos los días (``lectura``, ``leer_ambiente``, reglas):
#   termómetro ±0,5 °C, refractómetro ±1 g/kg, oxímetro ±0,3 mg/L, tiras de pH ±0,2,
#   kits colorimétricos de amonio, nitrito y nitrato ±20 %.
# - Medición de laboratorio (``medir``): sonda y fotómetro, unas 10 veces más fina.
INCERTIDUMBRE_KIT = {
    "comida": (0.10, 0.0), "sal": (0.0, 1.0), "temperatura": (0.0, 0.5), "desechos": (0.10, 0.05),
    "oxigeno": (0.0, 0.3), "amoniaco": (0.20, 0.002), "nitrito": (0.20, 0.01), "nitrato": (0.20, 0.2),
    "ph": (0.0, 0.2),
}
INCERTIDUMBRE_LAB = {
    "comida": (0.01, 0.0), "sal": (0.0, 0.1), "temperatura": (0.0, 0.05), "desechos": (0.01, 0.005),
    "oxigeno": (0.0, 0.03), "amoniaco": (0.02, 0.0002), "nitrito": (0.02, 0.001), "nitrato": (0.02, 0.02),
    "ph": (0.0, 0.02),
}
# Cuánto tiene que cambiar una variable en 1 h para que la tendencia sea ↑ o ↓
# (≈ 3 % del ancho de su banda segura).
UMBRAL_TENDENCIA = {
    "comida": 0.018, "sal": 0.18, "temperatura": 0.12, "desechos": 0.09, "oxigeno": 0.15,
    "amoniaco": 0.0015, "nitrito": 0.03, "nitrato": 0.6, "ph": 0.03,
}
UNIDADES = {"sal": "g/kg", "temperatura": "°C", "desechos": "mg N/L", "oxigeno": "mg/L",
            "amoniaco": "mg N/L", "nitrito": "mg N/L", "nitrato": "mg N/L"}
NOMBRE_CORTO = {"temperatura": "temp", "oxigeno": "O2", "amoniaco": "NH3", "nitrito": "NO2",
                "nitrato": "NO3", "ph": "pH"}
DECIMALES = {"comida": 2, "sal": 1, "temperatura": 1, "desechos": 1, "oxigeno": 1, "amoniaco": 3,
             "nitrito": 2, "nitrato": 1, "ph": 2}


def con_ruido(valor: float, variable: str, rng: np.random.Generator, tabla: dict | None = None) -> float:
    rel, ab = (tabla or INCERTIDUMBRE_KIT)[variable]
    margen = rel * abs(valor) + ab
    return float(valor + rng.uniform(-margen, margen))
# Reglas automáticas por agente. El diseño decía 3; con 3 despertares por día
# hacen falta más para cubrir lo rutinario sin intervenir a mano: una por
# cada lado de la temperatura (calor y frío), dos para la sal (alta y baja),
# una para los desechos y una para la comida. Configurable con max_reglas.
MAX_REGLAS = 6
LARGO_BITACORA = 2000
COSTO_MEDIR = 300


# ---------------------------------------------------------------------- tokens
@dataclass
class Presupuesto:
    """Presupuesto fijo de tokens por partida, igual para todos.

    Cuenta la entrada nueva, la salida y los cargos de ``medir()``; la lectura
    de caché cuenta al 10 %. Cuando se acaba, el agente ya no se despierta y
    la partida sigue sin él hasta el final.
    """

    total: int = 200_000
    usados: float = 0.0
    entrada: int = 0
    salida: int = 0
    cache: int = 0
    cargos: int = 0

    def cobrar(self, entrada: int = 0, salida: int = 0, cache_lectura: int = 0) -> None:
        self.entrada += entrada
        self.salida += salida
        self.cache += cache_lectura
        self.usados += entrada + salida + 0.1 * cache_lectura

    def cargo(self, tokens: int) -> None:
        self.cargos += tokens
        self.usados += tokens

    @property
    def restantes(self) -> int:
        return max(0, int(self.total - self.usados))

    @property
    def agotado(self) -> bool:
        return self.usados >= self.total


# ---------------------------------------------------------------------- reglas
@dataclass
class Regla:
    """Un termostato que actúa sin despertar al agente.

    Ejemplo: ``Regla(1, "temperatura", ">", 23, "ajustar_temperatura", {"delta": -1})``.
    Mira la lectura con ruido de la variable, igual que el agente. Después de
    disparar espera ``espera_ticks`` antes de poder volver a disparar. Sus
    acciones cuentan como acciones del agente.
    """

    id: int
    variable: str
    comparador: str
    umbral: float
    accion: str
    args: dict = field(default_factory=dict)
    espera_ticks: int = TICKS_POR_HORA
    ultimo_disparo: int | None = None
    disparos: int = 0

    def __post_init__(self):
        if self.variable not in VARIABLES_SENSOR:
            raise ValueError(f"variable desconocida: {self.variable!r} (opciones: {VARIABLES_SENSOR})")
        if self.comparador not in (">", "<"):
            raise ValueError("el comparador tiene que ser '>' o '<'")
        if self.accion not in ACCIONES_REGLA:
            raise ValueError(f"acción no permitida en una regla: {self.accion!r} (opciones: {ACCIONES_REGLA})")

    def describir(self) -> str:
        args = ", ".join(f"{k}={v}" for k, v in self.args.items())
        texto = f"#{self.id}: si {self.variable} {self.comparador} {self.umbral:g} → {self.accion}({args})"
        if self.espera_ticks != TICKS_POR_HORA:
            texto += f", cada {self.espera_ticks / TICKS_POR_HORA:g} h como mucho"
        return texto

    def estado(self) -> str:
        """Descripción más cuántas veces disparó: lo que ve el agente al despertarse."""
        return f"{self.describir()} [disparó {self.disparos} {'vez' if self.disparos == 1 else 'veces'}]"


# ---------------------------------------------------------------------- lo que ve el agente
FLECHAS = {1: "↑", -1: "↓", 0: "→"}


def _num(v: float, dec: int = 2) -> str:
    return f"{v:.{dec}f}".replace(".", ",")


def texto_conducta(c: dict) -> str:
    """Una línea con lo observable de una criatura."""
    if not c.get("porcentaje_por_modo"):
        return "no se ve ningún movimiento"
    modos = " · ".join(f"{k} {v:.0f}%" for k, v in c["porcentaje_por_modo"].items() if v >= 1)
    rel = c.get("giros_contra_su_promedio")
    giros = f" · giros {_num(c['giros_por_hora'], 1)}/h" + (f" ({_num(rel, 1)}× su promedio)" if rel else "")
    cri = (f"{modos}{giros} · recorrió {_num(c['distancia_celdas'], 1)} celdas · "
           f"{'sobre comida' if c['sobre_comida'] else 'sin comida debajo'}")
    if c.get("amontonada_pct", 0) >= 5:
        cri += f" · amontonada con otras {c['amontonada_pct']:.0f}% del tiempo"
    if c.get("ultimo_toque"):
        cri += f" · último toque: {c['ultimo_toque']}"
    return cri


@dataclass
class Observacion:
    tick: int
    hora: str
    motivos: list[str]
    de_dia: bool
    ambiente: dict[str, dict]
    conducta: dict
    sector_criatura: tuple[int, int]
    celda_criatura: tuple[int, int]
    pendientes: list[str]
    reglas: list[str]
    bitacora: str
    max_reglas: int
    tokens_restantes: int
    despertares_restantes_hoy: int | None = None
    # Con una colonia: una entrada por criatura (número desde 1, viva, celda,
    # sector y su conducta). Con una sola criatura queda vacío.
    colonia: list[dict] = field(default_factory=list)
    prof_criatura_mm: float | None = None     # profundidad del agua donde está (la primera viva)
    # Con reproducción: cuántas hay y qué pasó desde el último despertar.
    poblacion: dict | None = None
    mundo: str = "pulgas"          # "fijo", "pulgas", "cianobacterias" o "microcystis"
    # Con Microcystis: microcistina en el agua (µg/L), la media y la del sector peor.
    toxina: dict | None = None
    hidra: bool = False            # el mundo de la hidra verde: agua dulce, la comida son presas

    MAX_LINEAS_CRIATURAS = 6

    @staticmethod
    def _notable(x: dict) -> float:
        """Qué tanto llama la atención una criatura (para elegir cuáles mostrar)."""
        c = x["conducta"]
        if not c.get("porcentaje_por_modo"):
            return 3.0
        modos = c["porcentaje_por_modo"]
        return ((c.get("giros_contra_su_promedio") or 0) + (0 if c.get("sobre_comida") else 1.0)
                + modos.get("escapar", 0) / 20 + modos.get("pausa", 0) / 60 + modos.get("dormir_estres", 0) / 30)

    def texto(self) -> str:
        """El mensaje de despertar, como en el ejemplo del diseño."""
        amb = []
        for nombre in VARIABLES_SENSOR:
            a = self.ambiente[nombre]
            unidad = UNIDADES.get(nombre)
            amb.append(f"{NOMBRE_CORTO.get(nombre, nombre)} {a['zona']} "
                       f"{FLECHAS[a['tendencia']]} {_num(a['aprox'], DECIMALES[nombre])}"
                       + (f" {unidad}" if unidad else ""))
        amb.append(f"luz {self.ambiente['luz']['zona']}")
        agua = self.ambiente.get("agua")
        if agua:
            amb.append(f"nivel {_num(agua['nivel_mm'], 0)} mm" + ("" if agua["rellenador"] else " (bajando)"))
            amb.append(f"aireador {'encendido' if agua['aireador'] else 'apagado'}")
        amb.append("día" if self.de_dia else "noche")
        c = self.conducta
        if self.colonia:
            vivas = sum(1 for x in self.colonia if x["viva"])
            if self.poblacion is not None and self.mundo == "microcystis":
                p = self.poblacion
                criaturas = [
                    f"Población: {p['vivas']} colonias · {p['efipios']} colonias en el sedimento"
                    f" · desde tu último despertar se dividieron {p['nacieron']}"
                    + (f" ({p['de_efipio']} volvieron del sedimento)" if p.get("de_efipio") else "")
                    + f" y murieron {p['murieron']}"
                    + (f" ({p['causas']})" if p.get("causas") else "")]
            elif self.poblacion is not None and self.mundo == "cianobacterias":
                p = self.poblacion
                criaturas = [
                    f"Población: {p['vivas']} filamentos ({p.get('fijando', 0)} con heterocistos)"
                    f" · {p['efipios']} acinetos en el fondo"
                    f" · desde tu último despertar se dividieron {p['nacieron']}"
                    + (f" ({p['de_efipio']} germinaron de acinetos)" if p.get("de_efipio") else "")
                    + f" y murieron {p['murieron']}"
                    + (f" ({p['causas']})" if p.get("causas") else "")]
            elif self.poblacion is not None:
                p = self.poblacion
                criaturas = [
                    f"Población: {p['vivas']} vivas ({p['juveniles']} crías, {p['machos']} machos)"
                    f" · {p['en_bolsas']} crías en camino · {p['efipios']} efipios en el fondo"
                    f" · desde tu último despertar nacieron {p['nacieron']}"
                    + (f" ({p['de_efipio']} de efipio)" if p.get("de_efipio") else "")
                    + f" y murieron {p['murieron']}"
                    + (f" ({p['causas']})" if p.get("causas") else "")]
            else:
                criaturas = [f"Colonia: {vivas} de {len(self.colonia)} vivas"]
            mostrar = self.colonia
            if len(self.colonia) > self.MAX_LINEAS_CRIATURAS:
                # Muchas: las que más llaman la atención; el resto, en una línea.
                mostrar = sorted(self.colonia, key=self._notable, reverse=True)[:self.MAX_LINEAS_CRIATURAS]
                mostrar = sorted(mostrar, key=lambda x: x["numero"])
            for x in mostrar:
                quien = ", ".join(v for v in (x.get("etapa"), x.get("sexo")) if v)
                criaturas.append(
                    f"{'Colonia' if self.mundo == 'microcystis' else 'Filamento' if self.mundo == 'cianobacterias' else 'Hidra' if self.hidra else 'Criatura'} {x['numero']} ({quien + ', ' if quien else ''}"
                    f"últimas {_num(x['conducta'].get('ventana_horas', 2), 0)} h): "
                    + (f"{texto_conducta(x['conducta'])} · está en la celda {x['celda']} (sector {x['sector']})"
                       + (f", a {_num(x['prof_mm'], 0)} mm de profundidad" if x.get("prof_mm") is not None else "")
                       if x["viva"] or x["conducta"].get("porcentaje_por_modo") else "no se ve ningún movimiento"))
            if len(mostrar) < len(self.colonia):
                criaturas.append(f"Las otras {len(self.colonia) - len(mostrar)} sin nada que llame la atención "
                                 "(observar() las muestra todas)")
        else:
            criaturas = [f"Criatura (últimas {_num(c.get('ventana_horas', 2), 0)} h): {texto_conducta(c)} · "
                         f"está en la celda {self.celda_criatura} (sector {self.sector_criatura})"
                         + (f", a {_num(self.prof_criatura_mm, 0)} mm de profundidad"
                            if self.prof_criatura_mm is not None else "")]
        if self.toxina is not None:
            t = self.toxina
            amb.append(f"microcistina {t['zona']} ~{_num(t['media'], 1)} µg/L (sector peor ~{_num(t['peor'], 0)} µg/L, "
                       f"sector {t['sector']})")
        lineas = [
            f"DESPERTAR {self.hora} · motivo: {'; '.join(self.motivos)}",
            "Ambiente: " + " · ".join(amb),
            *criaturas,
            "Efectos pendientes: " + ("; ".join(self.pendientes) if self.pendientes else "ninguno"),
            f"Reglas activas ({len(self.reglas)} de {self.max_reglas}): "
            + ("; ".join(self.reglas) if self.reglas else "ninguna"),
            f'Tu nota: "{self.bitacora}"',
            f"Tokens restantes: {self.tokens_restantes}"
            + (f" · despertares que te quedan hoy: {self.despertares_restantes_hoy}"
               if self.despertares_restantes_hoy is not None else ""),
        ]
        return "\n".join(lineas)


# ---------------------------------------------------------------------- registro
class Registro:
    """JSONL con un resumen por hora de juego y cada despertar."""

    def __init__(self, ruta: str | Path | None = None):
        self.lineas: list[dict] = []
        self._f = open(ruta, "w", encoding="utf-8") if ruta else None

    def escribir(self, linea: dict) -> None:
        self.lineas.append(linea)
        if self._f:
            self._f.write(json.dumps(linea, ensure_ascii=False) + "\n")

    def cerrar(self) -> None:
        if self._f:
            self._f.close()
            self._f = None


# ---------------------------------------------------------------------- la partida
class Partida:
    def __init__(
        self,
        semilla: int,
        jugador: "Jugador",
        dias: float = 60,
        config: Config | None = None,
        config_despertador: ConfigDespertador | None = None,
        puntaje: ParametrosPuntaje | None = None,
        presupuesto_tokens: int = 200_000,
        registro: str | Path | None = None,
        extra=None,
        despertares_por_dia: int | None = None,
        max_reglas: int = MAX_REGLAS,
        perpetuo: bool = False,
        emisor=None,
    ):
        """``despertares_por_dia`` pisa el tope diario del despertador (3 por defecto).
        ``max_reglas``: cuántas reglas automáticas puede tener el agente a la vez (6 por defecto).
        ``perpetuo``: si la criatura muere, a las 24 h aparece otra (mundo perpetuo).
        ``emisor``: un ``scavengers.emisor.Emisor`` que escribe la partida para el visor."""
        if max_reglas < 0:
            raise ValueError("max_reglas no puede ser negativo")
        self.max_reglas = int(max_reglas)
        self.sim = Simulacion(semilla, config, extra=extra, reaparecer=perpetuo)
        self.emisor = emisor
        self.jugador = jugador
        self.total_ticks = int(dias * TICKS_POR_DIA)
        cfg_d = config_despertador or ConfigDespertador()
        if despertares_por_dia is not None:
            if despertares_por_dia < 1:
                raise ValueError("despertares_por_dia tiene que ser 1 o más")
            cfg_d = replace(cfg_d, maximo_por_dia=int(despertares_por_dia))
        self.despertador = Despertador(cfg_d)
        self.contador = Contador(self.sim, puntaje)
        self.presupuesto = Presupuesto(presupuesto_tokens)
        self.registro = Registro(registro)
        self.reglas: list[Regla] = []
        self._proximo_id_regla = 1
        self.bitacora = ""
        self.despertares = 0
        self.dolares = 0.0
        # Ruido de sensores: su propio generador, derivado de la semilla.
        self.rng_sensores = np.random.default_rng(np.random.SeedSequence([semilla, 7]))
        self._indicadores: deque[dict] = deque(maxlen=TICKS_POR_HORA + 1)
        self._indicadores.append(dict(self.sim.mundo.ultimos_indicadores))
        self.controles = Controles(self)
        self._vistos_nac = 0
        self._vistos_mue = 0

    # ------------------------------------------------------------------ sensores
    def lectura(self, variable: str) -> float:
        """Lectura de un indicador con la incertidumbre del kit de campo."""
        return con_ruido(self.sim.mundo.ultimos_indicadores[variable], variable, self.rng_sensores)

    def tendencia(self, variable: str) -> int:
        ahora = self._indicadores[-1][variable]
        antes = self._indicadores[0][variable]
        if abs(ahora - antes) < UMBRAL_TENDENCIA[variable]:
            return 0
        return 1 if ahora > antes else -1

    def observar(self, motivos: list[str], ventana_horas: float = 2) -> Observacion:
        sim = self.sim
        ambiente = {v: {"zona": str(sim.niveles[v]), "tendencia": self.tendencia(v), "aprox": self.lectura(v)}
                    for v in VARIABLES_SENSOR}
        ambiente["luz"] = {"zona": str(sim.niveles["luz"]), "modo": sim.mundo.modo_luz}
        ambiente["agua"] = {"nivel_mm": sim.mundo.profundidad * 1000, "rellenador": sim.mundo.rellenador,
                            "aireador": sim.mundo.aireador}
        pendientes = [
            f"{ef.tipo} {ef.datos} llega en ~{max(0, ef.tick_listo - sim.tick) / TICKS_POR_HORA:.1f} h"
            for ef in sim.mundo.pendientes
        ]
        ventana = int(ventana_horas * TICKS_POR_HORA)
        colonia = []
        repro = sim.cfg.reproduccion
        if sim.n_criaturas > 1 or repro:
            for i, cr in enumerate(sim.criaturas):
                colonia.append({"numero": cr.id, "viva": cr.viva, "celda": (int(cr.x), int(cr.y)),
                                "sector": sim.mundo.sector_de(cr.x, cr.y),
                                "prof_mm": round(float(sim.mundo.prof()[cr.celda()]) * 1000, 1),
                                "etapa": ("con heterocistos" if getattr(cr, "fijando", False) else None) if sim.es_ciano
                                else ("adulta" if cr.adulta else "cría") if repro else None,
                                "sexo": "macho" if repro and cr.sexo == "macho" else None,
                                "conducta": sim.resumen_conducta(ventana, i)})
        poblacion = None
        if repro:
            poblacion = sim.poblacion()
            nuevos = sim.nacimientos[self._vistos_nac:]
            muertes = sim.muertes[self._vistos_mue:]
            self._vistos_nac, self._vistos_mue = len(sim.nacimientos), len(sim.muertes)
            causas: dict[str, int] = {}
            for m in muertes:
                k = "vejez" if m.get("vejez") else (m["causa"] or "?").split(",")[0]
                causas[k] = causas.get(k, 0) + 1
            poblacion.update({"nacieron": len(nuevos), "de_efipio": sum(1 for n in nuevos if n["sexual"]),
                              "murieron": len(muertes),
                              "causas": ", ".join(f"{v} de {k}" if k != "vejez"
                                                  else f"{v} por virus" if sim.es_ciano else f"{v} de vieja"
                                                  for k, v in causas.items())})
        primera = self.criatura_de_referencia()
        return Observacion(
            tick=sim.tick,
            hora=sim.hora_texto(),
            motivos=motivos,
            de_dia=sim.mundo.es_de_dia(sim.tick),
            ambiente=ambiente,
            conducta=sim.resumen_conducta(ventana, primera),
            sector_criatura=sim.mundo.sector_de(sim.criaturas[primera].x, sim.criaturas[primera].y),
            celda_criatura=(int(sim.criaturas[primera].x), int(sim.criaturas[primera].y)),
            pendientes=pendientes,
            reglas=[r.estado() for r in self.reglas],
            bitacora=self.bitacora,
            max_reglas=self.max_reglas,
            tokens_restantes=self.presupuesto.restantes,
            despertares_restantes_hoy=self.restantes_hoy(sim.tick),
            colonia=colonia,
            poblacion=poblacion,
            mundo=getattr(sim.cfg, "mundo", "pulgas"),
            hidra=bool(getattr(sim.cfg, "hidra", False)),
            toxina=self._toxina(sim) if sim.es_micro else None,
            prof_criatura_mm=round(float(sim.mundo.prof()[sim.criaturas[primera].celda()]) * 1000, 1),
        )

    def _toxina(self, sim) -> dict:
        """La microcistina como la mide un kit (±20 %): la media y el sector peor."""
        m, cfg = sim.mundo, sim.cfg
        sectores = m.medias_por_sector(m.toxina)
        sy, sx = np.unravel_index(int(np.argmax(sectores)), sectores.shape)
        ruido = lambda v: max(0.0, v * (1.0 + float(self.rng_sensores.normal(0, 0.2))))
        peor = float(sectores.max())
        zona = "colapso" if peor > cfg.toxina_colapso_ug else "riesgo" if peor > cfg.toxina_riesgo_ug else "seguro"
        return {"media": ruido(float(m.toxina.mean())), "peor": ruido(peor), "sector": (int(sx), int(sy)), "zona": zona}

    def criatura_de_referencia(self) -> int:
        """La primera criatura viva (o la primera, si no queda ninguna)."""
        vivas = self.sim.vivas()
        return vivas[0] if vivas else 0

    def registrar_lectura(self, tipo: str, sector: tuple[int, int] | None = None) -> None:
        """El agente miró algo (observar, leer con ruido o medir exacto): solo para el visor."""
        if self.emisor is not None:
            self.emisor.lectura(self, tipo, sector)

    # ------------------------------------------------------------------ reglas
    def aplicar_reglas(self) -> None:
        for r in self.reglas:
            if r.ultimo_disparo is not None and self.sim.tick - r.ultimo_disparo < r.espera_ticks:
                continue
            valor = self.lectura(r.variable)
            if (valor > r.umbral) if r.comparador == ">" else (valor < r.umbral):
                r.ultimo_disparo = self.sim.tick
                r.disparos += 1
                self.controles._ejecutar(r.accion, r.args, origen=f"regla {r.id}")

    # ------------------------------------------------------------------ jugar
    def jugar(self) -> dict:
        if self.emisor is not None:
            self.emisor.empezar(self)
        eventos: list[dict] = []
        for _ in range(self.total_ticks):
            motivos = self.despertador.revisar(self.sim, eventos)
            if motivos and self.puede_despertar():
                self._despertar(motivos)
            eventos = self.avanzar()
        resultado = self.resultado()
        self.registro.escribir({"tipo": "fin", **resultado})
        self.registro.cerrar()
        if self.emisor is not None:
            self.emisor.terminar(self, resultado)
        return resultado

    def restantes_hoy(self, tick: int) -> int:
        """Despertares que quedan hoy. Con el agente único los cuenta el cupo compartido
        (``cupo_restantes``, lo pone el mundo perpetuo)."""
        externo = getattr(self, "cupo_restantes", None)
        return externo() if externo else self.despertador.restantes_hoy(tick)

    def puede_despertar(self) -> bool:
        return not self.presupuesto.agotado and not getattr(self.jugador, "tope_alcanzado", False)

    def avanzar(self) -> list[dict]:
        """Reglas automáticas y un tick de simulación. Devuelve los eventos del tick."""
        sim = self.sim
        self.aplicar_reglas()
        eventos = sim.paso()
        d = self.contador.registrar(sim)
        self._indicadores.append(dict(sim.mundo.ultimos_indicadores))
        if sim.tick % TICKS_POR_HORA == 0:
            self._registrar_hora()
        if self.emisor is not None:
            self.emisor.tick(self, eventos, d)
        return eventos

    def _despertar(self, motivos: list[str]) -> None:
        inicio = self.preparar_despertar(motivos)
        self.jugador.despertar(inicio["obs"], self.controles)
        self.cerrar_despertar(inicio)

    def preparar_despertar(self, motivos: list[str]) -> dict:
        """Primera mitad de un despertar: arma lo que ve el agente."""
        self.despertares += 1
        return {"obs": self.observar(motivos), "motivos": motivos, "antes": len(self.sim.acciones),
                "tokens_antes": self.presupuesto.usados, "dolares_antes": self.dolares}

    def cerrar_despertar(self, inicio: dict) -> None:
        """Segunda mitad: registra lo que hizo el agente."""
        obs = inicio["obs"]
        acciones = [a for a in self.sim.acciones[inicio["antes"]:]
                    if not str(a.get("origen", "")).startswith("regla")]
        self.registro.escribir({
            "tipo": "despertar",
            "tick": obs.tick,
            "hora": obs.hora,
            "motivos": inicio["motivos"],
            "mensaje": obs.texto(),
            "acciones": acciones,
            "tokens": round(self.presupuesto.usados - inicio["tokens_antes"]),
            "costo_usd": round(self.dolares - inicio["dolares_antes"], 6),
        })
        if self.emisor is not None:
            self.emisor.despertar(self, obs, acciones)

    def _registrar_hora(self) -> None:
        sim = self.sim
        self.registro.escribir({
            "tipo": "hora",
            "tick": sim.tick,
            "hora": sim.hora_texto(),
            "indicadores": {k: round(v, 4) for k, v in sim.mundo.ultimos_indicadores.items()},
            "zonas": sim.zonas(),
            "oculto": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in sim.estado_oculto().items()},
            "x": round(sim.criatura.x, 2),
            "y": round(sim.criatura.y, 2),
            **({"colonia": [{**{k: (round(v, 4) if isinstance(v, float) else v)
                                for k, v in sim.estado_oculto(i).items()},
                             "id": c.id, "x": round(c.x, 2), "y": round(c.y, 2)}
                            for i, c in enumerate(sim.criaturas)]}
               if sim.n_criaturas > 1 or sim.cfg.reproduccion else {}),
            **({"poblacion": sim.poblacion(), "generacion_max": sim.generaciones} if sim.cfg.reproduccion else {}),
            "reglas": [r.describir() for r in self.reglas],
        })

    def resultado(self) -> dict:
        r = self.contador.resultado(self.sim.acciones)
        return {
            "jugador": self.jugador.nombre,
            "semilla": self.sim.semilla,
            "dias": self.total_ticks / TICKS_POR_DIA,
            **r,
            "acciones_de_reglas": sum(1 for a in self.sim.acciones if str(a.get("origen", "")).startswith("regla")),
            "despertares": self.despertares,
            "tokens": round(self.presupuesto.usados),
            "dolares": self.dolares,
            **({"llamadas_api": self.jugador.llamadas, "rechazos": self.jugador.rechazos,
                "errores_api": len(self.jugador.errores)} if hasattr(self.jugador, "llamadas") else {}),
        }


# ---------------------------------------------------------------------- herramientas
class Controles:
    """Las herramientas del agente (tabla «Herramientas» del diseño)."""

    def __init__(self, partida: Partida):
        self._p = partida
        self._turno = 0     # las reglas con "criatura" van rotando entre las vivas

    @property
    def _sim(self) -> Simulacion:
        return self._p.sim

    def _marcar(self, resultado: dict, origen: str) -> dict:
        self._sim.acciones[-1]["origen"] = origen
        return resultado

    # --- no hacer nada / mirar -------------------------------------------------
    def esperar(self, hasta_tick: int | None = None, horas: float | None = None) -> dict:
        """No hace nada. Puede pedir que lo despierten a una hora."""
        if horas is not None:
            hasta_tick = self._sim.tick + int(horas * TICKS_POR_HORA)
        if hasta_tick is not None:
            self._p.despertador.pedir(max(self._sim.tick + 1, int(hasta_tick)))
        return {"ok": True, "despierta_en_tick": hasta_tick}

    def observar(self, ventana_horas: float = 6, criatura: int | None = None) -> dict:
        """Resumen de conducta más largo o más fino. Solo cuesta tokens.

        ``criatura``: su número (desde 1). Sin número, con una colonia, devuelve
        el resumen de todas."""
        self._p.registrar_lectura("observar")
        sim = self._sim
        ventana = int(ventana_horas * TICKS_POR_HORA)
        if criatura is not None:
            i = self._indice(criatura)
            return {"criatura": sim.criaturas[i].id, **sim.resumen_conducta(ventana, i)}
        if sim.n_criaturas == 1 and not sim.cfg.reproduccion:
            return sim.resumen_conducta(ventana)
        return {"colonia": [{"criatura": c.id, "viva": c.viva,
                             **({"heterocistos": bool(getattr(c, "fijando", False))} if sim.es_ciano
                                else {"etapa": "adulta" if c.adulta else "cría", "sexo": c.sexo}
                                if sim.cfg.reproduccion else {}),
                             **sim.resumen_conducta(ventana, i)}
                            for i, c in enumerate(sim.criaturas)]}

    def _indice(self, criatura) -> int:
        """De número de criatura (su id, desde 1) a su lugar en la lista."""
        try:
            return self._sim.indice_de(int(criatura))
        except ValueError:
            ids = ", ".join(str(c.id) for c in self._sim.criaturas if c.viva)
            raise ValueError(f"no hay criatura {criatura}: las vivas son {ids or 'ninguna'}") from None

    def leer_ambiente(self, sx: int, sy: int) -> dict:
        """Detalle de un sector con el kit de campo: no toca nada, pero tiene su error."""
        self._p.registrar_lectura("leer", (sx, sy))
        rng = self._p.rng_sensores
        return {"sector": (sx, sy), **{k: round(con_ruido(v, k, rng), DECIMALES[k])
                                       for k, v in self._sim.mundo.valores_sector(sx, sy).items()}}

    def medir(self, sx: int, sy: int) -> dict:
        """Medición de laboratorio de un sector: mucho más fina, pero cuesta 300 tokens y
        perturba lo que mide. Para tomar la muestra hay que revolver el sector, que queda
        parejo (cada valor en su media), y si la criatura está ahí se sobresalta."""
        p = self._p
        m = self._sim.mundo
        valores = m.valores_sector(sx, sy)            # antes de revolver: la muestra
        p.presupuesto.cargo(COSTO_MEDIR)
        p.registrar_lectura("medir", (sx, sy))
        m.mezclar_sector(sx, sy)
        sobresalto = False
        for c in self._sim.criaturas:
            if c.viva and m.sector_de(c.x, c.y) == (sx, sy):
                c.estres = min(1.0, c.estres + 0.03)
                sobresalto = True
        incert = {k: float(f"{INCERTIDUMBRE_LAB[k][0] * abs(v) + INCERTIDUMBRE_LAB[k][1]:.1g}")
                  for k, v in valores.items()}
        return {"sector": (sx, sy), **{k: round(con_ruido(v, k, p.rng_sensores, INCERTIDUMBRE_LAB),
                                                DECIMALES[k] + 1) for k, v in valores.items()},
                "incertidumbre": incert,
                "perturbacion": "revolví el sector para la muestra" + (
                    ("; la criatura estaba ahí y se sobresaltó" if self._sim.n_criaturas == 1
                     else "; las criaturas que estaban ahí se sobresaltaron") if sobresalto else "")}

    def profundidad(self, x: int, y: int) -> dict:
        """Cuánta agua hay en la celda (x, y) y en su sector (mm). El fondo tiene lomas y
        cuencas: es un mapa, así que leerlo no cuesta nada ni toca nada."""
        m = self._sim.mundo
        n = self._sim.cfg.lado
        if not (0 <= x < n and 0 <= y < n):
            raise ValueError(f"celda fuera de la placa: ({x}, {y})")
        h = m.prof() * 1000
        ys, xs = m.rebanada_sector(*m.sector_de(x, y))
        return {"celda": (int(x), int(y)), "profundidad_mm": round(float(h[y, x]), 1),
                "sector": m.sector_de(x, y), "sector_media_mm": round(float(h[ys, xs].mean()), 1),
                "sector_min_mm": round(float(h[ys, xs].min()), 1), "sector_max_mm": round(float(h[ys, xs].max()), 1),
                "nivel_mm": round(m.profundidad * 1000, 1)}

    # --- actuar --------------------------------------------------------------------
    def tocar_suave(self, criatura: int = 1) -> dict:
        """Toca a una criatura (su número, desde 1)."""
        r = self._sim.tocar_suave(self._indice(criatura))
        return self._marcar(r, "agente")

    def poner_comida(self, x: int, y: int, cantidad: float) -> dict:
        return self._ejecutar("poner_comida", {"donde": (x, y), "cantidad": cantidad})

    def ajustar_sal(self, sx: int, sy: int, delta: float) -> dict:
        return self._ejecutar("ajustar_sal", {"sector": (sx, sy), "delta": delta})

    def ajustar_temperatura(self, delta: float) -> dict:
        return self._ejecutar("ajustar_temperatura", {"delta": delta})

    def luz(self, modo: str) -> dict:
        return self._ejecutar("luz", {"modo": modo})

    def limpiar(self, sx: int, sy: int) -> dict:
        return self._ejecutar("limpiar", {"sector": (sx, sy)})

    def cambiar_agua(self, fraccion: float) -> dict:
        return self._ejecutar("cambiar_agua", {"fraccion": fraccion})

    def aireador(self, encendido: bool) -> dict:
        return self._ejecutar("aireador", {"encendido": encendido})

    def _ejecutar(self, accion: str, args: dict, origen: str = "agente") -> dict:
        """Ejecuta una acción. ``"criatura"`` y ``"peor"`` se resuelven acá (útil en reglas)."""
        sim = self._sim
        m = sim.mundo
        if accion == "ajustar_temperatura":
            r = sim.ajustar_temperatura(args["delta"])
        elif accion == "luz":
            r = sim.luz(args["modo"])
        elif accion == "poner_comida":
            donde = args.get("donde", "criatura")
            if donde == "criatura":
                c = self._criatura_objetivo()
                x, y = int(c.x), int(c.y)
            else:
                x, y = donde
            r = sim.poner_comida(x, y, args["cantidad"])
        elif accion == "ajustar_sal":
            sx, sy = self._resolver_sector(args.get("sector", "criatura"))
            r = sim.ajustar_sal(sx, sy, args["delta"])
        elif accion == "limpiar":
            sx, sy = self._resolver_sector(args.get("sector", "peor"))
            r = sim.limpiar(sx, sy)
        elif accion == "cambiar_agua":
            r = sim.cambiar_agua(float(args.get("fraccion", 0.1)))
        elif accion == "aireador":
            r = sim.aireador(bool(args.get("encendido", True)))
        else:
            raise ValueError(f"acción desconocida: {accion!r}")
        return self._marcar(r, origen)

    def _resolver_sector(self, sector) -> tuple[int, int]:
        m = self._sim.mundo
        if sector == "criatura":
            c = self._criatura_objetivo()
            return m.sector_de(c.x, c.y)
        if sector == "peor":
            medias = m.medias_por_sector(m.desechos_totales())
            sy, sx = np.unravel_index(int(np.argmax(medias)), medias.shape)
            return int(sx), int(sy)
        return tuple(sector)

    def _criatura_objetivo(self):
        """Para "criatura" en una acción: va rotando entre las vivas."""
        sim = self._sim
        vivas = sim.vivas() or [0]
        c = sim.criaturas[vivas[self._turno % len(vivas)]]
        self._turno += 1
        return c

    # --- reglas y memoria --------------------------------------------------------
    def crear_regla(self, variable: str, comparador: str, umbral: float, accion: str,
                    args: dict | None = None, espera_horas: float = 1.0) -> dict:
        """Deja un termostato que actúa sin despertar al agente (hasta ``max_reglas``)."""
        if len(self._p.reglas) >= self._p.max_reglas:
            return {"ok": False, "error": f"ya hay {self._p.max_reglas} reglas; borrá una primero"}
        r = Regla(self._p._proximo_id_regla, variable, comparador, float(umbral), accion,
                  dict(args or {}), int(espera_horas * TICKS_POR_HORA))
        self._p._proximo_id_regla += 1
        self._p.reglas.append(r)
        return {"ok": True, "id": r.id, "regla": r.describir()}

    def borrar_regla(self, id: int) -> dict:
        antes = len(self._p.reglas)
        self._p.reglas = [r for r in self._p.reglas if r.id != id]
        return {"ok": len(self._p.reglas) < antes}

    def anotar(self, texto: str) -> dict:
        """Escribe la bitácora (reemplaza la anterior). Hasta 2.000 caracteres."""
        self._p.bitacora = texto[:LARGO_BITACORA]
        return {"ok": True, "cortado": len(texto) > LARGO_BITACORA}


def jugar(semilla: int, jugador: "Jugador", **kwargs) -> dict:
    """Atajo: arma una partida, la juega y devuelve el resultado."""
    return Partida(semilla, jugador, **kwargs).jugar()
