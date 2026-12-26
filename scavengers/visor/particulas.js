// SCAVENGERS · visor: el mundo como un campo de partículas.
//
// Cada celda suelta un enjambre de puntos por cada variable que el registro trae
// por celda (comida, desechos, sal, temperatura y las que vengan: O2, NH3, pH...).
// Cuántos puntos y de qué color dicen cuánto hay; los puntos se alejan de donde
// hay mucho (siguen el gradiente) y van hacia donde algo está cambiando, así una
// ola de calor se ve como una ola de puntos que cruza el mundo.
//
// La simulación de los puntos corre en la CPU (es liviana y se puede probar sin
// navegador). El dibujo va por WebGL cuando hay (PuntosGL: decenas de miles de
// puntos con brillo aditivo) y, si no, por canvas 2D con menos puntos.
(function (g) {
  "use strict";
  const SCV = g.SCV || (g.SCV = {});
  const acotar = (v, a, b) => (v < a ? a : v > b ? b : v);

  // Cómo se ve cada capa conocida: color (o rampa), porción de puntos, valor típico y altura.
  const ESTILO = {
    desechos: { color: "#c8805c", parte: 0.22, tipico: 0.2, z: [0.0, 0.35], tam: 2.2 },
    comida: { color: "#3fd6c8", parte: 0.38, tipico: 0.45, z: [0.2, 1.9], tam: 2.0 },
    sal: { color: "#8fb3ff", parte: 0.14, tipico: 0.45, z: [1.7, 3.3], tam: 1.6 },
    temperatura: { rampa: ["#4f7bff", "#ffb347", "#ff3d6e"], tramos: [0.25, 0.5, 0.7], parte: 0.16, tipico: 0.4, z: [3.4, 5.8], tam: 1.7, sube: 0.25 },
    o2: { color: "#b8f2ff", parte: 0.12, tipico: 0.5, tam: 1.5 },
    oxigeno: { color: "#b8f2ff", parte: 0.12, tipico: 0.5, tam: 1.5 },
    nh3: { color: "#e6ff6a", parte: 0.1, tipico: 0.2, tam: 1.8 },
    no2: { color: "#ff9ef0", parte: 0.1, tipico: 0.2, tam: 1.8 },
    no3: { color: "#c49bff", parte: 0.1, tipico: 0.3, tam: 1.8 },
    ph: { rampa: ["#ff6a6a", "#7dffcf", "#6a8cff"], tramos: [0.3, 0.5, 0.7], parte: 0.1, tipico: 0.5, tam: 1.5 },
    // Microcistina: verde ácido, baja, pegada al agua de la orilla donde se junta.
    toxina: { rampa: ["#9dff3d", "#d4ff3d", "#ff3df0"], tramos: [0.2, 0.48, 0.9], parte: 0.16, tipico: 0.12, z: [0.1, 0.9], tam: 2.3 },
    // Las dos Chlorella libres del mundo de la hidra: verde pasto y verde limón, abajo como las algas.
    chlorella_vulgaris: { color: "#58d66a", parte: 0.2, tipico: 0.3, z: [0.2, 1.6], tam: 1.8 },
    chlorella_sorokiniana: { color: "#d2ef4a", parte: 0.16, tipico: 0.3, z: [0.2, 1.6], tam: 1.8 },
  };
  const COLORES_LIBRES = ["#ffd36a", "#9effa1", "#ff8fb1", "#7fd1ff", "#d7a6ff", "#ffc49e"];

  function hexARgb(hex) {
    const n = parseInt(hex.slice(1), 16);
    return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
  }

  function estiloDe(nombre, i) {
    const clave = nombre.toLowerCase();
    const e = Object.assign({ parte: 0.1, tipico: 0.5, tam: 1.6 }, ESTILO[clave] || { color: COLORES_LIBRES[i % COLORES_LIBRES.length] });
    if (!e.z) { const base = 6 + 1.6 * i; e.z = [base, base + 1.4]; }   // capas nuevas: más arriba, una sobre otra
    e.rgb = e.color ? hexARgb(e.color) : null;
    e.rampaRgb = e.rampa ? e.rampa.map(hexARgb) : null;
    return e;
  }

  function colorDe(e, v) {
    if (!e.rampaRgb) return e.rgb;
    const [a, b, c] = e.tramos;
    const [r0, r1, r2] = e.rampaRgb;
    const mezcla = (p, q, f) => [p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f, p[2] + (q[2] - p[2]) * f];
    if (v <= a) return r0;
    if (v <= b) return mezcla(r0, r1, (v - a) / (b - a));
    if (v <= c) return mezcla(r1, r2, (v - b) / (c - b));
    return r2;
  }

  class Particulas {
    constructor(max) {
      this.max = max || 8000;
      const n = this.max;
      this.x = new Float32Array(n); this.y = new Float32Array(n); this.z = new Float32Array(n);
      this.vida = new Float32Array(n); this.edad = new Float32Array(n); this.rumbo = new Float32Array(n);
      this.capa = new Uint8Array(n); this.activas = 0;
      this.nombres = []; this.estilos = [];
      this.lado = 32;
      this.semilla = 12345;
      for (let i = 0; i < n; i++) this.vida[i] = 0;
    }

    azar() { this.semilla = (this.semilla * 1103515245 + 12345) & 0x7fffffff; return this.semilla / 0x7fffffff; }

    // Lee la placa en ``tick``: valores, cambio y gradientes de cada capa.
    preparar(partida, tick) {
      const campo = partida.campoEn(tick);
      if (!campo) { this.listo = false; return; }
      // Rastro, sedimento y plantas no son partículas: escena.js los dibuja como formas.
      const formas = SCV.CAPAS_FORMA || new Set();
      const capas = partida.capas.filter((c) => !formas.has(c.nombre) && (campo.a ? campo.a[c.nombre] : campo[c.nombre]));
      const nombres = capas.map((c) => c.nombre);
      if (nombres.join() !== this.nombres.join()) {
        this.nombres = nombres; this.info = capas;
        this.estilos = nombres.map((k, i) => estiloDe(k, i));
        // Otro mundo, otras capas: las partículas viejas apuntaban a capas que ya no están.
        this.vida.fill(0); this.edad.fill(0); this.capa.fill(0);
      }
      const n = partida.lado, nn = n * n, L = nombres.length;
      this.lado = n;
      if (!this.val || this.val.length !== L * nn) {
        this.val = new Float32Array(L * nn); this.cam = new Float32Array(L * nn);
        this.gx = new Float32Array(L * nn); this.gy = new Float32Array(L * nn);
        this.cx = new Float32Array(L * nn); this.cy = new Float32Array(L * nn);
        this.peso = new Float64Array(L * nn);
      }
      for (let l = 0; l < L; l++) {
        const k = nombres[l], o = l * nn;
        const A = campo.a ? campo.a[k] : campo[k], B = campo.a ? campo.b[k] : null, f = campo.a ? campo.f : 0;
        for (let i = 0; i < nn; i++) {
          this.val[o + i] = B ? A[i] + (B[i] - A[i]) * f : A[i];
          this.cam[o + i] = B ? Math.abs(B[i] - A[i]) : 0;
        }
        for (let y = 0; y < n; y++)
          for (let x = 0; x < n; x++) {
            const i = o + y * n + x;
            const xm = o + y * n + Math.max(0, x - 1), xp = o + y * n + Math.min(n - 1, x + 1);
            const ym = o + Math.max(0, y - 1) * n + x, yp = o + Math.min(n - 1, y + 1) * n + x;
            this.gx[i] = (this.val[xp] - this.val[xm]) / 2; this.gy[i] = (this.val[yp] - this.val[ym]) / 2;
            this.cx[i] = (this.cam[xp] - this.cam[xm]) / 2; this.cy[i] = (this.cam[yp] - this.cam[ym]) / 2;
          }
      }
      // Pesos para nacer: cuánto hay en cada celda de cada capa, según su porción.
      let suma = 0, ref = 0;
      for (let l = 0; l < L; l++) {
        const e = this.estilos[l], o = l * nn;
        ref += e.parte * nn;
        for (let i = 0; i < nn; i++) {
          const w = e.parte * (this.val[o + i] / e.tipico) * (1 + 4 * this.cam[o + i]);
          suma += w > 0 ? w : 0;
          this.peso[o + i] = suma;
        }
      }
      this.suma = suma;
      // Pocas: el espacio se lee casi vacío y oscuro; se encienden donde hay mucho o algo cambia.
      this.activas = Math.round(this.max * acotar(0.6 * suma / Math.max(1e-9, ref), 0.05, 1));
      this.listo = true;
    }

    _nacer(i) {
      const nn = this.lado * this.lado;
      const u = this.azar() * this.suma;
      let lo = 0, hi = this.peso.length - 1;
      while (lo < hi) { const m = (lo + hi) >> 1; if (this.peso[m] < u) lo = m + 1; else hi = m; }
      const l = Math.floor(lo / nn), c = lo % nn, e = this.estilos[l];
      this.capa[i] = l;
      this.x[i] = (c % this.lado) + this.azar(); this.y[i] = Math.floor(c / this.lado) + this.azar();
      this.z[i] = e.z[0] + (e.z[1] - e.z[0]) * this.azar();
      this.vida[i] = 2.5 + 4.5 * this.azar(); this.edad[i] = 0; this.rumbo[i] = this.azar() * 6.283;
    }

    // Avanza ``dt`` segundos reales.
    paso(dt, ahora) {
      if (!this.listo || this.suma <= 0) return;
      dt = Math.min(dt, 0.1);
      const n = this.lado, nn = n * n;
      for (let i = 0; i < this.max; i++) {
        if (i >= this.activas) { this.vida[i] = 0; continue; }
        if (this.edad[i] >= this.vida[i]) { this._nacer(i); continue; }
        this.edad[i] += dt;
        const l = this.capa[i], e = this.estilos[l];
        const cx = Math.min(n - 1, Math.max(0, this.x[i] | 0)), cy = Math.min(n - 1, Math.max(0, this.y[i] | 0));
        const k = l * nn + cy * n + cx;
        // Se aleja de donde hay mucho, va hacia donde cambia, y deambula.
        this.rumbo[i] += (this.azar() - 0.5) * 2.5 * dt;
        const vx = -5 * this.gx[k] + 28 * this.cx[k] + 0.3 * Math.cos(this.rumbo[i]);
        const vy = -5 * this.gy[k] + 28 * this.cy[k] + 0.3 * Math.sin(this.rumbo[i]);
        this.x[i] = acotar(this.x[i] + vx * dt, 0, n - 0.001);
        this.y[i] = acotar(this.y[i] + vy * dt, 0, n - 0.001);
        this.z[i] += ((e.sube || 0) + 0.15 * Math.sin(ahora * 0.7 + i)) * dt;
      }
    }

    // Llena ``buf`` con [x, y, tamaño, r, g, b, a] en pantalla. Devuelve cuántos puntos.
    puntos(pr, buf, inicio) {
      let j = inicio || 0;
      if (!this.listo) return j;
      const n = this.lado, nn = n * n, escala = Math.sqrt(pr.escala / 19);
      for (let i = 0; i < this.activas && j < buf.length / 7; i++) {
        if (this.vida[i] <= 0) continue;
        const l = this.capa[i], e = this.estilos[l];
        const cx = Math.min(n - 1, this.x[i] | 0), cy = Math.min(n - 1, this.y[i] | 0);
        const v = this.val[l * nn + cy * n + cx], cambio = this.cam[l * nn + cy * n + cx];
        const t = this.edad[i] / this.vida[i];
        const a = Math.sin(Math.PI * t) * (0.35 + 0.5 * Math.min(1, v / e.tipico)) * (1 + 3 * cambio);
        const q = pr(this.x[i], this.y[i], this.z[i]);
        const c = colorDe(e, v);
        const o = 7 * j++;
        buf[o] = q.x; buf[o + 1] = q.y; buf[o + 2] = e.tam * escala * (1 + 1.5 * cambio);
        buf[o + 3] = c[0]; buf[o + 4] = c[1]; buf[o + 5] = c[2]; buf[o + 6] = Math.min(1, a);
      }
      return j;
    }

    // Valor normalizado de una capa en una celda (para la lupa).
    valor(nombre, x, y) {
      const l = this.nombres.indexOf(nombre);
      if (l < 0 || !this.val) return null;
      return this.val[l * this.lado * this.lado + y * this.lado + x];
    }
  }

  // ---------------------------------------------------------------- dibujo de puntos
  // Canvas 2D: cuadraditos con mezcla aditiva.
  function dibujarPuntos2D(ctx, buf, n) {
    ctx.save();
    ctx.globalCompositeOperation = "lighter";
    for (let j = 0; j < n; j++) {
      const o = 7 * j, s = buf[o + 2];
      ctx.fillStyle = `rgba(${(buf[o + 3] * 255) | 0},${(buf[o + 4] * 255) | 0},${(buf[o + 5] * 255) | 0},${buf[o + 6].toFixed(3)})`;
      ctx.fillRect(buf[o] - s / 2, buf[o + 1] - s / 2, s, s);
    }
    ctx.restore();
  }

  // WebGL: un solo dibujo de todos los puntos, redondos y con brillo aditivo.
  class PuntosGL {
    constructor(ancho, alto) {
      const lienzo = typeof OffscreenCanvas !== "undefined" ? new OffscreenCanvas(ancho, alto)
        : Object.assign(document.createElement("canvas"), { width: ancho, height: alto });
      const gl = lienzo.getContext("webgl", { alpha: true, premultipliedAlpha: true, antialias: false, preserveDrawingBuffer: true });
      if (!gl) throw new Error("sin WebGL");
      const sombra = (tipo, src) => {
        const s = gl.createShader(tipo); gl.shaderSource(s, src); gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
        return s;
      };
      const prog = gl.createProgram();
      gl.attachShader(prog, sombra(gl.VERTEX_SHADER, `
        attribute vec2 p; attribute float s; attribute vec4 c;
        uniform vec2 res; varying vec4 vc;
        void main() {
          vec2 q = p / res * 2.0 - 1.0;
          gl_Position = vec4(q.x, -q.y, 0.0, 1.0);
          gl_PointSize = s * 1.8;
          vc = c;
        }`));
      gl.attachShader(prog, sombra(gl.FRAGMENT_SHADER, `
        precision mediump float; varying vec4 vc;
        void main() {
          float r = length(gl_PointCoord - vec2(0.5));
          float a = vc.a * smoothstep(0.5, 0.0, r);
          gl_FragColor = vec4(vc.rgb * a, a);
        }`));
      gl.linkProgram(prog);
      if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(prog));
      this.gl = gl; this.lienzo = lienzo; this.prog = prog;
      this.buf = gl.createBuffer();
      this.loc = { p: gl.getAttribLocation(prog, "p"), s: gl.getAttribLocation(prog, "s"), c: gl.getAttribLocation(prog, "c"), res: gl.getUniformLocation(prog, "res") };
    }

    // ``buf`` en coordenadas de pantalla; (ox, oy) es la esquina del lienzo GL en la pantalla.
    dibujar(ctx, buf, n, ox, oy) {
      const gl = this.gl;
      if (gl.isContextLost()) throw new Error("se perdió el contexto WebGL");
      const w = this.lienzo.width, h = this.lienzo.height;
      gl.viewport(0, 0, w, h);
      gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
      gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE);
      gl.useProgram(this.prog);
      gl.uniform2f(this.loc.res, w, h);
      // Pasar a coordenadas del lienzo GL.
      const datos = buf.subarray(0, 7 * n);
      for (let j = 0; j < n; j++) { datos[7 * j] -= ox; datos[7 * j + 1] -= oy; }
      gl.bindBuffer(gl.ARRAY_BUFFER, this.buf);
      gl.bufferData(gl.ARRAY_BUFFER, datos, gl.DYNAMIC_DRAW);
      const F = 4;
      gl.enableVertexAttribArray(this.loc.p); gl.vertexAttribPointer(this.loc.p, 2, gl.FLOAT, false, 7 * F, 0);
      gl.enableVertexAttribArray(this.loc.s); gl.vertexAttribPointer(this.loc.s, 1, gl.FLOAT, false, 7 * F, 2 * F);
      gl.enableVertexAttribArray(this.loc.c); gl.vertexAttribPointer(this.loc.c, 4, gl.FLOAT, false, 7 * F, 3 * F);
      gl.drawArrays(gl.POINTS, 0, n);
      ctx.save(); ctx.globalCompositeOperation = "lighter"; ctx.drawImage(this.lienzo, ox, oy); ctx.restore();
    }
  }

  Object.assign(SCV, { Particulas, PuntosGL, dibujarPuntos2D, estiloDe, colorParticula: colorDe });
  if (typeof module !== "undefined") module.exports = SCV;
})(typeof globalThis !== "undefined" ? globalThis : this);
