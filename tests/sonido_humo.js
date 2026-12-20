// Prueba de humo de la música, sin navegador: un AudioContext falso que anota cada nota.
// Falla si algo tira un error, si la música no programa notas o si una nota de los pads o del
// arpegio no es una razón simple de la fundamental (afinación justa).
// Uso: node tests/sonido_humo.js
const path = require("path");
const visor = path.join(__dirname, "..", "scavengers", "visor");
const SCV = require(path.join(visor, "datos.js"));
require(path.join(visor, "particulas.js"));
require(path.join(visor, "escena.js"));
require(path.join(visor, "dibujo.js"));
require(path.join(visor, "sonido.js"));

const notas = [];
class Param {
  constructor(v) { this.value = v; }
  setValueAtTime(v) { this.value = v; return this; }
  linearRampToValueAtTime() { return this; }
  exponentialRampToValueAtTime(v) { if (!(v > 0)) throw new Error("rampa exponencial a " + v); return this; }
  setTargetAtTime() { return this; }
  cancelScheduledValues() { return this; }
}
class Nodo {
  constructor() { this.salidas = []; }
  connect(n) { this.salidas.push(n); return n; }
}
class Osc extends Nodo {
  constructor() { super(); this.frequency = new Param(440); this.detune = new Param(0); this.type = "sine"; }
  start(t) { notas.push({ t, f: this.frequency.value, tipo: this.type }); }
  stop() {}
}
class Ctx {
  constructor() { this.currentTime = 0; this.sampleRate = 8000; this.state = "running"; this.destination = new Nodo(); }
  resume() {}
  createGain() { const n = new Nodo(); n.gain = new Param(1); return n; }
  createOscillator() { return new Osc(); }
  createBiquadFilter() { const n = new Nodo(); n.frequency = new Param(1000); n.Q = new Param(1); return n; }
  createDynamicsCompressor() { const n = new Nodo(); for (const k of ["threshold", "knee", "ratio", "attack", "release"]) n[k] = new Param(0); return n; }
  createConvolver() { return new Nodo(); }
  createDelay() { const n = new Nodo(); n.delayTime = new Param(0); return n; }
  createBuffer(c, n) { const d = Array.from({ length: c }, () => new Float32Array(n)); return { getChannelData: (i) => d[i] }; }
  createBufferSource() { const n = new Nodo(); n.playbackRate = new Param(1); n.start = () => {}; n.stop = () => {}; return n; }
}
global.AudioContext = Ctx;
global.setInterval = () => 0;

