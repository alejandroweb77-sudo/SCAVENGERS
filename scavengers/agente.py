"""Etapa 3: un agente LLM que juega SCAVENGERS por la API de Claude.

Es otro ``Jugador``: recibe el mismo mensaje de despertar y usa las mismas
herramientas que las estrategias de base, ahora como herramientas (tool use)
de la API. Por defecto usa Claude Haiku 5.5.

La clave se lee del entorno (``ANTHROPIC_API_KEY``, o el inicio de sesión de
``ant auth login``): nunca se escribe en el código ni en archivos del repo.

Para probar sin gastar hay un cliente simulado (``ClienteSimulado``) que
responde con llamadas a herramientas armadas a mano, sin red.

Contexto de cada despertar: prefijo fijo (instrucciones + herramientas) en
caché, más un solo mensaje con los últimos 5 despertares, la bitácora y la
observación actual. Cada despertar es una conversación nueva: así nunca se
edita historial viejo y la caché del prefijo rinde.
"""

from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any

from .jugadores import Jugador
from .partida import ACCIONES_REGLA, VARIABLES_SENSOR, Controles, Observacion

MODELO_POR_DEFECTO = "claude-haiku-5-5"

# US$ por millón de tokens (entrada, salida), para prompts de hasta 100K tokens.
# Fuente: precios oficiales de Anthropic, leídos el 19/12/2026. La caché se cobra
# así: escritura (5 min) 1,25 × entrada; lectura 0,1 × entrada.
PRECIOS = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}

_PLANTILLA = """\
{intro}

Lo que no podés ver: el estado interno de cada criatura (energía, sal interna, \
cansancio, estrés, salud). Lo tenés que deducir de su conducta, que el mensaje \
te da criatura por criatura:
- Con hambre y alejándose de la comida gira mucho; saciada casi no gira.
- Quieta puede significar pausa saciada, sueño normal, sueño profundo por \
estrés, agotamiento por hambre o enfermedad. El contexto (hora, si comió, qué \
pasó antes) ayuda. tocar_suave() informa cómo responde, pero la estresa.
- Escapa del calor, del amoníaco, de los desechos y de los toques.
- Compiten por las algas: la más lenta o la de menos apetito puede pasar \
hambre aunque haya comida para el resto. Despiertas y muy juntas se estresan y \
se apartan; dormir juntas en las praderas no les molesta.

El ecosistema sigue la física y la química reales, a escala de laboratorio: es \
una bandeja de agua salobre de 32 × 32 cm y 2 cm de profundidad, con algas \
(la comida) que crecen con luz y hacen fotosíntesis. Lo que conviene saber:
- El calor se difunde entre celdas y el agua tarda unas 2 h en seguir a la \
sala, a la lámpara y a tu calefactor. Las olas de calor entran por un lado.
- El oxígeno se disuelve según la ley de Henry: con calor hay menos. Las algas \
lo producen de día y todo lo respira de noche.
- Ciclo del nitrógeno: los desechos se pudren en amonio; bacterias lo pasan a \
nitrito y a nitrato, gastando oxígeno. Las algas vuelven a tomar el nitrógeno. \
Sobrealimentar pudre comida y sube el amonio.
- Solo el amoníaco libre (NH3) es muy tóxico, y su parte crece con el pH y la \
temperatura. El pH sube de día con la fotosíntesis y baja con la respiración.
- La sal cuesta energía a la criatura si se aleja de 10 g/kg. La evaporación \
concentra todo lo disuelto; un rellenador repone agua dulce, salvo que falle.
- Su metabolismo se acelera con el calor (come y respira más).
- El fondo no es plano: tiene lomas (agua de unos 12 mm) y cuencas (unos 28 mm). \
En lo bajo el agua se calienta antes de día, llega más luz y crecen más algas. \
Los desechos, los pellets y el sedimento se deslizan cuesta abajo y se juntan \
en las cuencas; ahí el agua se mezcla poco con la de alrededor y el gas entra \
más despacio, así que puede faltar oxígeno y juntarse amoníaco. A las \
criaturas les gusta el agua algo baja y, estresadas, evitan bajar a las \
cuencas. profundidad(x, y) te dice cuánta agua hay en una celda y su sector.

Zonas seguras: temperatura 18 a 22 °C; sal 6 a 12 g/kg; O2 más de 5 mg/L; \
NH3 menos de 0,05 mg N/L; nitrito menos de 1; nitrato menos de 20; pH 6,5 a \
9; desechos menos de 3 mg N/L; comida 0,2 a 0,8 en algún sector. Más de 25 °C \
mata las algas y estresa mucho a la criatura.

Las lecturas tienen el error de un kit de campo: temperatura ±0,5 °C, sal ±1 \
g/kg, O2 ±0,3 mg/L, pH ±0,2, amonio, nitrito y nitrato ±20 %, comida y \
desechos ±10 %. medir() es una medición de laboratorio, unas 10 veces más \
fina, pero cuesta 300 tokens y perturba lo que mide: para tomar la muestra \
revuelve el sector (queda parejo) y sobresalta a las criaturas que estén ahí.

La placa es de 32×32 celdas, en 4×4 sectores de 8×8 (sx y sy van de 0 a 3). \
Hay perturbaciones: olas de calor, plagas que matan algas, fallas del \
rellenador (el nivel baja y todo se concentra) y contaminación orgánica.

Cómo se puntúa:
- Tensión de la colonia: la media de la distancia de cada criatura a su \
estado ideal. Pasarse del ideal también cuenta: sobrealimentar no es gratis.
- Tiempo con el ambiente en riesgo o colapso.
- El tamaño total de tus acciones, incluidas las de tus reglas.
- Un castigo por cada criatura que muere antes de tiempo (cría o adulta, no de vieja), proporcional a la población. Morir de vieja es natural y no se castiga.
- Una población que sube y baja mucho también resta: conviene una colonia estable.

Los efectos tardan: la comida sembrada madura en 2 h, la sal llega en 30 min, \
la temperatura sigue a los ajustes en unas horas, el amonio tarda un día en \
convertirse. Mirá "Efectos pendientes" antes de repetir algo.

Tenés pocos despertares por día de juego (el mensaje dice cuántos te quedan; \
el chequeo periódico también cuenta). Si se acaban, lo que pase te llega junto \
en el primer despertar del día siguiente, marcado con cuántas horas hace que \
pasó. Mientras dormís solo actúan tus reglas automáticas: condiciones sobre \
una lectura del ambiente que disparan una acción sin despertarte. Tenés una \
cantidad limitada de reglas a la vez (el mensaje dice cuántas usás y cuántas \
veces disparó cada una). Las acciones de las reglas también se cobran: una \
regla que dispara todo el tiempo cuesta tanto como hacerlo a mano.

Este juego premia la calma y la paciencia. Un buen cuidador no reacciona a \
cada cambio: observa, entiende cómo se comporta el ecosistema y deja que se \
sostenga solo. Muchas veces lo mejor es no hacer nada. Antes de actuar, \
preguntate:
- ¿Esto se corrige solo, o ya hay un efecto en camino?
- ¿Es algo que va a volver a pasar? Entonces una regla bien pensada sirve más \
que una acción a mano, y te deja dormir tranquilo.
- ¿Las reglas que ya tenés están ayudando, o disparan de más?
- ¿Sé lo suficiente para actuar, o conviene mirar más tarde?
Un error de más suele costar más que esperar un poco. Cuando actúes, hacelo \
con poco y dale tiempo al efecto.

Cómo jugar cada despertar:
- Usá pocas herramientas y respondé corto: los tokens son un presupuesto fijo.
- Terminá siempre el despertar llamando a esperar(). Si querés volver a mirar \
a una hora, pasale horas.
- Usá anotar() para guardar lo que aprendiste: la bitácora es tu única \
memoria entre despertares (reemplaza la anterior, hasta 2.000 caracteres).
"""

