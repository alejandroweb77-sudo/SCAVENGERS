// Prueba de humo del visor, sin navegador: carga una partida del emisor y
// dibuja varios cuadros en un canvas falso. Falla si algo tira un error.
// Uso: node tests/visor_humo.js archivo.jsonl
const fs = require("fs");
const path = require("path");
const visor = path.join(__dirname, "..", "scavengers", "visor");
const SCV = require(path.join(visor, "datos.js"));
require(path.join(visor, "particulas.js"));
require(path.join(visor, "escena.js"));
require(path.join(visor, "dibujo.js"));
require(path.join(visor, "sonido.js"));

function ctxFalso() {
  const llamadas = { fillText: 0, arc: 0 };
  const gradiente = { addColorStop() {} };
  const ctx = new Proxy({}, {
    get(o, k) {
      if (k in o) return o[k];
      if (k === "measureText") return (s) => ({ width: String(s).length * 9 });
      if (k === "createRadialGradient" || k === "createLinearGradient") return () => gradiente;
      return (...args) => { if (k in llamadas) llamadas[k]++; return undefined; };
    },
    set(o, k, v) { o[k] = v; return true; },
  });
  return { ctx, llamadas };
}

const p = new SCV.Partida();
const n = p.agregarTexto(fs.readFileSync(process.argv[2], "utf8"));
if (!p.inicio) throw new Error("sin línea de inicio");
if (!p.tieneMovimiento()) throw new Error("sin movimiento");
const { ctx, llamadas } = ctxFalso();
const sonido = new SCV.Sonido();   // sin Web Audio en Node: no debe romper nada
sonido.actualizar(null); sonido.medicion(); sonido.despertar(); sonido.regla();
const ticks = [];
for (let i = 0; i <= 10; i++) ticks.push(p.primerTick + ((p.ultimoTick - p.primerTick) * i) / 10);
for (const t of ticks) {
  SCV.dibujar(ctx, p, t, { ahora: t / 60, vivo: false, sonido: false, ayuda: "x" });
  SCV.dibujar(ctx, p, t, { ahora: t / 60, camara: { theta: t, phi: 0.3 + (t % 1), zoom: 0.6 + (t % 2) } });
  SCV.dibujar(ctx, p, t + 0.5, { ahora: t / 60, vivo: true });
}
// Colonia: una pista por criatura, la lupa puede seguir a cualquiera y cada una tiene su tono.
const ids = p.idsEn(p.ultimoTick);
if (!ids.length) throw new Error("sin criaturas al final");
for (const c of ids) {
  if (!p.pos(p.ultimoTick, c)) throw new Error("sin posición de la criatura " + c);
  SCV.dibujar(ctx, p, p.ultimoTick, { ahora: 3, elegida: c });
}
if (ids.length > 1 && SCV.tonoCriatura(p, ids[0], 0) === SCV.tonoCriatura(p, ids[1], 1))
  throw new Error("dos criaturas con el mismo tono");
// Relieve: la altura del fondo se interpola entre celdas y las curvas de nivel salen cerradas o de borde a borde.
if (p.relieve) {
  const h = p.alturaFondo(10.5, 20.5), r = p.relieve;
  if (!(h >= r.min - 1e-6 && h <= r.max + 1e-6)) throw new Error("altura del fondo rara: " + h);
  if (!SCV.curvasDeNivel(p, 2).some((c) => c.segs.length > 0)) throw new Error("sin curvas de nivel");
}
// Partículas: nacen según cuánto hay de cada capa, con las capas que traiga el registro.
const part = new SCV.Particulas(3000);
part.preparar(p, p.ultimoTick);
for (let i = 0; i < 30; i++) part.paso(0.1, i * 0.1);
if (!(part.activas > 100)) throw new Error("muy pocas partículas: " + part.activas);
const buf = new Float32Array(7 * 3000);
const np = part.puntos(SCV.proyector(null, p.lado), buf, 0);
if (np < 100 || !buf.slice(0, 7 * np).every(Number.isFinite)) throw new Error("puntos raros");
SCV.dibujar(ctx, p, p.ultimoTick, { ahora: 2, particulas: part, lupa: { x: 3, y: 4 } });
// Inversa de la cámara: de la pantalla a la celda.
const pr = SCV.proyector({ theta: 1.1, phi: 0.7, zoom: 1.3 }, p.lado), q = pr(10.5, 20.5, 0), c = pr.invertir(q.x, q.y);
if (Math.abs(c.x - 10.5) > 1e-6 || Math.abs(c.y - 20.5) > 1e-6) throw new Error("la inversa no vuelve: " + JSON.stringify(c));

// Mundo en vivo: recortar lo viejo no rompe nada.
p.recortar(Math.floor((p.primerTick + p.ultimoTick) / 2));
SCV.dibujar(ctx, p, p.ultimoTick, { ahora: 1, vivo: true });
const r = SCV.ritmo(p.estEn(p.ultimoTick));
if (!(r.bpm >= 32 && r.bpm <= 120 && r.cents >= 0)) throw new Error("ritmo raro: " + JSON.stringify(r));
// La cámara: quieta, no gira; pasados `cada` segundos sin tocarla, va sola a otro ángulo.
const cam = new SCV.Camara(77);
const a0 = Object.assign({}, cam.actualizar(10));
if (cam.actualizar(70).theta !== a0.theta) throw new Error("la cámara giró antes de tiempo");
cam.actualizar(78);
const a1 = Object.assign({}, cam.actualizar(78 + 20));
if (Math.abs(a1.theta - a0.theta) < Math.PI / 3 - 1e-6) throw new Error("la cámara no giró sola");
cam.girar(50, 0, 100);   // el mouse la toca: espera otros 77 s
if (cam.actualizar(150).theta !== cam.actualizar(170).theta) throw new Error("giró aunque la tocaron hace poco");
const inc = SCV.incertidumbre(p, p.ultimoTick);
if (!(inc.sigma > 0 && inc.sigma < 6)) throw new Error("incertidumbre rara: " + inc.sigma);
if (llamadas.fillText < 50 || llamadas.arc < 100) throw new Error("dibujó muy poco: " + JSON.stringify(llamadas));
console.log(JSON.stringify({ relieve: !!p.relieve, criaturas: p.criaturas, ids: ids.length, efipios: p.efipiosEn(p.ultimoTick).length, capas: p.capas.map((c) => c.nombre), particulas: part.activas, lineas: n, despertares: p.despertares.length, lecturas: p.lecturas.length, cuadros: ticks.length * 2 + 1, ...llamadas }));
