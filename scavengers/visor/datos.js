// SCAVENGERS · visor: los datos de una partida (formato de scavengers/emisor.py).
// Sin dependencias. Funciona en el navegador y en Node (para las pruebas).
(function (g) {
  "use strict";
  const SCV = g.SCV || (g.SCV = {});

  const ALFABETO = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_";
  const VALOR = new Float32Array(128);
  for (let i = 0; i < ALFABETO.length; i++) VALOR[ALFABETO.charCodeAt(i)] = i / 63;
  const MODOS = { a: "avanzar", g: "girar", e: "escapar", p: "pausa", d: "dormir", s: "dormir_estres", x: "muerta" };

  function decodificar(texto) {
    const v = new Float32Array(texto.length);
    for (let i = 0; i < texto.length; i++) v[i] = VALOR[texto.charCodeAt(i)];
    return v;
  }

  // Primer índice con a[i].tick > tick (búsqueda binaria).
  function despuesDe(a, tick) {
    let lo = 0, hi = a.length;
    while (lo < hi) {
      const m = (lo + hi) >> 1;
      if (a[m].tick <= tick) lo = m + 1; else hi = m;
    }
    return lo;
  }

  class Partida {
    constructor() {
      this.inicio = null;
      this.t0 = null;          // tick del primer punto de movimiento guardado
      this.pistas = new Map();   // por número (id) de criatura: {t0, xs, ys, modos}
      this.fichas = new Map();   // por id: {tono, sexo, generacion, padres, sexual}
      this.efipios = [];         // líneas "efipios": dónde están los huevos de resistencia
      this.est = []; this.campos = []; this.eventos = []; this.acciones = [];
      this.despertares = []; this.pensando = []; this.lecturas = []; this.reglas = []; this.fin = null;
      this.reflexiones = [];   // lo que opina el agente cada tantos días (no se recorta)
      this.ultimoTick = 0; this.primerTick = null;
      this.relieve = null;
      this._cache = new Map();
    }

    // Las capas por celda: [{nombre, min, max, unidad}]. Los registros viejos
    // (comida, desechos y sal sueltos en cada campo) se leen igual.
    get capas() {
      if (this.inicio && this.inicio.capas) return this.inicio.capas;
      return ["comida", "sal", "desechos"].map((nombre) => ({ nombre, min: 0, max: 1, unidad: "" }));
    }

    // Cuántas criaturas empezaron (los archivos viejos tienen una).
    get criaturas() {
      return (this.inicio && this.inicio.criaturas) || Math.max(1, this.pistas.size);
    }

    _pista(id, tick) {
      let p = this.pistas.get(id);
      if (!p) { p = { t0: tick, xs: [], ys: [], modos: [] }; this.pistas.set(id, p); }
      return p;
    }

    // Los números (ids) de las criaturas que hay en ``tick``, en el orden del registro.
    idsEn(tick) {
      const e = this.estEn(tick);
      if (e && e.ids) return e.ids.filter((id) => this.pos(tick, id));
      const ids = [];
      for (const [id, p] of this.pistas) if (tick >= p.t0 - 1 && tick <= p.t0 + p.xs.length) ids.push(id);
      return ids.length ? ids : [...this.pistas.keys()].slice(0, 1);
    }

    // Lo que se sabe de una criatura: su tono heredado, sexo y generación.
    ficha(id) { return this.fichas.get(id) || null; }

    efipiosEn(tick) {
      const l = this.ultimoAntes(this.efipios, tick);
      return l ? l.lista : [];
    }

    // El fondo: altura en mm sobre la media en cada celda (null si es plano o es un registro viejo).
    _leerRelieve(r) {
      this.relieve = null;
      if (!r || !r.valores) return;
      const v = decodificar(r.valores), mm = new Float32Array(v.length);
      for (let i = 0; i < v.length; i++) mm[i] = r.min_mm + v[i] * (r.max_mm - r.min_mm);
      this.relieve = { mm, min: r.min_mm, max: r.max_mm, profundidad: r.profundidad_mm || 20 };
    }

    // Altura del fondo (mm) en un punto, interpolada entre los centros de las celdas.
    alturaFondo(x, y) {
      const r = this.relieve;
      if (!r) return 0;
      const n = this.lado;
      const fx = Math.min(n - 1, Math.max(0, x - 0.5)), fy = Math.min(n - 1, Math.max(0, y - 0.5));
      const i = Math.min(n - 2, Math.floor(fx)), j = Math.min(n - 2, Math.floor(fy)), u = fx - i, w = fy - j;
      const a = r.mm[j * n + i], b = r.mm[j * n + i + 1], c = r.mm[(j + 1) * n + i], d = r.mm[(j + 1) * n + i + 1];
      return (a * (1 - u) + b * u) * (1 - w) + (c * (1 - u) + d * u) * w;
    }

    get ticksPorDia() { return (this.inicio && this.inicio.ticks_por_dia) || 1440; }
    get lado() { return (this.inicio && this.inicio.lado) || 32; }

    agregarTexto(texto) {
      let n = 0;
      for (const linea of texto.split("\n")) {
        if (!linea.trim()) continue;
        try { this.agregar(JSON.parse(linea)); n++; } catch (e) { /* línea cortada: se ignora */ }
      }
      return n;
    }

    agregar(l) {
      const tick = l.tick || 0;
      switch (l.t) {
        case "inicio":
          if (!this.inicio) {
            this.inicio = l; this._leerRelieve(l.relieve);
            for (const f of l.fundadoras || [])
              this.fichas.set(f.id, { tono: f.genoma.tono, sexo: f.sexo, generacion: f.generacion, padres: [], sexual: false });
          }
          return;
        case "mov": {
          if (this.t0 === null) this.t0 = l.tick;
          const nc = l.n || 1;                 // criaturas por tick
          const ids = l.ids || Array.from({ length: nc }, (_, c) => c + 1);   // archivos viejos: 1, 2, 3...
          const n = Math.floor(l.m.length / nc);
          for (let i = 0; i < n; i++) {
            for (let c = 0; c < nc; c++) {
              const p = this._pista(ids[c], l.tick + i), q = i * nc + c;
              const k = l.tick + i - p.t0;
              if (k < 0) continue;
              // Puede haber huecos (por ejemplo al retomar): se rellenan con el último punto.
              while (p.xs.length < k) {
                const j = p.xs.length - 1;
                p.xs.push(j >= 0 ? p.xs[j] : l.xy[2 * q]); p.ys.push(j >= 0 ? p.ys[j] : l.xy[2 * q + 1]);
                p.modos.push(j >= 0 ? p.modos[j] : "p");
              }
              p.xs[k] = l.xy[2 * q]; p.ys[k] = l.xy[2 * q + 1]; p.modos[k] = l.m[q];
            }
          }
          this._fin(l.tick + n);
          return;
        }
        case "est": this._insertar(this.est, l); break;
        case "campo": this._insertar(this.campos, l); break;
        case "ev":
          this._insertar(this.eventos, l);
          if (l.tipo === "nacimiento" && l.datos) {
            const d = l.datos;
            this.fichas.set(d.id, { tono: d.genoma ? d.genoma.tono : null, sexo: d.sexo, generacion: d.generacion,
              padres: d.padres || [], sexual: !!d.sexual });
          }
          break;
        case "efipios": this._insertar(this.efipios, l); break;
        case "accion": this._insertar(this.acciones, l); break;
        case "despertar": this._insertar(this.despertares, l); break;
        case "pensando": this._insertar(this.pensando, l); break;
        case "lectura": this._insertar(this.lecturas, l); break;
        case "regla": this._insertar(this.reglas, l); break;
        case "fin": this.fin = l; break;
        case "reflexion": if (!this.reflexiones.some((r) => r.dia === l.dia)) this.reflexiones.push(l); break;
        default: return;
      }
      this._fin(tick);
    }

    _insertar(a, l) {
      if (!a.length || a[a.length - 1].tick <= l.tick) a.push(l);
      else a.splice(despuesDe(a, l.tick), 0, l);
    }

    _fin(tick) {
      if (tick > this.ultimoTick) this.ultimoTick = tick;
      if (this.primerTick === null || tick < this.primerTick) this.primerTick = tick;
    }

    // Olvida lo anterior a ``tick`` (mundo en vivo: no crecer para siempre).
    recortar(tick) {
      const corta = (a, guardarUno) => {
        let i = despuesDe(a, tick);
        if (guardarUno) i = Math.max(0, i - 1);
        if (i > 0) a.splice(0, i);
      };
      corta(this.est, true); corta(this.campos, true); corta(this.reglas, true);
      corta(this.eventos); corta(this.acciones); corta(this.despertares); corta(this.pensando); corta(this.lecturas);
      corta(this.efipios, true);
      for (const [id, p] of this.pistas) {
        if (tick <= p.t0) continue;
        const k = Math.min(tick - p.t0, p.xs.length);
        p.xs.splice(0, k); p.ys.splice(0, k); p.modos.splice(0, k);
        p.t0 += k;
        if (!p.xs.length) this.pistas.delete(id);
      }
      if (this.t0 !== null && tick > this.t0) this.t0 = tick;
      this.primerTick = Math.max(this.primerTick || 0, tick);
      this._cache.clear();
    }

    // ---------------------------------------------------------------- consultas
    tieneMovimiento() { return this.t0 !== null && this.pistas.size > 0; }

    // Dónde está la criatura de número ``id`` en ``tick`` (sin número, la primera que haya).
    // null si todavía no nació o ya no está.
    pos(tick, id) {
      if (!this.tieneMovimiento()) return null;
      if (id === undefined || id === null) {
        for (const [k, p] of this.pistas) if (tick >= p.t0 - 1 && tick <= p.t0 + p.xs.length) { id = k; break; }
        if (id === undefined || id === null) id = this.pistas.keys().next().value;
      }
      const p = this.pistas.get(id);
      if (!p || !p.xs.length) return null;
      let k = tick - p.t0;
      if (k < -1 || k > p.xs.length) return null;
      if (k < 0) k = 0;
      if (k > p.xs.length - 1) k = p.xs.length - 1;
      const i = Math.floor(k), f = k - i, j = Math.min(i + 1, p.xs.length - 1);
      return {
        x: p.xs[i] + (p.xs[j] - p.xs[i]) * f,
        y: p.ys[i] + (p.ys[j] - p.ys[i]) * f,
        modo: MODOS[p.modos[i]] || "avanzar",
        codigo: p.modos[i],
      };
    }

    // Rumbo de la criatura ``id`` (radianes), mirando unos ticks atrás.
    rumbo(tick, id) {
      const a = this.pos(tick - 3, id), b = this.pos(tick, id);
      if (!a || !b) return 0;
      const dx = b.x - a.x, dy = b.y - a.y;
      return dx * dx + dy * dy > 1e-6 ? Math.atan2(dy, dx) : null;
    }

    estEn(tick) {
      const a = this.est;
      if (!a.length) return null;
      const i = despuesDe(a, tick);
      if (i === 0) return a[0];
      if (i >= a.length) return a[a.length - 1];
      const p = a[i - 1], q = a[i];
      const f = (tick - p.tick) / Math.max(1, q.tick - p.tick);
      const mezcla = (u, v) => {
        const r = {};
        for (const k in u) r[k] = (typeof u[k] === "number" && typeof v[k] === "number") ? u[k] + (v[k] - u[k]) * f : u[k];
        return r;
      };
      // Por criatura solo se mezcla si son las mismas criaturas en los dos registros.
      const mismas = !p.ids || !q.ids || (p.ids.length === q.ids.length && p.ids.every((id, k) => id === q.ids[k]));
      const mezclaLista = (u, v) => (mismas && u && v && u.length === v.length)
        ? u.map((x, k) => (typeof x === "number" ? x + (v[k] - x) * f
          : Array.isArray(x) ? x.map((y, j) => y + (v[k][j] - y) * f)
          : (x && v[k] ? mezcla(x, v[k]) : x))) : u;
      return Object.assign({}, p, {
        tick, ind: mezcla(p.ind, q.ind), oc: mezcla(p.oc, q.oc),
        ocs: mezclaLista(p.ocs, q.ocs), ds: mezclaLista(p.ds, q.ds), acts: mezclaLista(p.acts, q.acts),
        cuerpos: mezclaLista(p.cuerpos, q.cuerpos),
        D: p.D + (q.D - p.D) * f, luz: p.luz + (q.luz - p.luz) * f,
        act: p.act + (q.act - p.act) * f, giros_h: p.giros_h + (q.giros_h - p.giros_h) * f,
      });
    }

    _decodificado(c) {
      let d = this._cache.get(c.tick);
      if (!d) {
        const fuente = c.capas || { comida: c.comida, desechos: c.desechos, sal: c.sal };
        d = { tick: c.tick };
        for (const k in fuente) if (typeof fuente[k] === "string") d[k] = decodificar(fuente[k]);
        this._cache.set(c.tick, d);
        if (this._cache.size > 6) this._cache.delete(this._cache.keys().next().value);
      }
      return d;
    }

    // La placa en ``tick``, mezclando los dos campos que lo rodean.
    campoEn(tick) {
      const a = this.campos;
      if (!a.length) return null;
      const i = despuesDe(a, tick);
      const p = this._decodificado(a[Math.max(0, i - 1)]);
      if (i === 0 || i >= a.length) return p;
      const q = this._decodificado(a[i]);
      const f = (tick - p.tick) / Math.max(1, q.tick - p.tick);
      return { tick, a: p, b: q, f };
    }

    // Una capa en una celda a lo largo del tiempo, sin decodificar todo: [{tick, v}] con v normalizado.
    serieCelda(nombre, i, desde, hasta) {
      const out = [];
      for (const c of this.entre(this.campos, desde, hasta)) {
        const texto = c.capas ? c.capas[nombre] : c[nombre];
        if (typeof texto === "string") out.push({ tick: c.tick, v: VALOR[texto.charCodeAt(i)] });
      }
      return out;
    }

    reglasDetalleEn(tick) {
      const i = despuesDe(this.reglas, tick);
      return i > 0 ? this.reglas[i - 1].detalle || [] : [];
    }

    reglasEn(tick) {
      const i = despuesDe(this.reglas, tick);
      return i > 0 ? this.reglas[i - 1].reglas : [];
    }

    // Elementos de ``lista`` con tick en (desde, hasta].
    entre(lista, desde, hasta) {
      const i = despuesDe(lista, desde), j = despuesDe(lista, hasta);
      return lista.slice(i, j);
    }

    ultimoAntes(lista, tick) {
      const i = despuesDe(lista, tick);
      return i > 0 ? lista[i - 1] : null;
    }
  }

  // El estado oculto de la criatura ``k`` de un registro ``est`` (lista de números o, en los
  // archivos de antes, un objeto por criatura).
  const CLAVES_OC = ["energia", "sal", "cansancio", "estres", "salud"];
  function ocDe(est, k) {
    if (!est) return null;
    const o = est.ocs ? est.ocs[k] : (k === 0 ? est.oc : null);
    if (!o) return null;
    if (!Array.isArray(o)) return o;
    const r = {};
    CLAVES_OC.forEach((c, j) => { r[c] = o[j]; });
    return r;
  }

  SCV.Partida = Partida;
  SCV.ocDe = ocDe;
  SCV.decodificar = decodificar;
  SCV.MODOS = MODOS;
  SCV.despuesDe = despuesDe;
  if (typeof module !== "undefined") module.exports = SCV;
})(typeof globalThis !== "undefined" ? globalThis : this);