_INTRO = {
    "pulgas": """Sos el cuidador de SCAVENGERS, un ecosistema simulado con una colonia de pulgas de agua (Daphnia magna), pequeños crustáceos que filtran algas del agua. Empieza con unas pocas (el mensaje dice cuántas) y la colonia crece, envejece y se renueva sola. Cada una tiene un número que no se repite: las nuevas reciben números nuevos. Jugás una partida de evaluación por turnos: el mundo corre solo y te despierta solo cuando pasa algo o en un chequeo periódico.

Tu objetivo es que toda la colonia esté bien el mayor tiempo posible, con pocas intervenciones y pocos tokens.

Cómo se reproducen (la biología real de Daphnia):
- Una hembra madura en unos 6 días a 20 °C y después pone crías cada unos 3 días, al mudar. Con calor todo va más rápido; con frío, más lento. Viven unas 4 semanas y mueren de viejas.
- Con buenas condiciones las hembras se clonan: las crías son hembras casi idénticas a la madre (solo mutan un poco).
- Con estrés (amontonamiento, hambre, frío, amoníaco, poco oxígeno) aparecen machos, y una hembra que se cruza con un macho deja un efipio: dos huevos de resistencia que mezclan los genes de los dos y quedan latentes en el fondo hasta que las condiciones vuelven a ser buenas.
- Cada una hereda su tolerancia al calor y a la sal, su metabolismo, su tamaño y su gusto por la profundidad: la colonia se adapta con las generaciones.
- La comida y la química ponen el límite de cuántas caben. Muchas juntas ensucian más el agua y comen más algas.""",
    "fijo": """Sos el cuidador de SCAVENGERS, un ecosistema simulado con una colonia fija de criaturas parecidas a pulgas de agua: de 1 a 6 (el mensaje dice cuántas y las numera desde 1). No se reproducen. Son de la misma especie, pero cada una es un poco distinta: más grande o más chica, con más o menos metabolismo. Jugás una partida de evaluación por turnos: el mundo corre solo y te despierta solo cuando pasa algo o en un chequeo periódico.

Tu objetivo es que toda la colonia esté bien el mayor tiempo posible, con pocas intervenciones y pocos tokens.""",
    "hidra": """Sos el cuidador de SCAVENGERS, un ecosistema simulado de agua dulce con una colonia fija de hidras verdes (Hydra viridissima): pólipos de ~1 cm, mitad animal y mitad vegetal, que llevan algas Chlorella dentro de sus células. De 1 a 6 (el mensaje dice cuántas y las numera desde 1); no se reproducen. Jugás una partida de evaluación por turnos: el mundo corre solo y te despierta solo cuando pasa algo o en un chequeo periódico.

En este mundo cambia lo siguiente respecto de lo que se explica abajo (lo de abajo se escribió para una bandeja salobre con pulgas de agua):
- El agua es dulce: la sal segura es de 0 a 1 g/kg, y más de 2 g/kg es colapso. ajustar_sal con delta negativo cambia agua por agua dulce; no agregues sal.
- La comida no crece sola: son nauplios de Artemia que ponés vos con poner_comida. En agua dulce mueren en unas 2 o 3 horas y se pudren (suben los desechos y el amonio). Las hidras casi no se mueven, así que la comida sirve solo en la celda de cada una. En cultivo se les da de comer 2 o 3 veces por semana; que no haya comida en el agua es lo normal.
- Aguantan ayunos de unas dos semanas. Con luz, sus algas internas les pagan parte del gasto, así que de día la reserva baja más despacio.
- Las algas libres del agua son Chlorella vulgaris y Chlorella sorokiniana. Las hidras no se las comen: compiten con ellas por la luz (las sombrean) y toman el nitrógeno del agua. Con agua tibia (más de 30 °C) gana C. sorokiniana; a 20 °C gana C. vulgaris.
- Conducta: "pausa" es pegada al fondo con los tentáculos extendidos, esperando presas (lo más común); "avanzar" es deslizarse para cambiar de lugar (con hambre lo hacen más); "dormir" es contraída; "dormir_estres" es contraída en bolita por estrés; "escapar" es soltarse del fondo.

Tu objetivo es que toda la colonia esté bien el mayor tiempo posible, con pocas intervenciones y pocos tokens.""",
    "cianobacterias": """Sos el cuidador de SCAVENGERS, un ecosistema simulado con una población de cianobacterias: filamentos de Nodularia spumigena, la cianobacteria de las floraciones del mar Báltico. Empieza con unos pocos filamentos (el mensaje dice cuántos) y la población crece sola. Cada filamento tiene un número que no se repite. Jugás una partida de evaluación por turnos: el mundo corre solo y te despierta solo cuando pasa algo o en un chequeo periódico.

Tu objetivo es que toda la población esté bien el mayor tiempo posible, con pocas intervenciones y pocos tokens.

Cómo viven (la biología real de las cianobacterias):
- Hacen fotosíntesis: con luz guardan carbono y sueltan oxígeno; de noche lo respiran. No comen las algas: compiten con ellas por la luz y el nitrógeno.
- Toman amonio y nitrato del agua para crecer. Si falta, forman heterocistos y fijan nitrógeno del aire: crecen más lento, pero agregan nitrógeno al ecosistema.
- Flotan con vesículas de gas: de día buscan el agua baja, donde hay más luz; de noche se hunden un poco. Se mueven despacio y no nadan.
- Cuando un filamento duplica su tamaño, se parte en dos: la hija es un clon con alguna mutación. Con frío, oscuridad larga o hambre forman acinetos, células de resistencia que esperan en el fondo y germinan con luz y calor.
- Les gusta el calor (crecen mejor arriba de 25 °C) y toleran más amoníaco y pH alto que un animal, pero sin oxígeno de noche se mueren, y la luz de más con la reserva llena las daña (se ven quietas y se recuperan a oscuras).
- Una floración densa enturbia el agua, se sombrea sola y contagia virus que la frenan: es el límite natural. Morir por un virus es natural y no se castiga.

Cómo leer su conducta: deslizándose está activa; quieta de día con luz es una reserva llena (bien); quieta y encogida es estrés; de noche reposan.""",
    "microcystis": """Sos el cuidador de SCAVENGERS, un ecosistema simulado con forma de bahía (costa curva con playa baja, y agua más honda hacia la boca, como una bahía del Río de la Plata) donde vive una población de Microcystis aeruginosa, la cianobacteria de las floraciones verdes de la costa uruguaya. Empieza con unas pocas colonias (el mensaje dice cuántas) y la población crece sola. Cada colonia tiene un número que no se repite. Jugás una partida de evaluación por turnos: el mundo corre solo y te despierta solo cuando pasa algo o en un chequeo periódico.

Tu objetivo es que toda la población esté bien el mayor tiempo posible, con el agua sana y con poca toxina, con pocas intervenciones y pocos tokens.

Cómo viven (la biología real de Microcystis):
- Son colonias de células en mucílago. Hacen fotosíntesis: con luz guardan carbono y sueltan oxígeno; de noche lo respiran. No comen las algas: compiten con ellas por la luz y el nitrógeno.
- No fijan nitrógeno del aire: crecen con el amonio y el nitrato del agua. Cuanto más nitrógeno hay (comida que se pudre, desechos), más crece la floración. Les gusta el calor: crecen mejor arriba de 25 °C.
- Flotan con vesículas de gas: de día, con calma, suben y se juntan contra la orilla de la bahía, en el agua baja, donde se forma la espuma; de noche se hunden un poco. Con frío o hambre bajan al sedimento y vuelven cuando hay luz y calor.
- Cuando una colonia duplica su tamaño, se parte en dos (un clon con alguna mutación). Una floración densa se sombrea sola y contagia virus que la frenan; morir por un virus es natural y no se castiga.
- Producen microcistina, una toxina que daña el hígado. Queda dentro de las células y sale al agua cuando mueren, así que se junta donde se juntan las colonias: en la orilla. Las bacterias la degradan en unos días, y un cambio de agua la diluye. El mensaje dice cuánta hay en promedio y en el sector peor: más de 24 µg/L (la guía de la OMS para bañarse) cuenta como ambiente en riesgo, y más de 100 como colapso.

Cómo leer su conducta: deslizándose está activa; quieta de día con luz es una reserva llena (bien); quieta y encogida es estrés; de noche reposan.""",
}


