"""El mundo perpetuo: corre sin fin, a reloj, y se puede mirar en vivo.

    python -m scavengers.perpetuo                       # agente simulado, 1 día de juego cada 24 min
    python -m scavengers.perpetuo --jugador haiku       # el agente de verdad (usa la API)

Abre el visor en http://127.0.0.1:8765. Diferencias con una partida de evaluación:

- **Ritmo:** reloj fijo (por defecto 1 minuto de juego por segundo real: un día
  cada 24 minutos). No espera al agente: mientras piensa, el mundo sigue.
- **Sin fin:** si la criatura muere, a las 24 h de juego aparece otra.
- **Topes por día de juego**, no por partida: despertares (3), tokens y dólares.
- **Guarda el estado** cada hora de juego para retomarlo si se reinicia
  (``--retomar``), y escribe un archivo del visor por día de juego.
"""

from __future__ import annotations

import argparse
import json
import pickle
import signal
import sys
import threading
import time
from pathlib import Path

from .config import MUNDOS, TICKS_POR_HORA, TICKS_POR_DIA, Config, config_de_mundo
from .reflexion import Diario, guardar as guardar_reflexion, reflexionar
from . import semana
from .emisor import Emisor
from .jugadores import TODOS, crear
from .compartido import Cuaderno, Cupo
from .partida import Partida, Presupuesto
from .servidor import Difusor, crear_servidor, en_hilo, imprimir_direcciones

CAMPOS_ESTADO = ("sim", "reglas", "_proximo_id_regla", "bitacora", "despertador", "contador",
                 "rng_sensores", "despertares", "dolares", "_indicadores")


class ControlesConCandado:
    """Las herramientas del agente, pero cada llamada toma el candado del mundo.

    El agente piensa en otro hilo mientras el mundo sigue corriendo; así sus
    acciones nunca caen en medio de un tick.
    """

    def __init__(self, controles, candado: threading.Lock):
        self._controles = controles
        self._candado = candado
        self._p = controles._p

    def __getattr__(self, nombre):
        valor = getattr(self._controles, nombre)
        if not callable(valor) or nombre.startswith("_"):
            return valor

        def con_candado(*args, **kwargs):
            with self._candado:
                return valor(*args, **kwargs)
        return con_candado


