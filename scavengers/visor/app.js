// SCAVENGERS · visor: carga los datos, lleva el reloj y atiende teclado, ratón y sonido.
//
// Direcciones:
//   /?vivo                     el mundo perpetuo en vivo (python -m scavengers.perpetuo)
//   /?partida=archivo.jsonl    repetir una partida (python -m scavengers.ver la sirve como /partida.jsonl)
//   &velocidad=10              minutos de juego por segundo en una repetición (por defecto 10)
//   &transmision               para transmitir: sin ayudas ni cursor, el sonido arranca solo
//   &sonido=0                  sin sonido
//   &solosonido                solo la música, sin dibujar nada
//   &retraso=120               en vivo, con esa demora en segundos
//   &cuadros                   video adelantado para la transmisión (ver emisor_adelantado.py)
//   &grande=0                  la disposición vieja (mundo más chico, paneles grandes)
//   &giro=77                   segundos sin tocar la vista antes de que la cámara gire sola
//   &particulas=5000           cuántos puntos dibuja el mundo (por defecto 5000 con WebGL, 1500 sin)
//   &gl=0                      dibujar los puntos sin WebGL
//   &rotar=20                  en vivo con varios mundos: pasar al siguiente cada 20 minutos (para la transmisión)
//   &lupa=0                    sin la lupa
//   &criatura=2                con una colonia, el número de la criatura que sigue la lupa (por defecto la primera)
//   &mundo=cianobacterias      con varios mundos (o varias partidas), cuál mostrar; el menú de arriba los cambia
//   &rotar=15                  con varios mundos, pasa al siguiente cada 15 minutos (para la transmisión)
//   &canal                     el ecosistema lo elige el mundo en vivo (perpetuo --canal-horas 24): uno por vez
//   &menu                      para usarlo a mano: el menú de mundos y el cursor siempre a la vista (también con &transmision)
(function () {
  "use strict";
  const SCV = window.SCV;
  const q = new URLSearchParams(location.search);
  const TRANSMISION = q.has("transmision") || q.has("stream");
  const lienzo = document.getElementById("lienzo");
  const ctx = lienzo.getContext("2d");
  const entrada = document.getElementById("archivo");

  let partida = null;
  let vivo = false;
  let tick = 0, tickPrevio = null;
  // El cajón del agente (agente.js) lee de acá el mundo y el momento en pantalla.
  SCV.estadoVisor = () => ({ partida, tick });
  let velocidad = parseFloat(q.get("velocidad")) || 10;
  let pausa = false;
  let mensaje = "cargando…";
  let mensajeHasta = 0;
  const sonido = new SCV.Sonido();
  // La música arranca en ambient y sube hacia el estilo rítmico de cada mundo con las interacciones
  // (con un salto cuando el agente se despierta). &estilo= lo fija: ambient, ritmo (los cuatro), o
  // el nombre de uno: house (pulgas), broken (hidra), minimal (cianobacterias), breakbeat (Microcystis).
  for (const pedido of (q.get("estilo") || "").toLowerCase().split(",").map((x) => x.replace(/\s/g, "")).filter(Boolean))
    for (const [mundo, estilos] of Object.entries(SCV.ESTILOS_MUSICA)) {
      const nombre = Object.keys(estilos)[0];
      if (pedido === "ambient") sonido.estilos[mundo] = "ambient";
      else if (pedido === "ritmo" || nombre.replace(/\s/g, "").startsWith(pedido)) sonido.estilos[mundo] = nombre;
    }
  // &fondo: el mundo como fondo de la portada de la web (va en un iframe): solo la bandeja,
  // sin paneles, sin lupa, sin textos y sin sonido.
  const FONDO = q.has("fondo");
  let conSonido = q.get("sonido") !== "0" && !FONDO;
  let sonidoListo = false;
  const camara = new SCV.Camara(parseFloat(q.get("giro")) || 77);
  let gl = null;
  if (q.get("gl") !== "0") {
    try { gl = new SCV.PuntosGL(SCV.MUNDO_3D.ancho, SCV.MUNDO_3D.alto); }
    catch (e) { console.warn("Sin WebGL, los puntos van en 2D:", e.message); }
  }
  const particulas = new SCV.Particulas(parseInt(q.get("particulas"), 10) || (gl ? 5000 : 1500));
  let lupa = null;   // celda fija de la lupa; null = sigue a la criatura elegida
  // Con una colonia: el número (id) de la criatura que sigue la lupa. Con reproducción los números
  // siguen creciendo; las teclas 1–6 y Tab eligen por lugar entre las que hay ahora.
  let elegida = parseInt(q.get("criatura"), 10) || null;
  const varias = () => partida && (partida.criaturas > 1 || (partida.inicio && partida.inicio.reproduccion));
  function elegirId(id) {
    if (!varias()) return;
    elegida = id;
    lupa = null;
    avisar(`siguiendo a la criatura ${id}`);
  }
  function elegir(lugar) {
    if (!varias()) return;
    const ids = partida.idsEn(tick);
    if (!ids.length) return;
    elegirId(ids[((lugar % ids.length) + ids.length) % ids.length]);
  }
  function lugarElegida() {
    const ids = partida ? partida.idsEn(tick) : [];
    return Math.max(0, ids.indexOf(elegida));
  }
  let ultimaActualizacionSonido = 0;

  // ---------------------------------------------------------------- tamaño
  // En la transmisión (dibujo aligerado) el lienzo se pinta al tamaño de la pantalla, no a 1920×1080:
  // en un servidor de 720p eran 2,25 veces más píxeles de los que salen al aire.
  // &solosonido: solo la música, sin dibujar (la transmisión la corre en un Chromium aparte, con
  // prioridad, para que el dibujo pesado no le deje huecos).
  const SOLO_SONIDO = q.has("solosonido");
  // &retraso=120: en vivo, mostrar el mundo con esa demora en segundos (la transmisión lo usa para
  // que la música, calculada por adelantado en musica.html, llegue a tiempo).
  const RETRASO = Math.max(0, parseFloat(q.get("retraso")) || 0);
  // &cuadros: video adelantado para la transmisión. No dibuja al ritmo de la pantalla: pinta cuadro
  // por cuadro con un reloj propio, tan rápido como puede, cada cuadro con su instante del mundo, y
  // se los manda a transmision/emisor_adelantado.py, que los pasa a ffmpeg a ritmo real junto con
  // la música. Así un cuadro que tarda no congela la imagen: solo baja cuántos cuadros por segundo hay.
  // &grabar=SEGUNDOS: graba un tramo fijo del mundo, cuadro por cuadro a 24 por segundo, para el
  // modo en bucle de la transmisión (transmision/grabador.py). Implica &cuadros.
  const GRABAR = parseFloat(q.get("grabar")) || 0;
  const CUADROS = q.has("cuadros") || GRABAR > 0;
  let adelantoRotacion = 0;   // con &cuadros: segundos que va adelantado lo que se pinta
  const LIGERO = TRANSMISION && q.get("ligero") !== "0";
  // &piso=0: sin la capa del piso (para comparar). Al grabar no: la capa se repinta 4 veces por segundo
  // y en un tramo de 24 cuadros por segundo eso se ve como un tironeo.
  const CAPA_PISO = LIGERO && q.get("piso") !== "0" && !(parseFloat(q.get("grabar")) > 0);
  // En la web, el panel del agente es texto de verdad, más grande y con desplazamiento (#panel-agente).
  const PANEL_HTML = !TRANSMISION && !FONDO && !CUADROS && q.get("panel") !== "0";
  const panelAg = document.getElementById("panel-agente");
  let firmaPanel = "", lugarPanel = "";
  if (panelAg && PANEL_HTML) {
    for (const ev of ["wheel", "pointerdown", "mousedown", "click", "dblclick", "touchstart", "touchmove"])
      panelAg.addEventListener(ev, (e) => e.stopPropagation(), { passive: true });
  }
  function ponerPanelAgente(partida, tick) {
    if (!panelAg || !PANEL_HTML) return;
    const z = SCV.zonaAgente;
    if (!partida || !z) { panelAg.hidden = true; return; }
    const r = lienzo.getBoundingClientRect(), f = r.width / lienzo.width;
    const lugar = [r.left + z.x * f, r.top + z.y * f, z.w * f, z.h * f].map(Math.round).join(",");
    if (lugar !== lugarPanel) {
      const [x, y, w, h] = lugar.split(",");
      Object.assign(panelAg.style, { left: x + "px", top: y + "px", width: w + "px", height: h + "px" });
      lugarPanel = lugar;
    }
    const a = SCV.htmlAgente(partida, tick);
    if (a.firma !== firmaPanel) { const s = panelAg.scrollTop; panelAg.innerHTML = a.html; panelAg.scrollTop = s; firmaPanel = a.firma; }
    panelAg.hidden = false;
  }
  function ajustar() {
    const k = Math.min(window.innerWidth / SCV.W, window.innerHeight / SCV.H);
    lienzo.style.width = SCV.W * k + "px";
    lienzo.style.height = SCV.H * k + "px";
    // Con &cuadros el lienzo es fijo: 1920×1080, o 1280×720 con &lienzo=720 (pinta el doble de
    // rápido sin placa de video; ffmpeg lo agranda).
    if (CUADROS) {
      const f = q.get("lienzo") === "720" ? 2 / 3 : 1;
      lienzo.width = Math.round(SCV.W * f); lienzo.height = Math.round(SCV.H * f);
      ctx.setTransform(f, 0, 0, f, 0, 0);
    } else if (LIGERO && k > 0 && k < 1) {
      lienzo.width = Math.round(SCV.W * k); lienzo.height = Math.round(SCV.H * k);
      ctx.setTransform(lienzo.width / SCV.W, 0, 0, lienzo.height / SCV.H, 0, 0);
    }
  }
  window.addEventListener("resize", ajustar);
  ajustar();
  if (TRANSMISION) document.body.classList.add("transmision");
  if (FONDO) document.body.classList.add("sin-cursor");
  // &menu: para usarlo a mano (también al transmitir a una tele): el cursor y el menú siempre a la vista.
  const MANUAL = q.has("menu");
  if (MANUAL) document.body.classList.add("manual");

  // ---------------------------------------------------------------- carga
  async function traer(url) {
    const r = await fetch(url, { cache: "no-store" });
    if (!r.ok) throw new Error(`${url}: ${r.status}`);
    return r.text();
  }

  function usarPartida(texto) {
    partida = new SCV.Partida();
    partida.agregarTexto(texto);
    if (!partida.inicio) { mensaje = "el archivo no tiene una partida del visor"; partida = null; return; }
    tick = partida.primerTick || 0;
    tickPrevio = null;
    mensaje = "";
    sonido.especie = partida.inicio.mundo || "pulgas";
  }

  // Con varios mundos (o varias partidas), cuál se muestra: va como ?mundo= en cada pedido.
  let mundoActual = q.get("mundo") || "";
  const conMundo = (ruta) => (mundoActual ? `${ruta}${ruta.includes("?") ? "&" : "?"}mundo=${encodeURIComponent(mundoActual)}` : ruta);
  let fuenteVivo = null;

  async function empezarVivo() {
    vivo = true;
    mensaje = "conectando con el mundo…";
    const enEspera = [];
    let cargado = false;
    if (fuenteVivo) fuenteVivo.close();
    const fuente = (fuenteVivo = new EventSource(conMundo("/vivo")));
    const esta = mundoActual;
    fuente.onmessage = (e) => {
      if (esta !== mundoActual) return;   // llegó tarde, de otro mundo
      let l;
      try { l = JSON.parse(e.data); } catch (_) { return; }
      if (!cargado) enEspera.push(e.data);
      else partida.agregar(l);
    };
    fuente.onerror = () => { mensaje = "sin conexión con el mundo: reintentando…"; };
    fuente.onopen = () => { if (cargado) mensaje = ""; };
    const historia = await traer(conMundo("/historia"));
    if (esta !== mundoActual) return;      // cambiaron de mundo mientras cargaba
    partida = new SCV.Partida();
    partida.agregarTexto(historia);
    const vistas = new Set(historia.split("\n").slice(-800));
    for (const t of enEspera) if (!vistas.has(t)) partida.agregar(JSON.parse(t));
    cargado = true;
    tick = Math.max(partida.primerTick || 0, partida.ultimoTick - 3 - RETRASO * ((partida.inicio && partida.inicio.velocidad) || 1));
    if (partida.inicio) sonido.especie = partida.inicio.mundo || "pulgas";
    mensaje = partida.inicio ? "" : "esperando al mundo…";
  }

  // El menú para cambiar de mundo (o de partida) sin salir de la pestaña.
  const menu = document.getElementById("mundo");
  async function prepararMenu() {
    let info;
    try { const r = await fetch("/mundos", { cache: "no-store" }); if (!r.ok) return; info = await r.json(); }
    catch (_) { return; }
    const lista = info.mundos || [];
    listaMundos = lista.map((m) => m.clave);
    if (lista.length < 2) return;
    if (!lista.some((m) => m.clave === mundoActual)) mundoActual = lista[0].clave;
    if (TRANSMISION && !q.has("menu")) return;     // &menu: el menú también al transmitir
    menu.innerHTML = "";
    for (const m of lista) {
      const o = document.createElement("option");
      o.value = m.clave; o.textContent = m.nombre;
      menu.appendChild(o);
    }
    if (!lista.some((m) => m.clave === mundoActual)) mundoActual = lista[0].clave;
    menu.value = mundoActual;
    menu.hidden = false;
    const barra = document.getElementById("barra");
    if (barra && !TRANSMISION && !FONDO) {
      barra.hidden = false;
      // Las letras de la portada, solo en la web (la transmisión no las pide).
      const l = document.createElement("link"); l.rel = "stylesheet";
      l.href = "https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500&family=JetBrains+Mono:wght@400&display=swap";
      document.head.appendChild(l);
    }
  }
  let listaMundos = [];
  async function cambiarMundo(clave) {
    mundoActual = clave;
    const u = new URL(location.href);
    u.searchParams.set("mundo", mundoActual);
    history.replaceState(null, "", u);
    partida = null; elegida = null; lupa = null; tickPrevio = null;
    modosPrevios = new Map(); juntas = new Set();
    mensaje = "cargando…";
    menu.blur();
    if (vivo) return empezarVivo();
    try { usarPartida(await traer(conMundo("partida.jsonl"))); } catch (e) { mensaje = "no pude cargar esa partida"; }
  }
  menu.addEventListener("change", () => cambiarMundo(menu.value));
  // En la transmisión, con varios mundos: pasar al siguiente cada N minutos (&rotar=20).
  // El mundo sale del reloj (no de cuándo se abrió la página): así el visor y la música
  // (en otro proceso) cambian de mundo al mismo tiempo.
  const rotarMinutos = parseFloat(q.get("rotar"));
  if (rotarMinutos > 0) {
    (async () => {
      let lista = [];
      try {
        const r = await fetch("/mundos", { cache: "no-store" });
        if (r.ok) lista = ((await r.json()).mundos || []).map((m) => m.clave);
      } catch (_) { return; }
      if (lista.length < 2) return;
      const toca = () => lista[Math.floor((Date.now() + adelantoRotacion * 1000) / (rotarMinutos * 60000)) % lista.length];
      const revisar = () => {
        const m = toca();
        if (m === mundoActual) return;
        cambiarMundo(m);
        if (!menu.hidden) menu.value = m;
      };
      revisar();
      setInterval(revisar, 2000);
    })();
  }

  // Que las teclas del visor no muevan el menú.
  menu.addEventListener("keydown", (e) => { if (e.key !== "Enter" && e.key !== "Escape") e.stopPropagation(); });

  // &canal: el ecosistema lo elige el mundo en vivo (python -m scavengers.perpetuo --canal-horas 24):
  // uno por vez, y el visor cambia solo cuando le toca al siguiente.
  const CANAL = q.has("canal");
  async function mundoDelCanal() {
    try { const r = await fetch("/en-pantalla", { cache: "no-store" }); return r.ok ? (await r.json()).mundo : null; }
    catch (_) { return null; }
  }
  if (CANAL) setInterval(async () => {
    const m = await mundoDelCanal();
    if (m && m !== mundoActual) { cambiarMundo(m); if (!menu.hidden) menu.value = m; }
  }, 20000);

  async function cargar() {
    if (CANAL) { const m = await mundoDelCanal(); if (m) mundoActual = m; }
    await prepararMenu();
    if (q.has("vivo")) return empezarVivo();
    const url = q.get("partida") || conMundo("partida.jsonl");
    try { usarPartida(await traer(url)); return; } catch (_) { /* sigue */ }
    try {
      const r = await fetch("/estado");
      if (r.ok && (await r.json()).vivo) return empezarVivo();
    } catch (_) { /* sigue */ }
    mensaje = "arrastrá acá un archivo .visor.jsonl, o hacé clic para elegirlo";
  }

  document.addEventListener("dragover", (e) => e.preventDefault());
  document.addEventListener("drop", (e) => {
    e.preventDefault();
    const f = e.dataTransfer.files[0];
    if (f) f.text().then(usarPartida);
  });
  entrada.addEventListener("change", () => { const f = entrada.files[0]; if (f) f.text().then(usarPartida); });

  // ---------------------------------------------------------------- sonido
  function activarSonido() {
    if (!conSonido || sonidoListo) return;
    sonidoListo = sonido.iniciar();
  }
  if (conSonido && TRANSMISION) activarSonido();   // Chromium con --autoplay-policy=no-user-gesture-required

  // Cada cosa que pasa entre ``desde`` y ``hasta`` suena con su tono (ver sonido.evento).
  let modosPrevios = new Map(), juntas = new Set();
  function sonarEventos(desde, hasta) {
    if (!sonidoListo || !partida || hasta <= desde || hasta - desde > 180) return;
    for (const _ of partida.entre(partida.despertares, desde, hasta)) sonido.evento("despertar");
    for (const _ of partida.entre(partida.pensando, desde, hasta)) sonido.evento("pensando");
    for (const l of partida.entre(partida.lecturas, desde, hasta)) sonido.evento(l.tipo === "medir" ? "medir" : "leer");
    for (const a of partida.entre(partida.acciones, desde, hasta)) sonido.evento("accion", a);
    for (const e of partida.entre(partida.eventos, desde, hasta)) {
      if (e.tipo === "accion") continue;   // ya sonó como acción
      sonido.evento(e.tipo, Object.assign({ detalle: e.detalle }, e.datos || {}));
    }
    for (const r of partida.reflexiones || []) if (r.tick > desde && r.tick <= hasta) sonido.evento("reflexion");
    // Cada criatura: sus cambios de conducta, y los encuentros (dos que se acercan a menos de 1,5 celdas).
    const ids = partida.idsEn(hasta), pos = new Map();
    for (const id of ids) {
      const p = partida.pos(hasta, id);
      if (!p) continue;
      pos.set(id, p);
      const antes = modosPrevios.get(id);
      // Con muchas, no todas suenan: así 24 filamentos no tapan la música.
      if (antes && antes !== p.modo && Math.random() < Math.min(1, 3 / Math.sqrt(ids.length + 1)))
        sonido.evento("modo", { id, modo: p.modo });
      modosPrevios.set(id, p.modo);
    }
    const ahora = new Set(), lista = [...pos.entries()];
    for (let i = 0; i < lista.length; i++)
      for (let j = i + 1; j < lista.length; j++) {
        const [a, pa] = lista[i], [b, pb] = lista[j];
        if ((pa.x - pb.x) ** 2 + (pa.y - pb.y) ** 2 < 2.25) {
          const clave = a + "-" + b;
          ahora.add(clave);
          if (!juntas.has(clave)) sonido.evento("encuentro", { a, b });
        }
      }
    juntas = ahora;
    // Qué parte de la colonia está amontonada: el zumbido de las pulgas de agua.
    const enGrupo = new Set();
    for (const c of ahora) for (const id of c.split("-")) enGrupo.add(id);
    sonido.amontonadas = pos.size ? enGrupo.size / pos.size : 0;
  }
  // El sonido arranca con el primer gesto en cualquier parte de la página (los navegadores
  // no dejan que suene antes). En el iPhone hace falta que el gesto sea un toque que termina.
  for (const tipo of ["pointerup", "touchend", "keydown", "click"])
    document.addEventListener(tipo, () => activarSonido(), { passive: true });

  // ---------------------------------------------------------------- teclado y ratón
  function avisar(t) { mensaje = t; mensajeHasta = performance.now() + 1800; }
  window.addEventListener("keydown", (e) => {
    activarSonido();
    if (e.key === " ") { if (!vivo) { pausa = !pausa; avisar(pausa ? "en pausa" : "▶"); } e.preventDefault(); }
    else if (e.key === "ArrowRight" && !vivo) { velocidad = Math.min(1440, velocidad * 2); avisar(`×${velocidad} min/s`); }
    else if (e.key === "ArrowLeft" && !vivo) { velocidad = Math.max(0.25, velocidad / 2); avisar(`×${velocidad} min/s`); }
    else if (e.key === "Home" && partida && !vivo) { tick = partida.primerTick || 0; tickPrevio = null; }
    else if (e.key === "m") { if (!sonidoListo) { conSonido = true; activarSonido(); } else avisar(sonido.alternarSilencio() ? "sin sonido" : "con sonido"); }
    else if (/^[1-6]$/.test(e.key)) elegir(parseInt(e.key, 10) - 1);
    else if (e.key === "Tab" && varias()) { elegir(lugarElegida() + (e.shiftKey ? -1 : 1)); e.preventDefault(); }
    else if (e.key === "b" && !e.metaKey && !e.ctrlKey) { const n = sonido.siguienteEstilo(); avisar(n ? "música: " + n : "este mundo tiene un solo estilo"); }
    else if (e.key === "f") { if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen(); }
  });
  // Cámara: arrastrar gira alrededor del eje central, la rueda acerca, doble clic vuelve.
  const enLienzo = (e) => {
    const caja = lienzo.getBoundingClientRect();
    return [((e.clientX - caja.left) / caja.width) * SCV.W, ((e.clientY - caja.top) / caja.height) * SCV.H];
  };
  const enMundo = ([x, y]) => { const m = SCV.MUNDO_3D; return x >= m.x && x <= m.x + m.ancho && y >= m.y && y <= m.y + m.alto; };
  let arrastre = null, movido = 0;
  // Punteros activos: un dedo (o el mouse) gira; dos dedos pellizcan para acercar.
  const punteros = new Map();
  let pellizco = null, ultimoToque = 0, ultimoToquePos = null, correr = false, medio = null;
  const centroDedos = () => { const [a, b] = [...punteros.values()]; return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2]; };
  // La celda del piso bajo un punto de la pantalla, con la cámara de ahora.
  const celdaEn = (p) => (partida ? SCV.proyector(camara.actual, partida.lado).invertir(p[0], p[1]) : null);
  function moverVista(desde, hasta, ahora) {
    const a = celdaEn(desde), b = celdaEn(hasta);
    if (a && b) camara.mover(a.x - b.x, a.y - b.y, ahora, partida.lado);
  }
  lienzo.addEventListener("contextmenu", (e) => e.preventDefault());   // el botón derecho corre la vista
  const distancia = () => { const [a, b] = [...punteros.values()]; return Math.hypot(a[0] - b[0], a[1] - b[1]); };
  lienzo.addEventListener("pointerdown", (e) => {
    const p = enLienzo(e);
    punteros.set(e.pointerId, p);
    try { lienzo.setPointerCapture(e.pointerId); } catch (_) { /* nada */ }
    // Con mayúscula o el botón derecho, arrastrar corre la vista en vez de girarla.
    correr = e.shiftKey || e.button === 2;
    if (punteros.size === 1) { movido = 0; arrastre = enMundo(p) ? p : null; }
    else { arrastre = null; pellizco = distancia(); medio = centroDedos(); movido += 99; }
  });
  lienzo.addEventListener("pointermove", (e) => {
    if (!punteros.has(e.pointerId)) return;
    const p = enLienzo(e);
    punteros.set(e.pointerId, p);
    if (punteros.size >= 2) {
      // Dos dedos: pellizcar acerca hacia el medio de los dedos; moverlos juntos corre la vista.
      const d = distancia(), c = centroDedos(), ahora = performance.now() / 1000;
      if (medio) moverVista(medio, c, ahora);
      if (pellizco && d > 0) camara.acercar(d / pellizco, ahora, celdaEn(c), partida && partida.lado);
      pellizco = d; medio = c;
      return;
    }
    if (!arrastre) return;
    if (correr) moverVista(arrastre, p, performance.now() / 1000);
    else camara.girar(p[0] - arrastre[0], p[1] - arrastre[1], performance.now() / 1000);
    movido += Math.abs(p[0] - arrastre[0]) + Math.abs(p[1] - arrastre[1]);
    arrastre = p;
  });
  const soltar = (e) => {
    punteros.delete(e.pointerId);
    if (punteros.size < 2) { pellizco = null; medio = null; }
    arrastre = punteros.size === 1 ? [...punteros.values()][0] : null;
    if (e.type !== "pointerup") return;
    activarSonido();   // en el iPhone el audio se destraba al levantar el dedo
    if (e.pointerType === "touch" && movido < 8 && punteros.size === 0) {
      // Doble toque: vuelve a la vista inicial (Safari no manda dblclick con el dedo).
      const ahora = performance.now(), p = enLienzo(e);
      if (ahora - ultimoToque < 320 && ultimoToquePos && Math.hypot(p[0] - ultimoToquePos[0], p[1] - ultimoToquePos[1]) < 60
          && enMundo(p)) {
        camara.reiniciar(ahora / 1000); ultimoToque = 0; return;
      }
      ultimoToque = ahora; ultimoToquePos = p;
    }
  };
  lienzo.addEventListener("pointerup", soltar);
  lienzo.addEventListener("pointercancel", soltar);
  lienzo.addEventListener("wheel", (e) => {
    if (!enMundo(enLienzo(e))) return;
    e.preventDefault();
    // La rueda o el pellizco del trackpad acercan hacia donde está el mouse.
    camara.acercar(Math.exp(-e.deltaY * (e.ctrlKey ? 0.01 : 0.0015)), performance.now() / 1000,
      celdaEn(enLienzo(e)), partida && partida.lado);
  }, { passive: false });
  // Safari del iPhone: que el gesto de pellizcar no agrande la página.
  for (const tipo of ["gesturestart", "gesturechange", "gestureend"]) document.addEventListener(tipo, (e) => e.preventDefault());
  lienzo.addEventListener("dblclick", (e) => { if (enMundo(enLienzo(e))) camara.reiniciar(performance.now() / 1000); });

  window.addEventListener("keydown", (e) => { if (e.key === "Escape") lupa = null; });
  // o: volver a ver (o cerrar) lo que opina el agente.
  let verReflexion = false;
  window.addEventListener("keydown", (e) => {
    if ((e.key === "o" || e.key === "O") && !e.metaKey && !e.ctrlKey) {
      verReflexion = !verReflexion && !!(partida && partida.reflexiones && partida.reflexiones.length);
      if (!partida || !partida.reflexiones || !partida.reflexiones.length) avisar("el agente opina cada 30 días de juego");
    }
  });

  lienzo.addEventListener("click", (e) => {
    activarSonido();
    if (movido > 4) return;   // fue un arrastre de la cámara
    if (!partida) { entrada.click(); return; }
    const p = enLienzo(e);
    if (enMundo(p)) {
      // Clic sobre una criatura de la colonia: la lupa pasa a seguirla.
      const pr = SCV.proyectorConSuelo(camara.actual, partida);
      if (varias()) {
        let mejor = null, dmin = 34 * 34;
        for (const id of partida.idsEn(tick)) {
          const yo = partida.pos(tick, id);
          if (!yo) continue;
          const s = pr(yo.x, yo.y, 0.7), d = (s.x - p[0]) ** 2 + (s.y - p[1]) ** 2;
          if (d < dmin) { dmin = d; mejor = id; }
        }
        if (mejor !== null) { elegirId(mejor); return; }
      }
      // Clic en una celda: la lupa la fija; clic en la misma o afuera de la placa: la suelta.
      const c = pr.invertir(p[0], p[1]);
      const x = Math.floor(c.x), y = Math.floor(c.y), n = partida.lado;
      lupa = x >= 0 && y >= 0 && x < n && y < n && !(lupa && lupa.x === x && lupa.y === y) ? { x, y } : null;
      return;
    }
    if (vivo) return;
    const caja = lienzo.getBoundingClientRect();
    const x = ((e.clientX - caja.left) / caja.width) * SCV.W, y = ((e.clientY - caja.top) / caja.height) * SCV.H;
    const z = SCV.ZONA_TENSION;
    if (x >= z.x && x <= z.x + z.ancho && y >= z.y && y <= z.y + z.alto) {
      tick = Math.max(partida.primerTick, tick - z.ventana + ((x - z.x) / z.ancho) * z.ventana);
      tickPrevio = null;
    }
  });
  let quieto;
  window.addEventListener("mousemove", () => {
    document.body.classList.remove("sin-cursor");
    document.body.classList.add("con-raton");          // al transmitir: el cursor y el menú vuelven un rato
    clearTimeout(quieto);
    if (!MANUAL)
      quieto = setTimeout(() => { document.body.classList.add("sin-cursor"); document.body.classList.remove("con-raton"); }, 2500);
  });

  // ---------------------------------------------------------------- reloj
  let antes = performance.now();
  // El próximo cuadro se pide primero: si uno falla, el visor sigue andando en vez de congelarse.
  function cuadro(ahoraMs) {
    const dt = CUADROS ? pasoCuadro : Math.min(0.25, (ahoraMs - antes) / 1000);
    antes = ahoraMs;
    if (partida && partida.inicio) {
      if (CUADROS) {
        tick = tickCuadro;
        if (partida.ultimoTick - (partida.primerTick || 0) > 3.5 * partida.ticksPorDia)
          partida.recortar(partida.ultimoTick - 3 * partida.ticksPorDia);
      } else if (vivo) {
        const vel = partida.inicio.velocidad || 1;
        const objetivo = Math.max(partida.primerTick || 0, partida.ultimoTick - 2 - RETRASO * vel);
        tick += dt * vel * (objetivo - tick > 6 ? 1.5 : 1);
        if (objetivo - tick > 30) tick = objetivo - 4;          // se atrasó (pestaña dormida): salta
        if (tick > objetivo) tick = objetivo;
        if (partida.ultimoTick - (partida.primerTick || 0) > 3.5 * partida.ticksPorDia)
          partida.recortar(partida.ultimoTick - 3 * partida.ticksPorDia);
      } else if (!pausa) {
        tick = Math.min(partida.ultimoTick, tick + dt * velocidad);
        if (tick >= partida.ultimoTick && partida.fin && !mensaje)
          mensaje = `fin · puntaje ${partida.fin.puntaje.toFixed(3).replace(".", ",")} · ` + (partida.fin.poblacion_media !== undefined
            ? `${partida.fin.vivas} vivas · población media ${String(partida.fin.poblacion_media).replace(".", ",")}`
            : partida.fin.criaturas > 1
            ? `${partida.fin.vivas} de ${partida.fin.criaturas} vivas` : partida.fin.sobrevivio ? "sobrevivió" : "murió");
      }
      if (tickPrevio !== null) sonarEventos(tickPrevio, tick);
      if (!SOLO_SONIDO) {
        particulas.preparar(partida, tick);
        // particulas.paso avanza a lo sumo 0,1 s por llamada: con &cuadros cada cuadro avanza más
        // (lo que tarda en pintarse), así que se parte en pasos o las partículas irían en cámara lenta.
        for (let r = dt, t = ahoraMs / 1000 - dt; r > 1e-6; r -= 0.1) { const d = Math.min(0.1, r); t += d; particulas.paso(d, t); }
      }
      tickPrevio = tick;
      if (sonidoListo && ahoraMs - ultimaActualizacionSonido > 250) {
        sonido.actualizar(partida.estEn(tick));
        ultimaActualizacionSonido = ahoraMs;
      }
    }
    if (!sonidoListo && sonido.ctx && sonido.ctx.state === "running") sonidoListo = true;   // iPhone: se destrabó
    if (mensajeHasta && ahoraMs > mensajeHasta) { mensaje = ""; mensajeHasta = 0; }
    if (SOLO_SONIDO) return void requestAnimationFrame(cuadro);
    if (CUADROS) return void pintar(ahoraMs);
    pintar(ahoraMs);
    requestAnimationFrame(cuadro);
  }

  function pintar(ahoraMs) {
    let ayuda = "";
    if ((!TRANSMISION || MANUAL) && partida) {
      const tactil = window.matchMedia && window.matchMedia("(pointer: coarse)").matches;
      const son = !conSonido ? "" : sonidoListo ? (tactil ? "" : "m: silencio · ") : tactil ? "tocá para el sonido · " : "clic o una tecla: sonido · ";
      const hayVarias = varias();
      const cam = tactil ? "un dedo: girar · dos dedos: acercar y mover · doble toque: vista inicial · toque en una celda: lupa"
          + (hayVarias ? " · toque en una criatura: seguirla" : "")
        : "arrastrar: girar · mayúscula o botón derecho + arrastrar: mover · rueda: acercar · doble clic: vista inicial · clic: lupa"
          + (hayVarias ? " · 1–6, Tab o clic: seguir a una criatura" : "");
      ayuda = vivo ? `${cam} · ${son}f: pantalla completa`
        : `${pausa ? "❚❚" : "▶"} ×${velocidad} min/s · espacio: pausa · ← →: velocidad · ${cam} · ${son}clic en la tensión: saltar`;
    }
    SCV.dibujar(ctx, partida, tick, {
      ahora: ahoraMs / 1000, vivo, sonido: sonidoListo && !sonido.silencio, ayuda, mensaje,
      ligero: LIGERO,   // servidor sin placa de video: dibujo aligerado
      capaPiso: CAPA_PISO,
      grande: q.get("grande") !== "0",   // mundo grande, paneles chicos
      grabado: GRABAR > 0,               // tramo grabado para el bucle: no dice "en vivo"
      cartel: q.get("cartel") || "",     // transmisión: cartel fijo (líneas separadas por |)
      camara: camara.actualizar(ahoraMs / 1000),
      fondo: FONDO,
      agenteHtml: PANEL_HTML,
      particulas, gl, lupa, lupaVisible: q.get("lupa") !== "0" && !FONDO, verReflexion,
      fasePulso: sonidoListo && !sonido.silencio ? sonido.fase() : null,
      elegida: partida ? (partida.idsEn(tick).includes(elegida) ? elegida : partida.idsEn(tick)[0]) : null,
    });
    ponerPanelAgente(partida, tick);
  }

  // ---------------------------------------------------------------- video adelantado (&cuadros)
  let pasoCuadro = 1 / 12, tickCuadro = 0;
  async function cuadrosAdelantados() {
    const SALIDA = `http://127.0.0.1:${q.get("puerto") || "8770"}`;
    const dormir = (ms) => new Promise((ok) => setTimeout(ok, ms));
    let reloj = 0, siguiente = null, demora = 0.25;
    let t0 = performance.now();
    for (;;) {
      // El emisor dice qué instante del mundo está sonando (o va a sonar primero): los cuadros
      // se pintan desde ahí hasta RETRASO segundos más adelante, si el mundo ya llegó.
      let e;
      try { e = await (await fetch(SALIDA + "/cola", { cache: "no-store" })).json(); }
      catch (_) { await dormir(1000); continue; }
      adelantoRotacion = e.cola_video || 0;
      if (!partida || !partida.inicio || e.tick === null || e.tick === undefined) { await dormir(200); continue; }
      const vel = partida.inicio.velocidad || 1;
      if (siguiente === null || siguiente < e.tick || siguiente > e.tick + RETRASO * vel + Math.max(10 * vel, 3)) { siguiente = e.tick; tickPrevio = null; }
      if (siguiente >= e.tick + RETRASO * vel || siguiente > partida.ultimoTick - 2) { await dormir(100); t0 = performance.now(); continue; }
      // Cada cuadro avanza el mundo un poco más de lo que tarda en pintarse: así la cola se llena
      // y, llena, se espera. Con el servidor cargado salen menos cuadros, pero parejos.
      // Con poca cola, cada cuadro avanza bastante más de lo que tarda (para juntar margen);
      // con la cola llena, apenas más (para no perder cuadros).
      const margen = (e.cola_video || 0) < RETRASO / 2 ? 1.35 : 1.05;
      pasoCuadro = Math.min(1, Math.max(1 / 24, demora * margen));
      tickCuadro = siguiente; reloj += pasoCuadro;
      cuadro(reloj * 1000);
      const blob = await new Promise((ok) => lienzo.toBlob(ok, "image/jpeg", 0.85));
      try { await fetch(SALIDA + "/cuadro", { method: "POST", body: blob, headers: { "X-Tick": String(tickCuadro) } }); }
      catch (_) { await dormir(500); }
      const ahora = performance.now();
      demora = 0.8 * demora + 0.2 * ((ahora - t0) / 1000);
      t0 = ahora;
      siguiente += pasoCuadro * vel;
      await dormir(0);
    }
  }

  cargar().catch((e) => { mensaje = "no pude cargar: " + e.message; });
  // ---------------------------------------------------------------- grabación de un tramo (&grabar)
  async function grabarTramo() {
    const SALIDA = `http://127.0.0.1:${q.get("puerto") || "8772"}`;
    const dormir = (ms) => new Promise((ok) => setTimeout(ok, ms));
    const FPS = 24, n = Math.round(GRABAR * FPS);
    // El tramo: los últimos GRABAR segundos de video que el mundo ya tiene escritos.
    let desde, hasta, vel;
    for (;;) {
      if (partida && partida.inicio) {
        vel = partida.inicio.velocidad || 1;
        const fin = partida.ultimoTick - 2;
        desde = Math.max(partida.primerTick || 0, fin - GRABAR * vel);
        hasta = desde + GRABAR * vel;
        if (hasta <= fin) break;
      }
      await dormir(2000);   // mundo nuevo: todavía no tiene un tramo tan largo
    }
    await fetch(SALIDA + "/rango", { method: "POST", body: JSON.stringify({ mundo: mundoActual, desde, hasta, vel }) });
    pasoCuadro = 1 / FPS; tickPrevio = null;
    for (let i = 0; i < n; i++) {
      tickCuadro = desde + (i / FPS) * vel;
      cuadro((i / FPS) * 1000);
      const blob = await new Promise((ok) => lienzo.toBlob(ok, "image/jpeg", 0.9));
      for (;;) {
        try { await fetch(SALIDA + "/cuadro", { method: "POST", body: blob, headers: { "X-Indice": String(i) } }); break; }
        catch (_) { await dormir(1000); }
      }
    }
    await fetch(SALIDA + "/fin?parte=video", { method: "POST" });
  }

  if (GRABAR) grabarTramo();
  else if (CUADROS) cuadrosAdelantados(); else requestAnimationFrame(cuadro);
})();