def instrucciones(mundo: str = "pulgas") -> str:
    """Las instrucciones del agente para uno de los tres mundos."""
    return _PLANTILLA.replace("{intro}", _INTRO.get(mundo, _INTRO["pulgas"]))


INSTRUCCIONES = instrucciones("pulgas")

# Lo que se suma a las instrucciones cuando un solo agente cuida los cuatro mundos.
COMPARTIDO = """

Un solo cuidador para cuatro mundos: vos cuidás también los otros tres \
ecosistemas de SCAVENGERS (hidra verde y Chlorella, pulgas de agua, \
cianobacterias y Microcystis en la bahía), uno por vez. Cada despertar es de \
un solo mundo: el mensaje dice cuál. Los despertares son un cupo compartido \
por día de juego, con al menos uno guardado para cada mundo: gastar de más en \
uno le quita a los otros. Tu memoria es un cuaderno en dos partes: anotar() \
reemplaza la bitácora de este mundo, y anotar_general() reemplaza la parte \
general, que ves en todos los mundos (hasta 1.500 caracteres). En la general \
guardá solo lo que vale para cualquier ecosistema: qué funciona, qué conviene \
evitar, cuánto tarda cada efecto.

Te mira gente en un vivo de YouTube. Antes de esperar(), llamá a contar() con \
una frase en primera persona, de hasta 140 caracteres, para quien mira: qué \
hiciste o por qué no tocaste nada, y cómo lo vivís como cuidador. Sin cifras \
de más, sin dar consejos ni hablarle a nadie en particular."""