class MundoPerpetuo:
    def __init__(
        self,
        semilla: int = 0,
        jugador: str = "simulado",
        nombre: str | None = None,
        velocidad: float = 1.0,
        carpeta: str | Path = "mundo",
        tokens_por_dia: int = 40_000,
        tope_usd_dia: float = 0.10,
        despertares_por_dia: int = 3,
        max_reglas: int | None = None,
        difusor: Difusor | None = None,
        perturbaciones: bool = True,
        criaturas: int = Config.num_criaturas,
        mundo: str = "pulgas",
        reflexion_cada: int = 30,
        agente=None,
        cupo: Cupo | None = None,
    ):
        """``agente`` y ``cupo``: con ``--agente-unico``, el mismo agente para todos los mundos y el
        cupo de despertares que comparten (ver ``scavengers.compartido``)."""
        self.velocidad = velocidad
        self.clave = mundo
        self.carpeta = Path(carpeta)
        self.carpeta.mkdir(parents=True, exist_ok=True)
        self.tokens_por_dia = tokens_por_dia
        self.tope_usd_dia = tope_usd_dia
        self.difusor = difusor
        opciones = {"tope_usd": tope_usd_dia} if jugador in ("haiku", "simulado") else {}
        if jugador == "haiku":
            opciones["respaldo_simulado"] = True    # si falla la clave, cuida el simulado
        self.cupo = cupo
        self.jugador = agente if agente is not None else crear(jugador, **opciones)
        self._tick0: int | None = None      # para contar el día de juego común a todos los mundos
        self.emisor = Emisor(enviar=difusor.enviar if difusor else None, nombre=nombre or f"semilla {semilla}",
                             velocidad=velocidad)
        kwargs = {} if max_reglas is None else {"max_reglas": max_reglas}
        self.p = Partida(semilla, self.jugador, dias=0, config=config_de_mundo(mundo, perturbaciones=perturbaciones, num_criaturas=criaturas),
                         presupuesto_tokens=tokens_por_dia, despertares_por_dia=despertares_por_dia,
                         perpetuo=True, emisor=self.emisor, **kwargs)
        if cupo is not None:
            self.p.cupo_restantes = lambda: cupo.restantes(self.clave, self.tick_comun)
        self.candado = threading.Lock()
        self.controles = ControlesConCandado(self.p.controles, self.candado)
        self._pensando: threading.Thread | None = None
        self._en_espera: list[str] = []      # motivos que llegaron mientras pensaba
        self._eventos: list[dict] = []
        self._dia = -1
        self.detener = threading.Event()
        # Qué opina el agente: un diario por día y, cada ``reflexion_cada`` días, una reflexión.
        self.nombre_jugador = jugador
        self.diario = Diario(self.carpeta)
        self.reflexion_cada = reflexion_cada
        self._reflexionando: threading.Thread | None = None
        # Las últimas visitas del agente, para la página del cuaderno (sobreviven a un reinicio).
        self.visitas: list[dict] = []
        if self.ruta_visitas.exists():
            try:
                self.visitas = json.loads(self.ruta_visitas.read_text(encoding="utf-8"))[-VISITAS:]
            except (OSError, ValueError):
                self.visitas = []

    # ------------------------------------------------------------------ estado
    @property
    def ruta_visitas(self) -> Path:
        return self.carpeta / "visitas.json"

    def _anotar_visita(self, inicio: dict) -> None:
        """Con el candado tomado, después de ``cerrar_despertar``."""
        obs = inicio["obs"]
        acciones = [self.emisor._accion(a) for a in self.p.sim.acciones[inicio["antes"]:]
                    if not str(a.get("origen", "")).startswith("regla")]
        self.visitas.append({"n": self.p.despertares, "tick": obs.tick, "hora": obs.hora, "motivos": obs.motivos,
                             "acciones": acciones, "frase": getattr(self.p, "frase", "") or "",
                             "real": time.time()})
        self.visitas = self.visitas[-VISITAS:]
        tmp = self.ruta_visitas.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.visitas, ensure_ascii=False, default=str), encoding="utf-8")
        tmp.replace(self.ruta_visitas)

    def resumen_cuaderno(self) -> dict:
        """La página de este mundo en el cuaderno del agente."""
        with self.candado:
            return {"hora": self.p.sim.hora_texto(), "bitacora": self.p.bitacora,
                    "reglas": [r.describir() for r in self.p.reglas], "visitas": list(reversed(self.visitas)),
                    "pensando": self._pensando is not None}

    @property
    def ruta_estado(self) -> Path:
        return self.carpeta / "estado.pickle"

    def guardar(self) -> None:
        datos = {k: getattr(self.p, k) for k in CAMPOS_ESTADO}
        datos["gasto_usd"] = getattr(self.jugador, "gasto_usd", 0.0)
        tmp = self.ruta_estado.with_suffix(".tmp")
        with open(tmp, "wb") as f:
            pickle.dump(datos, f)
        tmp.replace(self.ruta_estado)

    def retomar(self) -> bool:
        """Carga el último estado guardado. Usar solo con archivos propios:
        pickle puede ejecutar código al cargar."""
        if not self.ruta_estado.exists():
            return False
        with open(self.ruta_estado, "rb") as f:
            datos = pickle.load(f)
        for k in CAMPOS_ESTADO:
            setattr(self.p, k, datos[k])
        if hasattr(self.jugador, "gasto_usd"):
            guardado = datos.get("gasto_usd", 0.0)
            # El agente único lo guarda cada mundo: vale el mayor.
            self.jugador.gasto_usd = max(self.jugador.gasto_usd, guardado) if self.cupo else guardado
        self.diario._acciones_antes = len(self.p.sim.acciones)   # el diario sigue desde acá
        return True

    # ------------------------------------------------------------------ correr
    def _archivo_del_dia(self, dia: int) -> Path:
        return self.carpeta / f"dia-{dia:05d}.jsonl"

    def _nuevo_dia(self, dia: int) -> None:
        """Topes por día: tokens y dólares vuelven a empezar. Archivo nuevo para el visor."""
        if self._dia >= 0:
            self.diario.cerrar_dia(self._dia, self.p)
            if self.reflexion_cada > 0 and dia > 0 and dia % self.reflexion_cada == 0:
                self._reflexionar(dia)
        self._dia = dia
        if self._pensando is None:
            self.p.presupuesto = Presupuesto(self.tokens_por_dia)
        if hasattr(self.jugador, "tope_usd") and self.cupo is None:   # el agente único: lo topea el cupo
            self.jugador.tope_usd = self.jugador.gasto_usd + self.tope_usd_dia
        self.emisor.rotar(self._archivo_del_dia(dia), self.p)

    def _reflexionar(self, dia: int) -> None:
        """Pide la reflexión en otro hilo, para que el mundo no se frene mientras Haiku escribe."""
        entradas = self.diario.ultimos(self.reflexion_cada)
        tick = self.p.sim.tick

        def trabajo():
            r = reflexionar(entradas, self.clave, self.nombre_jugador)
            ruta = guardar_reflexion(self.carpeta, dia, self.clave, r)
            print(f"[{MUNDOS.get(self.clave, self.clave)}] reflexión del día {dia} "
                  f"({'Haiku' if r['autor'] == 'haiku' else 'resumen sin API'}) → {ruta}", flush=True)
            with self.candado:
                self.emisor.reflexion(tick, dia, r["texto"], r["autor"])

        self._reflexionando = threading.Thread(target=trabajo, daemon=True)
        self._reflexionando.start()

    @property
    def tick_comun(self) -> int:
        """Ticks desde que arrancó este proceso: igual en todos los mundos."""
        if self._tick0 is None:
            self._tick0 = self.p.sim.tick
        return self.p.sim.tick - self._tick0

    def _aviso_cupo(self) -> str:
        e = self.cupo.estado(self.tick_comun)
        otros = ", ".join(f"{MUNDOS.get(m, m)} {n}" for m, n in e["por_mundo"].items())
        return (f"Este despertar es de {MUNDOS.get(self.clave, self.clave)}. Cupo compartido: llevás "
                f"{e['usados']} de {e['cupo']} despertares en el último día de juego, contando este ({otros}).")

    def _pensar(self, motivos: list[str]) -> None:
        try:
            with self.candado:
                inicio = self.p.preparar_despertar(motivos)
                self.emisor.pensando(self.p, inicio["obs"])
            if self.cupo is not None:
                self.jugador.aviso = self._aviso_cupo()
            try:
                self.jugador.despertar(inicio["obs"], self.controles)
            except SystemExit as e:
                # Sin credenciales o sin modelo: se avisa y el mundo sigue con sus reglas.
                print(f"  ! el agente se detuvo: {e}", file=sys.stderr, flush=True)
            except Exception as e:  # noqa: BLE001 - un despertar fallido no frena el mundo
                print(f"  ! el agente falló en este despertar: {e}", file=sys.stderr, flush=True)
            with self.candado:
                self.p.cerrar_despertar(inicio)
                try:
                    self._anotar_visita(inicio)
                except OSError as e:
                    print(f"  ! no pude guardar la visita: {e}", file=sys.stderr, flush=True)
        finally:
            with self.candado:
                self._pensando = None
            if self.cupo is not None:
                self.cupo.liberar()

    def paso(self) -> None:
        """Un tick de juego (más un posible despertar, que corre en otro hilo)."""
        p = self.p
        with self.candado:
            if p.sim.dia != self._dia:
                self._nuevo_dia(p.sim.dia)
            motivos = p.despertador.revisar(p.sim, self._eventos)
            if motivos:
                self._en_espera += [m for m in motivos if m not in self._en_espera]
            if self._en_espera and self._pensando is None and p.puede_despertar():
                turno = "si" if self.cupo is None else self.cupo.pedir(
                    self.clave, self.tick_comun, getattr(self.jugador, "gasto_usd", 0.0))
                if turno == "si":
                    motivos, self._en_espera = self._en_espera, []
                    self._pensando = threading.Thread(target=self._pensar, args=(motivos,), daemon=True)
                    self._pensando.start()
                elif turno == "no":
                    self._en_espera = []   # sin cupo en este día de juego: solo actúan las reglas
                # "ocupado": el agente está con otro mundo; este espera su turno
            elif self._en_espera and not p.puede_despertar():
                self._en_espera = []   # sin presupuesto hoy: solo actúan las reglas
            self._eventos = p.avanzar()
            self.diario.eventos(self._eventos)
            if p.sim.tick % TICKS_POR_HORA == 0:
                self.diario.hora(p.sim)
                self.emisor.vaciar()
                self.guardar()

    def correr(self, dias: float | None = None, reloj: bool = True, informe_cada: int = 6 * TICKS_POR_HORA) -> None:
        """Corre hasta ``dias`` días de juego más (None = sin fin) o hasta ``detener``."""
        p = self.p
        if self.emisor.linea_inicio is None:
            self.emisor.empezar(p)
        fin = None if dias is None else p.sim.tick + int(dias * TICKS_POR_DIA)
        segundos_por_tick = 1.0 / self.velocidad if reloj else 0.0
        proximo = time.monotonic()
        while not self.detener.is_set() and (fin is None or p.sim.tick < fin):
            self.paso()
            if p.sim.tick % informe_cada == 0:
                print(f"[{MUNDOS.get(self.clave, self.clave)}] {p.sim.linea()}  · despertares {p.despertares}"
                      + (f" · visores {self.difusor.conectados}" if self.difusor else ""), flush=True)
            if not reloj:
                if self._pensando is not None:
                    self._pensando.join()   # sin reloj (pruebas): esperar al agente
                continue
            proximo += segundos_por_tick
            espera = proximo - time.monotonic()
            if espera > 0:
                self.detener.wait(espera)
            elif espera < -5:
                proximo = time.monotonic()   # se atrasó mucho (la compu durmió): no correr para alcanzar
        if self._pensando is not None:
            self._pensando.join(timeout=60)
        if self._reflexionando is not None:
            self._reflexionando.join(timeout=60)
        with self.candado:
            self.emisor.vaciar(movimiento=True)
            self.guardar()


