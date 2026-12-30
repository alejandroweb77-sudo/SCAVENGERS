# Informe del agente: qué aprendió, qué falla y qué cambia con la velocidad

26/12/2026. Datos: los diarios de los cuatro mundos de la web (90 días de juego cada uno, del 24 al 26
de diciembre), las reflexiones guardadas y pruebas en una copia local con la misma versión del código.

## 1. Lo primero: hoy no hay un agente que aprenda

Lo que corre en el servidor, en la web y en el canal, es `--jugador simulado`: `ClienteSimulado`
(`scavengers/agente.py`), un reemplazo de prueba del modelo de lenguaje. No llama a ninguna API. Hasta hoy
hacía esto:

- en el primer despertar dejaba tres reglas (enfriar si la temperatura pasa de 24 °C, calentar si baja de
  16 °C, limpiar si los desechos pasan de 4,5) y una nota;
- en todos los despertares siguientes, esperaba. Nunca puso comida ni tocó la sal.

Las "reflexiones" que aparecen cada 30 días dicen *resumen sin API*: las arma el programa con números del
diario, porque en el servidor no hay clave de Anthropic. No las escribe el agente y él no las lee.

**Conclusión: el agente no aprendió nada, porque no tiene con qué.** Lo que sí hay es un diario de 90
días por mundo que muestra con claridad qué hay que mejorar.

Desde hoy el simulador cuida lo básico, como el jugador `termostato`: da presas a cada hidra cada dos días,
siembra comida cuando está baja y fuera de zona, y corrige la sal. Con 3 semillas, en 60 días de juego:

| | generación de hidras a los 60 días | energía final de las 4 hidras |
|---|---|---|
| simulador anterior | 70 a 74 (cada hidra muerta reaparece como generación nueva) | 0,00 a 0,47; 1 de cada 3 mundos con una muerta |
| simulador nuevo | 4 (no murió ninguna) | 0,68 a 0,77 |

## 2. ¿Es el mismo agente en todos los mundos?

No. Cada mundo crea su propio agente (`MundoPerpetuo` llama a `crear(jugador)` una vez por mundo), y la
web y el canal son dos programas aparte. Son **ocho agentes**: el mismo código y la misma estrategia, pero
cada uno con su memoria y sin hablar con los otros. Lo que pasa en las pulgas no le sirve a la hidra.

La memoria de cada uno es corta: recuerda sus últimos despertares y una nota de hasta 2.000 caracteres.
Lo que pasó hace 30 días no lo sabe.

## 3. Lo que muestran los diarios (90 días de juego en la web)

| mundo | nacieron | murieron | causa principal | fuera de zona segura |
|---|---|---|---|---|
| hidra verde | 0 | 124 | hambre (118), sal (12) | amoníaco 24 % del tiempo, temperatura 19 %, desechos 4 % |
| pulgas de agua | 75 | 70 | hambre (53), vejez (20) | temperatura 39 % |
| Microcystis | 40 | 34 | lisis por virus (34) | temperatura 46 %, desechos 13 % |
| cianobacterias | sin datos | | | el mundo estaba congelado (ver abajo) |

En los cuatro mundos el agente no hizo **ni una acción directa** en 90 días: todo lo hicieron sus tres
reglas, que dispararon unas 58 veces por mundo.

Lo que se aprende de esos datos, y que el agente debería saber:

1. **Sus reglas de temperatura no cuidan la zona segura.** La zona segura es 18–22 °C, pero las reglas
   recién actúan a 24 y a 16. Por eso la temperatura está fuera de zona entre el 19 y el 46 % del
   tiempo. El jugador `termostato` usa 23 y 17,5, con margen para el error del termómetro (±0,5 °C).
2. **La hidra no recibe comida.** Solo come las presas que pone el cuidador. Ya está corregido.
3. **Nadie cuida el amoníaco.** En el mundo de la hidra estuvo fuera de zona el 24 % del tiempo. El
   termostato tiene una regla: cambiar el 20 % del agua si el amoníaco pasa de 0,1.
4. **En Microcystis se acumulan desechos** (13 % del tiempo fuera de zona). La regla de limpiar a 4,5
   llega tarde para la bahía.
5. **En las pulgas, la mayoría muere de hambre**, no de vieja (53 contra 20). Hay que sembrar antes,
   junto a la que se ve con hambre, como hace el termostato.
6. **Las muertes por virus de Microcystis** no las puede evitar el cuidador. Hay que contarlas aparte al
   juzgarlo.

### Un error aparte: el mundo de las cianobacterias se congelaba

Un filamento guardado con una versión vieja del código no tenía el dato de la toxina. Cuando moría, el
programa fallaba y el mundo quedaba quieto sin avisar. Pasó 6 veces en 3 días, en la web y en el canal.
Ya está corregido: la web corre con el arreglo y el canal lo recibe en el próximo reinicio.

