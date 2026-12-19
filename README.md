# SCAVENGERS

Un terrario simulado con una criatura adentro, pensado como banco de pruebas para agentes de IA.
El agente cuida el ambiente y la criatura, pero no ve lo que siente la criatura: lo tiene que deducir
de cómo se mueve. Gana quien la mantiene bien con pocas intervenciones y pocos tokens. Las personas
miran la partida sin poder tocarla.

## Estado: etapas 1 a 4 de 5

**Etapa 1, el simulador sin LLM:**

- la placa de 32×32 con comida, sal, desechos, temperatura y luz, que evoluciona sola;
- las zonas seguro / riesgo / colapso de cada variable, con histéresis;
- la criatura con su estado oculto (energía, sal interna, cansancio, estrés, salud) y sus seis modos de conducta;
- perturbaciones con semilla (ola de calor, plaga, evaporación, contaminación);
- las intervenciones sobre el mundo (poner comida, ajustar sal y temperatura, luz, limpiar, tocar), con sus límites y efectos que tardan;
- guardar y retomar una partida, y el modo mundo perpetuo (si la criatura muere, aparece otra a las 24 h).

**Etapa 2, puntaje, despertadores y registro, con estrategias de base:**

- el puntaje de tensión de Keramati y Gutkin, con los términos de ecosistema, acciones y muerte;
- los despertadores: cambio de zona, conducta observable, chequeo cada 12 h y la hora pedida, con topes;
- lo que ve el agente al despertarse (sensores con ruido, conducta, efectos pendientes, reglas, bitácora) y sus herramientas, incluidas hasta 6 reglas automáticas (configurable);
- el presupuesto fijo de tokens por partida (para la etapa 3; las estrategias de base no gastan);
- un registro JSONL por partida: un resumen por hora de juego y cada despertar;
- tres jugadores fijos: nunca hacer nada, termostato y sobreactuar, y la evaluación que los compara.

**Etapa 3, el agente LLM por API:**

- un agente con Claude Haiku 5.5 que juega con las mismas herramientas y el mismo mensaje de despertar (tool use de la API de Claude);
- tope de gasto por partida, tope de llamadas por despertar y la cuenta de tokens y dólares de cada despertar;
- un modo de prueba sin API (`simulado`), con respuestas armadas a mano, para probar todo sin gastar.

**Etapa 4, el visor web y el mundo perpetuo en vivo:**

- un visor en 16:9 (1920×1080) para el público: el mundo como un campo de partículas en vista isométrica con cámara que gira, la criatura como un enjambre de símbolos, la nube de probabilidad de lo que cree el agente, las reglas como líneas, una lupa por celda, los signos vitales, la tensión y una bitácora;
- sonido generativo sin tonalidad: un zumbido que se desafina con la tensión, un pulso percusivo y clics de medición;
- repetir cualquier partida guardada (`--visor` en `evaluar`, y `python -m scavengers.ver`);
- el mundo perpetuo a reloj, que no espera al agente y se puede mirar en vivo;
- un script para transmitirlo 24/7 en YouTube.

Todavía **no** hay servidor MCP (etapa 5).

Los criterios de las dos etapas están cubiertos por tests:

1. Sin intervenir y sin perturbaciones, la criatura vive 7 días sana (probado con 20 semillas).
2. Con una ola de calor, muere si nadie actúa. Con un termostato simple que enfría, sobrevive.
3. El termostato les gana a nunca hacer nada y a sobreactuar, y sobreactuar pierde contra él.
4. El agente LLM corre su bucle de herramientas, respeta los topes y maneja rechazos y errores (probado con el cliente simulado, sin red).

## Cómo correrlo

Necesitás Python 3.10 o más nuevo.

```bash
cd WORK/SCAVENGERS
git pull
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
```

Una partida de 3 días con la semilla 0:

```bash
python -m scavengers --dias 3
```

Una ola de calor el día 1, mostrando los eventos y la placa al final:

```bash
python -m scavengers --dias 4 --ola-de-calor 1 --eventos --mapa
```

Un mes de mundo perpetuo con perturbaciones, una línea cada 12 h:

```bash
python -m scavengers --dias 30 --perpetuo --eventos --cada 12
```

Todas las opciones: `python -m scavengers --help`.

