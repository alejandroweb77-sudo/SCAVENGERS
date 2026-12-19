// SCAVENGERS · visor: sonido generativo con Web Audio, sin tonalidad ni melodía.
//
// - Zumbido: un grave fijo que se desafina y se vuelve áspero con la tensión.
// - Pulso: percusión y ruido filtrado, cuyo tempo sigue a la tensión (lento y
//   ralo en zona segura, más rápido y denso en riesgo y colapso).
// - Medición: un clic seco, tipo contador Geiger, cuando el agente mide exacto y
//   la nube colapsa; un chisporroteo suave con las lecturas con ruido. De fondo,
//   clics sueltos cada vez más seguidos con la tensión.
// - Acentos percusivos (no acordes) cuando el agente se despierta o dispara una regla.
(function (g) {
  "use strict";
  const SCV = g.SCV || (g.SCV = {});
  const FUNDAMENTAL = 41.2;   // Hz: un grave sin tonalidad que importe

  class Sonido {
    constructor() {
      this.ctx = null; this.activo = false; this.silencio = false;
      this.r = { tn: 0, bpm: 32, cents: 3, zona: "s" };
      this._proximoPulso = 0; this._paso = 0; this._proximoClic = 0;
    }

    iniciar() {
      if (this.ctx) { if (this.ctx.state === "suspended") this.ctx.resume(); return this.ctx.state !== "suspended"; }
      const AC = g.AudioContext || g.webkitAudioContext;
      if (!AC) return false;
      // iPhone: que suene aunque esté la llave de silencio (Safari 16.4+).
      try { if (g.navigator && g.navigator.audioSession) g.navigator.audioSession.type = "playback"; } catch (_) { /* nada */ }
      const ctx = (this.ctx = new AC());
      // iPhone: Safari solo destraba el audio si suena algo dentro del toque. Un instante de silencio alcanza.
      try {
        const vacio = ctx.createBufferSource();
        vacio.buffer = ctx.createBuffer(1, 1, 22050); vacio.connect(ctx.destination); vacio.start(0);
        if (ctx.state === "suspended") ctx.resume();
      } catch (_) { /* nada */ }
      const t = ctx.currentTime;

      this.maestro = ctx.createGain(); this.maestro.gain.setValueAtTime(0, t);
      this.maestro.gain.linearRampToValueAtTime(this.silencio ? 0 : 0.8, t + 4);
      const comp = ctx.createDynamicsCompressor(); comp.threshold.value = -16; comp.ratio.value = 4;
      this.maestro.connect(comp).connect(ctx.destination);

      // Ruido blanco compartido.
      const largo = ctx.sampleRate, buf = ctx.createBuffer(1, largo, ctx.sampleRate), d = buf.getChannelData(0);
      for (let i = 0; i < largo; i++) d[i] = Math.random() * 2 - 1;
      this.ruido = buf;

      // Zumbido: tres osciladores alrededor de la fundamental, una saturación que
      // agrega aspereza y un filtro. La tensión los separa (desafina) y abre todo.
      this.aspereza = ctx.createWaveShaper(); this._curva(0);
      this.filtroZ = ctx.createBiquadFilter(); this.filtroZ.type = "lowpass"; this.filtroZ.frequency.value = 160; this.filtroZ.Q.value = 0.7;
      this.zumbido = ctx.createGain(); this.zumbido.gain.value = 0.32;
      this.aspereza.connect(this.filtroZ).connect(this.zumbido).connect(this.maestro);
      this.osc = [["sine", 1, 0.6], ["triangle", 1, 0.35], ["sawtooth", 2, 0.08]].map(([tipo, mult, vol]) => {
        const o = ctx.createOscillator(); o.type = tipo; o.frequency.value = FUNDAMENTAL * mult;
        const gn = ctx.createGain(); gn.gain.value = vol;
        o.connect(gn).connect(this.aspereza); o.start();
        return o;
      });
      // Batido lento del volumen, que se acelera con la tensión.
      const lfo = ctx.createOscillator(); lfo.frequency.value = 0.08;
      this.lfoProf = ctx.createGain(); this.lfoProf.gain.value = 0.06;
      lfo.connect(this.lfoProf).connect(this.zumbido.gain); lfo.start();
      this.lfo = lfo;

      this._proximoPulso = ctx.currentTime + 0.5;
      this._proximoClic = ctx.currentTime + 1;
      this._reloj = setInterval(() => this._programar(), 50);
      this.activo = true;
      return ctx.state !== "suspended";
    }

    _curva(k) {   // saturación suave: k = 0 limpia, k = 1 áspera
      const n = 512, c = new Float32Array(n), a = 1 + k * 18;
      for (let i = 0; i < n; i++) { const x = (i / (n - 1)) * 2 - 1; c[i] = Math.tanh(a * x) / Math.tanh(a); }
      this.aspereza.curve = c;
    }

    alternarSilencio() {
      this.silencio = !this.silencio;
      if (this.ctx) this.maestro.gain.setTargetAtTime(this.silencio ? 0 : 0.8, this.ctx.currentTime, 0.3);
      return this.silencio;
    }

    // Llamar unas veces por segundo con el estado actual.
    actualizar(est) {
      if (!this.activo || !est) return;
      const r = SCV.ritmo(est), t = this.ctx.currentTime;
      if (Math.abs(r.tn - this.r.tn) > 0.01 || r.zona !== this.r.zona) {
        this.osc[0].detune.setTargetAtTime(-r.cents, t, 3);
        this.osc[1].detune.setTargetAtTime(r.cents * 0.7, t, 3);
        this.osc[2].detune.setTargetAtTime(r.cents * 1.6, t, 3);
        this.filtroZ.frequency.setTargetAtTime(140 + 900 * r.tn * r.tn, t, 2);
        this.lfo.frequency.setTargetAtTime(0.08 + 2.5 * r.tn * r.tn, t, 2);
        this.lfoProf.gain.setTargetAtTime(0.04 + 0.12 * r.tn, t, 2);
        if (Math.abs(r.tn - this.r.tn) > 0.05) this._curva(r.tn);
      }
      this.r = r;
    }

    // ---------------------------------------------------------------- piezas sueltas
    _ruido(t, dur, filtro, frec, q, vol, ataque) {
      const ctx = this.ctx, s = ctx.createBufferSource(); s.buffer = this.ruido;
      s.playbackRate.value = 0.8 + Math.random() * 0.4;
      const f = ctx.createBiquadFilter(); f.type = filtro; f.frequency.value = frec; f.Q.value = q;
      const gn = ctx.createGain();
      gn.gain.setValueAtTime(0, t); gn.gain.linearRampToValueAtTime(vol, t + (ataque || 0.002));
      gn.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      s.connect(f).connect(gn).connect(this.maestro);
      s.start(t, Math.random() * 0.5); s.stop(t + dur + 0.05);
    }

    _golpe(t, de, a, dur, vol) {   // tambor grave: un seno que cae de frecuencia
      const ctx = this.ctx, o = ctx.createOscillator(), gn = ctx.createGain();
      o.frequency.setValueAtTime(de, t); o.frequency.exponentialRampToValueAtTime(a, t + dur * 0.8);
      gn.gain.setValueAtTime(0, t); gn.gain.linearRampToValueAtTime(vol, t + 0.004);
      gn.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      o.connect(gn).connect(this.maestro); o.start(t); o.stop(t + dur + 0.05);
    }

    clic(t, vol) { this._ruido(t || this.ctx.currentTime, 0.012, "highpass", 2500, 0.7, vol || 0.5); }

    // El pulso, programado un poco por adelantado con el reloj del audio.
    _programar() {
      if (!this.activo) return;
      const ctx = this.ctx, hasta = ctx.currentTime + 0.2, r = this.r;
      while (this._proximoPulso < hasta) {
        const t = this._proximoPulso, negra = 60 / r.bpm, paso = this._paso++ % 4;
        // 4 semicorcheas por pulso: el golpe en la primera; el resto aparece con la tensión.
        if (paso === 0) {
          this._golpe(t, 95, 38, 0.5, 0.28 + 0.2 * r.tn);
          this._ruido(t, 0.9 + 0.6 * (1 - r.tn), "lowpass", 400 + 900 * r.tn, 0.5, 0.05, 0.08);   // respiro de ruido
        } else if (paso === 2 && r.tn > 0.15) {
          this._ruido(t, 0.05, "bandpass", 3200, 2, 0.05 + 0.12 * r.tn);
        } else if (r.zona !== "s" && Math.random() < r.tn * 0.7) {
          this._ruido(t, 0.03, "highpass", 5000, 0.7, 0.04 + 0.06 * r.tn);
        }
        if (r.zona === "c" && paso === 3 && Math.random() < 0.5) this._golpe(t, 70, 45, 0.25, 0.18);
        this._proximoPulso += negra / 4;
      }
      // Fondo de contador Geiger: clics al azar, más seguidos con más tensión.
      while (this._proximoClic < hasta) {
        this.clic(this._proximoClic, 0.08 + 0.12 * r.tn);
        const tasa = 0.25 + 7 * r.tn * r.tn;    // clics por segundo
        this._proximoClic += -Math.log(1 - Math.random()) / tasa;
      }
    }

    // ---------------------------------------------------------------- eventos del mundo
    medicion() {   // medir: un clic seco y fuerte, y la nube que colapsa
      if (!this.activo) return;
      const t = this.ctx.currentTime + 0.01;
      this.clic(t, 0.9); this.clic(t + 0.03, 0.5);
      this._golpe(t, 1800, 300, 0.06, 0.12);
    }

    lecturaRuidosa() {   // leer u observar: chisporroteo suave
      if (!this.activo) return;
      const t = this.ctx.currentTime;
      for (let i = 0; i < 9; i++) this.clic(t + Math.random() * 1.2, 0.08 + Math.random() * 0.1);
    }

    despertar() {   // acento: golpe grave y un roce metálico
      if (!this.activo) return;
      const t = this.ctx.currentTime + 0.01;
      this._golpe(t, 140, 45, 0.9, 0.45);
      this._ruido(t + 0.02, 0.6, "bandpass", 1900, 6, 0.12, 0.01);
      this.lecturaRuidosa();
    }

    regla() {   // acento corto, de madera
      if (!this.activo) return;
      const t = this.ctx.currentTime + 0.01;
      this._ruido(t, 0.04, "bandpass", 1200, 8, 0.25);
      this._golpe(t, 600, 420, 0.05, 0.08);
    }

    muerte() {   // el pulso se pierde en un golpe largo y ruido que baja
      if (!this.activo) return;
      const t = this.ctx.currentTime + 0.01;
      this._golpe(t, 60, 25, 4, 0.5);
      this._ruido(t, 5, "lowpass", 300, 0.5, 0.15, 1);
    }
  }

  SCV.Sonido = Sonido;
  if (typeof module !== "undefined") module.exports = SCV;
})(typeof globalThis !== "undefined" ? globalThis : this);