## 4. Cómo mejorar al agente

En orden, de lo más barato a lo más caro:

1. **Reglas alineadas con las zonas** (gratis, unas líneas): temperatura a 22,5 y 17,5; amoníaco a 0,1;
   desechos más bajo en la bahía.
2. **Un cuaderno por especie que dure** (gratis): que cada 30 días el resumen del diario entre en las
   instrucciones del agente de ese mundo. Hoy se escribe y nadie lo lee. Con eso, el agente "sabe" qué lo
   hizo fallar el mes anterior.
3. **Un cuaderno compartido entre los ocho agentes** (gratis): las lecciones de un mundo le sirven a los
   demás. (Hasta el 26/12 la web iba 20 veces más rápido y servía de laboratorio del canal; desde ese
   día va al mismo ritmo.)
4. **Un agente de verdad** (cuesta): el mismo programa ya sabe usar Haiku (`--jugador haiku`), con tope de
   gasto por día. Las reflexiones también pasarían a escribirlas Haiku. Hay que calcular el costo antes:
   solo el canal son unos 36 despertares por día; la web, unos 720.
5. **Medir al agente contra otros jugadores** con `scavengers.evaluar`: el termostato y el que nunca toca
   son la vara. Un cambio vale si mejora el puntaje en muchas semillas, no en un solo mundo.

## 5. Marco para el sistema de predicción: ¿qué cambia con la velocidad?

**Respuesta corta: acelerar no saltea nada de la biología.** Lo que cambia es cuándo llega lo que hace el
agente.

### Lo que no cambia

- El mundo avanza de a un minuto de juego por paso, siempre igual. La velocidad (`--velocidad 0.05` en el
  canal y, desde el 26/12, también en la web) solo decide cuánto espera el programa entre un paso y el siguiente.
- Lo aleatorio (nacimientos, mutaciones, encuentros, perturbaciones, virus) sale de la semilla, paso a
  paso. A velocidad 100 o a velocidad 0,005 se hacen las mismas tiradas en el mismo orden. No hay
  interacciones que "no lleguen a pasar" por ir rápido: el programa no da pasos más largos.
- Prueba: el mundo de las pulgas, con la misma semilla, durante un día de juego, da **exactamente el mismo
  estado final** sin reloj (lo más rápido que da la máquina), a 50 días por minuto y a 100 días por
  minuto.

### Lo que sí cambia

- **El tiempo que tarda el agente en decidir.** El agente piensa aparte, mientras el mundo sigue. En la
  misma prueba, el mundo de la hidra a 100 días por minuto termina distinto: el agente puso las presas
  unos minutos de juego más tarde y la historia se desvió.
  - Con el simulador eso es poco, porque decide en milésimas.
  - Con un modelo de verdad pesa mucho: si tarda 10 segundos en pensar, a velocidad 1 pasan 10 minutos
    de juego, y a velocidad 100 pasan unas 17 horas de juego antes de que actúe.
  - **Cómo se resuelve:** para predecir, el mundo se detiene mientras el agente piensa. Así funciona ya la
    evaluación sin reloj (`correr(reloj=False)` espera al agente). Con eso, acelerar no cuesta nada.
- **El límite de la máquina:** en la Mac, un mundo sin reloj corre unos 60 días de juego en 27 segundos
  (unas 3.000 veces más rápido que la web). Más allá de eso no se acelera.
- **Lo que se ve y se escucha:** la música y la cámara viven en tiempo real. A velocidad alta se pierde el
  detalle visual, no el biológico.

### Qué hacer para predecir bien

- **Las predicciones salen de muchas semillas, no de un mundo lento.** Un mundo, por lento que vaya, es
  una sola historia. Para saber qué pasa "en general" hay que correr, por ejemplo, 50 semillas sin reloj y
  mirar el promedio y la dispersión. Es lo que se hizo para los números del canal (10 mundos de 60 días).
- **Los eventos raros necesitan muchos días y muchas semillas:** una ola de calor fuerte o un brote de
  virus pueden no aparecer en un mundo y sí en otros. Acelerar es justamente lo que permite verlos.
- **Los mundos lentos (canal y web) son para mirar, no para medir.** Sirven para contar la historia y
  para comprobar que lo predicho se parece a lo que pasa en vivo.
- **Lo que no predice la simulación:** el mundo es un modelo con supuestos (por ejemplo, cuánto azúcar le
  pasan las algas a la hidra: `hidra_foto = 0,5`, un número supuesto). Las predicciones valen para ese
  modelo, no para un ecosistema real, hasta compararlas con uno.
