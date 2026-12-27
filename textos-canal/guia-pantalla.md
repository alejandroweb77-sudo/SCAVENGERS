# Guía de la pantalla: qué es cada número

Para un comentario fijado en el vivo (YouTube acepta hasta 10.000 caracteres), para la web o para una
placa. Sale de lo que dibuja el visor (`scavengers/visor/dibujo.js` y `escena.js`), recorrido sobre un
cuadro real del canal. La descripción del vivo ya está casi en el límite de 5.000 caracteres: esta guía
va aparte.

```
GUÍA DE LA PANTALLA · QUÉ ES CADA COSA

ARRIBA A LA IZQUIERDA
· SCAVENGERS · ecosistema virtual perpetuo · semilla 0: el nombre y la "semilla", el número del que sale todo lo que pasa al azar en este mundo. Misma semilla, misma historia.
· El nombre del mundo (por ejemplo, Pulgas de Agua) y, en cursiva, la especie (Daphnia magna).

ARRIBA A LA DERECHA DEL MUNDO
· EN VIVO: el mundo corre en este momento en el servidor (la transmisión va en diferido; ver la descripción).
· DÍA 57 19:58: el día y la hora del ecosistema, no los tuyos. Acá un día dura 8 horas reales: cada hora del ecosistema son 20 minutos. De noche la hora se pone violeta.
· "incertidumbre del agente sobre la 23 · σ 4,8 celdas": cuánto duda el agente de dónde está la criatura 23. Crece desde la última vez que la miró. Una celda es 1 cm.

EL MUNDO (EL CUADRO GRANDE)
Una bandeja de agua de 32 × 32 cm, vista en perspectiva, con lomas y cuencas en el fondo.
· Pasto: las plantas del fondo, unidas por raíces. Puntos verde agua: las algas sueltas, la comida. Cuantos más puntos, más hay.
· Puntos dorados: pellets (las heces de las criaturas), que se hunden y se pudren en el fondo.
· Óxido al ras del piso: desechos. Azul claro: sal. De azul a rojo: temperatura.
· Las manchas de color con un número: las criaturas. Cómo se mueve el enjambre dice qué hace: compacto avanza, en remolino gira, desarmado escapa, respirando lento duerme, temblando está estresada.
· La nube alrededor de una criatura: dónde cree el agente que está. Se achica cuando la mira.
· Las líneas que bajan desde arriba: las reglas automáticas del agente. Se encienden cuando disparan.
· Las curvas finas del fondo: curvas de nivel, cada 2 mm de altura.

LUPA (ABAJO A LA IZQUIERDA)
· LUPA · (15, 20) · 18 mm: la celda que se mira de cerca (columna 15, fila 20) y cuánta agua tiene encima, en milímetros. "sigue a la criatura 23": se mueve con ella.
· La grilla: esa celda y sus vecinas.
· Cada fila es una medida de esa celda. La flecha dice si sube, baja o se queda:
  comida (algas, de 0 a 1) · desechos (nitrógeno de restos, mg N/L) · sal (g/kg) · temperatura (°C) · oxígeno (mg/L) · nh3 (amoníaco, tóxico) · no2 (nitrito) · no3 (nitrato) · pH · rastro (nitrógeno de los pellets) · sedimento (nitrógeno guardado en el barro del fondo) · planta.
· "esta celda · últimas 24 h": cómo cambiaron esas medidas en el último día del ecosistema.

SIGNOS VITALES (PANEL DERECHO, ARRIBA)
Cada barra tiene su zona segura: verde bien, ámbar riesgo, rojo colapso. La palabra al lado (seguro, riesgo) dice dónde está.
· TEMPERATURA (°C; segura entre 18 y 22) · COMIDA (0 a 1) · SAL (g/kg) · DESECHOS (mg N/L) · LUZ (día o noche; en Microcystis, en su lugar, la microcistina contra la guía de la OMS para bañarse).
· POBLACIÓN · 48 H: cuántas viven, y un gráfico de los últimos dos días: crías, hembras y machos apilados, más los efipios (huevos de resistencia).
· TENSIÓN DE LA COLONIA: qué tan lejos está, en promedio, cada criatura de cómo estaría bien. 0 es perfecto. En la rayita de cada criatura, verde hasta 0,07, ámbar hasta 0,18 y rojo por encima.

EL AGENTE
· "simulado": qué agente cuida este mundo.
· "despertar 12 · 14:20" (o "todavía no se despertó"): la última vez que entró, y debajo qué hizo o "esperó, sin tocar nada".
· "despertares hoy: quedan 5": cuántas visitas le quedan en este día de juego. Un solo agente cuida los cuatro mundos y reparte 12 visitas por día entre todos, con al menos 1 para cada mundo.
· dice: «…»: la frase que el agente le deja a quien mira, en primera persona: qué hizo o por qué no tocó nada, y cómo lo vive. Cambia en cada visita.
· La línea entre comillas, más gris: su nota, la página de este mundo en su cuaderno. El cuaderno entero está en https://scavengers-eco.top/cuaderno
· "reglas activas 3/6": cuántas reglas automáticas tiene, de 6 posibles.

LA CRIATURA (PANEL DE AL LADO)
Lo que siente una criatura por dentro. Es justo lo que el agente no ve.
· CRIATURA 23 · "duerme": su número y qué está haciendo (come, avanza, gira, escapa, duerme…).
· "hembra · gen. 4": sexo y generación (las fundadoras son la 1, sus crías la 2…).
· La fila de puntos: toda la colonia, un punto por criatura, del tamaño de su cuerpo; la rayita de abajo es su tensión (verde, ámbar o roja).
· ENERGÍA, SAL INTERNA, CANSANCIO, ESTRÉS y SALUD, de 0 a 1. La marquita sobre cada barra es su ideal: cuanto más cerca, mejor.

PULSO Y MEDICIÓN
· 117 pulsos/min: el tempo de la música ahora. Sube cuando el mundo se complica.
· 2 cents: cuánto se desafina la música. Con más tensión, más desafinada.
· DETECTOR · ÚLTIMAS 12 H: cada vez que el agente midió algo es un golpe: alto si midió con laboratorio, mediano si solo miró o se despertó, corto si disparó una regla.
· "la última observación fue hace 9 h 33 min": cuánto hace que el agente no mira.

TENSIÓN Y SIGNOS VITALES · 48 H
Los últimos dos días de la criatura elegida: su tensión y sus signos vitales por dentro. Las franjas oscuras son las noches.

BITÁCORA DEL MUNDO
Lo que fue pasando, con día y hora: nacimientos, muertes, cambios de zona (ZONA), reglas que dispararon (REGLA #1), acciones del agente y perturbaciones (olas de calor, plagas, fallas), que también se anuncian en naranja sobre el mundo.

ABAJO
· La leyenda: qué símbolo es cada cosa en el mundo.
· El cartel con la hidra: cuánto dura un día y la dirección de la web, donde elegís el mundo.
```