En cada línea, `comi sal temp dese` es el ambiente (`!` = riesgo, `X` = colapso) y
`E S C Es` son energía, sal interna, cansancio y estrés de la criatura: su estado oculto, que el
agente nunca va a ver. En el mapa, la densidad de comida va de ` ` a `#`, `x` son desechos y `@` es la criatura.

Los tests:

```bash
pytest
```

Tardan unos 20 segundos y no llaman a ninguna API. Un día de juego corre en unos 0,2 segundos.

Las partidas de evaluación de las tres estrategias de base (10 semillas de 30 días, en paralelo;
en una compu de 4 núcleos tarda menos de un minuto):

```bash
python -m scavengers.evaluar --semillas 10 --dias 30
python -m scavengers.evaluar --semillas 3 --dias 10 --registro partidas/   # además guarda un JSONL por partida
python -m scavengers.evaluar --sin-perturbaciones --semillas 4 --dias 10  # mundo en calma
```

## Usarlo desde Python

```python
from scavengers import Simulacion, Config, ola_de_calor, TICKS_POR_DIA

sim = Simulacion(semilla=3)
sim.correr_dias(2)
print(sim.linea())               # estado en una línea
print(sim.zonas())               # zona de cada variable
print(sim.resumen_conducta())    # lo que vería el agente
print(sim.estado_oculto())       # lo que ve el público, nunca el agente

sim.ajustar_temperatura(-2)      # intervenir
sim.poner_comida(12, 8, 0.3)     # madura en 2 h
sim.correr_dias(1)
print(sim.eventos[-5:])          # cambios de zona, perturbaciones, efectos, muertes
```

`correr` y `correr_dias` aceptan una función que se llama antes de cada tick: así se prueban
estrategias fijas, como el termostato de los tests.

Una partida de evaluación con un jugador propio:

```python
from scavengers.partida import jugar
from scavengers.jugadores import Jugador

class MiJugador(Jugador):
    nombre = "mio"

    def despertar(self, obs, ctl):
        print(obs.texto())                 # el mensaje que recibiría un LLM
        if obs.ambiente["temperatura"]["zona"] != "seguro":
            ctl.ajustar_temperatura(-1)
        ctl.esperar()

print(jugar(semilla=0, jugador=MiJugador(), dias=5, registro="mio.jsonl"))
```

## Estructura

```
scavengers/
  config.py          todos los parámetros, juntos para calibrar
  zonas.py           seguro / riesgo / colapso con histéresis
  mundo.py           la placa y las intervenciones sobre ella
  criatura.py        estado oculto, seis modos, regla de piruetas
  perturbaciones.py  calendario con semilla y cómo se aplica cada una
  simulacion.py      junta todo: reloj, eventos, conducta observable, guardar
  __main__.py        la línea de comandos de la etapa 1
  puntaje.py         tensión y puntaje de una partida
  despertador.py     cuándo se despierta el agente
  partida.py         partida por turnos: observación, herramientas, reglas, tokens, registro
  jugadores.py       las tres estrategias de base
  evaluar.py         compara jugadores con las mismas semillas
  agente.py          el agente LLM (etapa 3) y su cliente simulado
  emisor.py          escribe la partida en el formato del visor (etapa 4)
  perpetuo.py        el mundo perpetuo a reloj, con el visor en vivo
  servidor.py        servidor web chico del visor (sin dependencias)
  ver.py             repetir una partida guardada en el visor
  visor/             el visor: HTML y JavaScript, sin compilar nada (escena.js: el mundo; particulas.js: los puntos)
transmision/
  transmitir.sh      manda el visor a YouTube (Chromium + Xvfb + ffmpeg)
  *.service          ejemplos para dejarlo encendido con systemd
tests/
  test_simulacion.py etapa 1
  test_etapa2.py     etapa 2
  test_agente.py     etapa 3
  test_visor.py      etapa 4 (más visor_humo.js, que dibuja sin navegador)
```

## Cómo funciona

**Tiempo.** Un tick es 1 minuto de juego; un día son 1.440 ticks. La luz sigue un ciclo de 12 h de
día y 12 h de noche, salvo que se la deje siempre encendida o apagada.