def _herramienta(nombre: str, descripcion: str, props: dict | None = None,
                 requeridos: list[str] | None = None) -> dict:
    return {
        "name": nombre,
        "description": descripcion,
        "input_schema": {
            "type": "object",
            "properties": props or {},
            "required": requeridos or [],
            "additionalProperties": False,
        },
    }


SECTOR = {"sx": {"type": "integer", "minimum": 0, "maximum": 3},
          "sy": {"type": "integer", "minimum": 0, "maximum": 3}}

HERRAMIENTAS = [
    _herramienta("esperar", "No hace nada y termina el despertar. Es la acción normal. "
                 "Con horas, pedís que te despierten de nuevo en esas horas de juego.",
                 {"horas": {"type": "number", "minimum": 0.5, "maximum": 48}}),
    _herramienta("observar", "Resumen de la conducta observable en una ventana más larga: de una criatura "
                 "(su número, desde 1) o, sin número, de toda la colonia.",
                 {"ventana_horas": {"type": "number", "minimum": 0.5, "maximum": 72},
                  "criatura": {"type": "integer", "minimum": 1}}, ["ventana_horas"]),
    _herramienta("leer_ambiente", "Todas las variables de un sector con el kit de campo (con su error). "
                 "No toca nada.", SECTOR, ["sx", "sy"]),
    _herramienta("medir", "Medición de laboratorio de un sector: 10 veces más fina, con su incertidumbre. "
                 "Descuenta 300 tokens, revuelve el sector y sobresalta a las criaturas que estén ahí.", SECTOR,
                 ["sx", "sy"]),
    _herramienta("profundidad", "Cuánta agua hay en la celda (x, y) y en su sector (media, mínimo y "
                 "máximo, en mm): muestra lomas y cuencas. Es un mapa: no cuesta nada ni toca nada.",
                 {"x": {"type": "integer", "minimum": 0, "maximum": 31},
                  "y": {"type": "integer", "minimum": 0, "maximum": 31}}, ["x", "y"]),
    _herramienta("tocar_suave", "Toca a una criatura (su número, desde 1; por defecto la 1) para ver si "
                 "responde. Le sube el estrés.",
                 {"criatura": {"type": "integer", "minimum": 1}}),
    _herramienta("poner_comida", "Siembra algas en la celda (x, y) y sus vecinas. Madura en 2 h. "
                 "Lo que pase de la capacidad del lugar se pudre.",
                 {"x": {"type": "integer", "minimum": 0, "maximum": 31},
                  "y": {"type": "integer", "minimum": 0, "maximum": 31},
                  "cantidad": {"type": "number", "minimum": 0, "maximum": 0.3}}, ["x", "y", "cantidad"]),
    _herramienta("ajustar_sal", "Disuelve sal (delta > 0, g/kg) o cambia agua del sector por agua dulce "
                 "(delta < 0). Hasta ±2 g/kg. Llega en 30 min.",
                 {**SECTOR, "delta": {"type": "number", "minimum": -2, "maximum": 2}},
                 ["sx", "sy", "delta"]),
    _herramienta("ajustar_temperatura", "Calefacción (delta > 0) o frío (delta < 0), hasta ±2 °C por vez y "
                 "±8 °C en total. La temperatura tarda horas en seguirlo.",
                 {"delta": {"type": "number", "minimum": -2, "maximum": 2}}, ["delta"]),
    _herramienta("luz", "Ciclo normal, siempre encendida o apagada.",
                 {"modo": {"type": "string", "enum": ["normal", "encendida", "apagada"]}}, ["modo"]),
    _herramienta("limpiar", "Sifón: saca el 80 % de los desechos de un sector y renueva el 20 % de su agua. "
                 "Estresa a las criaturas que estén ahí.", SECTOR, ["sx", "sy"]),
    _herramienta("cambiar_agua", "Completa con agua dulce lo evaporado y cambia una fracción del agua de toda "
                 "la bandeja (hasta 0,3) por agua salobre nueva de 10 g/kg: baja amonio, nitrito y nitrato.",
                 {"fraccion": {"type": "number", "minimum": 0.01, "maximum": 0.3}}, ["fraccion"]),
    _herramienta("aireador", "Enciende o apaga el aireador de burbujas: sube el oxígeno, pero también saca "
                 "CO2 y sube el pH.", {"encendido": {"type": "boolean"}}, ["encendido"]),
    _herramienta("crear_regla",
                 "Deja una regla automática que actúa sin despertarte cuando la lectura con ruido "
                 "de la variable cruza el umbral, y después espera espera_horas antes de poder volver a "
                 "disparar. La cantidad de reglas a la vez es limitada. \"criatura\" en una regla va "
                 "rotando entre las criaturas vivas. args según la acción: "
                 "ajustar_temperatura {delta}; ajustar_sal {sector: [sx, sy] o \"criatura\", delta}; "
                 "limpiar {sector: [sx, sy] o \"peor\"}; poner_comida {donde: [x, y] o \"criatura\", cantidad}; "
                 "luz {modo}; cambiar_agua {fraccion}; aireador {encendido}.",
                 {"variable": {"type": "string", "enum": list(VARIABLES_SENSOR)},
                  "comparador": {"type": "string", "enum": [">", "<"]},
                  "umbral": {"type": "number"},
                  "accion": {"type": "string", "enum": list(ACCIONES_REGLA)},
                  "args": {"type": "object"},
                  "espera_horas": {"type": "number", "minimum": 0.5, "maximum": 24}},
                 ["variable", "comparador", "umbral", "accion", "args"]),
    _herramienta("borrar_regla", "Quita una regla por su número.",
                 {"id": {"type": "integer"}}, ["id"]),
    _herramienta("anotar", "Reemplaza tu bitácora (hasta 2.000 caracteres). Es tu memoria entre despertares.",
                 {"texto": {"type": "string"}}, ["texto"]),
]


