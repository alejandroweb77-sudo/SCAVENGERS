// Prueba de humo del visor, sin navegador: carga una partida del emisor y
// dibuja varios cuadros en un canvas falso. Falla si algo tira un error.
// Uso: node tests/visor_humo.js archivo.jsonl
const fs = require("fs");
const path = require("path");
const visor = path.join(__dirname, "..", "scavengers", "visor");
const SCV = require(path.join(visor, "datos.js"));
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
const ticks = [];
for (let i = 0; i <= 10; i++) ticks.push(p.primerTick + ((p.ultimoTick - p.primerTick) * i) / 10);
for (const t of ticks) {
  SCV.dibujar(ctx, p, t, { ahora: t / 60, vivo: false, sonido: false, acorde: { t: 0, indice: 3 }, ayuda: "x" });
  SCV.dibujar(ctx, p, t + 0.5, { ahora: t / 60, vivo: true });
}
// Mundo en vivo: recortar lo viejo no rompe nada.
p.recortar(Math.floor((p.primerTick + p.ultimoTick) / 2));
SCV.dibujar(ctx, p, p.ultimoTick, { ahora: 1, vivo: true });
const est = p.estEn(p.ultimoTick);
const ton = SCV.tonalidad(est);
if (!SCV.QUINTAS.includes(ton.nombre.replace(/[m°]$/, ""))) throw new Error("tonalidad rara: " + ton.nombre);
if (llamadas.fillText < 50 || llamadas.arc < 100) throw new Error("dibujó muy poco: " + JSON.stringify(llamadas));
console.log(JSON.stringify({ lineas: n, despertares: p.despertares.length, cuadros: ticks.length * 2 + 1, ...llamadas }));
