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
  const CODIGO_A_MODO = { a: "avanzar", g: "girar", e: "escapar", p: "pausa", d: "dormir", s: "dormir_estres" };

  const MUNDO = { x: 40, y: 128, ancho: 904, alto: 876 };   // la ventana del mundo en la pantalla
  const ALTO_COMIDA = 5;        // altura (en celdas) de una celda con comida 1
  const CAMARA_INICIAL = { theta: Math.PI / 4, phi: Math.atan(1 / Math.SQRT2), zoom: 1.08 };   // isométrica clásica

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
    const medio = lado / 2;
    function p(x, y, z) {
      const dx = x - medio, dy = y - medio;
      const rx = dx * ct - dy * st, ry = dx * st + dy * ct;
      return { x: cx + escala * rx, y: cy + escala * (ry * sp - (z || 0) * cp), d: ry * cp + (z || 0) * sp };
    }
    p.escala = escala; p.camara = c;
    return p;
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
    if (campo.a) return campo.a[nombre][i] + (campo.b[nombre][i] - campo.a[nombre][i]) * campo.f;
    return campo[nombre][i];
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

  function cuadrilatero(ctx, pr, x0, y0, x1, y1, z) {
    const a = pr(x0, y0, z), b = pr(x1, y0, z), c = pr(x1, y1, z), d = pr(x0, y1, z);
    ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.lineTo(c.x, c.y); ctx.lineTo(d.x, d.y); ctx.closePath();
  }

  function circuloPiso(ctx, pr, x, y, r, z) {
    ctx.beginPath();
    for (let i = 0; i <= 40; i++) {
      const a = (i / 40) * 2 * Math.PI, q = pr(x + r * Math.cos(a), y + r * Math.sin(a), z || 0);
      if (i) ctx.lineTo(q.x, q.y); else ctx.moveTo(q.x, q.y);
    }
  }

  // Qué tan repartidos están los modos en la última hora (lo que el agente ve como resumen).
  function mezclaModos(partida, tick) {
    const cuenta = {}; let n = 0;
    for (let t = Math.floor(tick) - 60; t <= tick; t += 2) {
      const p = partida.pos(t);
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
  function incertidumbre(partida, tick) {
    const d = partida.ultimoAntes(partida.despertares, tick);
    const m = partida.ultimoAntes((partida.lecturas || []).filter((l) => l.tipo === "medir"), tick);
    const exacta = !!(m && (!d || m.tick >= d.tick));
    const ultima = exacta ? m : d;
    const desde = ultima ? tick - ultima.tick : tick - (partida.primerTick || 0);
    const base = exacta ? 0.12 : 1.1;
    const sigma = base + (5.5 - base) * (1 - Math.exp(-desde / 300));
    return { sigma, desde, exacta, colapso: ultima && desde < 25 ? 1 - desde / 25 : 0 };
  }

  // ---------------------------------------------------------------- la escena
  function dibujarEscena(ctx, partida, tick, est, vista) {
    const n = partida.lado, s = (partida.inicio && partida.inicio.lado_sector) || 8, k = n / s;
    const pr = proyector(vista.camara, n);
    const campo = partida.campoEn(tick);
    const ahora = vista.ahora || 0;

    ctx.save();
    ctx.beginPath(); ctx.rect(MUNDO.x, MUNDO.y, MUNDO.ancho, MUNDO.alto); ctx.clip();

    // Fondo: un brillo muy tenue del color de la peor zona.
    const peor = SCV.peorZona ? SCV.peorZona(est) : "s";
    const c0 = pr(n / 2, n / 2, 0);
    const halo = ctx.createRadialGradient(c0.x, c0.y, 0, c0.x, c0.y, MUNDO.ancho * 0.42);
    halo.addColorStop(0, rgba(ZONA[peor], peor === "s" ? 0.05 : 0.1)); halo.addColorStop(1, "rgba(0,0,0,0)");
    ctx.fillStyle = halo; ctx.fillRect(MUNDO.x, MUNDO.y, MUNDO.ancho, MUNDO.alto);

    // Piso: sectores teñidos por su zona.
    for (let sy = 0; sy < k; sy++)
      for (let sx = 0; sx < k; sx++) {
        const z = campo ? zonaSector(campo, n, s, sx, sy) : "s";
        const pulso = z === "s" ? 1 : 0.75 + 0.25 * Math.sin(ahora * 1.6 + sx + sy);
        cuadrilatero(ctx, pr, sx * s + 0.25, sy * s + 0.25, (sx + 1) * s - 0.25, (sy + 1) * s - 0.25, 0);
        ctx.fillStyle = rgba(ZONA[z], ({ s: 0.06, r: 0.14, c: 0.22 })[z] * pulso); ctx.fill();
      }
    // Retícula de puntos y borde.
    ctx.fillStyle = "#2a2838";
    for (let y = 0; y <= n; y += 2) for (let x = 0; x <= n; x += 2) { const q = pr(x, y, 0); ctx.fillRect(q.x - 0.6, q.y - 0.6, 1.2, 1.2); }
    cuadrilatero(ctx, pr, 0, 0, n, n, 0); ctx.strokeStyle = "#34314a"; ctx.lineWidth = 1; ctx.stroke();

    // Eje central: la línea vertical alrededor de la que gira la cámara.
    const ejeA = pr(n / 2, n / 2, 0), ejeB = pr(n / 2, n / 2, ALTO_COMIDA * 1.6);
    ctx.setLineDash([2, 6]); ctx.strokeStyle = rgba(P.violeta, 0.25);
    ctx.beginPath(); ctx.moveTo(ejeA.x, ejeA.y); ctx.lineTo(ejeB.x, ejeB.y); ctx.stroke(); ctx.setLineDash([]);

    // Desechos: cruces sobre el piso.
    if (campo) {
      ctx.lineWidth = 1.3;
      for (let y = 0; y < n; y++)
        for (let x = 0; x < n; x++) {
          const des = valorCampo(campo, "desechos", y * n + x);
          if (des < 0.05) continue;
          const r = 0.15 + 0.35 * des, cx = x + 0.5, cy = y + 0.5;
          const a = pr(cx - r, cy - r, 0), b = pr(cx + r, cy + r, 0), c = pr(cx + r, cy - r, 0), d = pr(cx - r, cy + r, 0);
          ctx.strokeStyle = rgba(P.desecho, 0.3 + 0.6 * des);
          ctx.beginPath(); ctx.moveTo(a.x, a.y); ctx.lineTo(b.x, b.y); ctx.moveTo(c.x, c.y); ctx.lineTo(d.x, d.y); ctx.stroke();
        }
    }

    // Anillos de despertar (la "medición") y pulsos de acciones, sobre el piso.
    dibujarSenales(ctx, partida, tick, pr, s);

    // Una medición exacta: un destello que baja como un rayo sobre la criatura.
    for (const l of partida.entre(partida.lecturas || [], tick - 30, tick)) {
      const p = partida.pos(l.tick);
      if (!p) continue;
      const f = 1 - (tick - l.tick) / 30, abajo = pr(p.x, p.y, 0), arriba = pr(p.x, p.y, l.tipo === "medir" ? 14 : 5);
      ctx.strokeStyle = rgba(l.tipo === "medir" ? "#ffe2b8" : P.violeta, (l.tipo === "medir" ? 0.9 : 0.4) * f);
      ctx.lineWidth = l.tipo === "medir" ? 2.5 : 1;
      ctx.beginPath(); ctx.moveTo(arriba.x, arriba.y); ctx.lineTo(abajo.x, abajo.y); ctx.stroke();
      if (l.tipo === "medir" && tick - l.tick < 20)
        SCV.texto(ctx, "MEDICIÓN EXACTA", arriba.x + 10, arriba.y, { tam: 12, color: "#ffe2b8", espacio: 3, alfa: f });
    }

    // Lo que tiene altura se ordena por profundidad: comida, estela, nube y criatura.
    const cosas = [];
    if (campo) {
      for (let y = 0; y < n; y++)
        for (let x = 0; x < n; x++) {
          const i = y * n + x, com = valorCampo(campo, "comida", i);
          if (com < 0.02) continue;
          const jx = (AZAR[i] - 0.5) * 0.5, jy = (AZAR[(i * 7 + 3) % AZAR.length] - 0.5) * 0.5;
          const q = pr(x + 0.5 + jx, y + 0.5 + jy, com * ALTO_COMIDA);
          cosas.push({ d: q.d, t: 0, x: q.x, y: q.y, v: com });
        }
    }
    const viva = !(est && est.viva === false);
    const yo = partida.pos(tick);
    if (yo && partida.tieneMovimiento()) {
      const ESTELA = 420, PASO = 3;
      const desde = Math.max(partida.t0, Math.floor(tick) - ESTELA);
      for (let t = Math.floor(tick) - ((Math.floor(tick) - desde) % PASO); t >= desde; t -= PASO) {
        const p = partida.pos(t);
        if (!p || p.codigo === "x") continue;
        const q = pr(p.x, p.y, 0.15);
        cosas.push({ d: q.d, t: 1, x: q.x, y: q.y, f: 1 - (tick - t) / ESTELA, modo: p.modo });
      }
      if (viva) {
        // La nube: dónde puede estar la criatura según lo último que vio el agente.
        const inc = incertidumbre(partida, tick);
        const visto = partida.pos(tick - inc.desde) || yo;   // dónde la vio por última vez
        const mezcla = mezclaModos(partida, tick);
        const N = 220;
        for (let i = 0; i < N; i++) {
          const fase = ahora * (0.15 + AZAR[(i * 13) % AZAR.length] * 0.35) + i;
          const gx = gauss(i) + 0.25 * Math.sin(fase), gy = gauss(i + 4001) + 0.25 * Math.cos(fase * 1.3);
          const gz = Math.abs(gauss(i + 2003)) * 0.55 + 0.1 * Math.sin(fase * 0.7);
          // Entre el lugar visto y el real, según cuánto pasó: el centro también se corre.
          const mezclaPos = acotar(inc.desde / 600, 0, 1);
          const bx = visto.x + (yo.x - visto.x) * mezclaPos, by = visto.y + (yo.y - visto.y) * mezclaPos;
          const sig = inc.sigma * (1 - (inc.exacta ? 0.95 : 0.6) * inc.colapso);
          const q = pr(bx + gx * sig, by + gy * sig, 0.3 + gz * sig);
          const u = AZAR[(i * 31 + 5) % AZAR.length];
          let modo = "avanzar";
          for (const [hasta, m] of mezcla) if (u <= hasta) { modo = m; break; }
          cosas.push({ d: q.d, t: 2, x: q.x, y: q.y, modo, a: 0.16 + 0.5 * (1 - acotar(sig / 6, 0, 1)) });
        }
      }
      const q = pr(yo.x, yo.y, 0.6);
      cosas.push({ d: q.d, t: 3, x: q.x, y: q.y, modo: viva ? yo.modo : "muerta", px: yo.x, py: yo.y });
    }
    cosas.sort((a, b) => a.d - b.d);

    for (const c of cosas) {
      if (c.t === 0) {
        ctx.fillStyle = rgba(P.comida, 0.12 + 0.55 * c.v * c.v + 0.2 * c.v);
        ctx.beginPath(); ctx.arc(c.x, c.y, 0.8 + 3.4 * c.v * Math.sqrt(pr.escala / 19), 0, 2 * Math.PI); ctx.fill();
      } else if (c.t === 1) {
        ctx.fillStyle = rgba(COLOR_MODO[c.modo] || P.blanco, 0.75 * c.f * c.f);
        ctx.fillRect(c.x - 1, c.y - 1, 2, 2);
      } else if (c.t === 2) {
        ctx.fillStyle = rgba(COLOR_MODO[c.modo] || P.blanco, c.a);
        ctx.beginPath(); ctx.arc(c.x, c.y, 1.4, 0, 2 * Math.PI); ctx.fill();
      } else {
        // La criatura: haz vertical con la tensión ("nivel de energía") y el orbital.
        const tn = est ? acotar(est.D / 0.3, 0, 1) : 0;
        const piso = pr(c.px, c.py, 0), techo = pr(c.px, c.py, 0.6 + tn * 9);
        const colorT = tn < 0.25 ? P.azul : tn < 0.6 ? P.ambar : P.rojo;
        const gr = ctx.createLinearGradient(piso.x, piso.y, techo.x, techo.y);
        gr.addColorStop(0, rgba(colorT, 0.6)); gr.addColorStop(1, rgba(colorT, 0));
        ctx.strokeStyle = gr; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.moveTo(piso.x, piso.y); ctx.lineTo(techo.x, techo.y); ctx.stroke();
        ctx.strokeStyle = rgba(P.blanco, 0.2); ctx.lineWidth = 1;
        circuloPiso(ctx, pr, c.px, c.py, 0.6, 0); ctx.stroke();
        orbital(ctx, c.modo, c.x, c.y, 11 * Math.sqrt(pr.escala / 19), ahora, 24);
      }
    }

    // Noche, calor y frío: tiñen el piso y un halo alrededor, sin bordes duros.
    if (est) {
      const noche = 1 - acotar(est.luz, 0, 1);
      if (noche > 0) { cuadrilatero(ctx, pr, 0, 0, n, n, 0); ctx.fillStyle = `rgba(3,2,18,${(0.35 * noche).toFixed(3)})`; ctx.fill(); }
      const t = est.ind.temperatura;
      let tono = null, a = 0;
      if (t > 22) { tono = P.rojo; a = acotar((t - 22) / 6, 0, 1); }
      else if (t < 18) { tono = P.azul; a = acotar((18 - t) / 5, 0, 1); }
      if (tono) {
        cuadrilatero(ctx, pr, 0, 0, n, n, 0); ctx.fillStyle = rgba(tono, 0.14 * a); ctx.fill();
        const gr = ctx.createRadialGradient(c0.x, c0.y, MUNDO.ancho * 0.1, c0.x, c0.y, MUNDO.ancho * 0.42);
        gr.addColorStop(0, rgba(tono, 0.12 * a)); gr.addColorStop(1, rgba(tono, 0));
        ctx.fillStyle = gr; ctx.fillRect(MUNDO.x, MUNDO.y, MUNDO.ancho, MUNDO.alto);
      }
    }

    // La incertidumbre del agente, en números.
    if (viva && yo) {
      const inc = incertidumbre(partida, tick);
      const txt = `incertidumbre del agente  σ ${inc.sigma.toFixed(1).replace(".", ",")} celdas`;
      SCV.texto(ctx, txt, MUNDO.x + 18, MUNDO.y + MUNDO.alto - 18, { tam: 12, color: P.tenue, espacio: 1 });
    }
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
    acercar(factor, ahora) { this.tocar(ahora); this.actual.zoom = acotar(this.actual.zoom * factor, 0.55, 2.6); }
    reiniciar(ahora) { this.tocar(ahora); this.actual = Object.assign({}, CAMARA_INICIAL); }
    actualizar(ahora, azar) {
      azar = azar || Math.random;
      const quieto = ahora - Math.max(this.ultimoToque, this.ultimoCambio);
      if (!this.hacia && quieto >= this.cada) {
        this.desde = Object.assign({}, this.actual);
        // Ángulo nuevo: al menos 60° más allá, para que se note el cambio.
        const giro = (Math.PI / 3 + azar() * (4 * Math.PI / 3)) * (azar() < 0.5 ? -1 : 1);
        this.hacia = { theta: this.actual.theta + giro, phi: 0.3 + azar() * 0.95, zoom: 0.85 + azar() * 0.45 };
        this.t0 = ahora; this.ultimoCambio = ahora;
      }
      if (this.hacia) {
        const f = acotar((ahora - this.t0) / this.duracion, 0, 1);
        const e = f < 0.5 ? 4 * f * f * f : 1 - Math.pow(-2 * f + 2, 3) / 2;   // suave al salir y al llegar
        for (const k of ["theta", "phi", "zoom"]) this.actual[k] = this.desde[k] + (this.hacia[k] - this.desde[k]) * e;
        if (f >= 1) { this.hacia = null; this.ultimoCambio = ahora; }
      }
      return this.actual;
    }
  }

  Object.assign(SCV, { PALETA: P, ZONA_COLOR: ZONA, COLOR_MODO, MUNDO_3D: MUNDO, dibujarEscena, orbital, proyector,
    Camara, CAMARA_INICIAL, incertidumbre, rgba, CODIGO_A_MODO });
  if (typeof module !== "undefined") module.exports = SCV;
})(typeof globalThis !== "undefined" ? globalThis : this);