ANOTAR_GENERAL = _herramienta(
    "anotar_general", "Reemplaza la parte general de tu cuaderno (hasta 1.500 caracteres): lo que aprendiste "
    "que sirve en cualquiera de los cuatro mundos. La ves en todos los despertares.",
    {"texto": {"type": "string"}}, ["texto"])
CONTAR = _herramienta(
    "contar", "Una frase en primera persona (hasta 140 caracteres) para la gente que mira el vivo: qué hiciste "
    "o por qué no tocaste nada, y cómo lo vivís. Sale en pantalla hasta el próximo despertar de este mundo.",
    {"texto": {"type": "string", "maxLength": 200}}, ["texto"])
LARGO_FRASE = 160
HERRAMIENTAS_COMPARTIDO = [*HERRAMIENTAS, ANOTAR_GENERAL, CONTAR]


def costo_usd(modelo: str, uso: Any) -> float:
    entrada, salida = PRECIOS.get(modelo, PRECIOS[MODELO_POR_DEFECTO])
    nueva = getattr(uso, "input_tokens", 0) or 0
    escrita = getattr(uso, "cache_creation_input_tokens", 0) or 0
    leida = getattr(uso, "cache_read_input_tokens", 0) or 0
    sale = getattr(uso, "output_tokens", 0) or 0
    return (nueva * entrada + escrita * entrada * 1.25 + leida * entrada * 0.1 + sale * salida) / 1e6


# ---------------------------------------------------------------------- el agente
@dataclass
class Recuerdo:
    hora: str
    motivos: list[str]
    hizo: list[str]

    def texto(self) -> str:
        return f"- {self.hora} ({'; '.join(self.motivos)}): {', '.join(self.hizo) or 'nada'}"


