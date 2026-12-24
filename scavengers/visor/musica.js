// SCAVENGERS · música adelantada para la transmisión (musica.html).
//
// En el servidor no hay placa de video: el dibujo ocupa el procesador y la música, calculada
// al instante, se cortaba (huecos de silencio). Acá la misma música (sonido.js) se calcula sin
// apuro en un OfflineAudioContext, de a pasos de un cuarto de segundo, siguiendo el mundo, y
// se manda ya hecha a transmision/musica_adelantada.py, que la pasa a PulseAudio a ritmo real.
//
// Para que imagen y sonido vayan juntos, el visor que sale al aire muestra el mundo con
// RETRASO segundos de demora (&retraso=120): cuando muestra el instante t, la música de t ya
// está calculada desde hace rato. Esta página va siempre unos RETRASO segundos adelante.
//
//   musica.html?retraso=120&rotar=20&puerto=8770
(async function () {
  "use strict";
  const SCV = window.SCV;
  const q = new URLSearchParams(location.search);
  const RETRASO = parseFloat(q.get("retraso")) || 120;        // segundos de música lista por delante
  const ROTAR = parseFloat(q.get("rotar")) || 0;               // minutos por mundo, como en el visor
  // &grabar: calcula la música de un tramo fijo (el que eligió el visor que graba los cuadros,
  // pedido a transmision/grabador.py) lo más rápido que puede, y termina.
  const GRABAR = q.has("grabar");
  const BASE_SALIDA = `http://127.0.0.1:${q.get("puerto") || (GRABAR ? "8772" : "8770")}`;
  const SALIDA = BASE_SALIDA + "/pcm";
  const TASA = 48000;
  const PASO_MUESTRAS = 12288;                                  // 96 bloques de 128: ~0,256 s
  const PASO = PASO_MUESTRAS / TASA;
  let LARGO = 15 * 60;                                          // segundos por contexto (memoria)
  const estado = (window.estadoMusica = { cola: 0, mundo: "", tick: 0, contextos: 0, saltos: 0, error: "" });
  const dormir = (ms) => new Promise((ok) => setTimeout(ok, ms));

  // ---------------------------------------------------------------- el mundo
  let lista = [];
  try { lista = ((await (await fetch("/mundos", { cache: "no-store" })).json()).mundos || []).map((m) => m.clave); } catch (_) { /* uno solo */ }
  let mundo = q.get("mundo") || "", partida = null, fuente = null;
  let rango = null;
  if (GRABAR) {
    for (;;) {
      try { const r = await (await fetch(BASE_SALIDA + "/rango", { cache: "no-store" })).json(); if (r && r.hasta) { rango = r; break; } }
      catch (_) { /* todavía no */ }
      await dormir(1000);
    }
    mundo = rango.mundo || "";
    LARGO = Math.min(25 * 60, Math.ceil((rango.hasta - rango.desde) / rango.vel) + 6);
  }
  const conMundo = (ruta) => (mundo ? `${ruta}?mundo=${encodeURIComponent(mundo)}` : ruta);

  async function cargarMundo(m) {
    mundo = m; partida = null;
    if (fuente) fuente.close();
    const enEspera = []; let nueva = null;
    fuente = new EventSource(conMundo("/vivo"));
    const esta = m;
    fuente.onmessage = (e) => {
      if (esta !== mundo) return;
      if (!nueva) { enEspera.push(e.data); return; }
      try { nueva.agregar(JSON.parse(e.data)); } catch (_) { /* línea rota */ }
    };
    const historia = await (await fetch(conMundo("/historia"), { cache: "no-store" })).text();
    if (esta !== mundo) return;
    const p = new SCV.Partida();
    p.agregarTexto(historia);
    const vistas = new Set(historia.split("\n").slice(-800));
    for (const t of enEspera) if (!vistas.has(t)) p.agregar(JSON.parse(t));
    nueva = p; partida = p;
    estado.mundo = m || "(único)";
  }
  // El mundo que va a estar en pantalla cuando suene lo que se calcula ahora (dentro de `cola` s).
  const mundoQueToca = () => (!GRABAR && ROTAR > 0 && lista.length > 1
    ? lista[Math.floor((Date.now() + estado.cola * 1000) / (ROTAR * 60000)) % lista.length] : mundo);
  if (!GRABAR && ROTAR > 0 && lista.length > 1) mundo = mundoQueToca();
  await cargarMundo(mundo);

  // ---------------------------------------------------------------- envío al alimentador
  let pendientes = [], muestrasPendientes = 0;
  // Qué instante del mundo suena en cada muestra: marcas (muestra, tick) de cada paso, para que
  // el emisor de video ponga cada cuadro con su sonido.
  let muestrasRecibidas = 0, baseContexto = 0, inicioPendientes = 0;
  const marcas = [];
  function tickDeMuestra(n) {
    let a = null, b = null;
    for (const m of marcas) { if (m[0] <= n) a = m; else { b = m; break; } }
    if (!a) return b ? b[1] : 0;
    if (!b || b[0] === a[0]) return a[1] + ((n - a[0]) / TASA) * vel();
    return a[1] + ((b[1] - a[1]) * (n - a[0])) / (b[0] - a[0]);
  }
  function recibir([L, R]) {
    const s = new Int16Array(L.length * 2);
    for (let i = 0; i < L.length; i++) {
      s[2 * i] = Math.max(-1, Math.min(1, L[i])) * 32767;
      s[2 * i + 1] = Math.max(-1, Math.min(1, R[i])) * 32767;
    }
    if (!pendientes.length) inicioPendientes = muestrasRecibidas;
    pendientes.push(s); muestrasPendientes += L.length; muestrasRecibidas += L.length;
  }
  let enviando = false;
  async function enviar() {
    if (enviando) return;
    enviando = true;
    const trozos = pendientes, desde = inicioPendientes; pendientes = []; muestrasPendientes = 0;
    try {
      // Sin nada nuevo, igual se pregunta cuánto queda en la cola (si no, nunca se sabría que bajó).
      const r = trozos.length
        ? await fetch(SALIDA, { method: "POST", body: new Blob(trozos), headers: {
            "Content-Type": "application/octet-stream", "X-Tick": String(tickDeMuestra(desde)), "X-Vel": String(vel()) } })
        : await fetch(SALIDA, { cache: "no-store" });
      estado.cola = (await r.json()).cola;
      estado.error = "";
    } catch (e) {
      estado.error = "alimentador: " + e.message;
      pendientes = trozos.concat(pendientes); muestrasPendientes = pendientes.reduce((a, t) => a + t.length / 2, 0);
      inicioPendientes = desde;
    }
    enviando = false;
  }
  setInterval(enviar, 250);
  // Lo que ya está calculado y todavía no suena (en el alimentador o esperando para irse).
  const colaTotal = () => estado.cola + muestrasPendientes / TASA;

  // La captura: un AudioWorklet que junta lo que sale y lo pasa de a 0,1 s a esta página.
  const CAPTURA = `class Captura extends AudioWorkletProcessor {
    constructor() { super(); this.n = 0; this.b = [new Float32Array(4800), new Float32Array(4800)]; }
    process(entradas) {
      const e = entradas[0];
      if (!e || !e.length) return true;
      const L = e[0], R = e[1] || e[0];
      for (let k = 0; k < L.length; k++) {
        this.b[0][this.n] = L[k]; this.b[1][this.n] = R[k];
        if (++this.n === 4800) { this.port.postMessage(this.b); this.b = [new Float32Array(4800), new Float32Array(4800)]; this.n = 0; }
      }
      return true;
    }
  }
  registerProcessor("captura", Captura);`;
  const urlCaptura = URL.createObjectURL(new Blob([CAPTURA], { type: "text/javascript" }));

  // ---------------------------------------------------------------- eventos (como app.js)
  function sonarEventos(son, desde, hasta) {
    if (!partida || hasta <= desde || hasta - desde > 180) return;
    if (partida.entre(partida.despertares, desde, hasta).length) son.despertar();
    const lect = partida.entre(partida.lecturas, desde, hasta);
    if (lect.some((l) => l.tipo === "medir")) son.medicion();
    else if (lect.length) son.lecturaRuidosa();
    if (partida.entre(partida.acciones, desde, hasta).length) son.regla();
    const evs = partida.entre(partida.eventos, desde, hasta);
    if (evs.some((e) => e.tipo === "muerte")) son.muerte();
    const nac = evs.filter((e) => e.tipo === "nacimiento" || e.tipo === "eclosion");
    if (nac.length) son.nacimiento(nac.some((e) => e.tipo === "eclosion" || (e.datos && e.datos.sexual)));
    if (evs.some((e) => e.tipo === "efipio")) son.efipio();
  }

  // ---------------------------------------------------------------- el cálculo
  let tick = null, tickPrevio = null;
  const vel = () => (partida && partida.inicio && partida.inicio.velocidad) || 1;
  // El tick que el visor va a estar mostrando cuando suene lo que se calcula ahora.
  const tickQueToca = () => partida.ultimoTick - 2 - (RETRASO - colaTotal()) * vel();

  let terminado = false;
  async function terminar() {
    terminado = true;
    while (pendientes.length || enviando) { await enviar(); await dormir(50); }
    for (;;) {
      try { await fetch(BASE_SALIDA + "/fin?parte=audio", { method: "POST" }); break; } catch (_) { await dormir(1000); }
    }
    estado.fin = true;
    await new Promise(() => {});   // listo: el grabador cierra esta página
  }

  async function unPaso(son, ctx) {
    if (GRABAR) {
      // Grabando un tramo: sin esperar al reloj, solo a que el envío no se atrase.
      if (tick === null) { tick = rango.desde; tickPrevio = null; }
      while (muestrasPendientes > 10 * TASA) await dormir(50);
      if (tick >= rango.hasta) await terminar();
      if (tick >= rango.hasta - 3 * rango.vel && !son._apagando) {   // se apaga en los últimos 3 s
        son._apagando = true; son.maestro.gain.setTargetAtTime(0, ctx.currentTime, 0.8);
      }
    }
    // Esperar a que haga falta más música y a que el mundo haya llegado hasta ahí.
    for (;;) {
      if (GRABAR) break;
      const m = mundoQueToca();
      if (m !== mundo) { await cargarMundo(m); tick = null; tickPrevio = null; }
      if (partida && partida.inicio) {
        if (tick === null || Math.abs(tick - tickQueToca()) > Math.max(4 * vel(), 3)) {
          if (tick !== null) estado.saltos++;
          tick = Math.max(partida.primerTick || 0, tickQueToca()); tickPrevio = null;
        }
        if (colaTotal() < RETRASO && tick + PASO * vel() <= partida.ultimoTick - 2) break;
      }
      await dormir(100);
    }
    son.especie = partida.inicio.mundo || "pulgas";
    son.actualizar(partida.estEn(tick));
    if (tickPrevio !== null) sonarEventos(son, tickPrevio, tick);
    son._programar();
    marcas.push([baseContexto + Math.round(ctx.currentTime * TASA), tick]);
    while (marcas.length > 4000) marcas.shift();
    tickPrevio = tick;
    tick += PASO * vel();
    estado.tick = tick;
    if (partida.ultimoTick - (partida.primerTick || 0) > 3.5 * partida.ticksPorDia)
      partida.recortar(partida.ultimoTick - 3 * partida.ticksPorDia);
  }

  // Un contexto dura LARGO segundos (el navegador reserva toda la memoria de una vez); al final
  // se apaga en 3 s y arranca otro, que entra en 3 s.
  for (;;) {
    try {
      const ctx = new OfflineAudioContext(2, LARGO * TASA, TASA);
      await ctx.audioWorklet.addModule(urlCaptura);
      const cap = new AudioWorkletNode(ctx, "captura", { numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [2] });
      cap.port.onmessage = (e) => recibir(e.data);
      cap.connect(ctx.destination);
      const son = new SCV.Sonido();
      son.salida = cap;
      son.iniciar(ctx);
      estado.contextos++;
      let t = 0;
      const siguiente = () => {
        t += PASO;
        if (t >= LARGO - PASO) return;
        ctx.suspend(t).then(async () => {
          try {
            if (t >= LARGO - 3.5 && !son._apagando) { son._apagando = true; son.maestro.gain.setTargetAtTime(0, ctx.currentTime, 0.8); }
            await unPaso(son, ctx);
          } catch (e) { estado.error = String(e && e.stack || e); }
          siguiente();
          ctx.resume();
        });
      };
      await unPaso(son, ctx);
      siguiente();
      await ctx.startRendering();
      baseContexto = muestrasRecibidas;
    } catch (e) {
      estado.error = String(e && e.stack || e);
      await dormir(2000);
    }
  }
})();