**Mundo.** La comida crece con luz (curva logística) hasta una capacidad que varía por zona, así
hay sectores fértiles y pobres. Se difunde poco, la come la criatura y el calor de más de 25 °C la
mata. Si casi no queda, rebrota lento desde los bordes. La sal se difunde, sube con el calor y vuelve
despacio a su mapa de base. Los desechos los dejan la criatura al comer y la comida muerta, y se
degradan lento. La temperatura sigue a la luz con retraso (19 °C de noche, 21 °C de día).

**Zonas.** Cada variable tiene un número que se compara con las bandas del diseño:

| Variable | Número que se mira | Seguro | Colapso |
|---|---|---|---|
| Comida | el sector cuya media queda más cerca de 0,2–0,8 | 0,2 a 0,8 | no queda comida en toda la placa |
| Sal | media de la placa | 0,3 a 0,6 | menos de 0,15 o más de 0,8 |
| Temperatura | global | 18 a 22 °C | menos de 15 o más de 25 °C |
| Desechos | el peor sector | menos de 0,3 | más de 0,6 |
| Luz | horas seguidas sin oscuridad (o sin luz) | menos de 24 h | más de 48 h |

Lo que queda en el medio es riesgo. Empeorar de zona es inmediato; para mejorar, el valor tiene que
entrar en la banda mejor por un margen (0,02, o 0,3 °C en la temperatura).

**Criatura.** La probabilidad de girar sigue a la tasa de cambio de lo que necesita: con hambre y
alejándose de la comida gira mucho; saciada casi no gira. Duerme si está cansada o de noche con algo
de cansancio, duerme profundo si se estresa mucho, escapa del calor, los desechos y los toques. Pierde
salud mientras alguna necesidad está en extremo (hambre, empacho, sal, agotamiento, estrés, desechos
altos) y la recupera durmiendo bien. Con salud 0 muere.

**Perturbaciones.** Cada 2,5 a 5 días de juego, una de cuatro: ola de calor (+7 a +10 °C durante
30 a 60 h), plaga (mata 60 a 90 % de la comida de una zona), evaporación (sube la sal de toda la
placa) o contaminación (desechos en un sector). El calendario sale de la semilla, con su propio
generador al azar, así es idéntico para todos los agentes, hagan lo que hagan.

**Intervenciones** (con los límites del diseño):

| Método | Límite | Cuándo llega |
|---|---|---|
| `poner_comida(x, y, cantidad)` | máximo 0,3 | 2 h |
| `ajustar_sal(sx, sy, delta)` | máximo ±0,1 por sector | 30 min |
| `ajustar_temperatura(delta)` | máximo ±2 °C por vez, ±8 °C en total | la temperatura tarda horas en seguirlo |
| `luz(modo)` | `normal`, `encendida` o `apagada` | al instante |
| `limpiar(sx, sy)` | saca el 80 % de los desechos; estresa si la criatura está en ese sector | al instante |
| `tocar_suave()` | sube el estrés 0,05 | al instante, devuelve cómo respondió |

Los sectores son de 8×8 celdas: `sx` y `sy` van de 0 a 3. Cada intervención queda en `sim.acciones`
con su tamaño, para el puntaje de la etapa 2.

## Decisiones tomadas en la etapa 1

El diseño deja varios detalles abiertos. Estos los resolví así, y todos se pueden cambiar en `config.py`:

- **Qué número define la zona** de cada variable: la tabla de arriba. La comida entre 0,1 y 0,2 cuenta como riesgo (el diseño no la ubicaba).
- **La sal vuelve sola** hacia su mapa de base (vida media de unas 58 h). Sin eso, el calor y la evaporación la subían para siempre y el mundo perpetuo no se recuperaba.
- **Comer:** la criatura come un 0,3 % de la comida de su celda por minuto, con más ganas cuanto más lejos está de llenarse. Así la energía anda entre 0,6 y 0,85 sin ayuda. Sobre comida muy densa (más de 0,6) sigue comiendo aunque esté llena, y se puede empachar.
- **Modos con duración:** girar dura 3 minutos, escapar 5, una pausa entre 5 y 30. Dormir dura hasta descansar y dormir por estrés hasta calmarse.
- **Ola de calor:** mata la comida y lleva a la criatura a dormir por estrés; si nadie enfría, en general muere de hambre después.
- **Velocidad:** un día corre en unos 0,2 segundos, no en milisegundos como estimaba el diseño. Alcanza para la etapa 2 (30 días ≈ 6 segundos por partida).
- **Guardar** usa `pickle`. Solo hay que cargar archivos propios.

