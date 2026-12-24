// SCAVENGERS · visor: música generativa con Web Audio. Ambient electrónico armónico.
//
// Pensada para que suene bien, con lo que se sabe de por qué algo suena consonante:
// - Afinación justa: todas las notas son razones simples de una misma fundamental
//   (1, 9/8, 5/4, 4/3, 3/2, 5/3, 15/8). Los armónicos de notas así coinciden, y el
//   oído lo oye como consonancia (Helmholtz; Plomp y Levelt 1965).
// - Escala pentatónica para la melodía: no tiene semitonos, así que dos notas
//   cualesquiera combinan.
// - Ritmos euclidianos (Toussaint 2005): los golpes repartidos lo más parejo posible,
//   como en muchos ritmos tradicionales.
// - Melodía en paseo aleatorio con pasos chicos casi siempre y saltos a veces
//   (parecido al ruido 1/f de la música, Voss y Clarke 1975).
// - Tempo entre 70 y 100 pulsos por minuto, el rango del pulso en reposo.
//
// Capas: pads largos con acordes que cambian cada dos compases, un bajo suave, un
// pulso de bombo blando y shaker, y un arpegio pentatónico con eco y reverberación.
//
// El mundo la mueve: con más tensión el tempo sube un poco, la armonía pasa a los acordes
// menores, los pads se desafinan apenas (un batido lento) y el arpegio se hace más denso.
// De noche baja de registro, se va el bombo y queda casi solo el pad. Los nacimientos
// suenan como campanas, un efipio como una quinta, la medición como un cristal y la
// muerte como una nota grave que se apaga.
//
// En el mundo de las cianobacterias la música toma su biología: los heterocistos aparecen
// cada unas 9 células del filamento, así que un ciclo de 9 pasos marca un acento de campana;
// la melodía sube en espiral de quintas (3/2), como la hélice de un filamento; y de día, con
// la fotosíntesis, suben burbujas de oxígeno: gotas agudas, más seguidas cuanto más fotosintetizan.
(function (g) {
  "use strict";
  const SCV = g.SCV || (g.SCV = {});

  const RAIZ = 110;   // Hz: La2. Todo es una razón simple de esta nota.
  // Acordes en afinación justa (razones sobre RAIZ), ya con su disposición.
  const ACORDES = {
    I: [1, 3 / 2, 9 / 4, 5 / 2, 15 / 4],          // La add9 (A E B C# G#)
    IV: [4 / 3, 2, 3, 10 / 3, 4],                 // Re add9 (D A E F# A)
    vi: [5 / 6, 5 / 4, 5 / 3, 5 / 2, 3],          // Fa#m7 (F# C# F# C# E) – un menor suave
    V: [3 / 4, 9 / 8, 3 / 2, 9 / 4, 15 / 4],      // Mi sus (E B E B G#)
    iii: [5 / 8, 15 / 16, 5 / 4, 15 / 8, 5 / 2],  // Do#m (C# G# C# G# C#) – oscuro pero consonante
  };
  // Progresiones según cómo está el mundo.
  const PROGRESIONES = {
    s: ["I", "IV", "vi", "IV", "I", "IV", "V", "IV"],
    r: ["vi", "IV", "I", "V", "vi", "IV", "V", "V"],
    c: ["vi", "iii", "IV", "V", "vi", "iii", "V", "V"],
    noche: ["I", "vi", "IV", "I"],
  };
  // Pentatónica mayor de La en afinación justa, dos octavas y media (para el arpegio).
  const PENTA = [1, 9 / 8, 5 / 4, 3 / 2, 5 / 3];
  const ESCALA = [];
  for (const oct of [2, 4, 8]) for (const r of PENTA) ESCALA.push(r * oct);

  // Ritmo euclidiano: k golpes repartidos en n pasos, rotado.
  function euclides(k, n, rot) {
    const p = [];
    for (let i = 0; i < n; i++) p.push(((i + (rot || 0)) * k) % n < k);
    return p;
  }

  class Sonido {
    constructor() {
      this.ctx = null; this.activo = false; this.silencio = false;
      this.r = { tn: 0, bpm: 72, cents: 2, zona: "s" };
      this.noche = false;
      this._paso = 0; this._proximoPaso = 0;
      this._acorde = null; this._voces = []; this._prog = 0; this._grado = 7;
      this.especie = "pulgas"; this.burbujas = 0; this._espiral = 0;
    }

    // ``externo``: un contexto ya armado (el generador de música adelantada usa uno
    // OfflineAudioContext y llama a _programar él mismo, al ritmo del mundo).
    iniciar(externo) {
      if (externo) return this._armar(externo, true, true);
      if (this.ctx) {
        if (this.ctx.state === "suspended") this.ctx.resume();
        return this.ctx.state !== "suspended";
      }
      const AC = g.AudioContext || g.webkitAudioContext;
      if (!AC) return false;
      // iPhone: que suene aunque esté la llave de silencio (Safari 17+).
      try { if (g.navigator && g.navigator.audioSession) g.navigator.audioSession.type = "playback"; } catch (_) { /* nada */ }
      // En la transmisión (?transmision) nadie toca la pantalla: se prioriza que el sonido no se
      // corte sobre que responda rápido. Búfer de audio más grande y notas programadas con más
      // adelanto, para que un tirón del navegador (sin GPU, en un servidor) no deje huecos.
      const enVivo = /[?&]transmision(&|=|$)/.test((g.location && g.location.search) || "");
      this._adelanto = enVivo ? 1.0 : 0.25;
      const ctx = (this.ctx = enVivo ? new AC({ latencyHint: "playback" }) : new AC());
      // iPhone: Safari solo destraba el audio si suena algo dentro del toque. Un instante de silencio alcanza.
      try {
        const vacio = ctx.createBufferSource();
        vacio.buffer = ctx.createBuffer(1, 1, 22050); vacio.connect(ctx.destination); vacio.start(0);
        if (ctx.state === "suspended") ctx.resume();
      } catch (_) { /* nada */ }
      return this._armar(ctx, enVivo, false);
    }

    _armar(ctx, enVivo, externo) {
      this.ctx = ctx;
      if (externo) this._adelanto = 0.6;
      const t = ctx.currentTime;

      // Salida: maestro → compresor suave → parlantes.
      this.maestro = ctx.createGain(); this.maestro.gain.setValueAtTime(0, t);
      this.maestro.gain.linearRampToValueAtTime(this.silencio ? 0 : 0.85, t + 3);
      const comp = ctx.createDynamicsCompressor();
      comp.threshold.value = -18; comp.knee.value = 12; comp.ratio.value = 3; comp.attack.value = 0.01; comp.release.value = 0.3;
      this.maestro.connect(comp).connect(this.salida || ctx.destination);

      // Reverberación: una respuesta al impulso de ruido que decae (unos 4 s), en estéreo.
      this.reverb = ctx.createConvolver();
      // En la transmisión, una cola más corta: calcularla es lo más pesado de la música y en el
      // servidor el hilo de audio no llegaba a tiempo (huecos de silencio en el vivo).
      this.reverb.buffer = this._impulso(enVivo ? 1.8 : 4.2);
      this.envioRev = ctx.createGain(); this.envioRev.gain.value = 0.55;
      this.envioRev.connect(this.reverb).connect(this.maestro);

      // Eco a corchea con puntillo, con filtro para que cada repetición sea más oscura.
      this.eco = ctx.createDelay(2.0);
      this.ecoVuelta = ctx.createGain(); this.ecoVuelta.gain.value = 0.38;
      const ecoFiltro = ctx.createBiquadFilter(); ecoFiltro.type = "lowpass"; ecoFiltro.frequency.value = 2600;
      this.eco.connect(ecoFiltro).connect(this.ecoVuelta).connect(this.eco);
      this.envioEco = ctx.createGain(); this.envioEco.gain.value = 0.35;
      this.envioEco.connect(this.eco);
      ecoFiltro.connect(this.maestro); ecoFiltro.connect(this.envioRev);

      // Bus de los pads: un filtro que se abre de día y con calma, y se cierra de noche.
      this.filtroPad = ctx.createBiquadFilter(); this.filtroPad.type = "lowpass";
      this.filtroPad.frequency.value = 1400; this.filtroPad.Q.value = 0.5;
      this.busPad = ctx.createGain(); this.busPad.gain.value = 0.16;
      this.busPad.connect(this.filtroPad);
      this.filtroPad.connect(this.maestro); this.filtroPad.connect(this.envioRev);
      // Un vaivén muy lento del filtro: el pad "respira".
      const lfo = ctx.createOscillator(); lfo.frequency.value = 0.05;
      const prof = ctx.createGain(); prof.gain.value = 350;
      lfo.connect(prof).connect(this.filtroPad.frequency); lfo.start();

      // Ruido blanco compartido (shaker, aire, madera).
      const largo = ctx.sampleRate, buf = ctx.createBuffer(1, largo, ctx.sampleRate), d = buf.getChannelData(0);
      for (let i = 0; i < largo; i++) d[i] = Math.random() * 2 - 1;
      this.ruido = buf;

      this._proximoPaso = ctx.currentTime + 0.3;
      this._cambiarAcorde(ctx.currentTime + 0.1);
      if (!externo) this._reloj = setInterval(() => this._programar(), 50);
      this.activo = true;
      return externo || ctx.state !== "suspended";
    }

    _impulso(seg) {
      const ctx = this.ctx, n = Math.floor(seg * ctx.sampleRate), b = ctx.createBuffer(2, n, ctx.sampleRate);
      for (let c = 0; c < 2; c++) {
        const d = b.getChannelData(c);
        for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / n, 3);
      }
      return b;
    }

    alternarSilencio() {
      this.silencio = !this.silencio;
      if (this.ctx) this.maestro.gain.setTargetAtTime(this.silencio ? 0 : 0.85, this.ctx.currentTime, 0.3);
      return this.silencio;
    }

    // Llamar unas veces por segundo con el estado actual.
    actualizar(est) {
      if (!this.activo || !est) return;
      const r = SCV.ritmo(est), t = this.ctx.currentTime;
      const noche = (est.luz !== undefined ? est.luz : 1) < 0.5;
      if (Math.abs(r.tn - this.r.tn) > 0.01 || r.zona !== this.r.zona || noche !== this.noche) {
        const brillo = noche ? 700 : 1500 - 500 * r.tn;
        this.filtroPad.frequency.setTargetAtTime(brillo, t, 3);
        this.envioRev.gain.setTargetAtTime(noche ? 0.75 : 0.55, t, 4);
        for (const v of this._voces) for (const o of v.osc) o.detune.setTargetAtTime(o._lado * r.cents, t, 3);
      }
      this.r = r; this.noche = noche;
      if (est.foto && est.foto.length) this.burbujas = est.foto.reduce((a, b) => a + b, 0) / est.foto.length;
    }

    // ---------------------------------------------------------------- piezas
    _nota(t, frec, o) {
      // Una nota con dos osciladores: o = {tipo, vol, ataque, caida, destino, armonico}.
      const ctx = this.ctx, gn = ctx.createGain();
      gn.gain.setValueAtTime(0, t);
      gn.gain.linearRampToValueAtTime(o.vol, t + (o.ataque || 0.005));
      gn.gain.exponentialRampToValueAtTime(0.0001, t + (o.ataque || 0.005) + o.caida);
      const a = ctx.createOscillator(); a.type = o.tipo || "sine"; a.frequency.value = frec;
      a.connect(gn);
      let b = null;
      if (o.armonico) {
        b = ctx.createOscillator(); b.type = "sine"; b.frequency.value = frec * o.armonico;
        const gb = ctx.createGain(); gb.gain.value = 0.25; b.connect(gb).connect(gn);
      }
      for (const dest of o.destino || [this.maestro]) gn.connect(dest);
      const fin = t + (o.ataque || 0.005) + o.caida + 0.1;
      a.start(t); a.stop(fin);
      if (b) { b.start(t); b.stop(fin); }
    }

    _ruido(t, dur, filtro, frec, q, vol, ataque, destino) {
      const ctx = this.ctx, s = ctx.createBufferSource(); s.buffer = this.ruido;
      const f = ctx.createBiquadFilter(); f.type = filtro; f.frequency.value = frec; f.Q.value = q;
      const gn = ctx.createGain();
      gn.gain.setValueAtTime(0, t); gn.gain.linearRampToValueAtTime(vol, t + (ataque || 0.002));
      gn.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      s.connect(f).connect(gn).connect(destino || this.maestro);
      s.start(t, Math.random() * 0.5); s.stop(t + dur + 0.05);
    }

    _bombo(t, vol) {   // blando: un seno que cae de 120 a 50 Hz, con un armónico para los parlantes chicos
      const ctx = this.ctx, o = ctx.createOscillator(), gn = ctx.createGain();
      o.frequency.setValueAtTime(120, t); o.frequency.exponentialRampToValueAtTime(50, t + 0.18);
      gn.gain.setValueAtTime(0, t); gn.gain.linearRampToValueAtTime(vol, t + 0.006);
      gn.gain.exponentialRampToValueAtTime(0.0001, t + 0.45);
      o.connect(gn).connect(this.maestro); o.start(t); o.stop(t + 0.5);
      this._nota(t, 220, { tipo: "sine", vol: vol * 0.25, caida: 0.12 });
    }

    // Un acorde nuevo: las voces viejas se apagan despacio mientras entran las nuevas.
    _cambiarAcorde(t) {
      const ctx = this.ctx;
      const prog = this.noche ? PROGRESIONES.noche : PROGRESIONES[this.r.zona] || PROGRESIONES.s;
      const nombre = prog[this._prog++ % prog.length];
      this._acorde = nombre;
      const notas = ACORDES[nombre].map((r) => RAIZ * r * (this.noche ? 0.5 : 1));
      const subida = 2.5, bajada = 5;
      for (const v of this._voces) {
        if (v.gn.gain.cancelAndHoldAtTime) v.gn.gain.cancelAndHoldAtTime(t);
        else { v.gn.gain.cancelScheduledValues(t); v.gn.gain.setValueAtTime(v.gn.gain.value, t); }
        v.gn.gain.linearRampToValueAtTime(0.0001, t + bajada);
        for (const o of v.osc) o.stop(t + bajada + 0.1);
      }
      this._voces = notas.map((f, i) => {
        const gn = ctx.createGain();
        gn.gain.setValueAtTime(0.0001, t);
        gn.gain.linearRampToValueAtTime(i === 0 ? 0.9 : 0.6 / Math.sqrt(i), t + subida);
        gn.connect(this.busPad);
        // Dos osciladores apenas desafinados entre sí: el coro suave de un pad.
        const osc = [["triangle", -1], ["sawtooth", 1]].map(([tipo, lado]) => {
          const o = ctx.createOscillator(); o.type = tipo; o.frequency.value = f;
          o._lado = lado; o.detune.value = lado * this.r.cents;
          const gv = ctx.createGain(); gv.gain.value = tipo === "sawtooth" ? 0.22 : 0.5;
          o.connect(gv).connect(gn); o.start(t);
          return o;
        });
        return { gn, osc };
      });
      // El bajo: la nota más grave del acorde, una octava abajo, que entra con el acorde.
      if (!this.noche) this._nota(t, notas[0] / 2, { tipo: "sine", vol: 0.16, ataque: 0.4, caida: 6, armonico: 2 });
    }

    // Una nota del arpegio: paseo por la pentatónica, con pasos chicos casi siempre.
    _arpegio(t, vol) {
      const pasos = [-2, -1, -1, 1, 1, 2, 3, -3];
      let k = this._grado + pasos[Math.floor(Math.random() * pasos.length)];
      if (k < 0) k = 1;
      if (k >= ESCALA.length) k = ESCALA.length - 2;
      this._grado = k;
      const f = RAIZ * ESCALA[k] * (this.noche ? 0.5 : 1);
      this._nota(t, f, { tipo: "triangle", vol, caida: 0.9, armonico: 2, destino: [this.maestro, this.envioEco, this.envioRev] });
    }

    _campana(t, frec, vol, caida) {
      this._nota(t, frec, { tipo: "sine", vol, caida: caida || 2.5, armonico: 2.76, destino: [this.maestro, this.envioRev, this.envioEco] });
    }

    // Programa los pasos (semicorcheas) un poco por adelantado con el reloj del audio.
    _programar() {
      if (!this.activo) return;
      const ctx = this.ctx, hasta = ctx.currentTime + (this._adelanto || 0.25), r = this.r, noche = this.noche;
      const bpm = noche ? Math.max(60, r.bpm - 12) : r.bpm;
      const semi = 60 / bpm / 4;
      this.eco.delayTime.setTargetAtTime(semi * 3, ctx.currentTime, 0.5);   // corchea con puntillo
      const bombo = euclides(4, 16, 0);
      const shaker = euclides(Math.round(3 + 6 * r.tn), 16, 2);
      const arpe = euclides(noche ? 3 : Math.round(5 + 4 * r.tn), 16, 1);
      while (this._proximoPaso < hasta) {
        const t = this._proximoPaso, p = this._paso++ % 32;
        if (p === 0 && this._paso > 1) this._cambiarAcorde(t);
        const s = p % 16;
        if (!noche && bombo[s] && (s === 0 || r.tn > 0.1 || s === 8)) this._bombo(t, s === 0 ? 0.42 : 0.3);
        if (!noche && shaker[s]) this._ruido(t, 0.06, "highpass", 6500, 0.7, 0.035 + 0.04 * r.tn, 0.004);
        if (arpe[s] && Math.random() < (noche ? 0.5 : 0.85)) this._arpegio(t, (s % 4 === 0 ? 0.075 : 0.05) * (noche ? 0.7 : 1));
        // Un respiro de aire cada compás, que se abre con la tensión.
        if (s === 12 && !noche) this._ruido(t, 1.6, "bandpass", 900 + 1500 * r.tn, 0.8, 0.02, 0.6, this.envioRev);
        if (this.especie === "cianobacterias") this._ciano(t, this._paso, noche);
        this._proximoPaso += semi;
      }
    }

    // Cianobacterias: el acento del heterocisto cada 9 pasos, la espiral de quintas y las burbujas.
    _ciano(t, paso, noche) {
      if (paso % 9 === 0) {
        // Espiral de quintas: cada acento sube una quinta (3/2), plegada a una octava y media.
        let r = Math.pow(1.5, this._espiral++ % 5);
        while (r > 3) r /= 2;
        this._campana(t, RAIZ * 2 * r * (noche ? 0.5 : 1), 0.05, 2.2);
      }
      if (!noche && Math.random() < Math.min(0.5, 0.12 * this.burbujas)) {
        const f = RAIZ * PENTA[Math.floor(Math.random() * 5)] * 16;
        this._nota(t, f, { tipo: "sine", vol: 0.025, caida: 0.18, destino: [this.maestro, this.envioRev] });
      }
    }

    // ---------------------------------------------------------------- eventos del mundo
    _tonoAcorde(oct) {
      const a = ACORDES[this._acorde || "I"];
      return RAIZ * a[Math.floor(Math.random() * a.length)] * (oct || 1);
    }

    medicion() {   // medir: un cristal, la quinta y la octava juntas
      if (!this.activo) return;
      const t = this.ctx.currentTime + 0.01;
      this._campana(t, RAIZ * 12, 0.09, 1.4);
      this._campana(t + 0.04, RAIZ * 8, 0.07, 1.8);
      this._ruido(t, 0.01, "highpass", 4000, 0.7, 0.12);
    }

    lecturaRuidosa() {   // leer u observar: unas gotas suaves de la escala, arriba
      if (!this.activo) return;
      const t = this.ctx.currentTime;
      for (let i = 0; i < 3; i++) this._campana(t + 0.1 + Math.random() * 1.2, RAIZ * PENTA[Math.floor(Math.random() * 5)] * 8, 0.035, 1.2);
    }

    despertar() {   // el agente se despierta: el acorde subiendo, como una campana
      if (!this.activo) return;
      const t = this.ctx.currentTime + 0.01, a = ACORDES[this._acorde || "I"];
      a.slice(1).forEach((r, i) => this._campana(t + i * 0.14, RAIZ * r * 2, 0.06, 2.2));
    }

    regla() {   // una regla actúa: un golpe de madera afinado
      if (!this.activo) return;
      const t = this.ctx.currentTime + 0.01, f = this._tonoAcorde(4);
      this._ruido(t, 0.06, "bandpass", f, 14, 0.18);
      this._nota(t, f, { tipo: "sine", vol: 0.05, caida: 0.15 });
    }

    nacimiento(sexual) {   // una campana alta; si nació de un efipio, dos (la mezcla de los padres)
      if (!this.activo) return;
      const t = this.ctx.currentTime + 0.02, f = this._tonoAcorde(4);
      this._campana(t, f, 0.06, 3);
      if (sexual) this._campana(t + 0.18, f * 3 / 2, 0.05, 3);
    }

    efipio() {   // un efipio: una quinta grave y quieta, que queda en el fondo
      if (!this.activo) return;
      const t = this.ctx.currentTime + 0.02;
      this._nota(t, RAIZ, { tipo: "sine", vol: 0.08, ataque: 0.3, caida: 3.5, destino: [this.maestro, this.envioRev] });
      this._nota(t + 0.2, RAIZ * 3 / 2, { tipo: "sine", vol: 0.06, ataque: 0.3, caida: 3.5, destino: [this.maestro, this.envioRev] });
    }

    muerte() {   // una nota grave que se apaga despacio
      if (!this.activo) return;
      const t = this.ctx.currentTime + 0.01, f = RAIZ * ACORDES[this._acorde || "I"][0];
      this._nota(t, f, { tipo: "triangle", vol: 0.12, ataque: 0.05, caida: 6, armonico: 2, destino: [this.maestro, this.envioRev] });
    }
  }

  SCV.Sonido = Sonido;
  SCV.ACORDES = ACORDES;
  SCV.euclides = euclides;
  if (typeof module !== "undefined") module.exports = SCV;
})(typeof globalThis !== "undefined" ? globalThis : this);