const s = new SCV.Sonido();
if (!s.iniciar()) throw new Error("no arrancó");
const est = (D, luz, zona) => ({ D, luz, z: { temperatura: zona } });
for (const [D, luz, zona, seg] of [[0.02, 1, "s", 40], [0.15, 1, "r", 30], [0.28, 1, "c", 30], [0.03, 0, "s", 40]]) {
  s.actualizar(est(D, luz, zona));
  for (let i = 0; i < seg * 20; i++) { s.ctx.currentTime += 0.05; s._programar(); }
  s.medicion(); s.lecturaRuidosa(); s.despertar(); s.regla(); s.nacimiento(true); s.efipio(); s.muerte();
}
// Cada ecosistema con su música: las cianobacterias con burbujas, Microcystis con la toxina.
const porMundo = {};
for (const especie of ["fijo", "cianobacterias", "microcystis", "pulgas"]) {
  s.especie = especie;
  const antes = notas.length;
  for (const [D, zona] of [[0.05, "s"], [0.2, "r"], [0.3, "c"]]) {
    s.actualizar(Object.assign(est(D, 1, zona), { foto: [2, 3, 1], tox: [10, 40] }));
    for (let i = 0; i < 300; i++) { s.ctx.currentTime += 0.05; s._programar(); }
    s.despertar(); s.regla(); s.muerte(); s.nacimiento(false);
    // Todo lo que pasa suena: acciones, conductas, encuentros, zonas, perturbaciones...
    for (const accion of ["poner_comida", "ajustar_sal", "ajustar_temperatura", "luz", "limpiar", "cambiar_agua", "aireador", "tocar_suave", "otra"])
      s.evento("accion", { accion, delta: -1, origen: accion === "luz" ? "regla 2" : "agente", criatura: 2 });
    for (const modo of ["escapar", "dormir", "dormir_estres", "girar", "pausa"]) s.evento("modo", { id: 3, modo });
    for (const [tipo, datos] of [["encuentro", { a: 1, b: 4 }], ["cambio_de_zona", { detalle: "desechos → seguro" }],
      ["cambio_de_zona", { detalle: "oxigeno → riesgo" }], ["perturbacion", {}], ["efecto_listo", {}], ["reaparicion", { id: 2 }],
      ["eclosion", { id: 5 }], ["pensando", {}], ["leer", {}], ["medir", {}], ["reflexion", {}], ["desconocido", {}]])
      s.evento(tipo, datos);
    if (s._cola.length > 10) throw new Error("la cola de eventos no se recorta");
    for (let i = 0; i < 60; i++) { s.ctx.currentTime += 0.05; s._programar(); }
    if (s._cola.length) throw new Error("quedaron eventos sin sonar");
  }
  porMundo[especie] = notas.length - antes;
  if (!(porMundo[especie] > 100)) throw new Error("casi no suena en " + especie);
}
// El zumbido de fondo sigue a un evento de cada mundo.
s.especie = "fijo"; s.actualizar({ D: 0.02, luz: 0, z: {}, vivas: [true, true] });
if (s.zumbido !== 0.45) throw new Error("la hidra ambient no queda en su colchón mínimo de noche");
// La versión anterior quedó como estilo "broken beat": sin colchón de noche, batería entera.
if (s.siguienteEstilo() !== "broken beat") throw new Error("la hidra no tiene el estilo broken beat");
if (s.perfil.bateria !== 1 || s.perfil.pad !== 0.09) throw new Error("el broken beat no es la versión anterior");
s.actualizar({ D: 0.02, luz: 0, z: {}, vivas: [true, true] });
if (s.zumbido !== 0) throw new Error("el broken beat zumba de noche");
if (s.siguienteEstilo() !== "ambient" || s.perfil.bateria !== 0.5) throw new Error("no vuelve al ambient");
s.especie = "pulgas"; if (s.siguienteEstilo() !== null) throw new Error("las pulgas no tienen otro estilo");
s.especie = "fijo";
s.actualizar({ D: 0.02, luz: 1, z: {}, vivas: [true, true] });
if (s.zumbido !== 1) throw new Error("la hidra no zumba de día");
s.especie = "microcystis"; s.actualizar({ D: 0.02, luz: 1, z: {}, tox: [1, 2] });
if (!(s.zumbido < 0.1)) throw new Error("Microcystis zumba con el agua limpia");
s.especie = "cianobacterias"; s.actualizar({ D: 0.02, luz: 1, z: {}, foto: [1.5, 2] });
if (!(s.zumbido > 0.9)) throw new Error("la floración no zumba");
s.actualizar({ D: 0.02, luz: 0, z: {}, foto: [0, 0] });
if (!(s.zumbido >= 0.75)) throw new Error("en las cianobacterias el zumbido es la base: no se apaga");
// La base de los otros tres suena siempre, también de noche y sin eventos.
for (const especie of ["pulgas", "fijo", "microcystis"]) {
  s.especie = especie; s._cola = [];
  s.actualizar({ D: 0.0, luz: 0, z: {} });
  const antes = notas.length;
  for (let i = 0; i < 80; i++) { s.ctx.currentTime += 0.05; s._programar(); }
  if (!(notas.length - antes > 4)) throw new Error("sin base de fondo en " + especie);
}
s.especie = "pulgas"; s.amontonadas = 0; s.actualizar({ D: 0.02, luz: 1, z: {} });
if (s.zumbido !== 0) throw new Error("las pulgas zumban separadas");
// El pulso del panel late con las negras de la música.
const f = s.fase();
if (!(f >= 0 && f < 1)) throw new Error("fase del pulso rara: " + f);
const tempos = ["pulgas", "fijo", "cianobacterias", "microcystis"].map((m) => SCV.tempoMusica(SCV.ritmo(est(0.02, 1, "s")), m));
if (new Set(tempos).size !== 4) throw new Error("los ecosistemas tienen el mismo tempo: " + tempos);
if (!(Math.min(...tempos) >= 85)) throw new Error("tempo lento: " + tempos);   // la hidra es downtempo
const r = SCV.ritmo(est(0.02, 1, "s")), r2 = SCV.ritmo(est(0.3, 1, "c"));
if (r.bpm < 70 || r2.bpm > 105) throw new Error(`tempo fuera de 70–105: ${r.bpm}, ${r2.bpm}`);

// Afinación justa: cada nota de los pads (triangle, sawtooth) es RAIZ × p/q con q chico.
const simple = (x) => { for (let q = 1; q <= 48; q++) if (Math.abs(x * q - Math.round(x * q)) < 1e-6) return true; return false; };
const pads = notas.filter((n) => n.tipo === "triangle" || n.tipo === "sawtooth");
const raras = pads.filter((n) => !simple(n.f / 110));
if (!pads.length) throw new Error("sin notas");
if (raras.length) throw new Error("notas fuera de la afinación justa: " + raras.slice(0, 5).map((n) => n.f).join(", "));
const acordes = new Set(pads.map((n) => n.f)).size;
console.log(JSON.stringify({ notas: notas.length, pads: pads.length, alturas: acordes, bpm: [r.bpm, r2.bpm], tempos, porMundo }));