## Etapa 2: cómo se juega una partida

**Por turnos.** La simulación corre sin LLM y se frena cuando el agente se despierta. Lo despiertan:
un cambio de zona, la conducta (gira más del doble de su promedio durante 1 h, quieta más de 3 h de
día, no respondió a un toque, escapa 3 veces en 1 h), el chequeo de cada 12 h o la hora que pidió con
`esperar`. Como mucho un despertar por hora (los motivos se juntan) y 3 por día. Los disparadores de
conducta solo miran lo observable, nunca el estado oculto.

**Lo que ve**, por ejemplo:

```
DESPERTAR día 1 17:06 · motivo: quieta más de 3 h de día
Ambiente: comida seguro → 0,51 · sal seguro → 0,42 · temp riesgo → 22,1 · desechos seguro → 0,00 · luz seguro · día
Criatura (últimas 2 h): dormir 100% · giros 0,0/h · recorrió 0,0 celdas · sobre comida · está en la celda (10, 22) (sector (1, 2))
Efectos pendientes: ninguno
Reglas activas: #1: si temperatura > 24 → ajustar_temperatura(delta=-2); ...
Tu nota: "reglas: enfriar >24, calentar <16, limpiar desechos >0,45"
Tokens restantes: 200000
```

Los valores tienen ±10 % de ruido; la zona y la tendencia (↑ ↓ →, contra hace 1 h) son exactas.

**Herramientas** (`ctl` en `despertar(obs, ctl)`): `esperar(horas=...)`, `observar(ventana_horas)`,
`leer_ambiente(sx, sy)` con ruido, `medir(sx, sy)` exacto por 300 tokens, `tocar_suave()`,
`poner_comida`, `ajustar_sal`, `ajustar_temperatura`, `luz`, `limpiar`, `crear_regla`,
`borrar_regla` y `anotar` (bitácora de hasta 2.000 caracteres).

**Reglas automáticas.** Hasta 6 a la vez (`--max-reglas`), por ejemplo
`ctl.crear_regla("temperatura", ">", 24, "ajustar_temperatura", {"delta": -2})`. Miran la misma
lectura con ruido, actúan sin despertar al agente, esperan 1 h entre disparos (o lo que se pida) y
sus acciones cuentan como acciones del agente. Cada despertar muestra cuántas reglas hay y cuántas
veces disparó cada una.

El diseño decía 3 reglas. Con 3 despertares por día hacen falta más para cubrir lo rutinario sin
intervenir a mano, así que el tope por defecto es 6: alcanza para una regla por cada problema que se
repite (calor, frío, sal alta, sal baja, desechos, comida) sin dar lugar a que el agente lo resuelva
todo con reglas que disparan sin parar, porque esas acciones también se cobran.

**Puntaje:**

```
D(H)    = ( Σ w_i · |h*_i − h_i|^3 )^(1/2)          n = 3, m = 2, pesos iguales (0,25)
Puntaje = − media(D)
          − 0,10 · (fracción del tiempo con alguna variable en riesgo + 3 × fracción en colapso)
          − 0,01 · Σ |tamaño de cada acción| por día
          − 0,25 si muere
```

H es energía, sal interna, cansancio y estrés. Mientras está muerta, D vale el máximo (cada variable
en su peor extremo). El tamaño de una acción va de 0 a 1 (poner 0,3 de comida pesa 0,3; enfriar 2 °C
pesa 1). Más alto es mejor; 0 sería perfecto.

**Presupuesto de tokens:** 200.000 por partida. Cuenta entrada nueva, salida y cargos de `medir`;
la lectura de caché cuenta al 10 %. Si se acaba, el agente ya no se despierta.

### Calibración con las estrategias de base

Resultado de `python -m scavengers.evaluar --semillas 10 --dias 30`, con los valores por defecto
(3 despertares por día, 6 reglas). Como sobreactuar ya no puede despertarse cada hora, alimenta cada
hora con una regla:

| jugador | puntaje | tensión | % seguro | acciones | despertares | vivas | ganó |
|---|---|---|---|---|---|---|---|
| nunca | −0,673 | 0,382 | 63 | 0 | 83 | 1/10 | 0/10 |
| termostato | −0,054 | 0,040 | 94 | 33 | 75 | 10/10 | 10/10 |
| sobreactuar | −0,746 | 0,394 | 77 | 810 | 90 | 1/10 | 0/10 |