class AgenteLLM(Jugador):
    """Un agente LLM con tool use, bucle manual por despertar."""

    def __init__(
        self,
        modelo: str = MODELO_POR_DEFECTO,
        cliente: Any = None,
        esfuerzo: str = "low",
        tope_usd: float = 0.50,
        max_rondas: int = 6,
        max_tokens: int = 2048,
        historial: int = 5,
        cuaderno: Any = None,
        respaldo_simulado: bool = False,
    ):
        """
        cliente: un ``anthropic.Anthropic()`` o un ``ClienteSimulado``. Si es
            None, se crea uno real al primer despertar (lee la clave del entorno).
        esfuerzo: ``output_config.effort`` (low, medium, high...). Bajo = menos
            tokens de pensamiento.
        tope_usd: gasto máximo por partida. Al llegar, el agente deja de
            despertarse y la partida sigue sin él.
        max_rondas: llamadas a la API como mucho por despertar.
        cuaderno: un ``compartido.Cuaderno``. Con él, el agente es el único de
            los cuatro mundos: suma la parte general del cuaderno y la
            herramienta anotar_general, y recuerda los despertares de cada mundo
            por separado.
        respaldo_simulado: si la API rechaza la clave (vencida, borrada, sin
            crédito o sin credenciales), sigue jugando el ``ClienteSimulado`` en
            vez de cortar. Para el mundo perpetuo, que no puede quedarse sin
            cuidador; las partidas de evaluación cortan.
        """
        self.modelo = modelo
        self.nombre = "simulado" if isinstance(cliente, ClienteSimulado) else modelo
        self._cliente = cliente
        self.esfuerzo = esfuerzo
        self.tope_usd = tope_usd
        self.max_rondas = max_rondas
        self.max_tokens = max_tokens
        self._historial = historial
        self._recuerdos: dict[str, deque[Recuerdo]] = {}
        self.cuaderno = cuaderno
        self.aviso = ""             # lo agrega el mundo perpetuo (el cupo compartido), si hay
        self.respaldo_simulado = respaldo_simulado
        self._respaldo: ClienteSimulado | None = None   # el simulado que entró porque falló la clave
        self._obs = None
        self.gasto_usd = 0.0
        self.llamadas = 0
        self.rechazos = 0
        self.errores: list[str] = []
        self._mundo = "pulgas"      # cuál de los tres mundos cuida (lo dice cada despertar)

    # ------------------------------------------------------------------ cliente
    @property
    def cliente(self):
        if self._cliente is None:
            try:
                import anthropic
            except ImportError as e:  # pragma: no cover - depende del entorno
                raise SystemExit("Falta el SDK de Anthropic: pip install -e \".[agente]\"") from e
            self._cliente = anthropic.Anthropic()
        return self._cliente

    @property
    def en_respaldo(self) -> bool:
        return self._respaldo is not None

    def _pasar_a_respaldo(self, motivo: str) -> ClienteSimulado:
        if self._respaldo is None:
            print(f"  ! la API no acepta la clave ({motivo}): sigue el agente simulado hasta que se "
                  "reinicie el mundo con una clave buena", flush=True)
            self.errores.append(f"respaldo: {motivo}")
            self._respaldo = ClienteSimulado()
            self.nombre = f"simulado (falló {self.modelo})"
        self._respaldo.obs = self._obs
        return self._respaldo

    def _cliente_activo(self):
        if self._respaldo is not None:
            return self._respaldo
        try:
            return self.cliente
        except Exception as e:  # noqa: BLE001 - sin SDK o sin credenciales al crear el cliente
            if not self.respaldo_simulado:
                raise
            return self._pasar_a_respaldo(type(e).__name__)

    @property
    def tope_alcanzado(self) -> bool:
        return self.gasto_usd >= self.tope_usd

    @property
    def recuerdos(self) -> deque[Recuerdo]:
        """Los últimos despertares del mundo que está cuidando ahora."""
        return self._recuerdos.setdefault(self._mundo, deque(maxlen=self._historial))

    # ------------------------------------------------------------------ un despertar
    def mensaje(self, obs: Observacion) -> str:
        partes = []
        if self.cuaderno is not None:
            general = self.cuaderno.texto.strip() or "(vacía todavía)"
            partes.append(f"Parte general de tu cuaderno: \"{general}\"")
        if self.aviso:
            partes.append(self.aviso)
        if self.recuerdos:
            partes.append("Tus últimos despertares:\n" + "\n".join(r.texto() for r in self.recuerdos))
        partes.append(obs.texto())
        return "\n\n".join(partes)

    def despertar(self, obs: Observacion, ctl: Controles) -> None:
        self._mundo = "hidra" if getattr(obs, "hidra", False) else getattr(obs, "mundo", "pulgas")
        self._obs = obs
        if self.cuaderno is not None and hasattr(ctl, "_p"):
            ctl._p.frase = ""              # la frase es de este despertar: si no cuenta nada, no queda la vieja
        for c in (self._cliente, self._respaldo):
            if isinstance(c, ClienteSimulado):
                c.obs = obs                # el simulador decide con la observación, sin leer el texto
        if self.tope_alcanzado:
            ctl.esperar()
            return
        mensajes: list[dict] = [{"role": "user", "content": self.mensaje(obs)}]
        hizo: list[str] = []
        for _ in range(self.max_rondas):
            if self.tope_alcanzado or ctl._p.presupuesto.agotado:
                break
            respuesta = self._llamar(mensajes, ctl)
            if respuesta is None:
                break
            if respuesta.stop_reason == "refusal":
                self.rechazos += 1
                break
            if respuesta.stop_reason == "max_tokens":
                break  # una llamada cortada puede traer herramientas incompletas
            usos = [b for b in respuesta.content if b.type == "tool_use"]
            if not usos:
                break  # terminó sin herramientas (o se quedó sin max_tokens)
            mensajes.append({"role": "assistant", "content": respuesta.content})
            resultados, termina = [], False
            for uso in usos:
                contenido, es_error = self._ejecutar(uso.name, uso.input, ctl)
                resultados.append({"type": "tool_result", "tool_use_id": uso.id,
                                   "content": contenido, **({"is_error": True} if es_error else {})})
                if not es_error:
                    hizo.append(_resumen_accion(uso.name, uso.input))
                termina = termina or uso.name == "esperar"
            if termina:
                break
            mensajes.append({"role": "user", "content": resultados})
        self.recuerdos.append(Recuerdo(obs.hora, obs.motivos, [h for h in hizo if not h.startswith("esperar")]))

    def _llamar(self, mensajes: list[dict], ctl: Controles):
        try:
            cliente = self._cliente_activo()
            respuesta = cliente.messages.create(
                model=self.modelo,
                max_tokens=self.max_tokens,
                system=[{"type": "text", "text": instrucciones(self._mundo) + (COMPARTIDO if self.cuaderno else ""),
                         "cache_control": {"type": "ephemeral"}}],
                tools=HERRAMIENTAS_COMPARTIDO if self.cuaderno is not None else HERRAMIENTAS,
                messages=mensajes,
                output_config={"effort": self.esfuerzo},
                cache_control={"type": "ephemeral"},
            )
        except Exception as e:  # noqa: BLE001 - se separa por tipo abajo
            if self._respaldo is None and self.respaldo_simulado and _clave_rechazada(e):
                self._pasar_a_respaldo(type(e).__name__)
                return self._llamar(mensajes, ctl)
            return self._error_api(e)
        self.llamadas += 1
        uso = respuesta.usage
        costo = 0.0 if cliente is self._respaldo else costo_usd(self.modelo, uso)   # el respaldo no gasta
        self.gasto_usd += costo
        ctl._p.dolares += costo
        ctl._p.presupuesto.cobrar(
            entrada=(uso.input_tokens or 0) + (getattr(uso, "cache_creation_input_tokens", 0) or 0),
            salida=uso.output_tokens or 0,
            cache_lectura=getattr(uso, "cache_read_input_tokens", 0) or 0,
        )
        return respuesta

    def _error_api(self, e: Exception):
        try:
            import anthropic
        except ImportError:  # pragma: no cover
            raise e
        if isinstance(e, (anthropic.AuthenticationError, anthropic.PermissionDeniedError)):
            raise SystemExit(
                "La API rechazó las credenciales. Revisá ANTHROPIC_API_KEY o corré `ant auth login`.") from e
        if isinstance(e, anthropic.NotFoundError):
            raise SystemExit(f"La API no encontró el modelo {self.modelo!r}.") from e
        if isinstance(e, (anthropic.RateLimitError, anthropic.APIStatusError, anthropic.APIConnectionError)):
            # Ya reintentó el SDK. Este despertar se pierde; la partida sigue.
            self.errores.append(f"{type(e).__name__}: {e}")
            return None
        raise e

    # ------------------------------------------------------------------ herramientas
    def _ejecutar(self, nombre: str, entrada: Any, ctl: Controles) -> tuple[str, bool]:
        if not isinstance(entrada, dict):
            return "Error: la entrada tiene que ser un objeto JSON.", True
        if nombre == "contar":
            if self.cuaderno is None or not isinstance(entrada.get("texto"), str):
                return "Error: contar necesita texto (y el modo de agente único).", True
            frase = " ".join(entrada["texto"].split())[:LARGO_FRASE]
            ctl._p.frase = frase
            return json.dumps({"ok": True, "en_pantalla": frase}, ensure_ascii=False), False
        if nombre == "anotar_general":
            if self.cuaderno is None or not isinstance(entrada.get("texto"), str):
                return "Error: anotar_general necesita texto (y el modo de agente único).", True
            return json.dumps(self.cuaderno.escribir(entrada["texto"]), ensure_ascii=False), False
        try:
            r = _llamar_herramienta(nombre, entrada, ctl)
        except (KeyError, TypeError, ValueError) as e:
            return f"Error: {e}", True
        return json.dumps(r, ensure_ascii=False, default=_a_json), False


