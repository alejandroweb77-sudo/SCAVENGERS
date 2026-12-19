// SCAVENGERS · visor: carga los datos, lleva el reloj y atiende teclado, ratón y sonido.
//
// Direcciones:
//   /?vivo                     el mundo perpetuo en vivo (python -m scavengers.perpetuo)
//   /?partida=archivo.jsonl    repetir una partida (python -m scavengers.ver la sirve como /partida.jsonl)
//   &velocidad=10              minutos de juego por segundo en una repetición (por defecto 10)
//   &transmision               para transmitir: sin ayudas ni cursor, el sonido arranca solo
//   &sonido=0                  sin sonido
//   &giro=77                   segundos sin tocar la vista antes de que la cámara gire sola
//   &particulas=30000          cuántos puntos dibuja el mundo (por defecto 30000 con WebGL, 6000 sin)
//   &gl=0                      dibujar los puntos sin WebGL
//   &lupa=0                    sin la lupa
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
  let velocidad = parseFloat(q.get("velocidad")) || 10;
  let pausa = false;
  let mensaje = "cargando…";
  let mensajeHasta = 0;
  const sonido = new SCV.Sonido();
  let conSonido = q.get("sonido") !== "0";
  let sonidoListo = false;
  const camara = new SCV.Camara(parseFloat(q.get("giro")) || 77);
  let gl = null;
  if (q.get("gl") !== "0") {
    try { gl = new SCV.PuntosGL(SCV.MUNDO_3D.ancho, SCV.MUNDO_3D.alto); }
    catch (e) { console.warn("Sin WebGL, los puntos van en 2D:", e.message); }
  }
  const particulas = new SCV.Particulas(parseInt(q.get("particulas"), 10) || (gl ? 30000 : 6000));
  let lupa = null;   // celda fija de la lupa; null = sigue a la criatura
  let ultimaActualizacionSonido = 0;

  // ---------------------------------------------------------------- tamaño
  function ajustar() {
    const k = Math.min(window.innerWidth / SCV.W, window.innerHeight / SCV.H);
    lienzo.style.width = SCV.W * k + "px";
    lienzo.style.height = SCV.H * k + "px";
  }
  window.addEventListener("resize", ajustar);
  ajustar();
  if (TRANSMISION) document.body.classList.add("transmision");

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
  }

  async function empezarVivo() {
    vivo = true;
    mensaje = "conectando con el mundo…";
    const enEspera = [];
    let cargado = false;
    const fuente = new EventSource("/vivo");
    fuente.onmessage = (e) => {
      let l;
      try { l = JSON.parse(e.data); } catch (_) { return; }
      if (!cargado) enEspera.push(e.data);
      else partida.agregar(l);
    };
    fuente.onerror = () => { mensaje = "sin conexión con el mundo: reintentando…"; };
    fuente.onopen = () => { if (cargado) mensaje = ""; };
    const historia = await traer("/historia");
    partida = new SCV.Partida();
    partida.agregarTexto(historia);
    const vistas = new Set(historia.split("\n").slice(-800));
    for (const t of enEspera) if (!vistas.has(t)) partida.agregar(JSON.parse(t));
    cargado = true;
    tick = Math.max(partida.primerTick || 0, partida.ultimoTick - 3);
    mensaje = partida.inicio ? "" : "esperando al mundo…";
  }

  async function cargar() {
    if (q.has("vivo")) return empezarVivo();
    const url = q.get("partida") || "partida.jsonl";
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

  function sonarEventos(desde, hasta) {
    if (!sonidoListo || !partida || hasta <= desde || hasta - desde > 180) return;
    if (partida.entre(partida.despertares, desde, hasta).length) sonido.despertar();
    const lect = partida.entre(partida.lecturas, desde, hasta);
    if (lect.some((l) => l.tipo === "medir")) sonido.medicion();
    else if (lect.length) sonido.lecturaRuidosa();
    if (partida.entre(partida.acciones, desde, hasta).length) sonido.regla();
    if (partida.entre(partida.eventos, desde, hasta).some((e) => e.tipo === "muerte")) sonido.muerte();
  }

  // ---------------------------------------------------------------- teclado y ratón
  function avisar(t) { mensaje = t; mensajeHasta = performance.now() + 1800; }
  window.addEventListener("keydown", (e) => {
    activarSonido();
    if (e.key === " ") { if (!vivo) { pausa = !pausa; avisar(pausa ? "en pausa" : "▶"); } e.preventDefault(); }
    else if (e.key === "ArrowRight" && !vivo) { velocidad = Math.min(1440, velocidad * 2); avisar(`×${velocidad} min/s`); }
    else if (e.key === "ArrowLeft" && !vivo) { velocidad = Math.max(0.25, velocidad / 2); avisar(`×${velocidad} min/s`); }
    else if (e.key === "Home" && partida && !vivo) { tick = partida.primerTick || 0; tickPrevio = null; }
    else if (e.key === "m") { if (!sonidoListo) { conSonido = true; activarSonido(); } else avisar(sonido.alternarSilencio() ? "sin sonido" : "con sonido"); }
    else if (e.key === "f") { if (document.fullscreenElement) document.exitFullscreen(); else document.documentElement.requestFullscreen(); }
  });
  // Cámara: arrastrar gira alrededor del eje central, la rueda acerca, doble clic vuelve.
  const enLienzo = (e) => {
    const caja = lienzo.getBoundingClientRect();
    return [((e.clientX - caja.left) / caja.width) * SCV.W, ((e.clientY - caja.top) / caja.height) * SCV.H];
  };
  const enMundo = ([x, y]) => { const m = SCV.MUNDO_3D; return x >= m.x && x <= m.x + m.ancho && y >= m.y && y <= m.y + m.alto; };
  let arrastre = null, movido = 0;
  lienzo.addEventListener("pointerdown", (e) => {
    const p = enLienzo(e);
    movido = 0;
    if (!enMundo(p)) return;
    arrastre = p; lienzo.setPointerCapture(e.pointerId);
  });
  lienzo.addEventListener("pointermove", (e) => {
    if (!arrastre) return;
    const p = enLienzo(e);
    camara.girar(p[0] - arrastre[0], p[1] - arrastre[1], performance.now() / 1000);
    movido += Math.abs(p[0] - arrastre[0]) + Math.abs(p[1] - arrastre[1]);
    arrastre = p;
  });
  const soltar = () => { arrastre = null; };
  lienzo.addEventListener("pointerup", soltar);
  lienzo.addEventListener("pointercancel", soltar);
  lienzo.addEventListener("wheel", (e) => {
    if (!enMundo(enLienzo(e))) return;
    e.preventDefault();
    camara.acercar(Math.exp(-e.deltaY * 0.0015), performance.now() / 1000);
  }, { passive: false });
  lienzo.addEventListener("dblclick", (e) => { if (enMundo(enLienzo(e))) camara.reiniciar(performance.now() / 1000); });

  window.addEventListener("keydown", (e) => { if (e.key === "Escape") lupa = null; });

  lienzo.addEventListener("click", (e) => {
    activarSonido();
    if (movido > 4) return;   // fue un arrastre de la cámara
    if (!partida) { entrada.click(); return; }
    const p = enLienzo(e);
    if (enMundo(p)) {
      // Clic en una celda: la lupa la fija; clic en la misma o afuera de la placa: la suelta.
      const c = SCV.proyector(camara.actual, partida.lado).invertir(p[0], p[1]);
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
    clearTimeout(quieto);
    quieto = setTimeout(() => document.body.classList.add("sin-cursor"), 2500);
  });

  // ---------------------------------------------------------------- reloj
  let antes = performance.now();
  function cuadro(ahoraMs) {
    const dt = Math.min(0.25, (ahoraMs - antes) / 1000);
    antes = ahoraMs;
    if (partida && partida.inicio) {
      if (vivo) {
        const vel = partida.inicio.velocidad || 1;
        const objetivo = partida.ultimoTick - 2;
        tick += dt * vel * (objetivo - tick > 6 ? 1.5 : 1);
        if (objetivo - tick > 30) tick = objetivo - 4;          // se atrasó (pestaña dormida): salta
        if (tick > objetivo) tick = objetivo;
        if (partida.ultimoTick - (partida.primerTick || 0) > 3.5 * partida.ticksPorDia)
          partida.recortar(partida.ultimoTick - 3 * partida.ticksPorDia);
      } else if (!pausa) {
        tick = Math.min(partida.ultimoTick, tick + dt * velocidad);
        if (tick >= partida.ultimoTick && partida.fin && !mensaje)
          mensaje = `fin · puntaje ${partida.fin.puntaje.toFixed(3).replace(".", ",")} · ${partida.fin.sobrevivio ? "sobrevivió" : "murió"}`;
      }
      if (tickPrevio !== null) sonarEventos(tickPrevio, tick);
      particulas.preparar(partida, tick);
      particulas.paso(dt, ahoraMs / 1000);
      tickPrevio = tick;
      if (sonidoListo && ahoraMs - ultimaActualizacionSonido > 250) {
        sonido.actualizar(partida.estEn(tick));
        ultimaActualizacionSonido = ahoraMs;
      }
    }
    if (mensajeHasta && ahoraMs > mensajeHasta) { mensaje = ""; mensajeHasta = 0; }
    let ayuda = "";
    if (!TRANSMISION && partida) {
      const son = !conSonido ? "" : sonidoListo ? "m: silencio · " : "clic o una tecla: sonido · ";
      const cam = "arrastrar: girar · rueda: acercar · doble clic: vista inicial · clic en una celda: lupa";
      ayuda = vivo ? `${cam} · ${son}f: pantalla completa`
        : `${pausa ? "❚❚" : "▶"} ×${velocidad} min/s · espacio: pausa · ← →: velocidad · ${cam} · ${son}clic en la tensión: saltar`;
    }
    SCV.dibujar(ctx, partida, tick, {
      ahora: ahoraMs / 1000, vivo, sonido: sonidoListo && !sonido.silencio, ayuda, mensaje,
      camara: camara.actualizar(ahoraMs / 1000),
      particulas, gl, lupa, lupaVisible: q.get("lupa") !== "0",
    });
    requestAnimationFrame(cuadro);
  }

  cargar().catch((e) => { mensaje = "no pude cargar: " + e.message; });
  requestAnimationFrame(cuadro);
})();
