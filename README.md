# SCAVENGERS

Ecosistema simulado con química y física reales (relieve, ciclo del nitrógeno, oxígeno, pH) y tres mundos: colonia fija, pulgas de agua (Daphnia) que se reproducen y cianobacterias. Banco de pruebas para agentes de IA, con visor web en vivo y música generativa.

Un ecosistema simulado, pensado como banco de pruebas para agentes de IA: una bandeja de agua salobre
con química y física reales (calor, luz, oxígeno, ciclo del nitrógeno, pH) y un fondo con lomas y
cuencas, donde vive una colonia. Hay cuatro mundos para elegir (`--mundo`):

- **colonia fija: hidra verde y Chlorella** (`fijo`): cuatro hidras verdes (*Hydra viridissima*),
  mitad animal y mitad vegetal, que no se reproducen, en agua dulce con dos especies de *Chlorella*;
- **pulgas de agua** (`pulgas`, el de siempre): *Daphnia magna* que se clonan, ponen huevos de
  resistencia, heredan genes y envejecen;
- **cianobacterias** (`cianobacterias`): filamentos de *Nodularia spumigena* que hacen fotosíntesis,
  fijan nitrógeno del aire, se dividen y pueden formar floraciones;
- **Microcystis en la bahía** (`microcystis`): colonias de *Microcystis aeruginosa*, la cianobacteria
  de las floraciones del Río de la Plata, en una bandeja con forma de bahía, que sueltan microcistina.

El agente cuida el ambiente y la colonia, pero no ve lo que siente cada una: lo tiene que deducir de
cómo se mueve. Gana quien la mantiene bien con pocas intervenciones y pocos tokens. Las personas miran
la partida en un visor web, con música generativa, sin poder tocarla.

## Estado: etapas 1 a 4 de 5, con química y física reales