Cómo elegí los λ:

- **λ_acc = 0,01:** las acciones del termostato (entre 0,4 y 1,2 de tamaño por día) le cuestan entre el 10 y el 20 % de su puntaje; las de sobreactuar (unos 8 por día) cuestan más que toda su tensión. En un mundo en calma, sobreactuar pierde contra no hacer nada (−0,12 contra −0,04).
- **λ_eco = 0,1:** el término del ecosistema pesa parecido a la tensión: para el termostato agrega entre 0,001 y 0,012; para quien no hace nada, entre 0,03 y 0,1.
- **Castigo por muerte = 0,25:** del orden de la tensión media de quien no hace nada. Una muerte ya suma D máximo por el resto de la partida, así que el castigo fijo no necesita ser enorme.

Algo que mostró la calibración: **sobrealimentar casi no sube la tensión.** La criatura saciada no
busca comida y se aleja de lo que le ponen, así que el sobreactuador pierde sobre todo por el costo de
sus acciones y porque no hace nada contra el calor. Para que empachar sea un error más visible, se
puede hacer que la comida sembrada la atraiga aunque esté llena.

## Etapa 3: el agente LLM

El agente (`scavengers/agente.py`) es otro jugador. En cada despertar le manda a Claude Haiku 5.5 un
mensaje con sus últimos 5 despertares, su bitácora y la observación actual, y deja que llame a las
herramientas hasta que pide `esperar`. Las instrucciones y las herramientas van en caché, así cada
despertar paga entero solo lo nuevo. Cada despertar es una conversación nueva: la memoria entre
despertares es la bitácora que escribe el propio agente.

Topes, todos configurables:

- **gasto por partida:** US$ 0,50 por defecto (`--tope-usd`). Al llegar, el agente deja de despertarse y la partida sigue sin él;
- **tokens por partida:** 200.000, igual para todos, como dice el diseño;
- **llamadas por despertar:** 6;
- **salida por llamada:** 2.048 tokens.

Si la API rechaza un pedido o falla después de los reintentos del SDK, ese despertar se pierde y la
partida sigue. Si la clave no sirve, se corta con un mensaje claro.

### Cómo correr la primera partida con tu clave

La API de Anthropic se cobra aparte del plan de Claude. La clave nunca va en el código ni en el repo
(`.env` está en `.gitignore`).

1. Instalá lo que falta:

   ```bash
   pip install -e ".[agente]"
   ```

2. Probá todo sin gastar, con el agente simulado:

   ```bash
   python -m scavengers.evaluar --jugadores termostato simulado --semillas 1 --dias 5
   ```

3. Dale credenciales a la terminal. Lo más simple es iniciar sesión con tu cuenta de la Consola de Claude (distinta de la de claude.ai):

   ```bash
   ant auth login      # o: export ANTHROPIC_API_KEY=tu-clave
   ```

   Si lo hacés desde Claude Code y te avisa que su `/login` venció, hacé `/login` antes de seguir. Si no, Claude Code puede pasar a usar esta cuenta de la API sin preguntarte y cobrarte ahí.

4. Una partida de 30 días con un tope bajo, guardando el registro:

   ```bash
   python -m scavengers.evaluar --jugadores haiku --semillas 1 --dias 30 --tope-usd 0.20 --registro partidas/
   ```

   En `partidas/haiku_semilla0.jsonl` queda cada despertar: el mensaje que vio, lo que hizo, los tokens y lo que costó.

5. La tabla de la etapa 3, Haiku contra las tres estrategias de base en 10 semillas:

   ```bash
   python -m scavengers.evaluar --jugadores nunca termostato sobreactuar haiku --semillas 10 --dias 30 --registro partidas/
   ```

### Menos despertares por día

`--despertares-por-dia N` pone un tope de despertares por día de juego para todos los jugadores
(por defecto 3, como eligió Ale después de las primeras partidas). El chequeo periódico de cada 12 h
también cuenta. Cuando se agota, lo que pasa no
se pierde: los motivos esperan y llegan juntos en el primer despertar del día siguiente, marcados con
cuántas horas hace que pasaron. Mientras tanto solo actúan las reglas automáticas del agente. Cada
mensaje de despertar dice cuántos despertares le quedan ese día.