VISITAS = 20   # cuántas visitas guarda cada mundo para la página del cuaderno

ORDEN_CANAL = ("pulgas", "fijo", "cianobacterias", "microcystis")


class Canal:
    """Qué ecosistema muestra la transmisión: cambia cada ``horas`` reales, en ``orden``. El
    comienzo queda en ``canal.json``, así que al reiniciar (con o sin --retomar) sigue la cuenta."""

    def __init__(self, carpeta: str | Path, horas: float, orden: list[str], reloj=time.time):
        self.horas, self.orden, self.reloj = horas, list(orden), reloj
        self.ruta = Path(carpeta) / "canal.json"
        datos = {}
        if self.ruta.exists():
            try:
                datos = json.loads(self.ruta.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                datos = {}
        if datos.get("orden") != self.orden or datos.get("horas") != self.horas:
            datos = {"inicio": self.reloj(), "horas": self.horas, "orden": self.orden}
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            self.ruta.write_text(json.dumps(datos), encoding="utf-8")
        self.inicio = float(datos["inicio"])

    def ahora(self) -> dict:
        tramo = self.horas * 3600.0
        transcurrido = max(0.0, self.reloj() - self.inicio)
        n = int(transcurrido // tramo)
        return {"mundo": self.orden[n % len(self.orden)], "siguiente": self.orden[(n + 1) % len(self.orden)],
                "cambia_en_s": round(tramo * (n + 1) - transcurrido), "horas": self.horas}


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(
        prog="python -m scavengers.perpetuo",
        description="Mundo perpetuo de SCAVENGERS, a reloj, con el visor en vivo.")
    a.add_argument("--jugador", default="simulado", choices=list(TODOS),
                   help="quién cuida el mundo (por defecto 'simulado', sin API). 'haiku' usa la API y cuesta")
    a.add_argument("--semilla", type=int, default=0)
    a.add_argument("--nombre", help="nombre del mundo en pantalla (por defecto 'semilla N')")
    a.add_argument("--velocidad", type=float, default=1.0,
                   help="minutos de juego por segundo real (por defecto 1: un día cada 24 min)")
    a.add_argument("--carpeta", default="mundo", help="dónde guarda el estado y un archivo del visor por día")
    a.add_argument("--retomar", action="store_true", help="sigue desde el último estado guardado en --carpeta")
    a.add_argument("--puerto", type=int, default=8765, help="puerto del visor (por defecto 8765)")
    a.add_argument("--host", default="127.0.0.1",
                   help="dónde escucha el visor (por defecto solo esta compu); 0.0.0.0 = toda la red "
                        "local, para verlo desde el teléfono en el mismo Wi-Fi")
    a.add_argument("--sin-visor", action="store_true", help="no abre el servidor web")
    a.add_argument("--despertares-por-dia", type=int, default=3)
    a.add_argument("--max-reglas", type=int)
    a.add_argument("--tokens-por-dia", type=int, default=40_000)
    a.add_argument("--tope-usd-dia", type=float, default=0.10, help="gasto máximo del agente LLM por día de juego")
    a.add_argument("--reflexion-cada", type=int, default=30, metavar="DIAS",
                   help="cada cuántos días de juego el agente escribe qué opina (por defecto 30; 0 = nunca). "
                        "Con ANTHROPIC_API_KEY en el entorno la escribe Haiku; sin clave, un resumen sin API")
    a.add_argument("--canal-horas", type=float, default=0, metavar="HORAS",
                   help="para la transmisión: con /?vivo&canal el visor muestra un ecosistema por vez y pasa "
                        "al siguiente cada tantas horas reales (por ejemplo 24). Los cuatro mundos siguen "
                        "corriendo; solo cambia cuál se ve")
    a.add_argument("--canal-orden", default=",".join(ORDEN_CANAL),
                   help="el orden de la rotación (por defecto pulgas,fijo,cianobacterias,microcystis)")
    a.add_argument("--agente-unico", action="store_true",
                   help="un solo agente cuida todos los mundos, con un cuaderno compartido (parte general en "
                        "--carpeta/cuaderno-general.txt) y un cupo de despertares para repartir")
    a.add_argument("--cupo-por-dia", type=int, default=12, metavar="N",
                   help="con --agente-unico: despertares por día de juego para todos los mundos juntos, con al "
                        "menos uno para cada mundo (por defecto 12). --tope-usd-dia pasa a ser el tope de todos")
    a.add_argument("--dias", type=float, help="parar después de tantos días de juego (por defecto, nunca)")
    a.add_argument("--sin-reloj", action="store_true", help="corre lo más rápido posible (para generar pruebas)")
    a.add_argument("--sin-perturbaciones", action="store_true")
    a.add_argument("--criaturas", type=int, default=Config.num_criaturas, choices=range(1, 7), metavar="N",
                   help=f"criaturas de la colonia, de 1 a 6 (por defecto {Config.num_criaturas}); "
                        "al retomar sigue la colonia guardada")
    a.add_argument("--mundo", default="todos", choices=[*MUNDOS, "todos"],
                   help="fijo (sin reproducción), pulgas (Daphnia), cianobacterias, o todos (por defecto): "
                        "los tres a la vez, cada uno en una subcarpeta de --carpeta, y en el visor un menú "
                        "para pasar de uno a otro")
    args = a.parse_args(argv)

    claves = list(MUNDOS) if args.mundo == "todos" else [args.mundo]
    if args.mundo == "todos" and (Path(args.carpeta) / "estado.pickle").exists():
        print(f"En {args.carpeta}/ hay un mundo guardado de antes (uno solo). Para seguirlo: --mundo (el de ese "
              f"mundo) --retomar; para los tres mundos a la vez, usá otra --carpeta.", file=sys.stderr)
        return 1
    agente = cupo = None
    if args.agente_unico:
        if args.jugador not in ("haiku", "simulado"):
            print("--agente-unico es para los agentes LLM: --jugador haiku (o simulado, sin API).", file=sys.stderr)
            return 1
        cupo = Cupo(claves, args.cupo_por_dia, args.tope_usd_dia)
        agente = crear(args.jugador, tope_usd=float("inf"), cuaderno=Cuaderno(args.carpeta),
                       respaldo_simulado=True if args.jugador == "haiku" else None)
    mundos: dict[str, MundoPerpetuo] = {}
    for clave in claves:
        carpeta = Path(args.carpeta) / clave if args.mundo == "todos" else Path(args.carpeta)
        difusor = None if args.sin_visor else Difusor()
        nombre = args.nombre or f"semilla {args.semilla}"
        mundos[clave] = MundoPerpetuo(args.semilla, args.jugador, nombre, args.velocidad, carpeta,
                                      args.tokens_por_dia, args.tope_usd_dia,
                                      args.cupo_por_dia if args.agente_unico else args.despertares_por_dia,
                                      args.max_reglas, difusor, not args.sin_perturbaciones, args.criaturas, clave,
                                      args.reflexion_cada, agente=agente, cupo=cupo)
    for clave, mundo in mundos.items():
        if not args.retomar and mundo.ruta_estado.exists():
            print(f"Ya hay un mundo guardado en {mundo.carpeta}/. Para seguirlo, agregá --retomar; "
                  f"para empezar otro, usá otra --carpeta.", file=sys.stderr)
            return 1
        if args.retomar:
            if mundo.retomar():
                print(f"Retomo {MUNDOS[clave]} en {mundo.p.sim.hora_texto()}, generación {mundo.p.sim.generaciones}.")
            else:
                print(f"No hay estado guardado en {mundo.carpeta}: empiezo {MUNDOS[clave]} de cero.")
    if args.jugador == "haiku" and args.agente_unico:
        print(f"Ojo: 'haiku' llama a la API de Anthropic. Un solo agente para {len(mundos)} mundos: hasta "
              f"{args.cupo_por_dia} despertares y US$ {args.tope_usd_dia:.2f} por día de juego entre todos "
              f"({1440 / args.velocidad / 3600:.1f} h reales).", flush=True)
    elif args.jugador == "haiku":
        n = len(mundos)
        print(f"Ojo: 'haiku' llama a la API de Anthropic. Tope: US$ {args.tope_usd_dia:.2f} por día de juego "
              f"y por mundo ({n} mundo{'s' if n > 1 else ''}: hasta US$ {n * args.tope_usd_dia:.2f} por día de juego, "
              f"que a esta velocidad son {1440 / args.velocidad / 3600:.1f} h reales).", flush=True)
    servidor = None
    if not args.sin_visor:
        canal = None
        if args.canal_horas > 0:
            orden = [m for m in args.canal_orden.split(",") if m in mundos] or list(mundos)
            canal = Canal(args.carpeta, args.canal_horas, orden)
            c = canal.ahora()
            print(f"Canal: ahora {MUNDOS[c['mundo']]}; cambia a {MUNDOS[c['siguiente']]} en "
                  f"{c['cambia_en_s'] / 3600:.1f} h (cada {args.canal_horas:g} h). Abrí /?vivo&transmision&canal", flush=True)
        servidor = crear_servidor(args.puerto, args.host,
                                  difusor={k: m.difusor for k, m in mundos.items()},
                                  nombres={k: MUNDOS[k] for k in mundos},
                                  en_pantalla=canal.ahora if canal else None,
                                  cuaderno=lambda: {
                                      "agente": next(iter(mundos.values())).jugador.nombre,
                                      "unico": agente is not None,
                                      "general": agente.cuaderno.texto if agente is not None else None,
                                      "semanas": list(reversed(semana.leer(args.carpeta)))[:8] if agente is not None else [],
                                      "cupo": cupo.estado(next(iter(mundos.values())).tick_comun) if cupo else None,
                                      "mundos": [{"clave": k, "nombre": MUNDOS[k], **m.resumen_cuaderno()}
                                                 for k, m in mundos.items()]})
        en_hilo(servidor)
        imprimir_direcciones("Visor en vivo (Ctrl+C para parar):", args.host, args.puerto, "/?vivo")

    fin_semana = threading.Event()
    if agente is not None and args.mundo == "todos":
        # Cada 7 días reales, la anotación semanal del agente único (semana.py).
        semana.en_hilo(args.carpeta, list(mundos), args.velocidad, fin_semana)

    def parar(*_):
        fin_semana.set()
        for m in mundos.values():
            m.detener.set()
    signal.signal(signal.SIGINT, parar)
    signal.signal(signal.SIGTERM, parar)
    hilos = []
    for clave, m in list(mundos.items())[1:]:
        h = threading.Thread(target=m.correr, args=(args.dias,), kwargs={"reloj": not args.sin_reloj},
                             name=f"mundo-{clave}", daemon=True)
        h.start()
        hilos.append(h)
    primero = next(iter(mundos.values()))
    primero.correr(args.dias, reloj=not args.sin_reloj)
    for h in hilos:
        h.join()
    if servidor:
        servidor.shutdown()
    for clave, m in mundos.items():
        print(f"{MUNDOS[clave]}: paré en {m.p.sim.hora_texto()}. Estado guardado en {m.ruta_estado}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