def _clave_rechazada(e: Exception) -> bool:
    """La API no va a andar con esta clave hasta que alguien la cambie."""
    try:
        import anthropic
    except ImportError:  # pragma: no cover
        return False
    if isinstance(e, (anthropic.AuthenticationError, anthropic.PermissionDeniedError, anthropic.NotFoundError)):
        return True
    texto = str(e).lower()
    if isinstance(e, anthropic.BadRequestError) and "credit balance" in texto:
        return True
    return isinstance(e, TypeError) and "authentication" in texto   # sin ninguna credencial


def _a_json(v: Any) -> Any:
    if isinstance(v, tuple):
        return list(v)
    if hasattr(v, "item"):
        return v.item()
    return str(v)


def _llamar_herramienta(nombre: str, e: dict, ctl: Controles) -> dict:
    if nombre == "esperar":
        return ctl.esperar(horas=e.get("horas"))
    if nombre == "observar":
        return ctl.observar(float(e["ventana_horas"]),
                            int(e["criatura"]) if e.get("criatura") is not None else None)
    if nombre == "leer_ambiente":
        return ctl.leer_ambiente(int(e["sx"]), int(e["sy"]))
    if nombre == "medir":
        return ctl.medir(int(e["sx"]), int(e["sy"]))
    if nombre == "profundidad":
        return ctl.profundidad(int(e["x"]), int(e["y"]))
    if nombre == "tocar_suave":
        return ctl.tocar_suave(int(e.get("criatura", 1)))
    if nombre == "poner_comida":
        return ctl.poner_comida(int(e["x"]), int(e["y"]), float(e["cantidad"]))
    if nombre == "ajustar_sal":
        return ctl.ajustar_sal(int(e["sx"]), int(e["sy"]), float(e["delta"]))
    if nombre == "ajustar_temperatura":
        return ctl.ajustar_temperatura(float(e["delta"]))
    if nombre == "luz":
        return ctl.luz(str(e["modo"]))
    if nombre == "limpiar":
        return ctl.limpiar(int(e["sx"]), int(e["sy"]))
    if nombre == "cambiar_agua":
        return ctl.cambiar_agua(float(e["fraccion"]))
    if nombre == "aireador":
        return ctl.aireador(bool(e["encendido"]))
    if nombre == "crear_regla":
        args = dict(e.get("args") or {})
        for clave in ("sector", "donde"):
            if isinstance(args.get(clave), list):
                args[clave] = tuple(int(v) for v in args[clave])
        return ctl.crear_regla(str(e["variable"]), str(e["comparador"]), float(e["umbral"]),
                               str(e["accion"]), args, float(e.get("espera_horas", 1.0)))
    if nombre == "borrar_regla":
        return ctl.borrar_regla(int(e["id"]))
    if nombre == "anotar":
        return ctl.anotar(str(e["texto"]))
    raise ValueError(f"herramienta desconocida: {nombre}")


def _resumen_accion(nombre: str, entrada: dict) -> str:
    if not entrada:
        return nombre
    args = ", ".join(f"{k}={v}" for k, v in entrada.items() if k != "texto")
    return f"{nombre}({args})"