El mundo sigue las leyes reales a escala de laboratorio (ver
[Física y química reales](#física-y-química-reales)): calor que se difunde, oxígeno según la ley de
Henry, el ciclo del nitrógeno, el pH del sistema carbonato, la evaporación y un metabolismo que sigue
a Arrhenius. La masa de nitrógeno se conserva.

**Etapa 1, el simulador sin LLM:**

- un fondo con relieve propio de cada semilla (lomas, cuencas y pendientes) donde se juntan los restos (ver [El fondo con relieve](#el-fondo-con-relieve));
- la placa de 32×32 (una bandeja de agua salobre de 32 × 32 cm) con comida (algas), sal, desechos, temperatura, oxígeno, amonio, nitrito, nitrato, pH y luz, que evoluciona sola;
- las zonas seguro / riesgo / colapso de cada variable, con histéresis;
- una colonia de pulgas de agua (*Daphnia magna*) que empieza con 4 fundadoras (de 1 a 6, con `--criaturas`) y se reproduce: clones cuando todo va bien, machos y huevos de resistencia (efipios) con estrés, genes heredables, vejez y una población que limita la física (ver [La reproducción](#la-reproducción-daphnia-magna)); cada una con su estado oculto (energía, sal interna, cansancio, estrés, salud), sus seis modos de conducta y su propio rastro (ver [La colonia](#la-colonia));
- perturbaciones con semilla (ola de calor, plaga, evaporación, contaminación);
- las intervenciones sobre el mundo (poner comida, ajustar sal y temperatura, luz, limpiar, tocar), con sus límites y efectos que tardan;
- guardar y retomar una partida, y el modo mundo perpetuo (si una criatura muere, a las 24 h aparece otra en su lugar).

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
- música generativa ambient y armónica (afinación justa, pentatónica, ritmos euclidianos) que sigue al mundo: la tensión, el día y la noche, los nacimientos y las muertes;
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
agente nunca va a ver. En el mapa, la densidad de comida va de ` ` a `#`, `x` son desechos y los números son las criaturas
(`@` si hay una sola, `†` si murió). Con una colonia, la línea dice cuántas están vivas, su energía y
estrés medios y el modo de cada una. `--criaturas N` cambia el tamaño de la colonia (de 1 a 6).

Los tests:

```bash
pytest
```

Tardan unos dos minutos y no llaman a ninguna API. Con la colonia que se reproduce, un día de juego
corre en 1 a 2 segundos (más cuanto más grande es la población).

Las partidas de evaluación de las tres estrategias de base (10 semillas de 60 días, en paralelo; en
una compu de 4 núcleos tardan unos 8 minutos). Son 60 días por defecto porque una generación de
Daphnia dura una semana: en 30 días se ven 3 generaciones; en 60, 4 o 5 y las crías de los efipios:

```bash
python -m scavengers.evaluar --semillas 10
python -m scavengers.evaluar --semillas 10 --dias 30   # más corto: 3 generaciones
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
  quimica.py         las leyes físicas y químicas, con sus fuentes
  zonas.py           seguro / riesgo / colapso con histéresis
  mundo.py           la bandeja: calor, química, gases, evaporación, difusión e intervenciones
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
  test_fisica.py     leyes, conservación, oxígeno y calor, ciclo del amonio, medir
```

## Cómo funciona

**Tiempo.** Un tick es 1 minuto de juego; un día son 1.440 ticks. La luz sigue un ciclo de 12 h de
día y 12 h de noche, salvo que se la deje siempre encendida o apagada.

**Mundo.** Una bandeja de agua salobre de 32 × 32 cm y 2 cm de profundidad: cada celda es 1 cm².
La comida es un biofilm de algas que crece con luz y nitrógeno hasta una capacidad que varía por
zona, así hay sectores fértiles y pobres. La come la criatura; el calor de más de 25 °C y el
hacinamiento la matan, y lo muerto se pudre. Si casi no queda, rebrota lento desde los bordes. Todo lo
demás (calor, oxígeno, sal, nitrógeno, pH) sigue leyes reales: está en
[Física y química reales](#física-y-química-reales). El agua sigue a la sala, a la lámpara y al
calefactor con unas 2 h de retraso: 19 °C de noche, unos 21 °C de día (más en el centro, bajo la lámpara).

**Zonas.** Cada variable tiene un número que se compara con las bandas del diseño:

| Variable | Unidad | Número que se mira | Seguro | Colapso |
|---|---|---|---|---|
| Comida | cobertura de algas, 0 a 1 | el sector cuya media queda más cerca de 0,2–0,8 | 0,2 a 0,8 | no queda comida en toda la placa |
| Sal | g/kg | media de la placa | 6 a 12 | menos de 3 o más de 16 |
| Temperatura | °C | el sector más lejos de la banda (la media si todos están adentro) | 18 a 22 | menos de 15 o más de 25 |
| Desechos | N orgánico, mg N/L | el peor sector | menos de 3 | más de 6 |
| Oxígeno | mg/L | el sector con menos | más de 5 | menos de 2 (hipoxia) |
| Amoníaco libre (NH3) | mg N/L | el peor sector | menos de 0,05 | más de 0,5 |
| Nitrito | mg N/L | el peor sector | menos de 1 | más de 5 |
| Nitrato | mg N/L | media de la placa | menos de 20 | más de 80 |
| pH | | media de la placa | 6,5 a 9 | menos de 6 o más de 9,5 |
| Luz | horas | horas seguidas sin oscuridad (o sin luz) | menos de 24 h | más de 48 h |

Sal y desechos son las mismas bandas que antes, en unidades físicas: la sal de 0 a 1 por 20 g/kg y
los desechos por 10 mg N/L. Las fuentes de cada umbral están en `config.py`.

Lo que queda en el medio es riesgo. Empeorar de zona es inmediato; para mejorar, el valor tiene que
entrar en la banda mejor por un margen (por ejemplo 0,3 °C, 0,4 g/kg o 0,005 mg N/L de NH3).

**Criatura.** La probabilidad de girar sigue a la tasa de cambio de lo que necesita: con hambre y
alejándose de la comida gira mucho; saciada casi no gira. Duerme si está cansada o de noche con algo
de cansancio, duerme profundo si se estresa mucho, escapa del calor, del amoníaco, de los desechos y de
los toques. Siente el agua de su celda: el calor, el amoníaco libre, el nitrito, la falta de oxígeno y
el pH fuera de 6,5–9 la estresan. Pierde salud mientras alguna necesidad está en extremo (hambre,
empacho, sal, agotamiento, estrés, hipoxia, amoníaco, nitrito, pH) y la recupera durmiendo bien. Con
salud 0 muere y su cuerpo vuelve al agua como desechos.

**Perturbaciones.** Cada 2,5 a 5 días de juego, una de cuatro: ola de calor (el aire sube +7 a
+10 °C durante 30 a 60 h; entra como un frente por un lado y cruza la bandeja en 3 h), plaga (mata
60 a 90 % de las algas de una zona, que se pudren), falla del rellenador (32 a 60 h sin reponer agua:
el nivel baja y todo lo disuelto se concentra) o contaminación (materia orgánica en un sector). El calendario sale de la semilla, con su propio
generador al azar, así es idéntico para todos los agentes, hagan lo que hagan.

**Intervenciones** (con los límites del diseño):

| Método | Límite | Cuándo llega |
|---|---|---|
| `poner_comida(x, y, cantidad)` | máximo 0,3 de cobertura; lo que pase de la capacidad se pudre | 2 h |
| `ajustar_sal(sx, sy, delta)` | máximo ±2 g/kg por sector: con delta > 0 disuelve sal, con delta < 0 cambia agua del sector por agua dulce | 30 min |
| `ajustar_temperatura(delta)` | máximo ±2 °C por vez, ±8 °C en total (un calefactor o enfriador de ≈ 1,2 W por °C) | unas 2 h para el 63 % |
| `luz(modo)` | `normal`, `encendida` o `apagada` | al instante |
| `limpiar(sx, sy)` | sifón: saca el 80 % de los desechos y renueva el 20 % del agua del sector; estresa a las criaturas que estén ahí | al instante |
| `cambiar_agua(fraccion)` | hasta 0,3: completa lo evaporado con agua dulce y cambia esa parte del agua por agua salobre nueva (10 g/kg) | al instante |
| `aireador(encendido)` | el gas se intercambia 6 veces más rápido: más O2, pero también sube el pH | al instante |
| `tocar_suave(i)` | a la criatura `i` (0 = la primera); le sube el estrés 0,05 | al instante, devuelve cómo respondió |

Los sectores son de 8×8 celdas: `sx` y `sy` van de 0 a 3. Cada intervención queda en `sim.acciones`
con su tamaño, para el puntaje de la etapa 2.

## Física y química reales

El ecosistema es un modelo de laboratorio: usa las leyes macroscópicas reales a la escala de una
bandeja de agua de 2 litros, no moléculas. Cada 5 minutos de juego corre un paso físico sobre las
1.024 celdas. Las fórmulas están en `scavengers/quimica.py` y `scavengers/mundo.py`, con la fuente
de cada constante al lado.

| Qué | Ley | Fuente |
|---|---|---|
| Calor entre celdas | ecuación de difusión, ∂T/∂t = α·∇²T, resuelta exacta en la base de cosenos (bordes sin flujo) | α del agua 1,43·10⁻⁷ m²/s (CRC Handbook), más una mezcla lenta por convección |
| Calor con la sala | ley de enfriamiento de Newton hacia el equilibrio con el aire, la lámpara y el calefactor | coeficiente 12 W/m²K: constante de tiempo de ≈ 2 h con 2 cm de agua |
| Oxígeno disuelto | ley de Henry: saturación según temperatura y sal | Weiss 1970 (9,09 mg/L a 20 °C, 7,56 a 30 °C) |
| Intercambio de gases | flujo por la superficie con k = k600·(Sc/600)^−½ | números de Schmidt de Wanninkhof 2014; 2 cm/h quieta, 12 cm/h con aireador |
| Fotosíntesis y respiración | estequiometría de Redfield, C:N:O2 = 106:16:138 (o 106 con amonio) | Redfield 1958 |
| Ciclo del nitrógeno | desechos → NH4⁺ → NO2⁻ → NO3⁻; la nitrificación gasta 4,57 g de O2 por g de N y 2 de alcalinidad | Wolf-Gladrow y otros 2007 para la alcalinidad |
| pH | balance de cargas del sistema carbonato y borato a partir del carbono inorgánico y la alcalinidad | K1, K2: Millero 2010; Kw: Millero 1995; KB: Dickson 1990; CO2: Weiss 1974 |
| Amoníaco tóxico | fracción de NH3 libre según pH, temperatura y sal | pKa de Emerson y otros 1975, corregido con Bower y Bidwell 1978 |
| Nitrito | el cloruro lo hace menos tóxico | Russo y Thurston 1977 |
| Evaporación | ley de Dalton: E = f·(e_s(T_agua) − HR·e_s(T_aire)); la sal no se evapora | Tetens en la forma de FAO-56; ≈ 2,5 mm/día a 20 °C |
| Metabolismo | Boltzmann-Arrhenius con E = 0,65 eV (Q10 ≈ 2,4): bacterias y criatura; 0,32 eV la fotosíntesis | Gillooly y otros 2001; Allen y otros 2005 |
| Costo de la sal | la criatura gasta más energía cuanto más lejos está el agua de su sal isosmótica (10 g/kg) | modelo |

**Lo que se conserva.** El nitrógeno pasa de las algas a los desechos, al amonio, al nitrito y al
nitrato, y la criatura lo come, lo guarda en su reserva y lo excreta como amonio, pero no aparece ni
desaparece: `sim.nitrogeno_total_mg()` queda igual hasta la novena cifra en un mundo cerrado. Lo
que entra o sale por las intervenciones y la contaminación queda en `sim.mundo.balance`. La energía
de la criatura también: lo que come de algas es su reserva (80 % asimilado, el resto son heces),
lo que quema respira oxígeno según el equivalente oxicalórico (13,6 J por mg de O2, Gnaiger 1983) y
suelta CO2 y amonio. La difusión conserva el calor y cada soluto exactamente.

### El rastro de la criatura le da forma al lugar

La criatura no pasa sin dejar huella. Su historia se vuelve el paisaje:

1. **Pasta:** come algas de la celda donde está y deja surcos (es un animal de unos 0,3 g: pasta
   cuatro celdas de algas por cada unidad de energía que gana, `escala_cuerpo`).
2. **Pellets:** lo que no asimila (20 %) se junta en el intestino y lo deja como un pellet al
   despertar, donde durmió, o antes si ya no aguanta. Son los puntos cálidos del visor.
3. **Se pudren en el fondo:** las bacterias los vuelven amonio, gastando oxígeno. El 80 % queda en el
   agua de poro del sedimento y el resto pasa al agua. Ese sedimento abonado se difunde muy despacio:
   es el halo que se agranda alrededor de cada pellet.
4. **Crecen plantas:** plantas acuáticas enraizadas (como *Ruppia maritima*, que vive en agua salobre)
   echan raíz donde el fondo está abonado (curva de Hill: con poco abono casi no crecen), toman
   nitrógeno del sedimento y del agua y quedan como estructura: tallos que se mecen y rizomas que unen
   las matas. Mueren despacio (3 % por día) y vuelven a ser desechos.
5. **Se refuerza:** cansada y sin hambre, la criatura busca refugio entre las plantas para dormir, y
   al despertar deja ahí sus pellets. Así sus dormideros se vuelven praderas, sus caminos dejan
   rastros de plantas y cada semilla y cada agente terminan con un lugar distinto.

Todo eso conserva el nitrógeno: está en la cuenta de `sim.nitrogeno_total_mg()` (algas, desechos,
pellets, sedimento, plantas, agua y la reserva y el intestino de la criatura). Los parámetros están
en `config.py`, sección «Rastro de la criatura».

**Qué tiene de cuántico.** A la escala de la criatura la mecánica cuántica no se ve: actúa en las
moléculas, y ya está adentro de las constantes de arriba. Donde sí aparece, con honestidad, es en la
medición: medir tiene un costo, tiene incertidumbre real y perturba lo que mide.

### El fondo con relieve

El fondo de la bandeja no es plano. Cada semilla tiene su relieve (`generar_relieve` en `mundo.py`,
con su propio generador al azar, así no cambia el resto del mapa): lomas y cuencas grandes, detalle
más chico y una inclinación leve, de ±8 mm alrededor de la media (`relieve_mm`). El agua va de unos
12 mm sobre las lomas a unos 28 mm en las cuencas. Con `Config(relieve_mm=0)` el fondo es plano.

Lo que cambia con la profundidad de cada celda, todo con física simple:

| Qué | Cómo | Resultado |
|---|---|---|
| Volumen | cada celda tiene su columna de agua; la masa es concentración × volumen | la cuenta de nitrógeno y de sal cierra con el relieve |
| Calor | la constante de tiempo de Newton es ρ·c·h / coeficiente: proporcional a la profundidad | lo bajo se calienta antes con la lámpara y se enfría antes de noche |
| Luz en el fondo | Beer-Lambert con agua turbia (30 m⁻¹, `atenuacion_luz_m`) | más algas en lo bajo, menos en lo hondo |
| Gases | el O2 y el CO2 entran por la superficie y se reparten en toda la columna (k / h) | en las cuencas el agua se reoxigena más despacio |
| Mezcla con las vecinas | volúmenes finitos: el agua pasa entre dos celdas por una cara del alto de la más baja de las dos | una cuenca rodeada de lomas casi no se mezcla: se estanca |
| Evaporación | el nivel baja parejo | las lomas se concentran más que las cuencas |
| Restos | desechos, pellets y (más despacio) sedimento se corren cuesta abajo, a una tasa proporcional a la pendiente que pasa la de reposo (0,01); con pendiente 0,15 tardan unas 4 h en pasar de celda | se juntan en las cuencas, se pudren ahí y de ahí crecen las praderas |

En una partida del termostato (semilla 3, día 27), el 20 % más hondo de la placa tenía 3 veces más
desechos, 100 veces más pellets, 3,6 veces más plantas, menos algas y medio mg/L menos de oxígeno que
el 20 % más alto.

**Las criaturas** prefieren el agua algo baja (17 mm, cada una con ±2 mm propios): saciadas, giran
más si se alejan de esa profundidad. Estresadas (más de 0,3), giran si bajan hacia una cuenca. Con
hambre, buscar comida va primero.

**El agente** ve la profundidad donde está cada criatura en el mensaje de despertar ("a 23 mm de
profundidad") y tiene `profundidad(x, y)`: el agua de esa celda y la media, el mínimo y el máximo de
su sector. Es un mapa, así que no cuesta tokens ni toca nada.

### La colonia

Por defecto viven 4 criaturas (`Config(num_criaturas=4)`, de 1 a 6; en la consola, `--criaturas N` en
`scavengers`, `scavengers.evaluar` y `scavengers.perpetuo`). Son de la misma especie y cada una tiene
su estado oculto, su conducta y su rastro:

- **Variación individual:** cada una tiene su genoma (ver [La reproducción](#la-reproducción-daphnia-magna)):
  tolerancia al calor y a la sal, metabolismo, tamaño y gusto por la profundidad. Las fundadoras se
  sortean; las hijas los heredan. Con una sola fundadora, la de la especie.
- **Compiten por las algas:** comen del mismo campo, así que la más lenta o la de menos apetito puede
  pasar hambre aunque al resto le alcance.
- **Amontonarse:** despiertas y a menos de 1,5 celdas de otra, suman estrés (0,0015 por tick por cada
  vecina) y tienden a darse vuelta, lejos del centro de las vecinas.
- **Dormideros compartidos:** dormidas cerca no se molestan; de noche, otra que duerme cerca le sirve de
  refugio igual que las plantas.
- **El nitrógeno es uno solo:** las heces de todas cargan el mismo ciclo, y la cuenta de conservación
  suma la reserva y el intestino de cada una.

Un solo agente cuida a toda la colonia, con las mismas herramientas, el mismo tope de despertares y
las mismas reglas. El mensaje de despertar trae una línea por criatura ("Criatura 2 (últimas 2 h):
…", con su celda y su sector, y cuánto tiempo estuvo amontonada), y los despertadores de conducta
siguen a cada una por separado ("criatura 3: gira mucho más que su promedio"). `observar()` sin
número devuelve el resumen de todas; `observar(ventana_horas, criatura=2)` y
`tocar_suave(criatura=2)` van a una sola (números desde 1). En una regla, `"criatura"` va rotando
entre las vivas. `medir` sigue costando 300 tokens y sobresalta a todas las que estén en el sector.

**Puntaje de la colonia sin reproducción** (`Config(reproduccion=False)`, la colonia fija de antes): D es
la media de la tensión de las criaturas en cada tick (una muerta cuenta con la tensión máxima) y el
castigo por muerte se reparte: 0,25 × muertes / criaturas. Con reproducción, ver el puntaje de la
población más abajo.

### La reproducción (Daphnia magna)

Las criaturas son pulgas de agua (*Daphnia magna*): crustáceos de 2 a 5 mm que filtran algas, el
organismo modelo de la ecotoxicología porque se reproduce rápido y se cría fácil. Una generación dura
una semana, así que en una partida de 30 días se ven tres y en una de 60 (la de evaluación por
defecto), cuatro o cinco. Los números están en `config.py`,
con su fuente:

| Qué | Valor a 20 °C | Fuente |
|---|---|---|
| Madurez (primera puesta) | 6 días | 5–10 días (Ebert 2005, cap. 2) |
| Entre puestas | 3 días, una por muda | Ebert 2005 |
| Crías por puesta | hasta 4 × tamaño | 5–20 en la realidad; a escala de la placa |
| Vida | 30 ± 5 días (machos ×0,7) | 40–60 en laboratorio con comida de sobra (Pietrzak y otros 2010) |
| Temperatura | todo se acelera según Arrhenius (0,65 eV, Q10 ≈ 2,4) | desarrollo de cladóceros, Q10 de 2 a 3 (Bottrell y otros 1976) |
| Machos y efipios | con hacinamiento, hambre, frío, amoníaco, poco O2 o estrés | Kleiven, Larsson y Hobæk 1992 |
| Efipio | 2 huevos sexuales; esperan 6 días y eclosionan con luz, 15–25 °C y O2 | Vandekerkhove y otros 2005 |

- **Partenogénesis cíclica:** en cada muda la madre suelta las crías que llevaba en la bolsa
  incubatriz y pone la próxima puesta. Con las cosas bien son hijas clonadas (solo mutan un poco). Con
  estrés pare machos, más chicos; y si hay un macho a menos de 6 celdas, en vez de crías pone un
  **efipio**: dos huevos con los genes de los dos mezclados, que quedan en el fondo hasta que las
  condiciones mejoran. Así la colonia aguanta lo malo y se recombina.
- **Genoma** (`GENES` en `criatura.py`): `calor` (corre su umbral de calor, a cambio de gastar un poco
  más), `sal` (corre su salinidad ideal), `metabolismo` (gasto y velocidad de desarrollo), `tamano`
  (cuerpo, crías por puesta y velocidad; escala de Kleiber: gasto ∝ masa^0,75) y `prof` (la profundidad
  que prefiere), más `tono`, que no hace nada: es el color del linaje en el visor. Un clon hereda con
  mutación; una cría de efipio, el promedio de los dos padres con algo de azar (el tono, promedio
  circular).
- **Crecer cuesta nitrógeno:** una cría nace con el 25 % de la masa de una adulta y crece al madurar.
  La madre paga cada cría con su reserva, y no pone si le quedaría menos de la mitad. Los huevos y los
  efipios entran en la cuenta de conservación del nitrógeno.
- **La capacidad sale de la física:** muchas juntas comen más algas, ensucian más el agua y se
  amontonan, y eso frena las puestas (y dispara machos). Además hay un tope duro de 24, por
  rendimiento.
- **Vejez:** pasada su vida, una criatura se apaga en uno o dos días. Muere de vieja, y eso no se
  castiga.
- **Mundo perpetuo:** si se extinguen y no quedan efipios en el fondo, a las 24 h llegan fundadoras
  nuevas.

Cada criatura tiene un número que no se repite (las nuevas reciben números nuevos). El agente ve una
línea de población ("Población: 14 vivas (5 crías, 2 machos) · 3 crías en camino · 1 efipios en el
fondo · desde tu último despertar nacieron 3 y murieron 1 (vejez)") y las 6 criaturas que más muestran algo; `observar(criatura=N)` y
`tocar_suave(criatura=N)` van a cualquiera por su número.

**Puntaje de la población:**

```
puntaje = −D̄ − 0,1 × eco − 0,01 × acciones por día
          − 0,25 × muertes antes de tiempo / max(fundadoras, población media)
          − 0,1 × variación de la población
```

D̄ es la media, en cada tick, de la tensión de las vivas (la máxima si no queda ninguna). Una muerte
antes de tiempo es cualquiera menos la de vejez: una cría o una adulta que muere de hambre, de calor o
envenenada. La variación es el desvío de la población dividido por su media (una colonia que crece y
se desploma pierde). Así el puntaje se compara entre semillas aunque las poblaciones sean distintas.
Sin reproducción (`Config(reproduccion=False)`) el puntaje es el de antes.

### Los cuatro mundos

`--mundo` elige qué vive en la bandeja, en `scavengers`, `scavengers.evaluar` (también varios, o
`todos`, con una tabla por mundo) y `scavengers.perpetuo` (por defecto los cuatro a la vez). En Python,
`config_de_mundo("cianobacterias")`.

| mundo | qué vive | cómo se renueva |
|---|---|---|
| `fijo` (hidra verde y Chlorella) | 4 hidras verdes (*Hydra viridissima*), en agua dulce con *Chlorella vulgaris* y *C. sorokiniana* | no se reproducen; en el mundo perpetuo, una que muere reaparece a las 24 h |
| `pulgas` (pulgas de agua, por defecto) | *Daphnia magna* | clones, machos y efipios, genes y vejez (ver arriba) |
| `cianobacterias` | filamentos de *Nodularia spumigena* | se dividen al duplicar su tamaño; acinetos de resistencia |
| `microcystis` (Microcystis en la bahía) | colonias de *Microcystis aeruginosa* | se dividen al duplicar su tamaño; pasan el frío en el sedimento |

### La hidra verde y las Chlorella (colonia fija)

La colonia fija es de hidras verdes (*Hydra viridissima*, `scavengers/hidra.py`): pólipos de agua dulce
de ~1 cm, carnívoros, pegados al fondo por el disco basal, que llevan algas *Chlorella* dentro de sus
células. Son mitad animal y mitad vegetal: cazan con los tentáculos y sus algas les pasan azúcar
(maltosa) con la luz. Solo con `config_de_mundo("fijo")` (lo que usan `--mundo fijo`, `evaluar` y
`perpetuo`); `Config(reproduccion=False)` sigue siendo la colonia fija de pulgas de antes.

| Qué | Valor | Fuente |
|---|---|---|
| Agua | dulce: sal segura 0 a 1 g/kg, más de 2 es colapso | *H. viridissima* vive en agua dulce quieta; en laboratorio, agua desionizada (0 PSU) |
| Comida | nauplios de Artemia que pone el cuidador; en agua dulce mueren con vida media de 2,5 h y se pudren | mueren a las 2–3 h en agua dulce (FAO 1996, *Manual on the production and use of live food*); en cultivo se les da 2 o 3 veces por semana (Hamada y otros 2018) |
| Ayuno | 0,15 del gasto de una pulga: la reserva dura unas 2 semanas a oscuras | ayunos de 10 a 20 días, con algunas que se deshacen después de los 15 (Bossert y Slobodkin, NASA N83-31281) |
| Simbionte | con luz plena, sus algas pagan la mitad de su gasto (no suelta amonio ni gasta oxígeno por esa parte) | la *Chlorella* A99 le pasa maltosa y depende del nitrógeno de la hidra; las hidras con algas crecen más rápido (Hamada y otros 2018, eLife 7:e35122). La mitad es un **supuesto**: no encontré un número medido |
| Movimiento | unos 2 mm por hora; casi siempre fija, con hambre se cambia de lugar más seguido | se desliza o da volteretas (*Hydra viridissima*, Wikipedia) |

Las algas libres del agua son dos *Chlorella* reales que compiten por la luz y el nitrógeno, cada
una con su curva de temperaturas cardinales (modelo de Rosso y otros 1993, `quimica.ctmi`), con los
valores de la recopilación de Rossi y otros (2023, tabla 3) y crecimiento máximo de 1,7–2 por día:

| Especie | mínima | óptima | máxima |
|---|---|---|---|
| *Chlorella vulgaris* | 2,2 °C | 28,9 °C | 42,8 °C |
| *Chlorella sorokiniana* | 12,5 °C | 36,6 °C | 44,4 °C |

A 20 °C *C. vulgaris* crece 4 veces más rápido y le gana; con el agua tibia (más de unos 33 °C) gana
*C. sorokiniana*, que es termotolerante. Las hidras no se las comen: las Chlorella libres le quitan
luz a sus algas y toman el nitrógeno del agua. Las plagas matan Chlorella, no presas. El simbionte de
adentro es una tercera *Chlorella* (la cepa A99, cercana a *C. variabilis*), que fuera de la hidra no
crece.

En el visor, cada hidra es un tubo verde con su corona de seis tentáculos que se mecen; dormida se
contrae, estresada queda en bolita y de día suelta burbujitas de oxígeno. Las dos Chlorella son
capas de partículas propias (verde pasto y verde limón). El termostato les da nauplios junto a cada
una cada dos días; sin comida se mueren de hambre en unas dos semanas, y sobreactuar llena el agua de
presas muertas.

### Las cianobacterias (Nodularia spumigena)

La cianobacteria de las floraciones de verano del mar Báltico, de agua salobre como la de la
bandeja. Cada "criatura" es un filamento: una cadena de células (`scavengers/cianobacteria.py`).
Los números están en `config.py` (`ciano_*`), con su fuente:

| Qué | Valor | Fuente |
|---|---|---|
| Crecimiento | hasta 0,6 por día a 25 °C (se duplica en poco más de un día) | 0,3–0,7 por día (Lehtimäki y otros 1997) |
| Temperatura | Arrhenius con 0,8 eV (Q10 ≈ 3), mejor arriba de 25 °C, óptimo 28 °C | las floraciones prefieren el calor (Paerl y Huisman 2008) |
| Heterocistos | se forman si el amonio más el nitrato bajan de 0,1 mg N/L | fijar N2 cuesta 16 ATP por molécula |
| Flotación | de día suben al agua baja, de noche se hunden un poco | vesículas de gas y lastre de carbohidratos (Walsby 1994) |
| Virus | lisis de 0,015 por día, más seguida cuanto más densa la floración | cianófagos (Suttle 2005) |

- **Fotosíntesis:** con luz guardan carbono (glucógeno) y sueltan oxígeno al agua, 1 O2 por C; de
  noche respiran esa reserva y gastan oxígeno. Una floración sube el oxígeno de día y lo baja de
  noche. Luz de más con la reserva llena las daña (fotoinhibición: el "cansancio"), y a oscuras se
  reparan.
- **Nitrógeno:** toman amonio y después nitrato del agua para crecer. Si falta, fijan N2 del aire con
  los heterocistos: crecen más lento, gastan más carbono y suman nitrógeno nuevo al ecosistema (la
  cuenta de conservación lo registra como entrada).
- **No comen algas:** compiten con ellas por la luz y el nitrógeno. La luz que les llega baja con la
  profundidad (Beer-Lambert), con las algas encima y con la floración misma, que enturbia el agua.
- **División y acinetos:** al duplicar su tamaño se parten en dos (hormogonios); la hija hereda el
  genoma con mutación (no hay sexo). Con frío, hambre o estrés, parte del filamento se vuelve un
  acineto: una célula de resistencia que espera en el fondo al menos 6 días y germina con luz, más de
  15 °C y algo de oxígeno.
- **Tolerancias:** soportan mucho más amoníaco (hasta 1 mg N/L) y pH alto (hasta 10,5) que un
  crustáceo, pero sin oxígeno de noche se mueren, y arriba de unos 36 °C también.
- **Muerte natural:** morir por un virus no se castiga en el puntaje (como la vejez de una pulga).

Lo que ve el agente: "Población: 18 filamentos (12 con heterocistos) · 2 acinetos en el fondo · desde
tu último despertar se dividieron 3 y murieron 1 (1 por virus)", y una línea por filamento con su
conducta: se desliza (activo), flota quieto al sol (reserva llena), reposa de noche o se enrolla por
estrés. En el visor, cada filamento es una cadena de células verdeazuladas que ondula; los
heterocistos son células más grandes y pálidas; de día suben burbujas de oxígeno; los acinetos son
óvalos ámbar en el fondo, y el gráfico de población separa los filamentos con y sin heterocistos.
La música toma su biología: un acento de campana cada 9 pasos (un heterocisto cada unas 9 células),
una melodía en espiral de quintas (la hélice del filamento) y gotas agudas con la fotosíntesis.

### Microcystis en la bahía (Microcystis aeruginosa)

La cianobacteria de las floraciones de verano del Río de la Plata y de las costas de Montevideo, y
la de los avisos de playa. Cada "criatura" es una colonia de células en un mucílago
(`Microcystis` en `scavengers/cianobacteria.py`). Comparte con Nodularia la fotosíntesis, la
división, la lisis por virus y la resistencia en el fondo; cambia en esto:

| Qué | Valor | Fuente |
|---|---|---|
| Crecimiento | hasta 0,5 por día, óptimo 30 °C | 0,3–0,6 por día; prefiere más calor que otras (Reynolds 2006; Paerl y Huisman 2008) |
| Nitrógeno | **no fija N2**: depende del amonio y el nitrato del agua | no tiene heterocistos |
| Flotación | sube con fuerza de día y forma nata en la orilla | vesículas de gas (Reynolds 2006) |
| Microcistina | 1,5 µg por colonia al crecer, pierde 2 % por día, se libera toda al morir; el agua la degrada a 0,14 por día más la luz | la toxina es casi toda intracelular hasta la lisis (Jones y Orr 1994) |
| Riesgo | 24 µg/L riesgo moderado, 100 µg/L riesgo alto | valores guía de la OMS para aguas recreativas (OMS 2020) |

- **La bahía:** el fondo no tiene lomas al azar sino forma de bahía (`generar_bahia` en
  `mundo.py`): playa de unos 5 mm en el fondo de la U y boca de unos 44 mm abierta hacia la fila 0.
  De día las colonias derivan hacia el agua baja, que es más cálida y luminosa, y la nata se junta
  contra la costa, como pasa en las playas.
- **Sin nitrógeno, no hay floración:** como no lo fija, la floración crece con lo que entra por la
  comida que se pudre y los desechos. El agente puede frenarla sin agregar de más.
- **La toxina:** la microcistina queda en el agua y se difunde por la bahía. El kit del agente la
  mide (±20 %): "microcistina segura ~3 µg/L (sector peor ~18 µg/L, sector (1,6))". En el visor es
  una capa más, la fila MICROCISTINA en los signos vitales y una línea en el gráfico.
- **Puntaje:** si la media de microcistina del sector peor pasa de 24 µg/L cuenta como agua en
  riesgo, y si pasa de 100, como colapso del ambiente.
- **En el visor:** cada colonia es un racimo de células verdes en una gota de mucílago, con burbujas
  de día; las del sedimento son óvalos ámbar. La música usa las burbujas, sin el acento de los
  heterocistos.

### Medir: costo, incertidumbre y perturbación

| Cómo se mira | Error | Costo | Perturbación |
|---|---|---|---|
| El mensaje de despertar, `leer_ambiente` y las reglas (kit de campo) | termómetro ±0,5 °C, refractómetro ±1 g/kg, oxímetro ±0,3 mg/L, tiras de pH ±0,2, kits de amonio, nitrito y nitrato ±20 %, comida y desechos ±10 % | gratis | ninguna |
| `medir` (laboratorio) | unas 10 veces más fino (±0,05 °C, ±0,1 g/kg, ±0,03 mg/L, ±0,02 de pH, ±2 %); devuelve su incertidumbre | 300 tokens | revuelve el sector para tomar la muestra: cada valor queda en su media (como el colapso de la nube); las criaturas que estén ahí se sobresaltan (+0,03 de estrés) |

Las incertidumbres están en `INCERTIDUMBRE_KIT` e `INCERTIDUMBRE_LAB` de `partida.py`.

### Esquema de estado para el visor

El visor lee el JSONL que escribe `scavengers/emisor.py`. Lo que trae para dibujar el mundo como
campos de partículas:

**Por celda** (línea `campo`, cada media hora de juego y cuando algo cambia la placa, también al
medir): en `capas`, un texto por variable con un carácter por celda, 64 niveles, fila por fila
(32 × 32). La línea `inicio` trae en `capas` el mínimo, el máximo y la unidad de cada una
(`Mundo.CAPAS_VISOR`):

| Capa | Qué es | Unidad | Rango |
|---|---|---|---|
| `comida` | cobertura de algas | 0 a 1 | 0 a 1 |
| `desechos` | N orgánico | mg N/L | 0 a 10 |
| `sal` | salinidad | g/kg | 0 a 20 |
| `temperatura` | temperatura del agua | °C | 10 a 35 |
| `oxigeno` | O2 disuelto | mg/L | 0 a 12 |
| `nh3` | amoníaco libre (el tóxico) | mg N/L | 0 a 0,5 |
| `no2` | nitrito | mg N/L | 0 a 5 |
| `no3` | nitrato | mg N/L | 0 a 50 |
| `ph` | pH | | 6 a 10 |
| `rastro` | pellets frescos de la criatura | mg N/L | 0 a 3 |
| `sedimento` | abono en el agua de poro del fondo (los halos) | mg N/L | 0 a 2 |
| `planta` | plantas que crecen del abono (con 0,08 de semillas en todo el fondo) | mg N/L | 0 a 1 |

Valor = mínimo + nivel/63 × (máximo − mínimo), con nivel la posición del carácter en
`ALFABETO` (`0-9A-Za-z-_`). `comida`, `sal` y `desechos` dan los mismos niveles de 0 a 1 que antes.
`rastro`, `sedimento` y `planta` no van como partículas: el visor los dibuja como formas (pellets,
halos y tallos con rizomas).

**Global** (línea `est`, cada 5 ticks): `ind` trae el indicador de zona de las 9 variables en
unidades físicas (`comida`, `sal`, `temperatura`, `desechos`, `oxigeno`, `amoniaco`, `nitrito`,
`nitrato`, `ph`, más `luz`), `z` la zona de cada una (`s`, `r`, `c`), y además `aireador`, `nivel_mm`
(nivel del agua) y `rellenador` (si repone agua). **Las criaturas** (versión 2): `ids` (el número
de cada una, en orden), y en ese orden `ocs` (por criatura, una lista: energía, sal interna,
cansancio, estrés, salud, de 0 a 1), `vivas`, `ds` (tensión de cada una), `acts` (actividad de la
última hora) y `cuerpos` (masa relativa a una adulta: las crías son chicas); `D` es la tensión de la
colonia y `viva` dice si queda alguna. Con reproducción, `pob` (`vivas`, `juveniles`, `machos`,
`en_bolsas`, `efipios`), `nac` y `mue` (nacimientos y muertes hasta ahí). `oc`, `modo`, `act` y
`giros_h` son los de la primera, como antes. `inicio` trae `criaturas` (las fundadoras),
`reproduccion` y `fundadoras` (id, sexo, generación y genoma de cada una). Cada línea `mov` trae `n` e
`ids`: por tick, `n` pares (x, y) seguidos en `xy` y `n` letras de modo en `m`, de las criaturas de
`ids`; cuando nace o muere alguna empieza otro lote. Los nacimientos llegan como `ev` de tipo
`nacimiento` con `datos` (id, padres, sexo, si es sexual, generación, genoma); un efipio puesto, como
`ev` `efipio` (madre, padre, x, y), y los que esperan en el fondo, en la línea `efipios` (`lista` de
id, x, y), que se manda cuando cambia. Un archivo sin `n` es de una sola criatura (la versión 1) y
uno sin `ids` numera a las criaturas desde 1; el visor lee los dos. En el visor, un clon tiene el
color de su madre (que deriva unos grados por generación), una cría de efipio mezcla el de los
padres, las crías se ven chicas, un efipio puesto es una línea punteada con pulsos entre la madre y el
macho, y los que esperan en el fondo son óvalos oscuros con borde cálido. El panel de signos trae la
población de las últimas 48 h (crías, hembras y machos), y el de la criatura su sexo, su generación y,
con muchas, una grilla de puntos en el color de cada una. `inicio` trae también `relieve`: la altura del fondo en mm
sobre la media, un carácter por celda entre `min_mm` y `max_mm`, y la profundidad media
`profundidad_mm`. El visor dibuja el fondo como un campo de alturas (exagerado: 1 mm son 0,4 celdas
de alto), con curvas de nivel punteadas cada 2 mm (violeta en lo hondo, verde agua en las lomas), una
malla de puntos tenue sobre el terreno y un velo de barro donde se juntaron los restos. Todo lo que
está en el piso (partículas, criaturas, pellets, halos, plantas) sigue la altura del fondo, y la lupa
dice cuánta agua hay en su celda. Las acciones nuevas llegan como `accion` con `cambiar_agua` (`fraccion`) y `aireador`
(`encendido`).

## Decisiones tomadas en la etapa 1

El diseño deja varios detalles abiertos. Estos los resolví así, y todos se pueden cambiar en `config.py`:

- **Qué número define la zona** de cada variable: la tabla de arriba. La comida entre 0,1 y 0,2 cuenta como riesgo (el diseño no la ubicaba).
- **La sal ya no vuelve sola:** con la física real la sal se conserva. Lo que la sube es la evaporación cuando falla el rellenador, y vuelve cuando el rellenador repone el agua dulce.
- **Comer:** la criatura come un 0,3 % de la comida de su celda por minuto, con más ganas cuanto más lejos está de llenarse. Así la energía anda entre 0,6 y 0,85 sin ayuda. Sobre comida muy densa (más de 0,6) sigue comiendo aunque esté llena, y se puede empachar.
- **Modos con duración:** girar dura 3 minutos, escapar 5, una pausa entre 5 y 30. Dormir dura hasta descansar y dormir por estrés hasta calmarse.
- **Ola de calor:** mata la comida y lleva a la criatura a dormir por estrés; si nadie enfría, en general muere de hambre después.
- **Velocidad:** con la química real, un día corre en unos 0,35 segundos (30 días ≈ 11 segundos por partida).
- **Guardar** usa `pickle`. Solo hay que cargar archivos propios.

## Etapa 2: cómo se juega una partida

**Por turnos.** La simulación corre sin LLM y se frena cuando el agente se despierta. Lo despiertan:
un cambio de zona, la conducta (gira más del doble de su promedio durante 1 h, quieta más de 3 h de
día, no respondió a un toque, escapa 3 veces en 1 h), el chequeo de cada 12 h o la hora que pidió con
`esperar`. Como mucho un despertar por hora (los motivos se juntan) y 3 por día. Los disparadores de
conducta solo miran lo observable, nunca el estado oculto.

**Lo que ve**, por ejemplo:

```
DESPERTAR día 0 17:06 · motivo: chequeo periódico
Ambiente: comida seguro → 0,35 · sal seguro → 9,4 g/kg · temp seguro → 21,1 °C · desechos seguro → 0,3 mg N/L · O2 seguro → 9,1 mg/L · NH3 seguro → 0,006 mg N/L · NO2 seguro → 0,04 mg N/L · NO3 seguro → 0,2 mg N/L · pH seguro → 8,87 · luz seguro · nivel 20 mm · aireador apagado · día
Criatura (últimas 2 h): avanzar 82% · girar 7% · pausa 11% · giros 1,0/h (1,6× su promedio) · recorrió 11,8 celdas · sobre comida · está en la celda (16, 13) (sector (2, 1))
Efectos pendientes: ninguno
Reglas activas (0 de 6): ninguna
Tu nota: ""
Tokens restantes: 200000 · despertares que te quedan hoy: 3
```

Los valores tienen el error de un kit de campo (ver [Medir](#medir-costo-incertidumbre-y-perturbación));
la zona y la tendencia (↑ ↓ →, contra hace 1 h) son exactas.

**Herramientas** (`ctl` en `despertar(obs, ctl)`): `esperar(horas=...)`, `observar(ventana_horas)`,
`leer_ambiente(sx, sy)` con el kit de campo, `medir(sx, sy)` de laboratorio por 300 tokens, `tocar_suave()`,
`poner_comida`, `ajustar_sal`, `ajustar_temperatura`, `luz`, `limpiar`, `cambiar_agua`, `aireador`, `crear_regla`,
`borrar_regla` y `anotar` (bitácora de hasta 2.000 caracteres).

**Reglas automáticas.** Hasta 6 a la vez (`--max-reglas`), por ejemplo
`ctl.crear_regla("temperatura", ">", 24, "ajustar_temperatura", {"delta": -2})`. Miran la misma
lectura con ruido, actúan sin despertar al agente, esperan 1 h entre disparos (o lo que se pida) y
sus acciones cuentan como acciones del agente. Cada despertar muestra cuántas reglas hay y cuántas
veces disparó cada una. Pueden mirar cualquiera de las 9 variables del agua y hacer
`ajustar_temperatura`, `ajustar_sal`, `limpiar`, `poner_comida`, `luz`, `cambiar_agua` o `aireador`.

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
          − 0,25 · muertes / criaturas de la colonia
```

H es energía, sal interna, cansancio y estrés. Los ideales (h*) son energía 0,7, cansancio 0,2,
estrés 0,1 y sal interna 0,5, que ahora tiene unidad física: es la osmolalidad interna dividida por la
de 20 g/kg, y 0,5 es la isosmótica con el agua de 10 g/kg (`sal_isosmotica` en `config.py`), donde
la criatura no gasta nada en regular su sal. Mientras está muerta, D vale el máximo (cada variable
en su peor extremo). Con una colonia, D es la media de las criaturas en cada tick. El tamaño de una acción va de 0 a 1 (poner 0,3 de comida pesa 0,3; enfriar 2 °C
pesa 1). Más alto es mejor; 0 sería perfecto.

**Presupuesto de tokens:** 200.000 por partida. Cuenta entrada nueva, salida y cargos de `medir`;
la lectura de caché cuenta al 10 %. Si se acaba, el agente ya no se despierta.

### Calibración con las estrategias de base

Con la reproducción (Daphnia), `python -m scavengers.evaluar --semillas 10` (60 días, 4 fundadoras,
3 despertares por día, 6 reglas). «Nacidas» y «de efipio» son por partida; «gen. máx» es la
generación más alta que llegó a haber:

| jugador | puntaje | tensión | % seguro | acciones | población media | variación | nacidas | de efipio | gen. máx | muertes antes de tiempo | ganó |
|---|---|---|---|---|---|---|---|---|---|---|---|
| nunca | −1,436 | 0,498 | 59 | 0 | 2,6 | 2,17 | 12 | 0,6 | 2,4 | 11,5 | 0/10 |
| termostato | −0,230 | 0,047 | 69 | 1334 | 16,9 | 0,30 | 45 | 5,0 | 4,5 | 4,7 | 10/10 |
| sobreactuar | −2,052 | 0,403 | 15 | 1620 | 4,5 | 1,79 | 32 | 12,6 | 2,8 | 32,7 | 0/10 |

Los cuatro mundos, con `python -m scavengers.evaluar --semillas 10 --mundo todos` (60 días):

| mundo | nunca | termostato | sobreactuar | el termostato gana |
|---|---|---|---|---|
| hidra verde y Chlorella (colonia fija) | −0,929 (0 de 40 vivas: hambre) | −0,075 (40 de 40 vivas) | −1,196 (0 de 40) | 10/10 |
| pulgas de agua | −1,436 (población media 2,6) | −0,230 (16,9) | −2,052 (4,5) | 10/10 |
| cianobacterias | −0,183 (22,6) | −0,152 (22,6) | −0,866 (21,3; 43 muertes antes de tiempo) | 9/10 |
| Microcystis en la bahía | −0,696 (18,0) | −0,276 (17,4) | −1,845 (22,0; 118 muertes antes de tiempo) | 10/10 |

Las cianobacterias aguantan mucho más que las pulgas: sin cuidado la floración se sostiene sola (el
oxígeno lo ponen ellas), y lo que la pone en riesgo es el agua, que pasa solo el 36 % del tiempo en
zona segura sin cuidado contra el 65 % con el termostato. Sobreactuar la mata: la comida de más se
pudre, el agua pasa apenas el 6 % del tiempo en zona segura y en 8 de 10 semillas no queda ningún
filamento al final. La semilla que
pierde el termostato (la 4) es un mes tranquilo donde no hacer nada da −0,111 y el termostato
−0,142. Con fijación de nitrógeno sin límite, la floración llega al tope de 24 filamentos en unos 10
días y ahí se renueva con los virus: unas 125 divisiones y 5 o 6 generaciones en 60 días. En la
realidad suele frenarla el fósforo, que este modelo no tiene.

En la bahía, sin cuidado el agua pasa solo el 18 % del tiempo en zona segura (con el termostato, el
66 %; sobreactuando, el 3 %): sin fijar nitrógeno, la floración vive de lo que se pudre, y la comida
de más la alimenta y la llena de microcistina cuando las colonias mueren.

Con 30 días (`--dias 30`): nunca −1,188, termostato −0,166 (10/10, población media 15,3, 2,9
generaciones, ninguna cría de efipio) y sobreactuar −1,415. Por eso la evaluación pasó a 60 días: en
30 se ven 3 generaciones y, si el cuidador lo hace bien, el ciclo sexual casi no aparece.

Lo que se ve: sin cuidado la colonia se extingue (en 9 de 10 semillas no queda ninguna a los 60 días,
y casi todas mueren antes de tiempo). Con el termostato se queda cerca de 17, el límite que ponen la
comida y el agua: el hacinamiento dispara machos y efipios (unos 50 por partida, que se juntan en el
fondo), y cuando la población baja de 18 eclosionan algunos. Sobreactuar ensucia
tanto el agua que la colonia se desploma y vuelve a nacer de los efipios, una y otra vez: muchas crías
de efipio y muchas muertes. La población más grande ensucia más que la colonia fija de 4, y por eso el
% seguro del termostato bajó de 88 a 69.

Antes de la reproducción, `python -m scavengers.evaluar --semillas 10 --dias 30`, con la química y la física
reales, la colonia de 4 y los valores por defecto (3 despertares por día, 6 reglas). Sobreactuar
alimenta cada hora con una regla; el termostato deja reglas para la temperatura (>23 y <17,5 °C, con
el margen del termómetro), los desechos, el amoníaco y el nitrato (cambio de agua) y el oxígeno
(aireador), y en cada despertar siembra junto a la criatura que gira mucho más que su promedio (la
señal observable del hambre). «Vivas» cuenta criaturas al final, de las 40 de las 10 partidas:

| jugador | puntaje | tensión | % seguro | acciones | despertares | vivas | muertes por partida | ganó |
|---|---|---|---|---|---|---|---|---|
| nunca | −0,699 | 0,406 | 59 | 0 | 90 | 4/40 | 3,6 | 1/10 |
| termostato | −0,110 | 0,069 | 88 | 176 | 90 | 38/40 | 0,2 | 9/10 |
| sobreactuar | −0,811 | 0,357 | 21 | 810 | 90 | 5/40 | 3,5 | 0/10 |

Con el fondo con relieve. La semilla que no gana el termostato (la 4) es un mes tranquilo donde no
hacer nada da −0,068 y el termostato −0,071: le cuestan sus propias acciones. En las semillas 1 y 5
pierde una criatura de hambre: la más débil de la colonia se agota lejos de las algas entre dos
despertares, cuando el tope de 3 por día ya se gastó (con el fondo plano la semilla 1 también la
pierde). Antes del relieve, con la colonia, la tabla era: nunca −0,715, termostato −0,073 (40/40,
10/10) y sobreactuar −0,783.

Sin esa siembra junto a la que tiene hambre, el termostato perdía una criatura en 3 de las 10
semillas (−0,120, y sobreactuar le ganaba una): con la colonia compiten, y la más lenta o la de menos
apetito se queda sin algas aunque al resto le alcance. Con `--criaturas 1` la tabla es la de antes
(nunca −0,692, termostato −0,070 con 10/10 vivas, sobreactuar −0,794), porque con una sola no hay
variación individual ni amontonamiento y el termostato no cambia.

Antes de la química real era nunca −0,673, termostato −0,054 y sobreactuar −0,746. Con el rastro
(la criatura pasta más y busca refugio para dormir), la tensión del termostato sube un poco, de
0,040 a 0,055. Los λ no
cambiaron (siguen haciendo su trabajo):

- **λ_acc = 0,01:** las acciones del termostato le cuestan entre el 10 y el 20 % de su puntaje; las de sobreactuar (unos 8 por día) cuestan más que toda su tensión. En un mundo en calma, sobreactuar pierde contra no hacer nada (−0,14 contra −0,04).
- **λ_eco = 0,1:** el término del ecosistema pesa parecido a la tensión: para el termostato agrega alrededor de 0,01; para quien no hace nada, entre 0,02 y 0,1.
- **Castigo por muerte = 0,25:** del orden de la tensión media de quien no hace nada.

Lo que cambió con la química real: **sobrealimentar ahora es un error visible.** La comida que pasa de
la capacidad del lugar se pudre, los desechos se vuelven amonio y el agua sale de la zona segura (el
sobreactuador pasa solo el 26 % del tiempo con todo seguro, contra 77 % antes). Ahora pierde incluso
contra no hacer nada.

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
- **La colonia:** cada criatura tiene su enjambre, su estela y su nube, con un tono propio (celeste,
  ámbar, lila, verde, coral, rosa) que tiñe el color de su modo, y su número encima. Medir solo colapsa
  la nube de las que estaban en el sector medido. La lupa y el panel de la criatura siguen a la
  elegida: las teclas **1 a 6**, **Tab**, o un clic (o un toque) sobre una criatura la eligen
  (`&criatura=2` en la dirección elige la 2). El panel muestra una ficha por criatura con su modo y su
  tensión; los signos vitales muestran la actividad y la tensión de la colonia.
- **Paneles:** signos vitales, la criatura por dentro (con su ideal), el último despertar del agente
  y sus reglas, **pulso y medición** (tempo, desafinación y un detector de las últimas 12 h con cada
  lectura del agente), **tensión y signos vitales de las últimas 48 h** en una sola gráfica, y una bitácora.

**Música** (ambient electrónico armónico, todo generado con Web Audio en `visor/sonido.js`). Está
pensada para que suene agradable, con lo que se sabe de por qué algo suena consonante:

- **Afinación justa:** todas las notas son razones simples de La2 (110 Hz): 1, 9/8, 5/4, 4/3, 3/2,
  5/3, 15/8. Los armónicos de esas notas coinciden y el oído lo oye como consonancia (Helmholtz;
  Plomp y Levelt 1965). Hay una prueba que lo verifica nota por nota (`tests/sonido_humo.js`).
- **Pads:** acordes largos (La add9, Re add9, Fa#m7, Mi sus y Do#m) que cambian cada dos compases
  con entradas y salidas de varios segundos, dos osciladores por nota apenas desafinados entre sí, un
  filtro que respira y una reverberación de unos 4 s. Debajo, un bajo suave con la nota del acorde.
- **Arpegio:** la pentatónica mayor (sin semitonos: dos notas cualesquiera combinan), en paseo
  aleatorio de pasos chicos y saltos de vez en cuando, con eco a corchea con puntillo.
- **Pulso:** bombo blando y shaker con ritmos euclidianos (Toussaint 2005: los golpes repartidos lo
  más parejo posible), entre 72 y 100 pulsos por minuto.
- **Sigue al mundo:** con más tensión sube el tempo, la armonía pasa a los acordes menores (Fa#m, Do#m),
  los pads se desafinan apenas (un batido lento) y el arpegio y el shaker se hacen más densos. De noche
  baja una octava, se va el bombo y queda casi solo el pad. Un nacimiento suena como una campana alta
  (dos, si nació de un efipio), un efipio como una quinta grave, la medición como un cristal, el
  despertar del agente como el acorde subiendo, una regla como un golpe de madera afinado y una
  muerte como una nota grave que se apaga.

**Un sonido por ecosistema** (`PERFILES` en `visor/sonido.js`). Cada mundo tiene su tempo, escala,
acordes, ritmo y timbre, y todos siguen reaccionando a la tensión, al día y a la noche:

| ecosistema | estilo | tempo | escala y acordes | lo propio |
|---|---|---|---|---|
| pulgas de agua | house saltarín, con swing | 116–128 | mayor (los acordes de arriba) | bombo en negras, palmas, bajo a contratiempo, arpegio de onda cuadrada y "saltos" (un blip que sube) |
| hidra verde | downtempo broken beat, con swing | 88–100 | dórico (La m7, Re, Sol, Mi m) | colchón de acordes que no baja de 45 % ni de noche, mucha reverberación, la batería quebrada a media fuerza, arpegio de notas largas, bajo profundo y chasquidos agudos de los nematocistos |
| cianobacterias | minimal en polirritmia | 120–132 | quintas apiladas, escala lidia | el bajo gira cada 12 pasos sobre compases de 16, campanas en espiral de quintas, el acento del heterocisto cada 9 pasos y las burbujas |
| Microcystis | breakbeat oscuro | 136–150 | frigio (la segunda menor tensa) | bombo y caja quebrados, golpes fantasma, y un bajo de dos sierras desafinadas que se abre y se ensucia con la microcistina |

**Cada cosa que pasa suena con su tono**, en la escala, el compás y el timbre de su ecosistema
(plucks cuadrados en las pulgas, gotas que se van en el eco en la hidra, campanas en las
cianobacterias, glitches ásperos en Microcystis). Cada criatura tiene su nota, un grado de la escala
según su número, y con esa nota suenan su nacimiento, sus cambios de conducta (escapar sube rápido,
dormirse baja suave, girar es un tic), sus encuentros (dos que se acercan suenan sus dos notas juntas) y
su muerte. Cada acción del agente tiene su gesto: la comida un arpegio que sube, la sal un cristal
agudo, la temperatura dos notas que suben o bajan según el cambio, la luz una campana, limpiar un
barrido de ruido, cambiar el agua un lavado grave y el aireador burbujas; las que hace una regla suenan
más suaves. También suenan el despertar y el pensar del agente, sus lecturas y mediciones, los cambios
de zona (mejora: sube; empeora: baja), las perturbaciones (un rumor grave) y la opinión de los 30 días.
Los eventos esperan su paso del compás y suenan de a uno o dos por semicorchea; si se juntan muchos
quedan los últimos 10, y con muchas criaturas no suena cada cambio de conducta, para que no se vuelva
ruido.

**El zumbido de fondo** (el colchón de acordes y su bajo) ya no suena siempre: sube y baja con un
evento de cada mundo. En las cianobacterias sigue la fotosíntesis de la floración (suena casi siempre);
en la hidra, la luz que les llega a sus algas (de día sí, de noche no); en las pulgas, qué parte de la
colonia está amontonada (solo cuando crece y se juntan); en Microcystis, la microcistina del sector peor
(con el agua limpia casi no suena, y llega al máximo en el valor de riesgo de la OMS, 24 µg/L).

**La base de fondo** suena siempre, también de noche y sin eventos. En las cianobacterias la base es el
zumbido mismo, que ahí nunca baja de tres cuartos. En los otros tres es un pulso propio: en las pulgas, el
acorde en corcheas cortitas, como un pad que bombea; en la hidra, la batería quebrada del broken beat (bombo
quebrado, caja atrasada, golpes fantasma y hats con swing); en Microcystis, un ostinato grave en semicorcheas que no para. El zumbido
atado a eventos sigue encima.

**Del ambient al ritmo.** Cada ecosistema arranca en ambient: mucho colchón, reverberación y la
batería a la mitad. A medida que las interacciones se complican, la música va hacia su estilo rítmico de
la tabla: house en las pulgas, broken beat en la hidra, minimal en las cianobacterias y breakbeat en
Microcystis. Suma más batería, menos colchón y un poco más de tempo (hasta 6 %). Cuenta cada cosa que
pasa (encuentros, cambios de conducta, nacimientos, muertes, perturbaciones) y pesa más lo que hace el
agente. Cuando el agente se despierta hay un salto claro y un redoble de caja. Cuando todo se calma,
vuelve despacio al ambient (la intensidad se apaga a la mitad cada minuto real). La tecla **b** pasa de
automático a ambient fijo y a ritmo fijo. `&estilo=ambient`, `&estilo=ritmo` o el nombre de un estilo
(`house`, `broken`, `minimal`, `breakbeat`) lo dejan fijo desde el arranque.

**Una melodía que no se repite.** El arpegio toca, en orden, las últimas ocho cosas que pasaron. Cada
interacción escribe una nota según quién fue, qué hizo y con quién. Cada cambio real de la química
(temperatura, oxígeno, pH, amoníaco, nitrito, nitrato, comida, sal) sube o baja la melodía con él. La
nota nueva borra la más vieja. Lo que pasó en cada compás también decide cuánto avanza la progresión de
acordes y desde dónde arranca el patrón del arpegio. Como el ecosistema nunca hace lo mismo dos veces,
la música tampoco.

El panel "pulso y medición" muestra el tempo de la música del ecosistema que se ve, y con el sonido
prendido su pulso late justo en las negras de la música que está sonando. Todo sigue en afinación justa.

El navegador no deja que suene nada hasta el primer clic, toque o tecla en la página. En el iPhone,
el sonido arranca al levantar el dedo; Safari 17 o más nuevo suena aunque esté la llave de silencio,
pero en versiones anteriores la llave lo apaga.

### Repetir una partida

```bash
python -m scavengers.evaluar --jugadores simulado --semillas 1-1 --dias 10 --visor partidas/visor
python -m scavengers.ver partidas/visor/pulgas_simulado_semilla1.visor.jsonl
```

Los archivos llevan el mundo adelante (`pulgas_`, `fijo_`, `cianobacterias_`, `microcystis_`). `ver` acepta varios
archivos o una carpeta: arriba del visor aparece un menú para pasar de uno a otro sin salir de la
pestaña.

```bash
python -m scavengers.evaluar --jugadores termostato --semillas 2-2 --mundo todos --visor partidas/visor
python -m scavengers.ver partidas/visor/
```

Se abre el navegador en http://127.0.0.1:8765. La semilla 1 trae una ola de calor el día 3.
Teclas: **espacio** pausa, **← →** velocidad, **m** sonido, **f** pantalla completa, **Inicio**
vuelve a empezar; un clic en la línea de tensión salta a ese momento. Con el mouse sobre el mundo:
arrastrar gira la cámara, la rueda acerca y el doble clic vuelve a la vista isométrica. El navegador pide un clic o una
tecla antes de dejar sonar nada. El espacio es oscuro y casi vacío: pocas partículas para el agua y,
sobre el fondo, el rastro de la criatura (pellets, halos donde se pudren y plantas que crecen de ellos).

Con tu clave, una partida de Haiku también se puede guardar para el visor (`--jugadores haiku ... --visor partidas/visor`).

### El mundo perpetuo, en vivo

```bash
python -m scavengers.perpetuo
```

y abrí http://127.0.0.1:8765/?vivo. Por defecto corren **los cuatro mundos a la vez** (cada uno en una
subcarpeta de `mundo/`), y el menú de arriba del visor pasa de uno a otro; `--mundo pulgas` corre
uno solo. Para transmitir uno en particular: `/?vivo&transmision&mundo=cianobacterias`. Con
`--jugador haiku` y los cuatro mundos, el gasto se multiplica por cuatro. Con `&rotar=15` el visor pasa solo de un mundo al siguiente cada 15 minutos (la transmisión lo usa por defecto; el servicio de systemd corre `--mundo pulgas` para no gastar de más, y el comentario dice cómo pasar a los cuatro). Con `&menu`, el menú de mundos aparece también en modo transmisión: se apaga con el ratón quieto y vuelve al moverlo, así que se puede cambiar de ecosistema a mano mientras se transmite (por ejemplo a un Chromecast). Para una transmisión por ecosistema, cada navegador abre su mundo con `&mundo=` (por ejemplo `/?vivo&transmision&mundo=fijo`); con `transmitir.sh` habría que darle a cada instancia su pantalla virtual (`PANTALLA`) y su propia salida de sonido. Corre a reloj: **1 minuto de juego por segundo real**, o sea
un día de juego cada 24 minutos (`--velocidad` lo cambia). No espera al agente: mientras piensa, el
mundo sigue. Si la criatura muere, a las 24 h de juego aparece otra.

- Por defecto juega el agente **simulado** (sin API, gratis). Con `--jugador haiku` juega Haiku de
  verdad, con topes **por día de juego**: 3 despertares, 40.000 tokens y US$ 0,10
  (`--despertares-por-dia`, `--tokens-por-dia`, `--tope-usd-dia`). A esta velocidad pasan 60 días de
  juego por día real. Con las partidas de prueba (74 despertares por US$ 0,03), 3 despertares por
  día de juego dan unos **US$ 0,07 por día real**; el tope por defecto lo corta en US$ 6 por día real
  como mucho.
- Guarda el estado cada hora de juego en `mundo/<mundo>/estado.pickle` (con un solo mundo, en
  `mundo/estado.pickle`). Para seguir después de un corte,
  `--retomar` (sin `--retomar` no pisa un mundo guardado).
- Escribe un archivo del visor por día de juego (`mundo/dia-00012.jsonl`, unos 300 KB cada uno), que
  se puede repetir con `python -m scavengers.ver`.
- `--nombre "Ecosistema uno"` pone el nombre en pantalla.


**Canal de YouTube: un ecosistema por día.** Con `--canal-horas 24`, el mundo en vivo lleva la cuenta
de qué ecosistema toca mostrar: empieza con pulgas de agua y pasa al siguiente cada 24 horas reales
(`--canal-orden` cambia el orden). Los cuatro mundos siguen corriendo; solo cambia cuál se ve. La cuenta
queda en `canal.json`, así que sigue igual aunque se reinicie el programa o se recargue la página. La
rotación solo se activa con `&canal` en la dirección (`/?vivo&transmision&canal`, la de la
transmisión); sin `&canal`, el visor (`/?vivo`) tiene el menú para que cada persona elija su ecosistema.

**Qué opina el agente.** El mundo perpetuo anota un diario por día de juego (`diario.jsonl` en la
carpeta de cada mundo): quiénes viven, nacimientos y muertes, qué hizo el agente, cuántas horas estuvo
cada variable fuera de la zona segura y su nota. Cada 30 días (`--reflexion-cada`, 0 = nunca) le pasa
ese diario a Haiku en una sola consulta y guarda su reflexión en `reflexiones/dia-00030.md`: qué vio,
qué decidió, qué aprendió y qué haría distinto. El visor la muestra como una tarjeta durante 8 horas
de juego, y la tecla **o** la vuelve a mostrar. Cuesta menos de un centavo de dólar por mundo (unos
3.000 tokens de diario y 300 de respuesta). La clave se lee de `ANTHROPIC_API_KEY`, como en el SDK;
sin clave, o si la consulta falla, la tarjeta es un resumen armado con los datos, sin API. Con el
agente simulado, Haiku escribe como quien leyó el diario de ese cuidador; con `--jugador haiku`,
reflexiona sobre lo que hizo él. Para escribirla ahora, sin esperar al día 30:

```bash
python3 -m scavengers.reflexion --carpeta tele/fijo
```

### Mirarlo desde el iPhone (misma red Wi-Fi)

`ver` y `perpetuo` aceptan `--host 0.0.0.0`: así escuchan en la red local y escriben la dirección
para abrir desde el teléfono:

```bash
python3 -m scavengers.perpetuo --host 0.0.0.0
```

```
Visor en vivo (Ctrl+C para parar):
  http://127.0.0.1:8765/?vivo   ← en esta compu
  http://192.168.1.23:8765/?vivo   ← desde el teléfono (mismo Wi-Fi)
```

1. Conectá el iPhone al mismo Wi-Fi que la compu.
2. Abrí en Safari la segunda dirección (la de `192.168…`).
3. Si no carga: en la Mac, Configuración del Sistema → Red → Firewall, permití conexiones entrantes
   para `python3` (o aceptá el aviso que aparece la primera vez).
4. Gestos: **un dedo** gira la cámara, **dos dedos** acercan o alejan, **doble toque** vuelve a la
   vista inicial, **un toque en una celda** fija la lupa y **un toque sobre una criatura** hace que
   la lupa la siga.
5. **Sonido:** tocá la pantalla una vez (Safari no deja sonar nada sin un toque). En iOS 16.4 o más
   nuevo suena aunque la llave de silencio esté puesta; en versiones anteriores hay que sacarla.
6. Para verlo sin barras: en Safari, Compartir → Agregar a pantalla de inicio, y abrilo desde ahí.

Queda abierto para cualquiera en esa red mientras corre: usalo en una red de confianza. Ponelo de
costado: el visor es 16:9.

### Transmitir en YouTube

Hace falta una máquina que quede prendida. Hay dos caminos.

**A. Un servidor (24/7).** El visor dibuja las partículas sin placa de video y ffmpeg codifica
1080p30: juntos piden unos **4 núcleos y 8 GB**. Con 2 núcleos alcanza para 720p (`SALIDA=720`).
A unos 6 Mbps la transmisión manda unos 2 TB por mes, así que conviene un plan con tráfico de sobra.
Opciones (precios leídos en sus páginas el 19/12/2026, sin impuestos salvo que se diga):

| Servidor | Núcleos / RAM | Tráfico incluido | Por mes |
|---|---|---|---|
| Hetzner CPX32, Helsinki | 4 / 8 GB | 20 TB | €30,49 (€35,99 en Alemania) |
| Hetzner CPX22, Helsinki (720p) | 2 / 4 GB | 20 TB | €16,99 |
| DigitalOcean Basic | 4 / 8 GB | 5 TB | US$ 48 |
| Contabo Cloud VPS 4 | 4 / 8 GB | sin tope (uso razonable, 200 Mbit/s) | €5,76 con IVA, solo a 24 meses |
| Oracle Always Free, Ampere A1 (ARM, 720p) | 2 / 12 GB | 10 TB | gratis, pero puede reclamarla si queda ociosa |

Elegí **Debian 13** (o 12) al crear el servidor (en Ubuntu Chromium viene como snap y da más trabajo).
Después, conectado por SSH, una sola línea instala todo:

```bash
curl -fsSL https://raw.githubusercontent.com/alejandroweb77-sudo/SCAVENGERS/claude/project-thread-rlyltu/transmision/instalar.sh | sudo bash
```

`transmision/instalar.sh` instala Chromium, Xvfb, PulseAudio y ffmpeg, crea el usuario
`scavengers`, baja el repo, arma el entorno de Python, deja corriendo los tres mundos
(`scavengers-mundo`, con el cuidador simulado, que no usa la API) y crea
`/etc/scavengers/youtube.env` vacío, solo legible por ese usuario. Con menos de 4 núcleos reales
(los hilos no cuentan) ya pone `SALIDA=720` y `FPS=24`. La transmisión queda instalada pero apagada, hasta que pongas la clave:

```bash
sudo nano /etc/scavengers/youtube.env          # completá YOUTUBE_CLAVE=

# Prueba sin salir al aire: graba 60 s en /tmp/prueba.mp4 (bajalo con scp y miralo)
sudo -u scavengers bash -c 'set -a; . /etc/scavengers/youtube.env; PRUEBA=/tmp/prueba.mp4 ~/SCAVENGERS/transmision/transmitir.sh'

sudo systemctl start scavengers-transmision    # al aire
journalctl -u scavengers-transmision -f        # para ver cómo va
```

El script abre el visor en Chromium dentro de una pantalla virtual (Xvfb), toma el sonido de una
salida virtual de PulseAudio y ffmpeg lo manda a `rtmp://a.rtmp.youtube.com/live2` con la clave de
`YOUTUBE_CLAVE`: H.264 a 6000 kbps en 1080p (4000 en 720p), un cuadro clave cada 2 s y AAC estéreo
a 128 kbps y 44,1 kHz, como pide YouTube. En la transmisión el visor pasa de un mundo al siguiente
cada 20 minutos (`rotar=20` en `URL_VISOR`; `&mundo=cianobacterias` sin `rotar` deja uno fijo). Si
la conexión se corta, reintenta solo; el servicio se reinicia una vez por día para que Chromium no
acumule memoria. La clave nunca se escribe en el repo ni en la consola.

Para actualizar el servidor a la última versión: `sudo bash ~scavengers/SCAVENGERS/transmision/instalar.sh`
(baja los cambios de la rama y reinicia el mundo, que sigue desde donde estaba).

**C. Una compu propia con Debian 13 (gratis, 24/7).** Una notebook o PC que pueda quedar prendida
sirve igual que un servidor. Hace falta un procesador de 4 núcleos para 1080p (2 núcleos: 720p),
8 GB de RAM, cable de red y una subida de internet estable de al menos 10 Mbps para 1080p (unos
6 Mbps para 720p), en un plan sin tope mensual: la transmisión sube unos 2 TB por mes.

1. Guardá lo que tengas en esa compu: instalar Debian borra el disco.
2. Bajá la imagen `debian-13…-amd64-netinst.iso` de [debian.org](https://www.debian.org/distrib/) y
   grabala en un pendrive de 4 GB o más con [balenaEtcher](https://etcher.balena.io/) desde la Mac.
3. Enchufá el pendrive y el cable de red, prendé la compu y apretá F12 (en Dell) para elegir el
   pendrive. Elegí "Graphical install".
4. Dejá vacía la contraseña de root (así tu usuario puede usar `sudo`). En "Selección de
   programas", desmarcá el escritorio y marcá solo "servidor SSH" y "utilidades estándar".
5. Al reiniciar, entrá con tu usuario y corré la misma línea de instalación de arriba. El
   instalador además hace que no se duerma nunca, ni con la tapa cerrada.
6. Desde la Mac podés manejarla con `ssh tu-usuario@IP-de-la-compu` (la IP la muestra `ip -br a`).

**D. Oracle Cloud gratis (Always Free).** Una máquina ARM con 2 núcleos y 12 GB, gratis, que
alcanza para 720p. Incluye 10 TB por mes de tráfico de salida (la transmisión en 720p usa unos
1,3 TB). Oracle solo ofrece Ubuntu y Oracle Linux, así que el instalador arma un contenedor Docker
con Debian 13 adentro; el resto es igual. Datos leídos el 19/12/2026 en la documentación de Oracle.

1. Creá la cuenta en [oracle.com/cloud/free](https://www.oracle.com/cloud/free/). Pide una tarjeta de
   crédito para verificar (Oracle dice que no la cobra). La **región de origen** que elijas queda
   fija y las máquinas gratis solo se pueden crear ahí: elegí la más cercana.
2. Menú → Compute → Instances → **Create instance**.
   - Image: **Canonical Ubuntu 24.04**.
   - Shape: Change shape → Ampere → **VM.Standard.A1.Flex**, 2 OCPU y 12 GB. Tiene que decir
     "Always Free-eligible".
   - Networking: dejá que cree la red nueva, con IP pública.
   - SSH keys: **Generate a key pair** y bajá la clave privada (`ssh-key-….key`).
   - Create. Si dice "Out of capacity", probá otro "availability domain" o más tarde.
3. Cuando quede en verde, copiá la "Public IP address". Desde la Mac:
   `chmod 600 ~/Downloads/ssh-key-*.key && ssh -i ~/Downloads/ssh-key-*.key ubuntu@IP-PÚBLICA`
4. Ahí, la misma línea de instalación de arriba. No hay que abrir puertos: la transmisión solo sale.
5. `sudo nano /etc/scavengers/youtube.env`, completá `YOUTUBE_CLAVE=` y `sudo systemctl restart scavengers-docker`.
   Para ver cómo va: `journalctl -u scavengers-docker -f`.

Oracle recupera las máquinas gratis que pasan 7 días casi sin usar procesador, red ni memoria; esta
transmisión las usa todo el tiempo, así que no debería pasar.

**B. OBS en tu Mac.** Sin servidor, pero la Mac tiene que quedar prendida y sin dormir.

1. `python -m scavengers.perpetuo --retomar`
2. En OBS: Fuentes → **+** → Navegador. URL `http://127.0.0.1:8765/?vivo&transmision&rotar=20`, ancho 1920,
   alto 1080, y marcá "Controlar audio mediante OBS".
3. Ajustes → Emisión: servicio YouTube, y pegá la clave (o conectá la cuenta). Ajustes → Video: 1920×1080.
4. Iniciar transmisión.

**En YouTube, por única vez:** verificá el canal con tu teléfono en
[youtube.com/verify](https://www.youtube.com/verify). La primera vez, habilitar las transmisiones en
vivo puede tardar hasta 24 horas. Después, en YouTube Studio → Emitir en vivo → Transmisión, está la
clave para `YOUTUBE_CLAVE` (o para OBS). Conviene una clave **persistente** y activar el inicio y el
cierre automáticos, así cada reinicio retoma la misma transmisión sin tocar nada.

### El formato del visor

Un JSONL por partida, escrito por `scavengers/emisor.py`: `inicio`, `mov` (posición por tick, en
lotes), `est` (signos vitales cada 5 ticks), `campo` (la placa entera cada media hora, capa por capa, un carácter
por celda; `inicio` dice el mínimo, el máximo y la unidad de cada capa), `ev`, `accion`, `despertar`, `pensando`, `lectura` (medir, leer u observar), `regla` y `fin`. Una partida de 60 días con la colonia que se reproduce ocupa unos 90 MB (unos 40 MB por mes de juego). El esquema de estado está en
[Esquema de estado para el visor](#esquema-de-estado-para-el-visor). El mundo perpetuo manda las mismas líneas por `/vivo` (Server-Sent Events) y el último
día de juego por `/historia`.

**Capas nuevas por celda.** El emisor manda toda grilla `lado × lado` que tenga el `Mundo` (salvo
`fertilidad` y `sal_base`, que no cambian), y la temperatura como grilla pareja si es una sola. Para
elegir qué capas van o fijar su rango, el `Mundo` puede tener `capas_visor()` (nombre → grilla) y
`rangos_capas` (nombre → `(mínimo, máximo, unidad)`); si no, el rango sale de los valores al empezar.
El visor les da color y altura solo; O2, NH3, NO2, NO3 y pH ya tienen colores elegidos.
