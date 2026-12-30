// Cambiar de mundo con las mismas partículas: cada mundo trae otras capas (la hidra, las Chlorella;
// Microcystis, la toxina). Antes, las partículas viejas apuntaban a capas que ya no estaban y el
// visor se congelaba. Uso: node tests/visor_cambio_humo.js a.jsonl b.jsonl ...
const fs = require("fs");
const path = require("path");
const visor = path.join(__dirname, "..", "scavengers", "visor");
const SCV = require(path.join(visor, "datos.js"));
require(path.join(visor, "particulas.js"));
require(path.join(visor, "escena.js"));
require(path.join(visor, "dibujo.js"));
const part = new SCV.Particulas(3000);
const archivos = process.argv.slice(2);
for (const a of [...archivos, ...archivos.slice().reverse()]) {
  const p = new SCV.Partida();
  p.agregarTexto(fs.readFileSync(a, "utf8"));
  part.preparar(p, p.ultimoTick - 1);
  for (let i = 0; i < 20; i++) part.paso(0.1, i * 0.1);
  const buf = new Float32Array(7 * 3000);
  const n = part.puntos(SCV.proyector(null, p.lado), buf, 0);
  if (!buf.slice(0, 7 * n).every(Number.isFinite)) throw new Error("puntos raros en " + a);
}
console.log(JSON.stringify({ cambios: 2 * archivos.length }));