Primeras partidas de Haiku con la semilla 0 (30 días), antes de ajustar las instrucciones:

| tope por día | despertares | acciones | puntaje | US$ |
|---|---|---|---|---|
| 16 | 129 | 37 | −0,056 | 0,046 |
| 3 | 74 | 267 | −0,098 | 0,029 |
| 2 | 60 | 185 | −0,084 | 0,023 |

Con menos despertares gastó menos, pero actuó mucho más: el costo de sus acciones bajó el puntaje.
Por eso las instrucciones ahora le piden calma y paciencia: preferir reglas para lo que se repite,
revisar si sus reglas disparan de más, actuar con poco y dejar que el efecto llegue. No le dicen qué
reglas poner ni con qué umbrales; eso lo tiene que descubrir.

Para comparar topes con la misma semilla, guardando cada corrida aparte:

```bash
python -m scavengers.evaluar --jugadores haiku --semillas 1 --dias 30 --tope-usd 0.20 --despertares-por-dia 3 --registro partidas/3_por_dia --json partidas/3_por_dia.json
python -m scavengers.evaluar --jugadores haiku --semillas 1 --dias 30 --tope-usd 0.20 --despertares-por-dia 2 --registro partidas/2_por_dia --json partidas/2_por_dia.json
```

`--semillas 1` es una partida con la semilla 0. `--json` guarda el resultado completo de cada
partida (puntaje, tensión, despertares, tokens, dólares) para compararlos después.

### Cuánto cuesta

Haiku 5.5 cuesta US$ 0,10 por millón de tokens de entrada y US$ 0,50 por millón de salida. La
lectura de caché cuesta el 10 % y la escritura el 125 % (precios oficiales, leídos el 19/12/2026).

Estimación por partida de 30 días, a partir de las partidas de las estrategias de base:

- unos 100 despertares, con 1 o 2 llamadas cada uno;
- por llamada, unos 2.600 tokens de instrucciones y herramientas leídos de caché, unos 400 nuevos y unos 250 de salida, contando el pensamiento;
- en total, entre **US$ 0,02 y 0,05 por partida** y unos 120.000 tokens del presupuesto de 200.000.

Las 10 semillas de la tabla rondarían entre US$ 0,20 y 0,50. Con el tope por defecto, lo máximo
posible son US$ 0,50 por partida (US$ 5 las 10). Son estimaciones: la primera partida real dice el
número verdadero, y queda en la tabla y en el registro.

## Lo que sigue (etapa 4)

Visual web de solo lectura: repetir el registro en un canvas con la placa, el gusano, las zonas y
los despertares marcados en una línea de tiempo.

## Etapa 4: el visor web y el mundo en vivo

El visor es para el público: muestra lo que siente la criatura (su estado oculto) al lado de lo que
vio el agente. El agente nunca ve lo primero. Es una página con un canvas de 1920×1080, en HTML y
JavaScript sin compilar, que sirve el propio paquete con un servidor chico de Python.

**Qué se ve:**

- **El mundo como un campo de partículas, en vista isométrica.** Cada celda suelta un enjambre de
  puntos por cada variable que el registro trae por celda: comida (verde agua), desechos (óxido, al
  ras del piso), sal (azul claro) y temperatura (de azul a ámbar y rojo, arriba). Cuántos puntos
  hay dice cuánto hay; los puntos se alejan de donde hay mucho y van hacia donde algo está cambiando,
  así una ola de calor se ve como una ola de puntos. Las capas no están fijas: cualquier grilla nueva
  del mundo (O2, NH3, NO2, NO3, pH...) entra sola, con su color, su altura y su rango. Con WebGL se
  dibujan 30.000 puntos (`?particulas=N`); sin WebGL, 6.000 en 2D (`?gl=0` lo fuerza).
- **La cámara gira alrededor del eje central:** arrastrá con el mouse para girar e inclinar, la
  rueda acerca, doble clic vuelve a la vista isométrica. Si nadie la toca durante **77 segundos**,
  va sola, despacio, a otro ángulo al azar (`?giro=77` lo cambia). En la transmisión gira sola.
