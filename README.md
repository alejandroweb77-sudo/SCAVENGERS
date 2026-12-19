# SCAVENGERS

Un terrario simulado con una criatura adentro, pensado como banco de pruebas para agentes de IA.
El agente cuida el ambiente y la criatura, pero no ve lo que siente la criatura: lo tiene que deducir
de cómo se mueve. Gana quien la mantiene bien con pocas intervenciones y pocos tokens. Las personas
miran la partida sin poder tocarla.

## Estado: etapa 1 de 5

Esta versión es **la etapa 1 del plan del MVP: el simulador, sin LLM**. Incluye:

- la placa de 32×32 con comida, sal, desechos, temperatura y luz, que evoluciona sola;
- las zonas seguro / riesgo / colapso de cada variable, con histéresis;
- la criatura con su estado oculto (energía, sal interna, cansancio, estrés, salud) y sus seis modos de conducta;
- perturbaciones con semilla (ola de calor, plaga, evaporación, contaminación);
- las intervenciones sobre el mundo (poner comida, ajustar sal y temperatura, luz, limpiar, tocar), con sus límites y efectos que tardan;
- el resumen de conducta observable, que es lo que verá el agente;
- guardar y retomar una partida, y el modo mundo perpetuo (si la criatura muere, aparece otra a las 24 h).

Todavía **no** hay agente LLM, puntaje, despertadores, registro JSONL ni visual web. Eso llega en las etapas 2 a 5.

Los dos criterios de la etapa 1 están cubiertos por tests (y probados con 20 semillas):

1. Sin intervenir y sin perturbaciones, la criatura vive 7 días sana.
2. Con una ola de calor, muere si nadie actúa. Con un termostato simple que enfría, sobrevive.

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

Tardan unos 15 segundos. Un día de juego corre en unos 0,2 segundos.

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

## Estructura

```
scavengers/
  config.py          todos los parámetros, juntos para calibrar
  zonas.py           seguro / riesgo / colapso con histéresis
  mundo.py           la placa y las intervenciones sobre ella
  criatura.py        estado oculto, seis modos, regla de piruetas
  perturbaciones.py  calendario con semilla y cómo se aplica cada una
  simulacion.py      junta todo: reloj, eventos, conducta observable, guardar
  __main__.py        la línea de comandos
tests/
  test_simulacion.py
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

## Decisiones tomadas en esta etapa

El diseño deja varios detalles abiertos. Estos los resolví así, y todos se pueden cambiar en `config.py`:

- **Qué número define la zona** de cada variable: la tabla de arriba. La comida entre 0,1 y 0,2 cuenta como riesgo (el diseño no la ubicaba).
- **La sal vuelve sola** hacia su mapa de base (vida media de unas 58 h). Sin eso, el calor y la evaporación la subían para siempre y el mundo perpetuo no se recuperaba.
- **Comer:** la criatura come un 0,3 % de la comida de su celda por minuto, con más ganas cuanto más lejos está de llenarse. Así la energía anda entre 0,6 y 0,85 sin ayuda.
- **Modos con duración:** girar dura 3 minutos, escapar 5, una pausa entre 5 y 30. Dormir dura hasta descansar y dormir por estrés hasta calmarse.
- **Ola de calor:** mata la comida y lleva a la criatura a dormir por estrés; si nadie enfría, en general muere de hambre después.
- **Velocidad:** un día corre en unos 0,2 segundos, no en milisegundos como estimaba el diseño. Alcanza para la etapa 2 (30 días ≈ 6 segundos por partida).
- **Guardar** usa `pickle`. Solo hay que cargar archivos propios.

## Lo que sigue (etapa 2)

Puntaje de tensión (Keramati y Gutkin), despertadores, registro JSONL y tres estrategias de base
(nunca hacer nada, termostato, sobreactuar) para calibrar los λ del puntaje.
