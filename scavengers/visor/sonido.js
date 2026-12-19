// SCAVENGERS · visor: paisaje sonoro generativo con Web Audio.
// - Un colchón (raíz y quinta graves, viento filtrado) que sigue a la tensión:
//   con más tensión se abre el filtro, sube el viento y aparece una segunda menor.
// - Un acorde en cada despertar del agente, en la tonalidad de la zona del mundo
//   (seguro: C mayor; riesgo: A menor; colapso: F♯ disminuido, en el círculo de quintas).
// - Una campanita cuando actúa una regla o el agente, y un tono que cae si muere la criatura.
(function (g) {
  "use strict";
  const SCV = g.SCV || (g.SCV = {});

  const INTERVALOS = { mayor: [0, 4, 7, 12, 16], menor: [0, 3, 7, 12, 15], disminuido: [0, 3, 6, 12, 15] };
  const semitono = (indiceQuintas) => (indiceQuintas * 7) % 12;
  const frec = (base, semis) => base * Math.pow(2, semis / 12);

  class Sonido {
    constructor() {
      this.ctx = null; this.activo = false; this.silencio = false;
      this._ultimo = { indice: -1, tn: -1 }; this._ultimaCampana = 0;
    }

    iniciar() {
      if (this.ctx) { if (this.ctx.state === "suspended") this.ctx.resume(); return this.ctx.state !== "suspended"; }
      const AC = g.AudioContext || g.webkitAudioContext;
      if (!AC) return false;
      const ctx = (this.ctx = new AC());
      const t = ctx.currentTime;

      this.maestro = ctx.createGain(); this.maestro.gain.setValueAtTime(0, t);
      this.maestro.gain.linearRampToValueAtTime(this.silencio ? 0 : 0.7, t + 4);
      const comp = ctx.createDynamicsCompressor(); comp.threshold.value = -18; comp.ratio.value = 3;
      this.maestro.connect(comp).connect(ctx.destination);

      // Espacio: dos retardos realimentados con un filtro (un "reverb" barato y tibio).
      this.espacio = ctx.createGain(); this.espacio.gain.value = 0.55;
      for (const [d, fb] of [[0.37, 0.55], [0.53, 0.5]]) {
        const r = ctx.createDelay(2); r.delayTime.value = d;
        const f = ctx.createBiquadFilter(); f.type = "lowpass"; f.frequency.value = 2200;
        const re = ctx.createGain(); re.gain.value = fb;
        this.espacio.connect(r); r.connect(f); f.connect(re); re.connect(r); f.connect(this.maestro);
      }

      // Colchón.
      this.filtro = ctx.createBiquadFilter(); this.filtro.type = "lowpass"; this.filtro.frequency.value = 300; this.filtro.Q.value = 2;
      this.cama = ctx.createGain(); this.cama.gain.value = 0.22;
      this.filtro.connect(this.cama); this.cama.connect(this.maestro); this.cama.connect(this.espacio);
      const lfo = ctx.createOscillator(); lfo.frequency.value = 0.06;
      this.lfoProf = ctx.createGain(); this.lfoProf.gain.value = 120;
      lfo.connect(this.lfoProf).connect(this.filtro.frequency); lfo.start();
      this.lfo = lfo;
      this.voces = [["triangle", 0, 0.5], ["sine", 7, 0.32], ["sine", 12, 0.18], ["sine", 13, 0]].map(([tipo, semis, vol]) => {
        const o = ctx.createOscillator(); o.type = tipo;
        const gn = ctx.createGain(); gn.gain.value = vol;
        o.connect(gn).connect(this.filtro); o.start();
        return { o, g: gn, semis, vol };
      });
      this.voces[1].o.detune.value = 4; this.voces[2].o.detune.value = -5;

      // Viento: ruido filtrado.
      const largo = 2 * ctx.sampleRate, buf = ctx.createBuffer(1, largo, ctx.sampleRate), datos = buf.getChannelData(0);
      let ult = 0;
      for (let i = 0; i < largo; i++) { ult = 0.985 * ult + 0.015 * (Math.random() * 2 - 1); datos[i] = ult * 6; }
      const ruido = ctx.createBufferSource(); ruido.buffer = buf; ruido.loop = true;
      this.vientoF = ctx.createBiquadFilter(); this.vientoF.type = "bandpass"; this.vientoF.frequency.value = 500; this.vientoF.Q.value = 0.8;
      this.viento = ctx.createGain(); this.viento.gain.value = 0.02;
      ruido.connect(this.vientoF).connect(this.viento).connect(this.maestro); ruido.start();

      this.activo = true;
      return ctx.state !== "suspended";
    }

    alternarSilencio() {
      this.silencio = !this.silencio;
      if (this.ctx) this.maestro.gain.setTargetAtTime(this.silencio ? 0 : 0.7, this.ctx.currentTime, 0.3);
      return this.silencio;
    }

    // Llamar seguido (unas veces por segundo) con el estado actual.
    actualizar(est) {
      if (!this.activo || !est) return;
      const ton = SCV.tonalidad(est);
      const tn = Math.min(1, Math.max(0, est.D / 0.3));
      const ctx = this.ctx, t = ctx.currentTime;
      if (ton.indice !== this._ultimo.indice) {
        const raiz = frec(65.41, semitono(ton.indice) > 6 ? semitono(ton.indice) - 12 : semitono(ton.indice)); // cerca de C2
        for (const v of this.voces) {
          let s = v.semis;
          if (v.semis === 12 && ton.calidad !== "mayor") s = 15;   // la décima menor tiñe el colchón
          v.o.frequency.setTargetAtTime(frec(raiz, s), t, 3);
        }
        this._ultimo.indice = ton.indice;
      }
      if (Math.abs(tn - this._ultimo.tn) > 0.01) {
        this.filtro.frequency.setTargetAtTime(240 + 1500 * tn * tn + 200 * tn, t, 2);
        this.lfoProf.gain.setTargetAtTime(80 + 500 * tn, t, 2);
        this.lfo.frequency.setTargetAtTime(0.05 + 0.5 * tn, t, 2);
        this.voces[3].g.gain.setTargetAtTime(tn > 0.3 ? 0.12 * (tn - 0.3) : 0, t, 3);
        this.viento.gain.setTargetAtTime(0.015 + 0.08 * tn, t, 2);
        this.vientoF.frequency.setTargetAtTime(400 + 900 * tn, t, 2);
        this._ultimo.tn = tn;
      }
    }

    // El acorde de un despertar.
    acorde(est) {
      if (!this.activo) return null;
      const ton = SCV.tonalidad(est);
      const ctx = this.ctx, t0 = ctx.currentTime + 0.05;
      const raiz = frec(261.63, semitono(ton.indice) > 6 ? semitono(ton.indice) - 12 : semitono(ton.indice));
      INTERVALOS[ton.calidad].forEach((s, i) => {
        const t = t0 + i * 0.14;
        const gn = ctx.createGain();
        gn.gain.setValueAtTime(0, t);
        gn.gain.linearRampToValueAtTime(0.07 / (1 + i * 0.25), t + 1.4);
        gn.gain.setTargetAtTime(0, t + 2.6, 1.8);
        for (const [tipo, det] of [["sine", -6], ["triangle", 6]]) {
          const o = ctx.createOscillator(); o.type = tipo; o.frequency.value = frec(raiz, s); o.detune.value = det;
          o.connect(gn); o.start(t); o.stop(t + 12);
        }
        gn.connect(this.maestro); gn.connect(this.espacio);
      });
      return ton;
    }

    campana(esRegla) {
      if (!this.activo) return;
      const ahora = this.ctx.currentTime;
      if (ahora - this._ultimaCampana < 0.6) return;
      this._ultimaCampana = ahora;
      const base = frec(523.25, semitono(Math.max(0, this._ultimo.indice)) + (esRegla ? 7 : 12));
      const gn = this.ctx.createGain();
      gn.gain.setValueAtTime(0, ahora); gn.gain.linearRampToValueAtTime(0.035, ahora + 0.01);
      gn.gain.setTargetAtTime(0, ahora + 0.02, 0.7);
      for (const m of [1, 2.76]) {
        const o = this.ctx.createOscillator(); o.frequency.value = base * m; o.connect(gn); o.start(ahora); o.stop(ahora + 4);
      }
      gn.connect(this.maestro); gn.connect(this.espacio);
    }

    muerte() {
      if (!this.activo) return;
      const t = this.ctx.currentTime, o = this.ctx.createOscillator(), gn = this.ctx.createGain();
      o.type = "sine"; o.frequency.setValueAtTime(220, t); o.frequency.exponentialRampToValueAtTime(55, t + 6);
      gn.gain.setValueAtTime(0, t); gn.gain.linearRampToValueAtTime(0.12, t + 0.5); gn.gain.setTargetAtTime(0, t + 3, 1.5);
      o.connect(gn); gn.connect(this.maestro); gn.connect(this.espacio); o.start(t); o.stop(t + 10);
    }
  }

  SCV.Sonido = Sonido;
  if (typeof module !== "undefined") module.exports = SCV;
})(typeof globalThis !== "undefined" ? globalThis : this);