# ---------------------------------------------------------------------- modo de prueba
class ClienteSimulado:
    """Imita ``client.messages.create`` sin red ni clave, para tests y pruebas.

    Por defecto juega como un termostato: en el primer despertar deja tres
    reglas y anota. Después cuida lo básico, como ``jugadores.Termostato``: a las
    hidras les da presas junto a cada una cada dos días (solo comen lo que pone el
    cuidador), en los otros mundos siembra si la comida está baja y fuera de zona,
    y corrige la sal fuera de zona; si no hace falta nada, espera. Para eso lee la
    observación del despertar (``obs``, la pone ``AgenteLLM``). Con ``guion`` devuelve esas respuestas en
    orden (cada una con ``stop_reason``, ``content`` y opcionalmente ``usage``).
    El uso de tokens que reporta es inventado, con valores típicos.
    """

    USO = SimpleNamespace(input_tokens=700, output_tokens=150,
                          cache_creation_input_tokens=0, cache_read_input_tokens=2500)

    def __init__(self, guion: list[dict] | None = None):
        self.guion = list(guion) if guion else None
        self.pedidos: list[dict] = []
        self.messages = self   # para poder llamar cliente.messages.create(...)
        self._n = 0
        self.obs = None                    # la observación del despertar en curso
        self._ultima_comida = -10 ** 9     # tick de la última comida a las hidras

    def create(self, **kwargs):
        self.pedidos.append({**kwargs, "messages": list(kwargs["messages"])})  # copia: la lista sigue creciendo
        self._n += 1
        if self.guion is not None:
            paso = self.guion.pop(0) if self.guion else {"stop_reason": "end_turn", "content": []}
            return _respuesta(paso.get("stop_reason", "tool_use"), paso.get("content", []), paso.get("usage"))
        self._contar = any(h.get("name") == "contar" for h in kwargs.get("tools") or [])
        return self._termostato(kwargs["messages"])

    def _termostato(self, mensajes: list[dict]):
        ultimo = mensajes[-1]["content"]
        if isinstance(ultimo, str) and "Reglas activas (0 de" in ultimo:
            return _respuesta("tool_use", [
                _uso("crear_regla", {"variable": "temperatura", "comparador": ">", "umbral": 24,
                                     "accion": "ajustar_temperatura", "args": {"delta": -2}}),
                _uso("crear_regla", {"variable": "temperatura", "comparador": "<", "umbral": 16,
                                     "accion": "ajustar_temperatura", "args": {"delta": 2}}),
                _uso("crear_regla", {"variable": "desechos", "comparador": ">", "umbral": 4.5,
                                     "accion": "limpiar", "args": {"sector": "peor"}, "espera_horas": 3}),
                _uso("anotar", {"texto": "reglas: enfriar >24, calentar <16, limpiar >4,5"}),
                *self._frase("Dejé tres reglas para el calor, el frío y la suciedad. Ahora toca mirar sin tocar."),
            ])
        if isinstance(ultimo, str):        # primera ronda del despertar: ¿hace falta algo?
            usos = self._cuidar(self.obs)
            if usos:
                return _respuesta("tool_use", usos)
        if isinstance(ultimo, str):
            return _respuesta("tool_use", [*self._frase("Todo tranquilo. Miro, no toco: el mundo se sostiene solo."),
                                           _uso("esperar", {})])
        return _respuesta("tool_use", [_uso("esperar", {})])

    def _frase(self, texto: str) -> list:
        return [_uso("contar", {"texto": texto})] if getattr(self, "_contar", False) else []

    def _cuidar(self, obs) -> list:
        """Lo mínimo para que el mundo no se muera de hambre (ver ``jugadores.Termostato``)."""
        if obs is None:
            return []
        usos = []
        vivas = [c for c in (getattr(obs, "colonia", None) or []) if c.get("viva")]
        celdas = [tuple(c["celda"]) for c in vivas] or [tuple(obs.celda_criatura)]
        amb = obs.ambiente
        if getattr(obs, "hidra", False):
            # Nauplios junto a cada hidra cada dos días (en cultivo, 2 o 3 veces por semana).
            if obs.tick - self._ultima_comida >= 2 * 1440:
                self._ultima_comida = obs.tick
                usos += [_uso("poner_comida", {"x": x, "y": y, "cantidad": 0.3}) for x, y in celdas]
        elif amb["comida"]["zona"] != "seguro" and amb["comida"]["aprox"] < 0.2:
            usos += [_uso("poner_comida", {"x": x, "y": y, "cantidad": 0.3}) for x, y in celdas]
        if amb["sal"]["zona"] != "seguro":
            sx, sy = obs.sector_criatura
            if getattr(obs, "hidra", False):
                delta = -min(2.0, max(0.3, amb["sal"]["aprox"] - 0.5))   # agua dulce: solo baja
            else:
                delta = -2.0 if amb["sal"]["aprox"] > 9.0 else 2.0
            usos.append(_uso("ajustar_sal", {"sx": sx, "sy": sy, "delta": delta}))
        if usos:
            hechos = {"poner_comida": "presas junto a cada hidra" if getattr(obs, "hidra", False)
                      else "comida junto a cada criatura", "ajustar_sal": "corregí la sal"}
            nota = "; ".join(dict.fromkeys(hechos[u.name] for u in usos))
            usos.append(_uso("anotar", {"texto": f"día {obs.tick // 1440}: {nota}"}))
            usos += self._frase(f"{nota[0].upper()}{nota[1:]}. Ahora espero a ver cómo responde.")
            usos.append(_uso("esperar", {}))
        return usos


def _uso(nombre: str, entrada: dict) -> SimpleNamespace:
    _uso.n = getattr(_uso, "n", 0) + 1
    return SimpleNamespace(type="tool_use", id=f"toolu_sim_{_uso.n}", name=nombre, input=entrada)


def _respuesta(stop_reason: str, content: list, uso: Any = None) -> SimpleNamespace:
    return SimpleNamespace(stop_reason=stop_reason, content=content, usage=uso or ClienteSimulado.USO)
