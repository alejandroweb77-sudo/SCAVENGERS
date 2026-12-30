// SCAVENGERS · visor: el mundo en vista isométrica, con una cámara que gira
// alrededor del eje central. Proyección ortográfica dibujada en canvas 2D
// (sin WebGL), así el mismo código corre en el navegador, en la transmisión y
// en las pruebas sin pantalla.
//
// Idea "cuántica": el público ve dónde está la criatura (el orbital que brilla),
// pero también ve cómo la imagina el agente: una nube de probabilidad que se
// abre mientras el agente duerme y colapsa en un punto cada vez que se despierta
// y la observa. Los colores de la nube mezclan los modos de la última hora,
// como una superposición de lo que puede estar haciendo.
(function (g) {
  "use strict";
  const SCV = g.SCV || (g.SCV = {});

  // ---------------------------------------------------------------- paleta propia
  const P = {
    texto: "#ece9f5", tenue: "#8e8aa3", muy: "#4c4960", linea: "#1b1a26", fondoBarra: "#14131d",
    blanco: "#f6f4ff", violeta: "#8c7cff", menta: "#4ff0c3", azul: "#4f7bff", naranja: "#ff7a3d",
    rosa: "#ff4fd8", ambar: "#ffb347", rojo: "#ff3d6e", comida: "#3fd6c8", desecho: "#c8805c",
    regla: "#62f5d9",
  };
  const ZONA = { s: P.azul, r: P.ambar, c: P.rojo };
  const COLOR_MODO = {
    avanzar: P.blanco, girar: P.violeta, escapar: P.naranja, pausa: P.menta,
    dormir: P.azul, dormir_estres: P.rosa, muerta: P.tenue,
  };
  // Cada criatura de la colonia tiene un tono propio: el color del modo se corre un poco hacia el suyo.
  const TONO_CRIATURA = ["#7fe0ff", "#ffcf70", "#c9a0ff", "#8ff0b0", "#ff9a8a", "#ff9ad8"];
  const TINTES = {};
  function mezclarHex(hex, tono, w) {
    const clave = hex + tono + w;
    let t = TINTES[clave];
    if (!t) {
      const a = parseInt(hex.slice(1), 16), b = parseInt(tono.slice(1), 16);
      const mezcla = (s) => Math.round(((a >> s) & 255) * (1 - w) + ((b >> s) & 255) * w);
      t = TINTES[clave] = "#" + [16, 8, 0].map((s) => mezcla(s).toString(16).padStart(2, "0")).join("");
    }
    return t;
  }
  // De grados de color (el gen de tono) a un color claro.
  const HSL = {};
  function hexDeTono(grados) {
    const g = Math.round(((grados % 360) + 360) % 360);
    let h = HSL[g];
    if (!h) {
      const s = 0.75, l = 0.72, c = (1 - Math.abs(2 * l - 1)) * s, x = c * (1 - Math.abs(((g / 60) % 2) - 1)), m = l - c / 2;
      const [r, gg, b] = g < 60 ? [c, x, 0] : g < 120 ? [x, c, 0] : g < 180 ? [0, c, x] : g < 240 ? [0, x, c] : g < 300 ? [x, 0, c] : [c, 0, x];
      h = HSL[g] = "#" + [r, gg, b].map((v) => Math.round((v + m) * 255).toString(16).padStart(2, "0")).join("");
    }
    return h;
  }
  // El tono propio de una criatura: el heredado (gen de tono) o, en registros sin genes, uno por lugar.
  function tonoCriatura(partida, id, k) {
    const f = partida.ficha ? partida.ficha(id) : null;
    if (f && f.tono !== null && f.tono !== undefined && (partida.inicio && partida.inicio.reproduccion || partida.criaturas > 1))
      return hexDeTono(f.tono);
    if (partida.criaturas < 2 && !(partida.inicio && partida.inicio.reproduccion)) return null;
    return TONO_CRIATURA[(k === undefined ? id - 1 : k) % TONO_CRIATURA.length];
  }
  // El color del modo, corrido hacia el tono de la criatura.
  function colorCriatura(modo, tono) { return tono ? mezclarHex(COLOR_MODO[modo] || P.blanco, tono, 0.45) : (COLOR_MODO[modo] || P.blanco); }
  const CODIGO_A_MODO = { a: "avanzar", g: "girar", e: "escapar", p: "pausa", d: "dormir", s: "dormir_estres" };

  const MUNDO = { x: 40, y: 128, ancho: 904, alto: 876 };   // la ventana del mundo en la pantalla
  const ALTO_COMIDA = 5;        // altura (en celdas) de una celda con comida 1
  // ox, oy: cuánto se corrió el centro de la vista (en celdas), para mirar de cerca otra parte.
  const CAMARA_INICIAL = { theta: Math.PI / 4, phi: Math.atan(1 / Math.SQRT2), zoom: 1.08, ox: 0, oy: 0 };   // isométrica clásica

  const acotar = (v, a, b) => (v < a ? a : v > b ? b : v);
  function rgba(hex, a) {
    const n = parseInt(hex.slice(1), 16);
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${acotar(a, 0, 1).toFixed(3)})`;
  }

  // ---------------------------------------------------------------- cámara
  // Gira alrededor del eje vertical que pasa por el centro de la placa (theta),
  // se inclina (phi: 0 = de costado, 90° = desde arriba) y acerca (zoom).
  function proyector(camara, lado) {
    const c = Object.assign({}, CAMARA_INICIAL, camara || {});
    const ct = Math.cos(c.theta), st = Math.sin(c.theta), sp = Math.sin(c.phi), cp = Math.cos(c.phi);
    const escala = (MUNDO.ancho / (lado * Math.SQRT2 * 1.02)) * c.zoom;
    const cx = MUNDO.x + MUNDO.ancho / 2, cy = MUNDO.y + MUNDO.alto / 2 + 30 * cp;
    const medio = lado / 2, mx = medio + (c.ox || 0), my = medio + (c.oy || 0);
    function p(x, y, z) {
      const dx = x - mx, dy = y - my;
      const rx = dx * ct - dy * st, ry = dx * st + dy * ct;
      return { x: cx + escala * rx, y: cy + escala * (ry * sp - (z || 0) * cp), d: ry * cp + (z || 0) * sp };
    }
    p.escala = escala; p.camara = c;
    // De la pantalla al piso (z = 0): para elegir una celda con el mouse.
    p.invertir = (X, Y) => {
      const rx = (X - cx) / escala, ry = (Y - cy) / (escala * sp);
      return { x: rx * ct + ry * st + mx, y: -rx * st + ry * ct + my };
    };
    return p;
  }

  // ---------------------------------------------------------------- nacimientos y apareos
  // Un nacimiento: un anillo que se abre donde nace la cría, del tono que heredó (los clones,
  // el de la madre; las crías de un efipio, la mezcla de los dos). Un efipio puesto: madre y
  // macho unidos por una línea con pulsos que van y vienen.
  function dibujarNacimientos(ctx, partida, tick, pr, tonos) {
    const VIDA = 120;     // minutos de juego que se ve cada nacimiento o efipio
    for (const e of partida.entre(partida.eventos, tick - VIDA, tick)) {
      const d = e.datos;
      if (!d) continue;
      const f = 1 - (tick - e.tick) / VIDA;
      if (e.tipo === "nacimiento") {
        const fi = partida.ficha(d.id), tono = fi && fi.tono !== null ? hexDeTono(fi.tono) : P.blanco;
        ctx.strokeStyle = rgba(tono, 0.8 * f); ctx.lineWidth = d.sexual ? 2 : 1.2;
        circuloPiso(ctx, pr, d.x, d.y, 0.3 + 1.6 * (1 - f), 0.1, 24); ctx.stroke();
      } else if (e.tipo === "efipio") {
        const a = partida.pos(e.tick, d.madre) || d, b = partida.pos(e.tick, d.padre);
        if (!b) continue;
        const pa = pr(a.x, a.y, 0.8), pb = pr(b.x, b.y, 0.8);
        ctx.strokeStyle = rgba("#ffd2a0", 0.85 * f); ctx.lineWidth = 1.5; ctx.setLineDash([3, 3]);
        ctx.beginPath(); ctx.moveTo(pa.x, pa.y); ctx.lineTo(pb.x, pb.y); ctx.stroke(); ctx.setLineDash([]);
        for (let i = 0; i < 2; i++) {
          const u = ((tick - e.tick) / 12 + i / 2) % 1, w = i ? u : 1 - u;
          ctx.fillStyle = rgba("#ffd2a0", 0.9 * f);
          ctx.beginPath(); ctx.arc(pa.x + (pb.x - pa.x) * w, pa.y + (pb.y - pa.y) * w, 3.2, 0, 2 * Math.PI); ctx.fill();
        }
      } else if (e.tipo === "eclosion") {
        ctx.strokeStyle = rgba("#c98a4a", 0.9 * f); ctx.lineWidth = 2;
        circuloPiso(ctx, pr, d.x, d.y, 0.5 + 2.2 * (1 - f), 0.1, 24); ctx.stroke();
      }
    }
  }

  // ---------------------------------------------------------------- relieve
  // El fondo tiene lomas y cuencas: todo lo que se dibuja "en el piso" sigue su altura.
  // Exagerado para que se lea (8 mm de loma → 3 celdas de alto).
  const EXAGERACION = 0.4;    // celdas de alto por mm
  function conSuelo(base, partida) {
    if (!partida || !partida.relieve) return base;
    const p = (x, y, z) => base(x, y, (z || 0) + EXAGERACION * partida.alturaFondo(x, y));
    p.escala = base.escala; p.camara = base.camara; p.base = base;
    p.invertir = base.invertir;     // aproximado: invierte sobre el piso medio
    return p;
  }
  function proyectorConSuelo(camara, partida) { return conSuelo(proyector(camara, partida.lado), partida); }

  // Curvas de nivel (marching squares sobre los centros de las celdas), cada ``paso`` mm.
  const CURVAS = new WeakMap();
  function curvasDeNivel(partida, paso) {
    let c = CURVAS.get(partida);
    if (c && c.relieve === partida.relieve) return c.lineas;
    const r = partida.relieve, n = partida.lado, lineas = [];
    if (r) {
      const v = (i, j) => r.mm[j * n + i];
      for (let nivel = Math.ceil(r.min / paso) * paso; nivel <= r.max; nivel += paso) {
        const segs = [];
        for (let j = 0; j < n - 1; j++)
          for (let i = 0; i < n - 1; i++) {
            const a = v(i, j), b = v(i + 1, j), cc = v(i + 1, j + 1), d = v(i, j + 1);
            const pts = [];
            const corte = (p, q, x0, y0, x1, y1) => {
              if ((p < nivel) !== (q < nivel)) { const t = (nivel - p) / (q - p); pts.push([x0 + (x1 - x0) * t + 0.5, y0 + (y1 - y0) * t + 0.5]); }
            };
            corte(a, b, i, j, i + 1, j); corte(b, cc, i + 1, j, i + 1, j + 1);
            corte(cc, d, i + 1, j + 1, i, j + 1); corte(d, a, i, j + 1, i, j);
            if (pts.length >= 2) segs.push([pts[0], pts[1]]);
            if (pts.length === 4) segs.push([pts[2], pts[3]]);
          }
        lineas.push({ nivel, segs });
      }
    }
    CURVAS.set(partida, { relieve: r, lineas });
    return lineas;
  }

  // El terreno: curvas de nivel tenues (las cuencas en violeta, las lomas en verde agua) y,
  // en lo hondo, el barro de lo que se juntó (desechos y pellets) como un velo cálido.
  const C_HONDO = "#6b5cff", C_LOMA = "#3fb8a0", C_BARRO = "#a86a3c";
  function dibujarTerreno(ctx, partida, campo, pr, noche) {
    const r = partida.relieve, n = partida.lado;
    if (!r) return;
    const luz = 1 - 0.4 * noche;
    ctx.save();
    // Lo hondo, apenas teñido de violeta: las cuencas se ven sin encender el piso.
    for (let i = 0; i < n * n; i++) {
      const hondo = acotar((r.max - r.mm[i]) / Math.max(1e-6, r.max - r.min), 0, 1);
      if (hondo < 0.45) continue;
      const x = i % n, y = Math.floor(i / n);
      cuadrilatero(ctx, pr, x, y, x + 1, y + 1, 0.01);
      ctx.fillStyle = rgba(C_HONDO, 0.07 * (hondo - 0.45) / 0.55 * luz); ctx.fill();
    }
    // Barro: celdas con muchos restos, más visibles cuanto más hondo.
    const rd = (partida.capas || []).find((k) => k.nombre === "desechos");
    const rr = (partida.capas || []).find((k) => k.nombre === "rastro");
    if (campo && rd) {
      ctx.globalCompositeOperation = "lighter";
      for (let i = 0; i < n * n; i++) {
        const d = rd.min + valorCampo(campo, "desechos", i) * (rd.max - rd.min)
          + (rr ? rr.min + valorCampo(campo, "rastro", i) * (rr.max - rr.min) : 0);
        if (d < 0.4) continue;
        const hondo = acotar((r.max - r.mm[i]) / Math.max(1e-6, r.max - r.min), 0, 1);
        const f = acotar((d - 0.4) / 2, 0, 1);
        const x = i % n, y = Math.floor(i / n);
        cuadrilatero(ctx, pr, x, y, x + 1, y + 1, 0.03);
        ctx.fillStyle = rgba(C_BARRO, (0.03 + 0.16 * f) * (0.5 + 0.5 * hondo) * luz); ctx.fill();
      }
      ctx.globalCompositeOperation = "source-over";
    }
    // Curvas de nivel cada 2 mm.
    const lineas = curvasDeNivel(partida, 2);
    ctx.lineWidth = 1;
    for (const { nivel, segs } of lineas) {
      const f = acotar((nivel - r.min) / Math.max(1e-6, r.max - r.min), 0, 1);   // 0 = lo más hondo
      const color = f < 0.5 ? C_HONDO : C_LOMA;
      ctx.strokeStyle = rgba(color, (0.16 + 0.3 * Math.abs(f - 0.5) * 2) * luz);
      ctx.setLineDash(Math.abs(nivel) < 1e-6 ? [] : [3, 3]);
      ctx.beginPath();
      for (const [a, b] of segs) {
        const p = pr(a[0], a[1], 0.02), q = pr(b[0], b[1], 0.02);
        ctx.moveTo(p.x, p.y); ctx.lineTo(q.x, q.y);
      }
      ctx.stroke();
    }
    ctx.setLineDash([]);
    ctx.restore();
  }

  // ---------------------------------------------------------------- azar fijo
  const AZAR = new Float32Array(8192);
  { let s = 7; for (let i = 0; i < AZAR.length; i++) { s = (s * 1103515245 + 12345) & 0x7fffffff; AZAR[i] = s / 0x7fffffff; } }
  function gauss(i) {   // normal estándar, fija por índice
    const u = Math.max(1e-6, AZAR[(2 * i) % AZAR.length]), v = AZAR[(2 * i + 1) % AZAR.length];
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v);
  }

  // ---------------------------------------------------------------- orbital (la criatura)
  // Un núcleo con órbitas. Lo que hace se ve en las órbitas: avanzar = una órbita
  // tranquila; girar = órbitas que se cruzan rápido; escapar = órbitas abiertas que
  // tiemblan; pausa = un núcleo quieto; dormir = un halo que respira; dormir por estrés = parpadea.
  function orbital(ctx, modo, x, y, r, ahora, brillo) {
    const color = COLOR_MODO[modo] || P.blanco;
    ctx.save();
    if (brillo) { ctx.shadowColor = color; ctx.shadowBlur = brillo; }
    ctx.strokeStyle = color; ctx.fillStyle = color; ctx.lineWidth = 1.6;
    const elipse = (rx, ry, rot) => { ctx.beginPath(); ctx.ellipse(x, y, rx, ry, rot, 0, 2 * Math.PI); ctx.stroke(); };
    switch (modo) {
      case "avanzar":
        elipse(r * 1.25, r * 0.45, ahora * 0.8);
        break;
      case "girar":
        for (let i = 0; i < 3; i++) elipse(r * 1.2, r * 0.38, ahora * 4 + (i * Math.PI) / 3);
        break;
      case "escapar": {
        const temblor = 1 + 0.12 * Math.sin(ahora * 31);
        elipse(r * 1.5 * temblor, r * 0.5, ahora * 2.5); elipse(r * 1.1, r * 0.8 * temblor, -ahora * 3);
        break;
      }
      case "pausa":
        ctx.globalAlpha = 0.6; elipse(r * 0.9, r * 0.9, 0); ctx.globalAlpha = 1;
        break;
      case "dormir": {
        const s = 1 + 0.15 * Math.sin(ahora * 1.1);
        ctx.globalAlpha = 0.55; elipse(r * 1.3 * s, r * 1.3 * s, 0); ctx.globalAlpha = 0.3; elipse(r * 1.8 * s, r * 1.8 * s, 0);
        ctx.globalAlpha = 1;
        break;
      }
      case "dormir_estres":
        ctx.globalAlpha = 0.4 + 0.6 * Math.abs(Math.sin(ahora * 9));
        elipse(r * 1.3, r * 1.3, 0); elipse(r * 0.8, r * 1.4, ahora);
        ctx.globalAlpha = 1;
        break;
      default:   // muerta: un anillo roto y apagado
        ctx.globalAlpha = 0.6;
        ctx.beginPath(); ctx.arc(x, y, r, 0.3, Math.PI * 1.6); ctx.stroke();
        ctx.restore();
        return;
    }
    const nucleo = modo === "dormir" ? r * 0.3 : r * 0.42;
    const gr = ctx.createRadialGradient(x, y, 0, x, y, nucleo * 1.6);
    gr.addColorStop(0, P.blanco); gr.addColorStop(0.45, color); gr.addColorStop(1, rgba(color, 0));
    ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(x, y, nucleo * 1.6, 0, 2 * Math.PI); ctx.fill();
    ctx.restore();
  }

  // ---------------------------------------------------------------- helpers de la placa
  function valorCampo(campo, nombre, i) {
    if (!campo) return 0;
    if (campo.a) {
      const a = campo.a[nombre], b = campo.b[nombre] || a;
      return a ? a[i] + (b[i] - a[i]) * campo.f : 0;
    }
    return campo[nombre] ? campo[nombre][i] : 0;
  }

  function zonaSector(campo, n, s, sx, sy) {
    let des = 0, sal = 0;
    for (let y = sy * s; y < (sy + 1) * s; y++)
      for (let x = sx * s; x < (sx + 1) * s; x++) {
        const i = y * n + x;
        des += valorCampo(campo, "desechos", i); sal += valorCampo(campo, "sal", i);
      }
    des /= s * s; sal /= s * s;
    if (des > 0.6 || sal < 0.15 || sal > 0.8) return "c";
    if (des > 0.3 || sal < 0.3 || sal > 0.6) return "r";
    return "s";
  }

  // ---------------------------------------------------------------- el hábitat que deja la criatura
  // Tres etapas, cada una con su forma (no son partículas):
  // - rastro: pellets frescos de heces, puntos chicos y cálidos;
  // - sedimento: el pellet se pudre y abona el fondo, un halo que se agranda;
  // - planta: lo que crece de ese abono, tallos que se mecen y rizomas que unen las matas.
  const FORMAS = new Set(["rastro", "sedimento", "planta"]);
  SCV.CAPAS_FORMA = FORMAS;
  const C_RASTRO = "#ffcf8a", C_HALO = "#b0703c", C_PLANTA = "#7dffb0", C_RIZOMA = "#3fae86";

  function rangoCapa(partida, nombre) {
    const c = (partida.capas || []).find((k) => k.nombre === nombre);
    return c ? [c.min, c.max] : null;
  }

  function dibujarHabitat(ctx, partida, campo, pr, ahora, noche, ligero) {
    if (!campo) return;
    const n = partida.lado, nn = n * n;
    const rs = rangoCapa(partida, "sedimento"), rr = rangoCapa(partida, "rastro"), rp = rangoCapa(partida, "planta");
    const real = (rango, nombre, i) => rango[0] + valorCampo(campo, nombre, i) * (rango[1] - rango[0]);
    const luz = 1 - 0.35 * noche;
    ctx.save();
    // Halos: el fondo abonado alrededor de donde se pudrió un pellet.
    // (Ambos caminos dejan la mezcla en "lighter", como estaba, para lo que sigue.)
    if (rs && !(ligero && halosLigeros(ctx, ligero, (c) => halosEnLote(c, n, nn, rs, real, pr, ahora, luz))))
      halos(ctx, n, nn, rs, real, pr, ahora, luz);
    // Rizomas: líneas por el fondo que unen celdas con planta.
    if (rp) {
      const hay = new Float32Array(nn);
      for (let i = 0; i < nn; i++) hay[i] = acotar((real(rp, "planta", i) - 0.15) / 0.55, 0, 1);
      ctx.lineWidth = 1;
      for (let i = 0; i < nn; i++) {
        if (hay[i] <= 0) continue;
        const x = i % n, y = Math.floor(i / n), a = pr(x + 0.5, y + 0.5, 0.04);
        for (const [dx, dy] of [[1, 0], [0, 1], [1, 1]]) {
          if (x + dx >= n || y + dy >= n) continue;
          const j = (y + dy) * n + x + dx;
          if (hay[j] <= 0) continue;
          const b = pr(x + dx + 0.5, y + dy + 0.5, 0.04);
          ctx.strokeStyle = rgba(C_RIZOMA, (0.12 + 0.35 * Math.min(hay[i], hay[j])) * luz);
          ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
        }
      }
      // Tallos: de una a cuatro hebras por celda, más altas cuanto más planta hay.
      for (let i = 0; i < nn; i++) {
        const f = hay[i];
        if (f <= 0) continue;
        // Una pradera densa no tapa a las criaturas: hasta dos hebras, y una de cada tres celdas sin tallos.
        if (AZAR[(i * 23 + 7) % AZAR.length] < 0.33) continue;
        const x0 = i % n, y0 = Math.floor(i / n), k = 1 + Math.floor(1.6 * f), alto = 0.5 + 2.2 * f;
        for (let h = 0; h < k; h++) {
          const u = AZAR[(i * 7 + h * 13) % AZAR.length], w = AZAR[(i * 11 + h * 5 + 3) % AZAR.length];
          const bx = x0 + 0.2 + 0.6 * u, by = y0 + 0.2 + 0.6 * w, fase = 6.28 * u + ahora * (0.5 + 0.4 * w);
          ctx.strokeStyle = rgba(C_PLANTA, (0.15 + 0.3 * f) * luz); ctx.lineWidth = 0.6 + 0.5 * f;
          ctx.beginPath();
          let q = pr(bx, by, 0);
          ctx.moveTo(q.x, q.y);
          for (let s = 1; s <= 5; s++) {
            const z = (alto * s) / 5, d = 0.18 * (s / 5) * Math.sin(fase + s * 0.7);
            q = pr(bx + d, by + d * 0.6, z); ctx.lineTo(q.x, q.y);
          }
          ctx.stroke();
          if (f > 0.45) {   // la punta: un símbolo chico, una horquilla
            const t = pr(bx, by, alto), l = 2 + 3 * f;
            ctx.beginPath(); ctx.moveTo(t.x - l, t.y - l); ctx.lineTo(t.x, t.y); ctx.lineTo(t.x + l, t.y - l); ctx.stroke();
          }
        }
      }
    }
    // Pellets frescos: puntos cálidos.
    if (rr) {
      ctx.globalCompositeOperation = "lighter";
      for (let i = 0; i < nn; i++) {
        const v = real(rr, "rastro", i);
        if (v < 0.04) continue;
        const f = acotar(v / 1.5, 0, 1), u = AZAR[(i * 17) % AZAR.length], w = AZAR[(i * 19 + 1) % AZAR.length];
        const q = pr((i % n) + 0.25 + 0.5 * u, Math.floor(i / n) + 0.25 + 0.5 * w, 0.06), r = 1.2 + 2.6 * f;
        ctx.fillStyle = rgba(C_RASTRO, 0.35 + 0.6 * f);
        ctx.beginPath(); ctx.arc(q.x, q.y, r, 0, 6.2832); ctx.fill();
      }
    }
    ctx.restore();
  }

  function halos(ctx, n, nn, rs, real, pr, ahora, luz) {
    ctx.globalCompositeOperation = "lighter";
    for (let i = 0; i < nn; i++) {
      const v = real(rs, "sedimento", i);
      if (v < 0.015) continue;
      const f = acotar(v / 0.2, 0, 1), x = (i % n) + 0.5, y = Math.floor(i / n) + 0.5;
      const r = 0.45 + 1.5 * Math.sqrt(f) + 0.06 * Math.sin(ahora * 0.8 + i);
      circuloPiso(ctx, pr, x, y, r, 0.02, 18);
      ctx.fillStyle = rgba(C_HALO, 0.025 + 0.07 * f); ctx.fill();
      circuloPiso(ctx, pr, x, y, r * 1.15, 0.02, 18);
      ctx.strokeStyle = rgba(C_HALO, (0.05 + 0.25 * f) * luz); ctx.lineWidth = 0.8; ctx.stroke();
    }
  }

  // Los mismos halos en pocas tandas: se agrupan por intensidad (8 niveles) y cada grupo es un solo
  // relleno y un solo trazo. Donde dos halos del mismo grupo se pisan no se suman (casi no se nota),
  // pero son ~16 operaciones en vez de dos por celda.
  function halosEnLote(ctx, n, nn, rs, real, pr, ahora, luz) {
    const NIV = 8, grupos = Array.from({ length: NIV }, () => []);
    for (let i = 0; i < nn; i++) {
      const v = real(rs, "sedimento", i);
      if (v < 0.015) continue;
      const f = acotar(v / 0.2, 0, 1);
      grupos[Math.min(NIV - 1, Math.floor(f * NIV))].push(i);
    }
    ctx.globalCompositeOperation = "lighter";
    ctx.lineWidth = 0.8;
    const anillo = (x, y, r) => {
      for (let j = 0; j <= 10; j++) {   // 10 lados: es un brillo difuso a media resolución
        const a = (j / 10) * 2 * Math.PI, q = pr(x + r * Math.cos(a), y + r * Math.sin(a), 0.02);
        if (j) ctx.lineTo(q.x, q.y); else ctx.moveTo(q.x, q.y);
      }
    };
    grupos.forEach((g, k) => {
      if (!g.length) return;
      const f = (k + 0.5) / NIV;
      for (const trazo of [false, true]) {
        ctx.beginPath();
        for (const i of g) {
          const r = 0.45 + 1.5 * Math.sqrt(f) + 0.06 * Math.sin(ahora * 0.8 + i);
          anillo((i % n) + 0.5, Math.floor(i / n) + 0.5, trazo ? r * 1.15 : r);
        }
        if (trazo) { ctx.strokeStyle = rgba(C_HALO, (0.05 + 0.25 * f) * luz); ctx.stroke(); }
        else { ctx.fillStyle = rgba(C_HALO, 0.025 + 0.07 * f); ctx.fill(); }
      }
    });
  }

  // Transmisión (sin placa de video): los halos son lo más caro del cuadro (cientos de polígonos
  // semitransparentes sumados). Se pintan en un lienzo aparte a media resolución (un brillo difuso:
  // no se nota) y se reusan: medio segundo con la cámara quieta, un octavo de segundo mientras gira
  // (van apenas detrás del terreno; a esa velocidad de giro no se nota). Devuelve false si no puede.
  const CAPA_HALOS = { lienzo: null, clave: "", cuando: -Infinity, base: "" };
  function halosLigeros(ctx, ligero, pintar) {
    if (typeof document === "undefined" || !ctx.getTransform) return false;
    const m = ctx.getTransform(), k = 0.5;
    const ancho = Math.max(1, Math.ceil(MUNDO.ancho * m.a * k)), alto = Math.max(1, Math.ceil(MUNDO.alto * m.d * k));
    const cam = ligero.camara || {};
    const ahora = ligero.ahora || 0;
    const base = [ancho, alto, Math.floor(ahora * 2), ligero.mundo].join("|");
    const clave = base + "|" + [cam.theta, cam.phi, cam.zoom].join("|");
    let c = CAPA_HALOS.lienzo;
    if (!c) c = CAPA_HALOS.lienzo = document.createElement("canvas");
    const soloGiro = CAPA_HALOS.base === base && ahora - CAPA_HALOS.cuando < 0.125;
    if (CAPA_HALOS.clave !== clave && !soloGiro) {
      if (c.width !== ancho || c.height !== alto) { c.width = ancho; c.height = alto; }
      const g = c.getContext("2d");
      g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, ancho, alto);
      g.setTransform(m.a * k, 0, 0, m.d * k, -MUNDO.x * m.a * k, -MUNDO.y * m.d * k);
      pintar(g);
      Object.assign(CAPA_HALOS, { clave, base, cuando: ahora });
    }
    ctx.globalCompositeOperation = "lighter";
    ctx.drawImage(c, MUNDO.x, MUNDO.y, MUNDO.ancho, MUNDO.alto);
    return true;
  }

  function cuadrilatero(ctx, pr, x0, y0, x1, y1, z) {
    const a = pr(x0, y0, z), b = pr(x1, y0, z), c = pr(x1, y1, z), d = pr(x0, y1, z);
    ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.lineTo(c.x, c.y); ctx.lineTo(d.x, d.y); ctx.closePath();
  }

  function circuloPiso(ctx, pr, x, y, r, z, lados) {
    const k = lados || 40;
    ctx.beginPath();
    for (let i = 0; i <= k; i++) {
      const a = (i / k) * 2 * Math.PI, q = pr(x + r * Math.cos(a), y + r * Math.sin(a), z || 0);
      if (i) ctx.lineTo(q.x, q.y); else ctx.moveTo(q.x, q.y);
    }
  }

  // Qué tan repartidos están los modos en la última hora (lo que el agente ve como resumen).
  function mezclaModos(partida, tick, c) {
    const cuenta = {}; let n = 0;
    for (let t = Math.floor(tick) - 60; t <= tick; t += 2) {
      const p = partida.pos(t, c);
      if (!p || p.codigo === "x") continue;
      cuenta[p.modo] = (cuenta[p.modo] || 0) + 1; n++;
    }
    const lista = [];
    let acum = 0;
    for (const m in cuenta) { acum += cuenta[m] / n; lista.push([acum, m]); }
    return lista;
  }

  // Incertidumbre del agente sobre la criatura, en celdas: se abre desde su último despertar.
  // Cada despertar es una observación con ruido: la nube se achica pero no del todo.
  // Una medición exacta (medir, que cuesta tokens) la colapsa en un punto.
  // Con una colonia, medir solo colapsa la nube de las criaturas que estaban en el sector medido.
  function incertidumbre(partida, tick, c) {
    const d = partida.ultimoAntes(partida.despertares, tick);
    const s = (partida.inicio && partida.inicio.lado_sector) || 8;
    const enSector = (l) => {
      if (!l.sector || (partida.criaturas < 2 && !(partida.inicio && partida.inicio.reproduccion))) return true;
      const p = partida.pos(l.tick, c);
      return p && Math.floor(p.x / s) === l.sector[0] && Math.floor(p.y / s) === l.sector[1];
    };
    const m = partida.ultimoAntes((partida.lecturas || []).filter((l) => l.tipo === "medir" && enSector(l)), tick);
    const exacta = !!(m && (!d || m.tick >= d.tick));
    const ultima = exacta ? m : d;
    const desde = ultima ? tick - ultima.tick : tick - (partida.primerTick || 0);
    const base = exacta ? 0.12 : 1.1;
    const sigma = base + (5.5 - base) * (1 - Math.exp(-desde / 300));
    return { sigma, desde, exacta, colapso: ultima && desde < 25 ? 1 - desde / 25 : 0 };
  }

  // ---------------------------------------------------------------- la escena
  const MAX_NUBE = 260, ESTELA = 420;
  const locales = new WeakMap();   // partículas propias cuando el que llama no trae (pruebas, capturas)

  function particulasDe(partida, tick, vista) {
    if (vista.particulas) return vista.particulas;
    let p = locales.get(partida);
    if (!p) { p = new SCV.Particulas(1200); locales.set(partida, p); }
    p.preparar(partida, tick);
    for (let i = 0; i < 40; i++) p.paso(0.1, (vista.ahora || 0) + i * 0.1);   // llegar a un estado parejo
    return p;
  }

  function nodoAgente(n) { return [n / 2, n / 2, 9.5]; }

  // A qué celda apunta una regla (o la acción que acaba de disparar).
  function destinoDe(r, a, partida, tick, campo, s) {
    const n = partida.lado;
    const sector = (q) => [q[0] * s + s / 2, q[1] * s + s / 2];
    if (a && a.sector) return sector(a.sector);
    if (a && a.x !== undefined) return [a.x + 0.5, a.y + 0.5];
    const args = r.args || {};
    if (Array.isArray(args.sector)) return sector(args.sector);
    if (Array.isArray(args.donde)) return [args.donde[0] + 0.5, args.donde[1] + 0.5];
    if (args.sector === "peor" && campo) {
      let mejor = [n / 2, n / 2], max = -1;
      for (let sy = 0; sy < n / s; sy++)
        for (let sx = 0; sx < n / s; sx++) {
          let d = 0;
          for (let y = sy * s; y < (sy + 1) * s; y++) for (let x = sx * s; x < (sx + 1) * s; x++) d += valorCampo(campo, "desechos", y * n + x);
          if (d > max) { max = d; mejor = sector([sx, sy]); }
        }
      return mejor;
    }
    if (args.sector === "criatura" || args.donde === "criatura" || r.accion === "poner_comida") {
      const p = partida.pos(tick); return p ? [p.x, p.y] : [n / 2, n / 2];
    }
    return [n / 2, n / 2];   // temperatura y luz: toda la placa
  }

  function dibujarReglas(ctx, partida, tick, pr, campo, s, ahora) {
    const reglas = partida.reglasDetalleEn(tick);
    const n = partida.lado, [ax, ay, az] = nodoAgente(n);
    const A = pr(ax, ay, az);
    const recientes = partida.entre(partida.acciones, tick - 70, tick);
    if (reglas.length || recientes.length) {
      // El nodo del agente: de ahí salen sus reglas.
      ctx.save(); ctx.shadowColor = P.violeta; ctx.shadowBlur = 14;
      ctx.fillStyle = rgba(P.violeta, 0.9);
      ctx.beginPath(); ctx.moveTo(A.x, A.y - 6); ctx.lineTo(A.x + 5, A.y); ctx.lineTo(A.x, A.y + 6); ctx.lineTo(A.x - 5, A.y); ctx.closePath(); ctx.fill();
      ctx.restore();
      SCV.texto(ctx, "agente", A.x + 10, A.y + 4, { tam: 11, color: P.tenue, espacio: 2 });
    }
    for (const r of reglas) {
      const disparo = [...recientes].reverse().find((a) => a.origen === `regla ${r.id}`);
      const [dx, dy] = destinoDe(r, disparo, partida, tick, campo, s);
      const lado = (r.id % 2 ? 1 : -1) * (1.2 + 0.8 * Math.floor((r.id - 1) / 2));   // cada regla su curva
      const B = pr(dx, dy, 0), M = pr((ax + dx) / 2 + lado, (ay + dy) / 2 - lado, az * 0.75);
      const f = disparo ? 1 - (tick - disparo.tick) / 70 : 0;
      ctx.setLineDash(f > 0 ? [] : [3, 6]);
      ctx.strokeStyle = f > 0 ? rgba(P.regla, 0.4 + 0.6 * f) : rgba("#c9c2ff", 0.4); ctx.lineWidth = 1.2 + 1.8 * f;
      ctx.beginPath(); ctx.moveTo(A.x, A.y); ctx.quadraticCurveTo(M.x, M.y, B.x, B.y); ctx.stroke();
      ctx.setLineDash([]);
      if (f > 0) {
        // Un pulso de luz que baja por la línea.
        const t = acotar(1 - f * 1.6, 0, 1), u = 1 - t;
        const px = u * u * A.x + 2 * u * t * M.x + t * t * B.x, py = u * u * A.y + 2 * u * t * M.y + t * t * B.y;
        ctx.save(); ctx.shadowColor = P.regla; ctx.shadowBlur = 16; ctx.fillStyle = rgba(P.regla, f);
        ctx.beginPath(); ctx.arc(px, py, 3.5, 0, 2 * Math.PI); ctx.fill(); ctx.restore();
        circuloPiso(ctx, pr, dx, dy, 0.6 + (1 - f) * 2.5, 0); ctx.strokeStyle = rgba(P.regla, 0.8 * f); ctx.stroke();
      }
      SCV.texto(ctx, `#${r.id}`, M.x + 6, M.y, { tam: 11, color: P.regla, alfa: 0.35 + 0.65 * f });
    }
  }

  // La criatura: un enjambre de símbolos que se mantiene junto. Cómo se mueve el
  // enjambre dice qué hace: avanzar = compacto y estirado hacia atrás; girar = remolino;
  // escapar = se desarma; pausa = quieto; dormir = respira lento; estrés = tiembla.
  const SIMBOLOS = 30;
  function dibujarEnjambre(ctx, pr, x, y, modo, rumbo, ahora, tn, color, semilla = 0, cuerpo = 1) {
    color = color || COLOR_MODO[modo] || P.blanco;
    const conf = {
      avanzar: [0.55, 0.8, 0], girar: [0.7, 3.2, 0], escapar: [1.5, 1.6, 0.25], pausa: [0.45, 0.15, 0],
      dormir: [0.6, 0.12, 0], dormir_estres: [0.75, 0.5, 0.18], muerta: [1.2, 0.02, 0],
    }[modo] || [0.6, 0.8, 0];
    let [R, vel, temblor] = conf;
    const tam = Math.sqrt(Math.max(0.05, cuerpo));     // las crías, chicas; crecen hasta adultas
    R *= 0.35 + 0.65 * tam;
    if (modo === "dormir") R *= 1 + 0.18 * Math.sin(ahora * 1.1);
    const cola = modo === "avanzar" && rumbo !== null && rumbo !== undefined ? rumbo : null;
    const pts = [];
    const simbolos = Math.max(8, Math.round(SIMBOLOS * (0.3 + 0.7 * tam)));
    for (let i = 0; i < simbolos; i++) {
      const r = R * (0.25 + 0.75 * Math.sqrt(AZAR[(i * 17 + 3) % AZAR.length]));
      const fase = AZAR[(i * 29 + 7 + semilla * 101) % AZAR.length] * 6.283 + ahora * vel * (0.6 + AZAR[(i * 5) % AZAR.length]);
      const incl = (AZAR[(i * 11 + 1) % AZAR.length] - 0.5) * 1.6;
      let px = x + r * Math.cos(fase), py = y + r * Math.sin(fase), pz = 0.7 + r * Math.sin(fase * 0.7 + incl) * 0.6;
      if (cola !== null) { const atras = AZAR[(i * 3 + 2) % AZAR.length] * 0.9; px -= Math.cos(cola) * atras; py -= Math.sin(cola) * atras; }
      if (temblor) { px += (Math.sin(ahora * 37 + i * 3) * temblor); py += (Math.cos(ahora * 41 + i * 5) * temblor); }
      const q = pr(px, py, pz);
      pts.push({ q, i });
    }
    pts.sort((a, b) => a.q.d - b.q.d);
    const k = Math.sqrt(pr.escala / 19);
    ctx.save();
    ctx.shadowColor = color; ctx.shadowBlur = 8;
    ctx.strokeStyle = color; ctx.fillStyle = color; ctx.lineWidth = 1.3;
    ctx.globalAlpha = modo === "muerta" ? 0.35 : 0.95;
    for (const { q, i } of pts) {
      const t = 2.6 * k, tipo = i % 5;
      ctx.beginPath();
      if (tipo === 0) { ctx.moveTo(q.x - t, q.y); ctx.lineTo(q.x + t, q.y); ctx.moveTo(q.x, q.y - t); ctx.lineTo(q.x, q.y + t); ctx.stroke(); }
      else if (tipo === 1) { ctx.moveTo(q.x - t, q.y - t); ctx.lineTo(q.x + t, q.y + t); ctx.moveTo(q.x + t, q.y - t); ctx.lineTo(q.x - t, q.y + t); ctx.stroke(); }
      else if (tipo === 2) { ctx.arc(q.x, q.y, t * 0.9, 0, 2 * Math.PI); ctx.stroke(); }
      else if (tipo === 3) { ctx.moveTo(q.x, q.y - t); ctx.lineTo(q.x + t, q.y + t * 0.8); ctx.lineTo(q.x - t, q.y + t * 0.8); ctx.closePath(); ctx.stroke(); }
      else { ctx.arc(q.x, q.y, 1.4, 0, 2 * Math.PI); ctx.fill(); }
    }
    ctx.restore();
    // Núcleo.
    if (modo !== "muerta") {
      const c = pr(x, y, 0.7), r = 9 * k * (0.4 + 0.6 * tam);
      const gr = ctx.createRadialGradient(c.x, c.y, 0, c.x, c.y, r);
      gr.addColorStop(0, rgba(P.blanco, 0.9)); gr.addColorStop(0.4, rgba(color, 0.6)); gr.addColorStop(1, rgba(color, 0));
      ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(c.x, c.y, r, 0, 2 * Math.PI); ctx.fill();
    }
  }

  // Una cianobacteria: un filamento, una cadena de células verdeazuladas que ondula despacio.
  // Los heterocistos (cuando fija nitrógeno) son células más grandes y pálidas, una cada ~9.
  // De día, con fotosíntesis, suben burbujas de oxígeno. Acurrucada (estrés) se enrolla.
  const C_CIANO = "#3fd6a8", C_HETEROCISTO = "#f2e6a0";
  function dibujarFilamento(ctx, pr, x, y, modo, rumbo, ahora, color, semilla, cuerpo, het, foto) {
    const k = Math.sqrt(pr.escala / 19);
    const celdas = Math.round(8 + 7 * Math.min(2.4, cuerpo));
    const paso = 0.17;
    const dir = rumbo === null || rumbo === undefined ? AZAR[semilla % AZAR.length] * 6.283 : rumbo;
    const enrollado = modo === "dormir_estres" ? 1 : 0;
    const mueve = modo === "avanzar" || modo === "escapar" || modo === "girar";
    const fase = ahora * (mueve ? 1.4 : 0.35) + semilla;
    const tinte = color ? mezclarHex(C_CIANO, color, 0.35) : C_CIANO;
    const muerta = modo === "muerta";
    // Puntos del filamento, centrados en (x, y).
    const pts = [];
    let px = 0, py = 0, ang = dir;
    for (let i = 0; i < celdas; i++) {
      ang += enrollado ? 0.55 : 0.12 * Math.sin(fase + i * 0.45);
      px += paso * Math.cos(ang); py += paso * Math.sin(ang);
      pts.push([px, py]);
    }
    const cx = pts[celdas >> 1][0], cy = pts[celdas >> 1][1];
    ctx.save();
    ctx.globalAlpha = muerta ? 0.3 : modo === "dormir" ? 0.7 : 0.95;
    // La vaina: una línea suave que une las células.
    ctx.strokeStyle = rgba(tinte, 0.35); ctx.lineWidth = 3.2 * k;
    ctx.beginPath();
    pts.forEach(([u, v], i) => { const q = pr(x + u - cx, y + v - cy, 0.5); if (i) ctx.lineTo(q.x, q.y); else ctx.moveTo(q.x, q.y); });
    ctx.stroke();
    ctx.shadowColor = tinte; ctx.shadowBlur = 6;
    pts.forEach(([u, v], i) => {
      const q = pr(x + u - cx, y + v - cy, 0.5);
      const esHet = het && i > 1 && i < celdas - 2 && (i + semilla) % 9 === 0;
      ctx.fillStyle = esHet ? C_HETEROCISTO : tinte;
      ctx.beginPath(); ctx.arc(q.x, q.y, (esHet ? 2.6 : 1.7) * k, 0, 2 * Math.PI); ctx.fill();
    });
    ctx.restore();
    // Burbujas de oxígeno, de día: suben desde el filamento y se desvanecen.
    if (!muerta && foto > 0.05) {
      const nb = Math.min(5, Math.round(foto * 3));
      ctx.strokeStyle = rgba("#d8fff6", 0.6); ctx.lineWidth = 1;
      for (let b = 0; b < nb; b++) {
        const t = (ahora * 0.35 + AZAR[(semilla * 7 + b * 13) % AZAR.length]) % 1;
        const [u, v] = pts[(b * 5 + semilla) % celdas];
        const q = pr(x + u - cx, y + v - cy, 0.5 + t * 3.5);
        ctx.globalAlpha = 1 - t;
        ctx.beginPath(); ctx.arc(q.x, q.y, (1 + 1.5 * t) * k, 0, 2 * Math.PI); ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }
  }

  // Una colonia de Microcystis: muchas células chicas en un mucílago transparente, un racimo
  // irregular que crece con su tamaño. Flotando juntas contra la orilla forman la espuma verde.
  const C_MICRO = "#7fe04a";
  function dibujarColonia(ctx, pr, x, y, modo, ahora, color, semilla, cuerpo, foto) {
    const k = Math.sqrt(pr.escala / 19);
    const muerta = modo === "muerta";
    const tinte = color ? mezclarHex(C_MICRO, color, 0.25) : C_MICRO;
    const R = (0.35 + 0.28 * Math.sqrt(Math.min(2.4, cuerpo)));      // celdas
    const c = pr(x, y, 0.35);
    const radio = R * pr.escala * 0.9;
    // El mucílago: un halo verdoso que respira apenas.
    const gr = ctx.createRadialGradient(c.x, c.y, 0, c.x, c.y, radio * 1.3);
    gr.addColorStop(0, rgba(tinte, muerta ? 0.08 : 0.28)); gr.addColorStop(1, rgba(tinte, 0));
    ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(c.x, c.y, radio * 1.3, 0, 2 * Math.PI); ctx.fill();
    // Las células: un racimo, más denso al centro.
    const celdas = Math.round(14 + 16 * Math.min(2.4, cuerpo));
    ctx.save();
    ctx.globalAlpha = muerta ? 0.3 : modo === "dormir" ? 0.75 : 0.95;
    ctx.fillStyle = tinte; ctx.shadowColor = tinte; ctx.shadowBlur = 4;
    for (let i = 0; i < celdas; i++) {
      const a = AZAR[(i * 13 + semilla * 7) % AZAR.length] * 6.283 + 0.15 * Math.sin(ahora * 0.4 + i);
      const r = R * Math.sqrt(AZAR[(i * 29 + semilla * 3 + 1) % AZAR.length]);
      const q = pr(x + r * Math.cos(a), y + r * Math.sin(a), 0.35 + 0.25 * AZAR[(i * 7 + 2) % AZAR.length]);
      ctx.beginPath(); ctx.arc(q.x, q.y, 1.4 * k, 0, 2 * Math.PI); ctx.fill();
    }
    ctx.restore();
    if (!muerta && foto > 0.05) {     // burbujas de oxígeno, de día
      ctx.strokeStyle = rgba("#e6ffd8", 0.55); ctx.lineWidth = 1;
      for (let b = 0; b < Math.min(4, Math.round(foto * 3)); b++) {
        const t = (ahora * 0.3 + AZAR[(semilla * 11 + b * 17) % AZAR.length]) % 1;
        const q = pr(x + (AZAR[(b * 5 + semilla) % AZAR.length] - 0.5) * R, y + (AZAR[(b * 9 + semilla) % AZAR.length] - 0.5) * R, 0.5 + t * 3.5);
        ctx.globalAlpha = 1 - t; ctx.beginPath(); ctx.arc(q.x, q.y, (1 + 1.5 * t) * k, 0, 2 * Math.PI); ctx.stroke();
      }
      ctx.globalAlpha = 1;
    }
  }

  // Hidra verde: un pólipo de ~1 cm pegado al fondo por el disco basal, con el cuerpo verde por
  // las Chlorella de adentro y una corona de tentáculos que se mece buscando presas. Dormida se
  // contrae; estresada queda hecha una bolita; al cambiar de lugar se inclina hacia donde va.
  const C_HIDRA = "#5fd36a", C_TENTACULO = "#c9f5b0";
  function dibujarHidra(ctx, pr, x, y, modo, rumbo, ahora, color, semilla, cuerpo, luz) {
    const k = Math.sqrt(pr.escala / 19);
    const muerta = modo === "muerta";
    const tinte = color ? mezclarHex(C_HIDRA, color, 0.2) : C_HIDRA;
    const contraida = modo === "dormir" ? 0.45 : modo === "dormir_estres" ? 0.2 : muerta ? 0.15 : 1;
    const alto = (1.4 + 0.5 * Math.sqrt(cuerpo)) * contraida;          // en unidades de altura
    const fase = AZAR[semilla % AZAR.length] * 6.283;
    const inclina = modo === "avanzar" || modo === "escapar" ? 0.35 : 0.08 * Math.sin(ahora * 0.5 + fase);
    const dx = Math.cos(rumbo || fase) * inclina, dy = Math.sin(rumbo || fase) * inclina;
    const base = pr(x, y, 0.05);
    // El disco basal.
    ctx.fillStyle = rgba(tinte, muerta ? 0.2 : 0.5);
    ctx.beginPath(); ctx.ellipse(base.x, base.y, 2.6 * k, 1.4 * k, 0, 0, 2 * Math.PI); ctx.fill();
    // El cuerpo: un tubo que se angosta hacia el pedúnculo.
    const pasos = 8, pts = [];
    for (let i = 0; i <= pasos; i++) {
      const t = i / pasos;
      pts.push(pr(x + dx * t * t * alto * 0.5, y + dy * t * t * alto * 0.5, 0.05 + alto * t));
    }
    ctx.save();
    ctx.lineCap = "round";
    ctx.shadowColor = tinte; ctx.shadowBlur = muerta ? 0 : 6;
    for (let i = 0; i < pasos; i++) {
      const t = (i + 0.5) / pasos;
      ctx.strokeStyle = rgba(tinte, muerta ? 0.25 : 0.9);
      ctx.lineWidth = (1.6 + 2.6 * t) * k * (modo === "dormir_estres" ? 1.6 : 1);
      ctx.beginPath(); ctx.moveTo(pts[i].x, pts[i].y); ctx.lineTo(pts[i + 1].x, pts[i + 1].y); ctx.stroke();
    }
    // La corona de tentáculos (6), que ondulan; contraída casi no se ven.
    const cima = pts[pasos], largo = 1.1 * contraida * (0.8 + 0.3 * Math.sqrt(cuerpo));
    if (contraida > 0.3) {
      ctx.shadowBlur = 3;
      ctx.strokeStyle = rgba(C_TENTACULO, muerta ? 0.2 : 0.75); ctx.lineWidth = 0.9 * k;
      for (let j = 0; j < 6; j++) {
        const a = fase + j * 1.047;
        ctx.beginPath(); ctx.moveTo(cima.x, cima.y);
        for (let u = 1; u <= 5; u++) {
          const f = u / 5, ond = 0.25 * Math.sin(ahora * 1.3 + j * 1.7 + f * 3);
          const q = pr(x + dx * alto * 0.5 + Math.cos(a + ond) * largo * f, y + dy * alto * 0.5 + Math.sin(a + ond) * largo * f,
            0.05 + alto + 0.6 * f - 0.9 * f * f);
          ctx.lineTo(q.x, q.y);
        }
        ctx.stroke();
      }
    }
    // De día, burbujitas de oxígeno de sus algas.
    if (!muerta && luz > 0.3) {
      ctx.shadowBlur = 0; ctx.strokeStyle = rgba("#e6ffd8", 0.5); ctx.lineWidth = 1;
      for (let b = 0; b < 2; b++) {
        const t = (ahora * 0.25 + AZAR[(semilla * 11 + b * 17) % AZAR.length]) % 1;
        const q = pr(x, y, 0.3 + alto * 0.6 + t * 3);
        ctx.globalAlpha = 1 - t; ctx.beginPath(); ctx.arc(q.x + (b - 0.5) * 4 * k, q.y, (0.8 + 1.2 * t) * k, 0, 2 * Math.PI); ctx.stroke();
      }
    }
    ctx.restore();
  }

  const BUF_LOCAL = { buf: null };
  function bufferPara(n) {
    if (!BUF_LOCAL.buf || BUF_LOCAL.buf.length < 7 * n) BUF_LOCAL.buf = new Float32Array(7 * n);
    return BUF_LOCAL.buf;
  }

  // Capa del piso para el modo transmisión: misma resolución que el lienzo, opaca sobre el negro
  // de fondo, para que el resultado sea idéntico a dibujar directo. (No lee el lienzo principal:
  // sin placa de video, esa lectura frena todo el cuadro.)
  const CAPA_PISO = { lienzo: null, clave: "", camara: "" };
  function pisoEnCapa(ctx, camara, ahora, partida, pintar) {
    if (typeof document === "undefined" || !ctx.getTransform || !ctx.canvas) return false;
    const cam = camara || {};
    const deCamara = [cam.theta, cam.phi, cam.zoom].join("|");
    const quieta = deCamara === CAPA_PISO.camara;
    CAPA_PISO.camara = deCamara;
    if (!quieta) return false;
    const m = ctx.getTransform();
    const x0 = Math.round(MUNDO.x * m.a + m.e), y0 = Math.round(MUNDO.y * m.d + m.f);
    const ancho = Math.max(1, Math.round(MUNDO.ancho * m.a)), alto = Math.max(1, Math.round(MUNDO.alto * m.d));
    const clave = [deCamara, ancho, alto, Math.floor(ahora * 4), partida.inicio && partida.inicio.mundo].join("|");
    let c = CAPA_PISO.lienzo;
    if (!c) c = CAPA_PISO.lienzo = document.createElement("canvas");
    if (CAPA_PISO.clave !== clave) {
      if (c.width !== ancho || c.height !== alto) { c.width = ancho; c.height = alto; }
      const g = c.getContext("2d");
      g.setTransform(1, 0, 0, 1, 0, 0);
      g.fillStyle = "#000"; g.fillRect(0, 0, ancho, alto);   // el mismo negro que pone dibujar() debajo
      g.setTransform(m.a, 0, 0, m.d, m.e - x0, m.f - y0);
      g.save(); pintar(g); g.restore();
      CAPA_PISO.clave = clave;
    }
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.globalCompositeOperation = "source-over";
    ctx.drawImage(c, x0, y0);
    ctx.restore();
    return true;
  }

  function dibujarEscena(ctx, partida, tick, est, vista) {
    const n = partida.lado, s = (partida.inicio && partida.inicio.lado_sector) || 8, k = n / s;
    const pr = conSuelo(proyector(vista.camara, n), partida);
    const campo = partida.campoEn(tick);
    const relieve = !!partida.relieve;
    const ahora = vista.ahora || 0;

    ctx.save();
    ctx.beginPath(); ctx.rect(MUNDO.x, MUNDO.y, MUNDO.ancho, MUNDO.alto); ctx.clip();

    // El piso entero (fondo, baldosas, malla, borde, eje, noche, terreno y hábitat).
    const piso = (c) => {
      // Fondo: un brillo muy tenue del color de la peor zona.
      const peor = SCV.peorZona ? SCV.peorZona(est) : "s";
      const c0 = pr(n / 2, n / 2, 0);
      const halo = c.createRadialGradient(c0.x, c0.y, 0, c0.x, c0.y, MUNDO.ancho * 0.42);
      halo.addColorStop(0, rgba(ZONA[peor], peor === "s" ? 0.05 : 0.1)); halo.addColorStop(1, "rgba(0,0,0,0)");
      c.fillStyle = halo; c.fillRect(MUNDO.x, MUNDO.y, MUNDO.ancho, MUNDO.alto);

      // Piso: sectores teñidos por su zona (en baldosas de 2×2 que siguen el relieve), una malla
      // de puntos sobre el terreno, el borde y el eje central.
      const baldosa = relieve ? 2 : s;
      for (let sy = 0; sy < k; sy++)
        for (let sx = 0; sx < k; sx++) {
          const z = campo ? zonaSector(campo, n, s, sx, sy) : "s";
          const pulso = z === "s" ? 1 : 0.75 + 0.25 * Math.sin(ahora * 1.6 + sx + sy);
          c.fillStyle = rgba(ZONA[z], ({ s: 0.018, r: 0.07, c: 0.13 })[z] * pulso);
          for (let by = sy * s; by < (sy + 1) * s; by += baldosa)
            for (let bx = sx * s; bx < (sx + 1) * s; bx += baldosa) {
              const m0 = 0.25 * (bx === sx * s), m1 = 0.25 * (bx + baldosa === (sx + 1) * s);
              const n0 = 0.25 * (by === sy * s), n1 = 0.25 * (by + baldosa === (sy + 1) * s);
              cuadrilatero(c, pr, bx + m0, by + n0, bx + baldosa - m1, by + baldosa - n1, 0); c.fill();
            }
        }
      c.fillStyle = relieve ? "#26233a" : "#1c1a28";
      const pasoMalla = relieve ? 1 : 2;
      for (let y = 0; y <= n; y += relieve ? 2 : 4) for (let x = 0; x <= n; x += pasoMalla) { const q = pr(x, y, 0); c.fillRect(q.x - 0.6, q.y - 0.6, 1.2, 1.2); }
      c.beginPath();
      for (let i = 0; i <= 4 * n; i++) {
        const lado = Math.floor(i / n), t = i % n;
        const [x, y] = lado === 0 ? [t, 0] : lado === 1 ? [n, t] : lado === 2 ? [n - t, n] : lado === 3 ? [0, n - t] : [0, 0];
        const q = pr(x, y, 0);
        if (i) c.lineTo(q.x, q.y); else c.moveTo(q.x, q.y);
      }
      c.strokeStyle = "#34314a"; c.lineWidth = 1; c.stroke();
      const ejeA = pr(n / 2, n / 2, 0), ejeB = pr(n / 2, n / 2, 9.5);
      c.setLineDash([2, 6]); c.strokeStyle = rgba(P.violeta, 0.22);
      c.beginPath(); c.moveTo(ejeA.x, ejeA.y); c.lineTo(ejeB.x, ejeB.y); c.stroke(); c.setLineDash([]);

      // Noche: oscurece el piso (los puntos siguen brillando).
      if (est) {
        const noche = 1 - acotar(est.luz, 0, 1);
        if (noche > 0) {
          c.fillStyle = `rgba(3,2,18,${(0.45 * noche).toFixed(3)})`;
          const b = relieve ? 4 : n;
          for (let y = 0; y < n; y += b) for (let x = 0; x < n; x += b) { cuadrilatero(c, pr, x, y, x + b, y + b, 0); c.fill(); }
        }
      }
      dibujarTerreno(c, partida, campo, pr, est ? 1 - acotar(est.luz, 0, 1) : 0);
      dibujarHabitat(c, partida, campo, pr, ahora, est ? 1 - acotar(est.luz, 0, 1) : 0,
        vista.ligero && !vista.grabado ? { camara: vista.camara, ahora, mundo: partida.inicio && partida.inicio.mundo } : null);
    };
    // En modo transmisión, con la cámara quieta, el piso se pinta 4 veces por segundo en una capa
    // y se reusa entre medio; con la cámara girando se dibuja directo, como siempre.
    if (!(vista.ligero && vista.capaPiso !== false && pisoEnCapa(ctx, vista.camara, ahora, partida, piso))) piso(ctx);

    // Partículas del mundo, estela y nube de probabilidad: todo en un solo lote de puntos.
    const part = particulasDe(partida, tick, vista);
    const ids = partida.tieneMovimiento() ? partida.idsEn(tick) : [];
    const total = Math.max(1, ids.length);
    const estela = total > 6 ? 180 : ESTELA;
    const nubePorCriatura = Math.max(total > 6 ? 25 : 70, Math.floor(MAX_NUBE / total));
    const buf = bufferPara(part.max + total * (nubePorCriatura + estela / 3 + 2));
    let np = part.puntos(pr, buf, 0);
    const elegida = ids.includes(vista.elegida) ? vista.elegida : ids[0];
    const kDe = (id) => (est && est.ids ? est.ids.indexOf(id) : ids.indexOf(id));
    const vivaDe = (id) => {
      const k = kDe(id);
      return !(est && (est.vivas ? est.vivas[k] === false : (k === 0 && est.viva === false)));
    };
    const viva = elegida !== undefined && vivaDe(elegida);
    const yo = elegida !== undefined ? partida.pos(tick, elegida) : null;
    const tonos = new Map(ids.map((id, k) => [id, tonoCriatura(partida, id, k)]));
    for (const cr of ids) {
      const suyo = partida.pos(tick, cr);
      if (!suyo) continue;
      const tono = tonos.get(cr);
      const desde = Math.max(partida.t0, Math.floor(tick) - estela);
      for (let t = Math.floor(tick) - ((Math.floor(tick) - desde) % 3); t >= desde; t -= 3) {
        const p = partida.pos(t, cr);
        if (!p || p.codigo === "x") continue;
        const q = pr(p.x, p.y, 0.15), f = 1 - (tick - t) / estela, c = hexRgb(colorCriatura(p.modo, tono)), o = 7 * np++;
        buf[o] = q.x; buf[o + 1] = q.y; buf[o + 2] = 2.4; buf[o + 3] = c[0]; buf[o + 4] = c[1]; buf[o + 5] = c[2]; buf[o + 6] = 0.8 * f * f;
      }
      if (vivaDe(cr)) {
        const inc = incertidumbre(partida, tick, cr);
        const visto = partida.pos(tick - inc.desde, cr) || suyo;
        const mezcla = mezclaModos(partida, tick, cr);
        const mezclaPos = acotar(inc.desde / 600, 0, 1);
        const bx = visto.x + (suyo.x - visto.x) * mezclaPos, by = visto.y + (suyo.y - visto.y) * mezclaPos;
        const sig = inc.sigma * (1 - (inc.exacta ? 0.95 : 0.6) * inc.colapso);
        for (let j = 0; j < nubePorCriatura; j++) {
          const i = j + cr * 397;
          const fase = ahora * (0.15 + AZAR[(i * 13) % AZAR.length] * 0.35) + i;
          const gx = gauss(i) + 0.25 * Math.sin(fase), gy = gauss(i + 4001) + 0.25 * Math.cos(fase * 1.3);
          const gz = Math.abs(gauss(i + 2003)) * 0.55 + 0.1 * Math.sin(fase * 0.7);
          const q = pr(bx + gx * sig, by + gy * sig, 0.3 + gz * sig);
          const u = AZAR[(i * 31 + 5) % AZAR.length];
          let modo = "avanzar";
          for (const [hasta, m] of mezcla) if (u <= hasta) { modo = m; break; }
          const c = hexRgb(colorCriatura(modo, tono)), o = 7 * np++;
          buf[o] = q.x; buf[o + 1] = q.y; buf[o + 2] = 3;
          buf[o + 3] = c[0]; buf[o + 4] = c[1]; buf[o + 5] = c[2]; buf[o + 6] = 0.22 + 0.55 * (1 - acotar(sig / 6, 0, 1));
        }
      }
    }
    let dibujado = false;
    if (vista.gl && !vista.gl.fallo) {
      try { vista.gl.dibujar(ctx, buf, np, MUNDO.x, MUNDO.y); dibujado = true; }
      catch (e) { vista.gl.fallo = e; }   // sin WebGL: sigue en 2D
    }
    if (!dibujado) SCV.dibujarPuntos2D(ctx, buf, np);

    // Medición exacta: un rayo que baja sobre la criatura.
    for (const l of partida.entre(partida.lecturas || [], tick - 30, tick)) {
      const p = l.sector && total > 1 ? { x: (l.sector[0] + 0.5) * s, y: (l.sector[1] + 0.5) * s } : partida.pos(l.tick);
      if (!p) continue;
      const f = 1 - (tick - l.tick) / 30, abajo = pr(p.x, p.y, 0), arriba = pr(p.x, p.y, l.tipo === "medir" ? 14 : 5);
      ctx.strokeStyle = rgba(l.tipo === "medir" ? "#ffe2b8" : P.violeta, (l.tipo === "medir" ? 0.9 : 0.4) * f);
      ctx.lineWidth = l.tipo === "medir" ? 2.5 : 1;
      ctx.beginPath(); ctx.moveTo(arriba.x, arriba.y); ctx.lineTo(abajo.x, abajo.y); ctx.stroke();
      if (l.tipo === "medir" && tick - l.tick < 20)
        SCV.texto(ctx, "MEDICIÓN EXACTA", arriba.x + 10, arriba.y, { tam: 12, color: "#ffe2b8", espacio: 3, alfa: f });
    }

    dibujarReglas(ctx, partida, tick, pr, campo, s, ahora);
    dibujarSenales(ctx, partida, tick, pr, s);

    // Efipios (huevos de resistencia) o acinetos (células de resistencia) en el fondo: óvalos
    // oscuros con un borde tibio; los acinetos, más grandes y granulosos, color ámbar.
    const micro = !!(partida.inicio && partida.inicio.mundo === "microcystis");
    const ciano = micro || !!(partida.inicio && partida.inicio.mundo === "cianobacterias");
    const hidra = !!(partida.inicio && partida.inicio.hidra);
    for (const [x, y] of partida.efipiosEn ? partida.efipiosEn(tick) : []) {
      const q = pr(x, y, 0.05), r = (ciano ? 3.2 : 2.6) * Math.sqrt(pr.escala / 19);
      ctx.fillStyle = ciano ? "#3a2a0c" : "#120c08"; ctx.beginPath(); ctx.ellipse(q.x, q.y, r * 1.4, r, 0, 0, 2 * Math.PI); ctx.fill();
      ctx.strokeStyle = rgba(ciano ? "#e0b050" : "#c98a4a", 0.55); ctx.lineWidth = 1; ctx.stroke();
    }
    dibujarNacimientos(ctx, partida, tick, pr, tonos);

    // Las criaturas: haz de tensión y enjambre de cada una (la elegida, con su número marcado).
    const varias = total > 1 || !!(partida.inicio && partida.inicio.reproduccion);
    for (const cr of ids) {
      const p = partida.pos(tick, cr);
      if (!p) continue;
      const k = kDe(cr);
      const d = est ? (est.ds ? est.ds[k] : est.D) : 0;
      const cuerpo = est && est.cuerpos && est.cuerpos[k] !== undefined ? est.cuerpos[k] : 1;
      const tn = acotar((d || 0) / 0.3, 0, 1), vive = vivaDe(cr);
      const piso = pr(p.x, p.y, 0), techo = pr(p.x, p.y, 0.7 + tn * 9);
      const colorT = tn < 0.25 ? P.azul : tn < 0.6 ? P.ambar : P.rojo;
      const gr = ctx.createLinearGradient(piso.x, piso.y, techo.x, techo.y);
      gr.addColorStop(0, rgba(colorT, 0.6)); gr.addColorStop(1, rgba(colorT, 0));
      ctx.strokeStyle = gr; ctx.lineWidth = 2;
      ctx.beginPath(); ctx.moveTo(piso.x, piso.y); ctx.lineTo(techo.x, techo.y); ctx.stroke();
      const modo = vive ? p.modo : "muerta", tono = tonos.get(cr);
      if (hidra) dibujarHidra(ctx, pr, p.x, p.y, modo, partida.rumbo(tick, cr), ahora, tono, cr, cuerpo, est ? est.luz : 0);
      else if (micro) dibujarColonia(ctx, pr, p.x, p.y, modo, ahora, tono, cr, cuerpo, est && est.foto ? est.foto[k] || 0 : 0);
      else if (ciano) dibujarFilamento(ctx, pr, p.x, p.y, modo, partida.rumbo(tick, cr), ahora, tono, cr, cuerpo,
        est && est.het ? !!est.het[k] : false, est && est.foto ? est.foto[k] || 0 : 0);
      else dibujarEnjambre(ctx, pr, p.x, p.y, modo, partida.rumbo(tick, cr), ahora, tn, colorCriatura(modo, tono), cr, cuerpo);
      if (varias && (total <= 8 || cr === elegida)) {
        const et = pr(p.x, p.y, 1.2 + 1.2 * Math.sqrt(cuerpo)), color = tono || P.texto;
        if (cr === elegida) { ctx.strokeStyle = rgba(color, 0.8); ctx.lineWidth = 1.2; circuloPiso(ctx, pr, p.x, p.y, 1.6, 0); ctx.stroke(); }
        SCV.texto(ctx, String(cr), et.x, et.y, { tam: cr === elegida ? 13 : 11, color, alinear: "center",
          alfa: vive ? (cr === elegida ? 1 : 0.7) : 0.35 });
      }
    }

    // La celda que mira la lupa.
    const lupa = vista.fondo ? null : celdaLupa(partida, tick, vista);
    if (lupa) {
      cuadrilatero(ctx, pr, lupa.x, lupa.y, lupa.x + 1, lupa.y + 1, 0);
      ctx.strokeStyle = rgba(P.blanco, 0.9); ctx.lineWidth = 1.5; ctx.stroke();
      const a = pr(lupa.x + 0.5, lupa.y + 0.5, 0), b = pr(lupa.x + 0.5, lupa.y + 0.5, 3);
      ctx.strokeStyle = rgba(P.blanco, 0.35); ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.stroke();
    }

    if (viva && yo && !vista.fondo) {
      const inc = incertidumbre(partida, tick, elegida);
      SCV.texto(ctx, `incertidumbre del agente${varias ? ` sobre la ${elegida}` : ""}  σ ${inc.sigma.toFixed(1).replace(".", ",")} celdas`,
        MUNDO.x + MUNDO.ancho - 18, MUNDO.y + 30, { tam: 12, color: P.tenue, espacio: 1, alinear: "right" });
    }
    ctx.restore();
    if (vista.lupaVisible !== false && lupa) dibujarLupa(ctx, partida, tick, est, vista, lupa, part, pr);
  }

  const RGB = {};
  function hexRgb(hex) {
    let c = RGB[hex];
    if (!c) { const v = parseInt(hex.slice(1), 16); c = RGB[hex] = [((v >> 16) & 255) / 255, ((v >> 8) & 255) / 255, (v & 255) / 255]; }
    return c;
  }

  // ---------------------------------------------------------------- lupa
  function celdaLupa(partida, tick, vista) {
    if (vista.lupa) return { x: vista.lupa.x, y: vista.lupa.y, fija: true };
    const ids = partida.idsEn(tick);
    const p = partida.pos(tick, ids.includes(vista.elegida) ? vista.elegida : ids[0]);
    if (!p) return null;
    const n = partida.lado;
    return { x: Math.min(n - 1, Math.max(0, Math.floor(p.x))), y: Math.min(n - 1, Math.max(0, Math.floor(p.y))), fija: false };
  }

  // La lupa va en la esquina izquierda (arriba o abajo) más lejos de la criatura.
  const LUPA = { x: MUNDO.x + 14, abajo: MUNDO.y + MUNDO.alto - 344, arriba: MUNDO.y + 50, ancho: 400, alto: 330 };
  // Disposición de la transmisión (vista.grande): el mundo ocupa casi toda la pantalla y los
  // paneles van achicados a la derecha (ver dibujo.js).
  const MUNDO_NORMAL = Object.assign({}, MUNDO);
  const MUNDO_GRANDE = { x: 30, y: 128, ancho: 1190, alto: 930 };
  function usarMundoGrande(si) {
    Object.assign(MUNDO, si ? MUNDO_GRANDE : MUNDO_NORMAL);
    Object.assign(LUPA, { x: MUNDO.x + 14, abajo: MUNDO.y + MUNDO.alto - 344, arriba: MUNDO.y + 50 });
  }

  function dibujarLupa(ctx, partida, tick, est, vista, celda, part, pr) {
    const ids = partida.idsEn(tick), total = ids.length;
    const varias = total > 1 || !!(partida.inicio && partida.inicio.reproduccion);
    const elegida = ids.includes(vista.elegida) ? vista.elegida : ids[0];
    const yo = partida.pos(tick, elegida);
    let arriba = false;
    if (yo) { const q = pr(yo.x, yo.y, 0); arriba = q.y > MUNDO.y + MUNDO.alto / 2 && q.x < LUPA.x + LUPA.ancho + 40; }
    const L = { x: LUPA.x, y: arriba ? LUPA.arriba : LUPA.abajo, ancho: LUPA.ancho, alto: LUPA.alto };
    LUPA.y = L.y;
    const n = partida.lado, i = celda.y * n + celda.x;
    ctx.save();
    ctx.fillStyle = "rgba(8,7,16,0.88)"; ctx.fillRect(L.x, L.y, L.ancho, L.alto);
    ctx.strokeStyle = "#2c2a40"; ctx.lineWidth = 1; ctx.strokeRect(L.x + 0.5, L.y + 0.5, L.ancho - 1, L.alto - 1);
    const r = partida.relieve, nivel = est && est.nivel_mm ? est.nivel_mm : (r ? r.profundidad : 0);
    const agua = r ? Math.max(2, nivel - r.mm[celda.y * partida.lado + celda.x]) : null;
    SCV.texto(ctx, `LUPA · (${celda.x}, ${celda.y})${agua !== null ? ` · ${agua.toFixed(0)} mm` : ""}`,
      L.x + 14, L.y + 22, { tam: 12, color: P.texto, espacio: 2 });
    SCV.texto(ctx, celda.fija ? "fija · Esc: soltar" : varias ? `sigue a la criatura ${elegida}` : "sigue a la criatura",
      L.x + L.ancho - 14, L.y + 22, { tam: 10, color: P.muy, alinear: "right" });

    // Vecindario de 7×7 visto desde arriba, con los puntos de cada capa.
    const capas = partida.capas, campo = partida.campoEn(tick);
    const R = 3, lado = 19, mx = L.x + 14, my = L.y + 36;
    for (let dy = -R; dy <= R; dy++)
      for (let dx = -R; dx <= R; dx++) {
        const x = celda.x + dx, y = celda.y + dy, px = mx + (dx + R) * lado, py = my + (dy + R) * lado;
        ctx.strokeStyle = "#1c1b2a"; ctx.strokeRect(px + 0.5, py + 0.5, lado - 1, lado - 1);
        if (x < 0 || y < 0 || x >= n || y >= n || !campo) continue;
        capas.forEach((c, l) => {
          const v = valorCampo(campo, c.nombre, y * n + x), e = SCV.estiloDe(c.nombre, l);
          const cuantos = Math.round(6 * Math.min(1.5, v / e.tipico)), col = SCV.colorParticula(e, v);
          ctx.fillStyle = `rgba(${(col[0] * 255) | 0},${(col[1] * 255) | 0},${(col[2] * 255) | 0},0.85)`;
          for (let q = 0; q < cuantos; q++) {
            const h = (y * n + x) * 13 + l * 7 + q * 3;
            ctx.fillRect(px + 2 + AZAR[h % AZAR.length] * (lado - 4), py + 2 + AZAR[(h + 1) % AZAR.length] * (lado - 4), 1.6, 1.6);
          }
        });
      }
    ctx.strokeStyle = P.blanco; ctx.lineWidth = 1.5; ctx.strokeRect(mx + R * lado, my + R * lado, lado, lado);
    ids.forEach((cr, k) => {
      const q = partida.pos(tick, cr);
      if (!q || q.codigo === "x" || Math.abs(q.x - celda.x - 0.5) > R + 0.5 || Math.abs(q.y - celda.y - 0.5) > R + 0.5) return;
      ctx.fillStyle = colorCriatura(q.modo, tonoCriatura(partida, cr, k));
      ctx.beginPath(); ctx.arc(mx + (q.x - celda.x + R) * lado, my + (q.y - celda.y + R) * lado, cr === elegida ? 3.5 : 2.5, 0, 2 * Math.PI); ctx.fill();
    });

    // Valores exactos de la celda, capa por capa, y hacia dónde van (más apretado si son muchas).
    let y = L.y + 48;
    const paso = Math.min(26, (L.alto - 48 - 100) / Math.max(1, capas.length));
    const vx = mx + (2 * R + 1) * lado + 16, ancho = L.x + L.ancho - 14 - vx;
    capas.forEach((c, l) => {
      if (!campo) return;
      const v = valorCampo(campo, c.nombre, i), real = c.min + v * (c.max - c.min);
      const e = SCV.estiloDe(c.nombre, l), col = SCV.colorParticula(e, v);
      const hex = "#" + col.map((u) => ((u * 255) | 0).toString(16).padStart(2, "0")).join("");
      const tend = campo.a ? Math.sign((campo.b[c.nombre] || campo.a[c.nombre])[i] - campo.a[c.nombre][i]) : 0;
      SCV.texto(ctx, c.nombre, vx, y, { tam: paso >= 20 ? 11 : 10, color: P.tenue, espacio: 1 });
      const dec = Math.abs(c.max - c.min) > 5 ? 1 : 3;
      SCV.texto(ctx, `${real.toFixed(dec).replace(".", ",")}${c.unidad ? " " + c.unidad : ""} ${tend > 0 ? "↑" : tend < 0 ? "↓" : "→"}`,
        vx + ancho, y, { tam: paso >= 20 ? 12 : 10, color: P.texto, alinear: "right" });
      if (paso >= 20) {
        ctx.fillStyle = "#16151f"; ctx.fillRect(vx, y + 5, ancho, 3);
        ctx.fillStyle = hex; ctx.fillRect(vx, y + 5, ancho * acotar(v, 0, 1), 3);
      } else {
        ctx.fillStyle = hex; ctx.fillRect(vx - 7, y - 6, 3, 3);
      }
      y += paso;
    });

    // La celda en las últimas 24 h (cada capa entre su mínimo y su máximo).
    const gx = L.x + 14, gy = L.y + L.alto - 86, ga = L.ancho - 28, gh = 64, VENT = 24 * 60, desde = tick - VENT;
    SCV.texto(ctx, "esta celda · últimas 24 h", gx, gy - 8, { tam: 10, color: P.muy, espacio: 1 });
    ctx.fillStyle = "#14131d"; ctx.fillRect(gx, gy, ga, gh);
    capas.forEach((c, l) => {
      const serie = partida.serieCelda(c.nombre, i, desde, tick);
      if (serie.length < 2) return;
      const e = SCV.estiloDe(c.nombre, l), col = SCV.colorParticula(e, serie[serie.length - 1].v);
      ctx.strokeStyle = `rgba(${(col[0] * 255) | 0},${(col[1] * 255) | 0},${(col[2] * 255) | 0},0.9)`; ctx.lineWidth = 1.3;
      ctx.beginPath();
      serie.forEach((p, k) => {
        const X = gx + ((p.tick - desde) / VENT) * ga, Y = gy + gh - acotar(p.v, 0, 1) * gh;
        if (k) ctx.lineTo(X, Y); else ctx.moveTo(X, Y);
      });
      ctx.stroke();
    });
    ctx.restore();
  }

  function dibujarSenales(ctx, partida, tick, pr, s) {
    const VIDA_D = 150;
    for (const d of partida.entre(partida.despertares, tick - VIDA_D, tick)) {
      const edad = tick - d.tick, p = partida.pos(d.tick);
      if (!p) continue;
      for (let i = 0; i < 3; i++) {
        const e = edad - i * 18;
        if (e < 0) continue;
        const f = 1 - e / VIDA_D;
        ctx.strokeStyle = rgba(P.blanco, 0.7 * f * f); ctx.lineWidth = 1.4;
        circuloPiso(ctx, pr, p.x, p.y, 0.8 + e * 0.09, 0); ctx.stroke();
      }
      if (edad < 70) {
        const q = pr(p.x, p.y, 3);
        SCV.texto(ctx, "OBSERVA", q.x + 18, q.y, { tam: 13, color: P.blanco, espacio: 3, alfa: 1 - edad / 70 });
      }
    }
    const VIDA_A = 80;
    for (const a of partida.entre(partida.acciones, tick - VIDA_A, tick)) {
      const edad = tick - a.tick, f = 1 - edad / VIDA_A;
      const esRegla = String(a.origen || "").startsWith("regla");
      const color = esRegla ? P.regla : P.blanco;
      ctx.strokeStyle = rgba(color, 0.8 * f); ctx.lineWidth = 2;
      const etiqueta = (esRegla ? a.origen.replace(/regla\s*/, "regla #") : "agente") + " · " + (SCV.NOMBRE_ACCION[a.accion] || a.accion);
      let ancla;
      if (a.sector) {
        const e = edad * 0.02, sx = a.sector[0] * s, sy = a.sector[1] * s;
        cuadrilatero(ctx, pr, sx - e, sy - e, sx + s + e, sy + s + e, 0); ctx.stroke();
        ancla = pr(sx + s / 2, sy + s / 2, 1.5);
      } else if (a.x !== undefined) {
        circuloPiso(ctx, pr, a.x + 0.5, a.y + 0.5, 0.4 + edad * 0.04, 0); ctx.stroke();
        ancla = pr(a.x + 0.5, a.y + 0.5, 1.5);
      } else {
        let tono = color;
        if (a.accion === "ajustar_temperatura") tono = (a.delta || 0) < 0 ? "#6fb6ff" : P.naranja;
        const n = partida.lado, e = edad * 0.01;
        ctx.strokeStyle = rgba(tono, 0.7 * f); ctx.lineWidth = 3;
        cuadrilatero(ctx, pr, -e, -e, n + e, n + e, 0); ctx.stroke();
        const detalle = a.accion === "ajustar_temperatura" && a.delta !== undefined
          ? ` ${a.delta > 0 ? "+" : ""}${a.delta.toFixed(1).replace(".", ",")} °C` : a.modo ? " " + a.modo : "";
        SCV.texto(ctx, etiqueta + detalle, MUNDO.x + MUNDO.ancho - 18, MUNDO.y + MUNDO.alto - 18,
          { tam: 13, color: tono, alinear: "right", espacio: 1, alfa: f });
        continue;
      }
      SCV.texto(ctx, etiqueta, ancla.x + 10, ancla.y, { tam: 12, color, espacio: 1, alfa: f });
    }
  }

  // ---------------------------------------------------------------- cámara automática
  // Si nadie toca la vista durante `cada` segundos, elige un ángulo al azar y va
  // hacia él despacio. Arrastrar con el mouse gira; la rueda acerca; doble clic vuelve.
  const ZOOM_MAXIMO = 10;     // bien de cerca: una celda (1 cm²) llena buena parte de la vista
  class Camara {
    constructor(cada) {
      this.cada = cada > 0 ? cada : 77;
      this.actual = Object.assign({}, CAMARA_INICIAL);
      this.desde = null; this.hacia = null; this.t0 = 0; this.duracion = 9;
      this.ultimoToque = -Infinity; this.ultimoCambio = 0;
    }
    tocar(ahora) { this.ultimoToque = ahora; this.hacia = null; }
    girar(dx, dy, ahora) {
      this.tocar(ahora);
      this.actual.theta += dx * 0.008;
      this.actual.phi = acotar(this.actual.phi + dy * 0.006, 0.12, 1.5);
    }
    // Acercar: con ``foco`` (la celda bajo el mouse o entre los dedos), esa celda queda quieta en
    // la pantalla, como en un mapa.
    acercar(factor, ahora, foco, lado) {
      this.tocar(ahora);
      const a = this.actual, antes = a.zoom;
      a.zoom = acotar(a.zoom * factor, 0.55, ZOOM_MAXIMO);
      if (foco && lado) {
        const k = antes / a.zoom, mx = lado / 2 + (a.ox || 0), my = lado / 2 + (a.oy || 0);
        this.centrar(foco.x - (foco.x - mx) * k - lado / 2, foco.y - (foco.y - my) * k - lado / 2, lado);
      }
    }
    // Correr la vista: ``dx, dy`` en celdas del piso.
    mover(dx, dy, ahora, lado) {
      this.tocar(ahora);
      this.centrar((this.actual.ox || 0) + dx, (this.actual.oy || 0) + dy, lado);
    }
    centrar(ox, oy, lado) {
      const m = (lado || 32) / 2;
      this.actual.ox = acotar(ox, -m, m); this.actual.oy = acotar(oy, -m, m);
    }
    reiniciar(ahora) { this.tocar(ahora); this.actual = Object.assign({}, CAMARA_INICIAL); }
    actualizar(ahora, azar) {
      azar = azar || Math.random;
      const quieto = ahora - Math.max(this.ultimoToque, this.ultimoCambio);
      if (!this.hacia && quieto >= this.cada) {
        this.desde = Object.assign({}, this.actual);
        // Ángulo nuevo: al menos 60° más allá, para que se note el cambio.
        const giro = (Math.PI / 3 + azar() * (4 * Math.PI / 3)) * (azar() < 0.5 ? -1 : 1);
        this.hacia = { theta: this.actual.theta + giro, phi: 0.3 + azar() * 0.95, zoom: 0.85 + azar() * 0.45, ox: 0, oy: 0 };
        this.t0 = ahora; this.ultimoCambio = ahora;
      }
      if (this.hacia) {
        const f = acotar((ahora - this.t0) / this.duracion, 0, 1);
        const e = f < 0.5 ? 4 * f * f * f : 1 - Math.pow(-2 * f + 2, 3) / 2;   // suave al salir y al llegar
        for (const k of ["theta", "phi", "zoom", "ox", "oy"])
          this.actual[k] = (this.desde[k] || 0) + (this.hacia[k] - (this.desde[k] || 0)) * e;
        if (f >= 1) { this.hacia = null; this.ultimoCambio = ahora; }
      }
      return this.actual;
    }
  }

  SCV.usarMundoGrande = usarMundoGrande;
  Object.assign(SCV, { PALETA: P, ZONA_COLOR: ZONA, COLOR_MODO, MUNDO_3D: MUNDO, dibujarEscena, orbital, proyector,
    Camara, CAMARA_INICIAL, incertidumbre, rgba, CODIGO_A_MODO, LUPA, TONO_CRIATURA, colorCriatura, tonoCriatura, hexDeTono,
    proyectorConSuelo, EXAGERACION, curvasDeNivel });
  if (typeof module !== "undefined") module.exports = SCV;
})(typeof globalThis !== "undefined" ? globalThis : this);