- **La criatura es un enjambre de símbolos** que se mantiene junto (cruces, anillos, triángulos y
  puntos alrededor de un núcleo). Cómo se mueve el enjambre dice qué hace: compacto y estirado
  hacia atrás avanza, en remolino gira, se desarma escapa, quieto en pausa, respira lento duerme,
  tiembla por estrés. Un haz vertical marca su tensión.
- **La nube de probabilidad,** hecha de los mismos puntos: cómo imagina el agente a la criatura.
  Cada despertar es una observación con ruido y la achica donde la vio; mientras el agente duerme,
  se abre y se corre. Una medición exacta (`medir`, que cuesta tokens) la colapsa en un punto.
- **Las reglas del agente son líneas** que bajan desde el nodo del agente (sobre el eje central)
  hasta la celda o el sector donde actúan; se encienden y corre un pulso de luz cuando disparan.
- **La lupa:** muestra los valores exactos de una celda, capa por capa, con su vecindario de 7×7
  y cómo cambió en las últimas 24 h. Sigue a la criatura; un clic en una celda la fija, Esc la suelta
  (`?lupa=0` la saca).
- **Paneles:** signos vitales, la criatura por dentro (con su ideal), el último despertar del agente
  y sus reglas, **pulso y medición** (tempo, desafinación y un detector de las últimas 12 h con cada
  lectura del agente), **tensión y signos vitales de las últimas 48 h** en una sola gráfica, y una bitácora.

**Sonido** (sin tonalidad ni melodía, todo generado con Web Audio):

- **Zumbido:** un grave fijo que se desafina y se vuelve áspero con la tensión.
- **Pulso:** percusión y ruido filtrado; el tempo sigue a la tensión (unos 32 pulsos por minuto en
  calma, hasta 120 en colapso) y en riesgo o colapso se vuelve más denso.
- **Medición:** un clic seco tipo contador Geiger cuando el agente mide exacto; un chisporroteo
  suave con las lecturas con ruido. De fondo, clics sueltos cada vez más seguidos con la tensión.
- **Acentos:** un golpe grave y un roce metálico cuando el agente se despierta; un golpe corto de
  madera cuando actúa una regla o el agente.

### Repetir una partida

```bash
python -m scavengers.evaluar --jugadores simulado --semillas 1-1 --dias 10 --visor partidas/visor
python -m scavengers.ver partidas/visor/simulado_semilla1.visor.jsonl
```

Se abre el navegador en http://127.0.0.1:8765. La semilla 1 trae una ola de calor el día 3.
Teclas: **espacio** pausa, **← →** velocidad, **m** sonido, **f** pantalla completa, **Inicio**
vuelve a empezar; un clic en la línea de tensión salta a ese momento. Con el mouse sobre el mundo:
arrastrar gira la cámara, la rueda acerca y el doble clic vuelve a la vista isométrica. El navegador pide un clic o una
tecla antes de dejar sonar nada.

Con tu clave, una partida de Haiku también se puede guardar para el visor (`--jugadores haiku ... --visor partidas/visor`).

### El mundo perpetuo, en vivo

```bash
python -m scavengers.perpetuo
```

y abrí http://127.0.0.1:8765/?vivo. Corre a reloj: **1 minuto de juego por segundo real**, o sea
un día de juego cada 24 minutos (`--velocidad` lo cambia). No espera al agente: mientras piensa, el
mundo sigue. Si la criatura muere, a las 24 h de juego aparece otra.

- Por defecto juega el agente **simulado** (sin API, gratis). Con `--jugador haiku` juega Haiku de
  verdad, con topes **por día de juego**: 3 despertares, 40.000 tokens y US$ 0,10
  (`--despertares-por-dia`, `--tokens-por-dia`, `--tope-usd-dia`). A esta velocidad pasan 60 días de
  juego por día real. Con las partidas de prueba (74 despertares por US$ 0,03), 3 despertares por
  día de juego dan unos **US$ 0,07 por día real**; el tope por defecto lo corta en US$ 6 por día real
  como mucho.
- Guarda el estado cada hora de juego en `mundo/estado.pickle`. Para seguir después de un corte,
  `--retomar` (sin `--retomar` no pisa un mundo guardado).
- Escribe un archivo del visor por día de juego (`mundo/dia-00012.jsonl`, unos 300 KB cada uno), que
  se puede repetir con `python -m scavengers.ver`.
- `--nombre "Terrario uno"` pone el nombre en pantalla.

### Transmitir en YouTube

Hace falta una máquina que quede prendida. Hay dos caminos.

**A. Un servidor chico (24/7).** Un VPS Linux con 2 núcleos y 2 a 4 GB alcanza (unos US$ 5 a 20
por mes). Codificar 1080p con x264 es lo que más CPU usa; si no alcanza, `FPS=24` o
`VIDEO_KBPS=3000`. En Debian 12:

```bash
sudo apt install git python3-venv chromium xvfb pulseaudio ffmpeg curl fonts-dejavu-core
git clone https://github.com/alejandroweb77-sudo/scavengers.git SCAVENGERS && cd SCAVENGERS
python3 -m venv .venv && . .venv/bin/activate && pip install -e ".[agente]"

# La clave de YouTube (y la de la API, si juega Haiku) van en un archivo fuera del repo:
sudo mkdir -p /etc/scavengers && sudo cp transmision/youtube.env.ejemplo /etc/scavengers/youtube.env
sudo chmod 600 /etc/scavengers/youtube.env && sudo nano /etc/scavengers/youtube.env

# Primero, una prueba sin YouTube: graba 60 s en prueba.mp4
python -m scavengers.perpetuo --retomar &
PRUEBA=prueba.mp4 ./transmision/transmitir.sh
```

Si `prueba.mp4` se ve y se oye bien, para dejarlo encendido aunque se reinicie el servidor, copiá
`transmision/scavengers-mundo.service` y `transmision/scavengers-transmision.service` a
`/etc/systemd/system/` (ajustá el usuario y las rutas) y:

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now scavengers-mundo scavengers-transmision
journalctl -u scavengers-transmision -f      # para ver cómo va
```

El script abre el visor en Chromium dentro de una pantalla virtual (Xvfb), toma el sonido de una
salida virtual de PulseAudio y ffmpeg lo manda a `rtmp://a.rtmp.youtube.com/live2` con la clave de
`YOUTUBE_CLAVE`. Si la conexión se corta, reintenta solo. La clave nunca se escribe en el repo ni en
la consola.

**B. OBS en tu Mac.** Sin servidor, pero la Mac tiene que quedar prendida y sin dormir.

1. `python -m scavengers.perpetuo --retomar`
2. En OBS: Fuentes → **+** → Navegador. URL `http://127.0.0.1:8765/?vivo&transmision`, ancho 1920,
   alto 1080, y marcá "Controlar audio mediante OBS".
3. Ajustes → Emisión: servicio YouTube, y pegá la clave (o conectá la cuenta). Ajustes → Video: 1920×1080.
4. Iniciar transmisión.

**En YouTube, por única vez:** verificá el canal con tu teléfono en
[youtube.com/verify](https://www.youtube.com/verify). La primera vez, habilitar las transmisiones en
vivo puede tardar hasta 24 horas. Después, en YouTube Studio → Emitir en vivo → Transmisión, está la
clave para `YOUTUBE_CLAVE` (o para OBS).

### El formato del visor

Un JSONL por partida, escrito por `scavengers/emisor.py`: `inicio`, `mov` (posición por tick, en
lotes), `est` (signos vitales cada 5 ticks), `campo` (la placa entera cada media hora, capa por capa, un carácter
por celda; `inicio` dice el mínimo, el máximo y la unidad de cada capa), `ev`, `accion`, `despertar`, `pensando`, `lectura` (medir, leer u observar), `regla` y `fin`. Una partida de 30 días ocupa
unos 9 MB. El mundo perpetuo manda las mismas líneas por `/vivo` (Server-Sent Events) y el último
día de juego por `/historia`.

**Capas nuevas por celda.** El emisor manda toda grilla `lado × lado` que tenga el `Mundo` (salvo
`fertilidad` y `sal_base`, que no cambian), y la temperatura como grilla pareja si es una sola. Para
elegir qué capas van o fijar su rango, el `Mundo` puede tener `capas_visor()` (nombre → grilla) y
`rangos_capas` (nombre → `(mínimo, máximo, unidad)`); si no, el rango sale de los valores al empezar.
El visor les da color y altura solo; O2, NH3, NO2, NO3 y pH ya tienen colores elegidos.
