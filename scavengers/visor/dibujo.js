// SCAVENGERS · visor: dibuja un cuadro de 1920×1080 en un canvas 2D.
// dibujar(ctx, partida, tick, vista) no guarda estado: el mismo tick da el mismo cuadro
// (salvo las animaciones que usan vista.ahora, en segundos reales).
(function (g) {
  "use strict";
  const SCV = g.SCV || (g.SCV = {});

  const W = 1920, H = 1080;
  const MONO = '"DejaVu Sans Mono", "JetBrains Mono", "SF Mono", Menlo, Consolas, monospace';

  const C = {
    texto: "#e9e6dc", tenue: "#8d8a82", muy: "#4b4945", linea: "#1d1c1a", fondoBarra: "#151514",
    amarillo: "#ffd84a", rosa: "#ff5fa2", cian: "#5fe1ff", verde: "#6ff0b4", violeta: "#a48cff",
    naranja: "#ff8a3d", rojo: "#ff4b5c", blanco: "#ffffff", regla: "#7dffcf",
  };
  const ZONA = { s: C.cian, r: "#ffb547", c: C.rojo };
  const NOMBRE_ZONA = { s: "seguro", r: "riesgo", c: "colapso" };
  const NIVEL = { s: 0, r: 1, c: 2 };

  const MUNDO = { x: 64, y: 138, lado: 856 };
  const DER = { x: 1000, ancho: 856 };

  const COLOR_MODO = {
    avanzar: C.amarillo, girar: C.rosa, escapar: C.naranja, pausa: C.cian,
    dormir: C.violeta, dormir_estres: C.rosa, muerta: C.tenue,
  };
  const NOMBRE_MODO = {
    avanzar: "avanza", girar: "gira", escapar: "escapa", pausa: "en pausa",
    dormir: "duerme", dormir_estres: "duerme por estrés", muerta: "sin criatura",
  };
  const NOMBRE_ACCION = {
    poner_comida: "comida", ajustar_sal: "sal", ajustar_temperatura: "temperatura",
    luz: "luz", limpiar: "limpieza", tocar_suave: "toque",
  };
  const NOMBRE_PERT = {
    ola_de_calor: "OLA DE CALOR", plaga: "PLAGA", evaporacion: "EVAPORACIÓN", contaminacion: "CONTAMINACIÓN",
  };

  // ---------------------------------------------------------------- tonalidad (compartida con sonido.js)
  const QUINTAS = ["C", "G", "D", "A", "E", "B", "F♯", "D♭", "A♭", "E♭", "B♭", "F"];
  // Cada zona del mundo tiene su tonalidad, cada vez más lejos de C en el círculo de quintas.
  const TONO_ZONA = { s: { i: 0, calidad: "mayor" }, r: { i: 3, calidad: "menor" }, c: { i: 6, calidad: "disminuido" } };

  function peorZona(est) {
    if (!est || !est.z) return "s";
    let peor = "s";
    for (const k in est.z) if (NIVEL[est.z[k]] > NIVEL[peor]) peor = est.z[k];
    if (est.viva === false) peor = "c";
    return peor;
  }

  function tonalidad(est) {
    const z = peorZona(est);
    const t = TONO_ZONA[z];
    const sufijo = t.calidad === "mayor" ? "" : t.calidad === "menor" ? "m" : "°";
    return { zona: z, indice: t.i, nombre: QUINTAS[t.i] + sufijo, calidad: t.calidad };
  }

  // ---------------------------------------------------------------- utilidades
  const acotar = (v, a, b) => (v < a ? a : v > b ? b : v);
  function rgba(hex, a) {
    const n = parseInt(hex.slice(1), 16);
    return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${acotar(a, 0, 1).toFixed(3)})`;
  }
  function num(v, dec) { return v.toFixed(dec).replace(".", ","); }
  function hora(tick, tpd) {
    const d = Math.floor(tick / tpd), r = ((tick % tpd) + tpd) % tpd;
    const hh = Math.floor(r / 60), mm = Math.floor(r % 60);
    return { dia: d, hh, mm, texto: `día ${d} ${String(hh).padStart(2, "0")}:${String(mm).padStart(2, "0")}` };
  }
  function haceTexto(ticks) {
    if (ticks < 60) return `hace ${Math.max(0, Math.round(ticks))} min`;
    const h = Math.floor(ticks / 60), m = Math.round(ticks % 60);
    return m ? `hace ${h} h ${m} min` : `hace ${h} h`;
  }

  function fuente(ctx, tam, peso) { ctx.font = `${peso || ""} ${tam}px ${MONO}`.trim(); }
  function texto(ctx, s, x, y, o) {
    o = o || {};
    fuente(ctx, o.tam || 16, o.peso);
    ctx.fillStyle = o.color || C.texto;
    ctx.textAlign = o.alinear || "left";
    ctx.textBaseline = o.base || "alphabetic";
    if ("letterSpacing" in ctx) ctx.letterSpacing = (o.espacio || 0) + "px";
    ctx.globalAlpha = o.alfa === undefined ? 1 : o.alfa;
    ctx.fillText(s, x, y);
    ctx.globalAlpha = 1;
    if ("letterSpacing" in ctx) ctx.letterSpacing = "0px";
  }
  function titulo(ctx, s, x, y, color) { texto(ctx, s.toUpperCase(), x, y, { tam: 13, color: color || C.tenue, espacio: 3 }); }
  function cortar(ctx, s, ancho) {
    // Parte un texto en líneas que entran en ``ancho`` (con la fuente actual).
    const palabras = String(s).split(/\s+/), lineas = [];
    let l = "";
    for (const p of palabras) {
      const prueba = l ? l + " " + p : p;
      if (ctx.measureText(prueba).width > ancho && l) { lineas.push(l); l = p; } else l = prueba;
    }
    if (l) lineas.push(l);
    return lineas;
  }
  function parrafo(ctx, s, x, y, ancho, o) {
    fuente(ctx, (o && o.tam) || 15);
    let lineas = cortar(ctx, s, ancho);
    const max = (o && o.max) || 99;
    if (lineas.length > max) { lineas = lineas.slice(0, max); lineas[max - 1] = lineas[max - 1].replace(/.{0,2}$/, "…"); }
    const alto = (o && o.alto) || 21;
    lineas.forEach((l, i) => texto(ctx, l, x, y + i * alto, o));
    return y + lineas.length * alto;
  }

  // ---------------------------------------------------------------- glifos
  function poligono(ctx, x, y, r, lados, giro) {
    ctx.beginPath();
    for (let i = 0; i < lados; i++) {
      const a = giro + (i * 2 * Math.PI) / lados;
      const px = x + r * Math.cos(a), py = y + r * Math.sin(a);
      if (i) ctx.lineTo(px, py); else ctx.moveTo(px, py);
    }
    ctx.closePath();
  }

  function glifo(ctx, modo, x, y, r, rumbo, ahora, brillo) {
    const color = COLOR_MODO[modo] || C.amarillo;
    ctx.save();
    if (brillo) { ctx.shadowColor = color; ctx.shadowBlur = brillo; }
    ctx.strokeStyle = color; ctx.fillStyle = color; ctx.lineWidth = 2.2;
    const giro = rumbo === null || rumbo === undefined ? -Math.PI / 2 : rumbo;
    switch (modo) {
      case "avanzar":
        poligono(ctx, x, y, r, 3, giro); ctx.fill(); break;
      case "escapar":
        poligono(ctx, x, y, r * 1.25, 3, giro); ctx.stroke();
        poligono(ctx, x, y, r * 0.55, 3, giro); ctx.fill(); break;
      case "girar": {
        const a = ahora * 3;
        ctx.beginPath();
        for (let i = 0; i < 2; i++) {
          const b = a + (i * Math.PI) / 2;
          ctx.moveTo(x - r * Math.cos(b), y - r * Math.sin(b)); ctx.lineTo(x + r * Math.cos(b), y + r * Math.sin(b));
        }
        ctx.lineWidth = 3; ctx.stroke(); break;
      }
      case "pausa":
        ctx.beginPath(); ctx.arc(x, y, r * 0.8, 0, 2 * Math.PI); ctx.stroke();
        ctx.beginPath(); ctx.arc(x, y, 2, 0, 2 * Math.PI); ctx.fill(); break;
      case "dormir": {
        const s = 1 + 0.08 * Math.sin(ahora * 1.2);
        poligono(ctx, x, y, r * s, 5, -Math.PI / 2); ctx.stroke(); break;
      }
      case "dormir_estres": {
        const dx = Math.sin(ahora * 23) * 1.2, dy = Math.cos(ahora * 19) * 1.2;
        poligono(ctx, x + dx, y + dy, r, 5, -Math.PI / 2); ctx.stroke();
        poligono(ctx, x + dx, y + dy, r * 0.45, 5, -Math.PI / 2); ctx.fill(); break;
      }
      default: // muerta: una cruz apagada
        ctx.globalAlpha = 0.6;
        ctx.beginPath(); ctx.moveTo(x, y - r); ctx.lineTo(x, y + r); ctx.moveTo(x - r * 0.6, y - r * 0.3);
        ctx.lineTo(x + r * 0.6, y - r * 0.3); ctx.stroke();
    }
    ctx.restore();
  }

  // ---------------------------------------------------------------- la placa
  const JITTER = new Float32Array(4096);
  { let s = 12345; for (let i = 0; i < JITTER.length; i++) { s = (s * 1103515245 + 12345) & 0x7fffffff; JITTER[i] = s / 0x7fffffff; } }
  function celdaPx(partida) { return MUNDO.lado / partida.lado; }
  function aPx(partida, x, y) { const c = celdaPx(partida); return [MUNDO.x + x * c, MUNDO.y + y * c]; }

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
    let z = "s";
    if (des > 0.6 || sal < 0.15 || sal > 0.8) z = "c";
    else if (des > 0.3 || sal < 0.3 || sal > 0.6) z = "r";
    return z;
  }

  function dibujarPlaca(ctx, partida, tick, est, vista) {
    const n = partida.lado, c = celdaPx(partida);
    const s = (partida.inicio && partida.inicio.lado_sector) || 8, k = n / s;
    const campo = partida.campoEn(tick);
    const ahora = vista.ahora || 0;

    // Campos de color por sector, según su propia zona.
    for (let sy = 0; sy < k; sy++)
      for (let sx = 0; sx < k; sx++) {
        const z = campo ? zonaSector(campo, n, s, sx, sy) : "s";
        const pulso = z === "s" ? 1 : 0.75 + 0.25 * Math.sin(ahora * 1.6 + sx + sy);
        const a = { s: 0.035, r: 0.11, c: 0.17 }[z] * pulso;
        const x0 = MUNDO.x + sx * s * c + 3, y0 = MUNDO.y + sy * s * c + 3, lado = s * c - 6;
        const gr = ctx.createRadialGradient(x0 + lado / 2, y0 + lado / 2, 0, x0 + lado / 2, y0 + lado / 2, lado * 0.75);
        gr.addColorStop(0, rgba(ZONA[z], a * 1.4)); gr.addColorStop(1, rgba(ZONA[z], a * 0.35));
        ctx.fillStyle = gr; ctx.fillRect(x0, y0, lado, lado);
      }

    // Retícula de puntos.
    ctx.fillStyle = "#262522";
    for (let y = 0; y <= n; y += 2) for (let x = 0; x <= n; x += 2) ctx.fillRect(MUNDO.x + x * c - 0.5, MUNDO.y + y * c - 0.5, 1, 1);

    if (campo) {
      for (let y = 0; y < n; y++)
        for (let x = 0; x < n; x++) {
          const i = y * n + x, cx = MUNDO.x + (x + 0.5) * c, cy = MUNDO.y + (y + 0.5) * c;
          const sal = valorCampo(campo, "sal", i);
          if (sal > 0.5) { ctx.fillStyle = rgba("#4f6dff", (sal - 0.5) * 0.45); ctx.fillRect(cx - c / 2, cy - c / 2, c, c); }
          const com = valorCampo(campo, "comida", i);
          if (com > 0.015) {
            // Cada celda tiene su pequeño corrimiento fijo, para que no parezca una matriz de LEDs.
            const jx = (JITTER[i] - 0.5) * c * 0.5, jy = (JITTER[(i * 7 + 3) % JITTER.length] - 0.5) * c * 0.5;
            ctx.fillStyle = rgba(C.verde, 0.1 + 0.75 * com * com + 0.15 * com);
            ctx.beginPath(); ctx.arc(cx + jx, cy + jy, 0.9 + 5 * com, 0, 2 * Math.PI); ctx.fill();
          }
          const des = valorCampo(campo, "desechos", i);
          if (des > 0.05) {
            const r = 2 + 7 * des;
            ctx.strokeStyle = rgba("#d678aa", 0.35 + 0.6 * des); ctx.lineWidth = 1.5;
            ctx.beginPath(); ctx.moveTo(cx - r, cy - r); ctx.lineTo(cx + r, cy + r);
            ctx.moveTo(cx + r, cy - r); ctx.lineTo(cx - r, cy + r); ctx.stroke();
          }
        }
    }

    // Noche, calor y frío sobre toda la placa.
    if (est) {
      const noche = 1 - acotar(est.luz, 0, 1);
      if (noche > 0) { ctx.fillStyle = `rgba(2,3,20,${(0.38 * noche).toFixed(3)})`; ctx.fillRect(MUNDO.x, MUNDO.y, MUNDO.lado, MUNDO.lado); }
      const t = est.ind.temperatura;
      if (t > 22) {
        const gr = ctx.createRadialGradient(MUNDO.x + MUNDO.lado / 2, MUNDO.y + MUNDO.lado / 2, MUNDO.lado * 0.2,
          MUNDO.x + MUNDO.lado / 2, MUNDO.y + MUNDO.lado / 2, MUNDO.lado * 0.75);
        const a = acotar((t - 22) / 6, 0, 1) * 0.3;
        gr.addColorStop(0, rgba(C.naranja, a * 0.3)); gr.addColorStop(1, rgba(C.rojo, a));
        ctx.fillStyle = gr; ctx.fillRect(MUNDO.x, MUNDO.y, MUNDO.lado, MUNDO.lado);
      } else if (t < 18) {
        ctx.fillStyle = rgba("#5f9dff", acotar((18 - t) / 5, 0, 1) * 0.18); ctx.fillRect(MUNDO.x, MUNDO.y, MUNDO.lado, MUNDO.lado);
      }
    }

    // Marco y sectores.
    ctx.strokeStyle = C.linea; ctx.lineWidth = 1;
    for (let i = 1; i < k; i++) {
      ctx.beginPath(); ctx.moveTo(MUNDO.x + i * s * c, MUNDO.y); ctx.lineTo(MUNDO.x + i * s * c, MUNDO.y + MUNDO.lado);
      ctx.moveTo(MUNDO.x, MUNDO.y + i * s * c); ctx.lineTo(MUNDO.x + MUNDO.lado, MUNDO.y + i * s * c); ctx.stroke();
    }
    ctx.strokeStyle = "#2c2a27"; ctx.strokeRect(MUNDO.x - 0.5, MUNDO.y - 0.5, MUNDO.lado + 1, MUNDO.lado + 1);
  }

  function dibujarCriatura(ctx, partida, tick, est, vista) {
    if (!partida.tieneMovimiento()) return;
    const ESTELA = 420, PASO = 3;
    const desde = Math.max(partida.t0, Math.floor(tick) - ESTELA);
    for (let t = Math.floor(tick) - ((Math.floor(tick) - desde) % PASO); t >= desde; t -= PASO) {
      const p = partida.pos(t);
      if (!p || p.codigo === "x") continue;
      const f = 1 - (tick - t) / ESTELA;
      const [px, py] = aPx(partida, p.x, p.y);
      ctx.fillStyle = rgba(COLOR_MODO[p.modo] || C.amarillo, 0.85 * f * f);
      ctx.beginPath(); ctx.arc(px, py, 1.2 + 1.3 * f, 0, 2 * Math.PI); ctx.fill();
    }
    const p = partida.pos(tick);
    if (!p) return;
    const [px, py] = aPx(partida, p.x, p.y);
    const modo = est && est.viva === false ? "muerta" : p.modo;
    // Halo.
    if (modo !== "muerta") {
      const gr = ctx.createRadialGradient(px, py, 0, px, py, 46);
      gr.addColorStop(0, rgba(COLOR_MODO[modo], 0.28)); gr.addColorStop(1, rgba(COLOR_MODO[modo], 0));
      ctx.fillStyle = gr; ctx.beginPath(); ctx.arc(px, py, 46, 0, 2 * Math.PI); ctx.fill();
    }
    glifo(ctx, modo, px, py, 12, partida.rumbo(tick), vista.ahora || 0, 26);
  }

  // Anillos de despertar y pulsos de las acciones (del agente o de sus reglas).
  function dibujarSenales(ctx, partida, tick, vista) {
    const VIDA_D = 150;
    for (const d of partida.entre(partida.despertares, tick - VIDA_D, tick)) {
      const edad = tick - d.tick;
      const p = partida.pos(d.tick);
      if (!p) continue;
      const [px, py] = aPx(partida, p.x, p.y);
      for (let i = 0; i < 3; i++) {
        const e = edad - i * 18;
        if (e < 0) continue;
        const f = 1 - e / VIDA_D;
        ctx.strokeStyle = rgba(C.blanco, 0.75 * f * f); ctx.lineWidth = 1.5;
        ctx.beginPath(); ctx.arc(px, py, 18 + e * 1.9, 0, 2 * Math.PI); ctx.stroke();
      }
      if (edad < 70) {
        const izq = px + 150 > MUNDO.x + MUNDO.lado;
        texto(ctx, "DESPIERTA", px + (izq ? -24 : 24), py - 22,
          { tam: 13, color: C.blanco, espacio: 3, alfa: 1 - edad / 70, alinear: izq ? "right" : "left" });
      }
      // Un destello en el marco de la placa.
      const f = acotar(1 - edad / 40, 0, 1);
      if (f > 0) { ctx.strokeStyle = rgba(C.blanco, 0.35 * f); ctx.lineWidth = 2; ctx.strokeRect(MUNDO.x - 4, MUNDO.y - 4, MUNDO.lado + 8, MUNDO.lado + 8); }
    }

    const VIDA_A = 80;
    const c = celdaPx(partida), s = (partida.inicio && partida.inicio.lado_sector) || 8;
    for (const a of partida.entre(partida.acciones, tick - VIDA_A, tick)) {
      const edad = tick - a.tick, f = 1 - edad / VIDA_A;
      const esRegla = String(a.origen || "").startsWith("regla");
      const color = esRegla ? C.regla : C.blanco;
      const etiqueta = (esRegla ? a.origen.replace(/regla\s*/, "regla #") : "agente") + " · " + (NOMBRE_ACCION[a.accion] || a.accion);
      ctx.lineWidth = 2;
      if (a.sector) {
        const crece = edad * 0.25;
        const x0 = MUNDO.x + a.sector[0] * s * c - crece, y0 = MUNDO.y + a.sector[1] * s * c - crece;
        ctx.strokeStyle = rgba(color, 0.8 * f); ctx.strokeRect(x0 + 2, y0 + 2, s * c - 4 + 2 * crece, s * c - 4 + 2 * crece);
        texto(ctx, etiqueta, x0 + 10, y0 + 22, { tam: 12, color, espacio: 1, alfa: f });
      } else if (a.x !== undefined) {
        const [px, py] = aPx(partida, a.x + 0.5, a.y + 0.5);
        ctx.strokeStyle = rgba(color, 0.8 * f);
        ctx.beginPath(); ctx.arc(px, py, 8 + edad * 0.6, 0, 2 * Math.PI); ctx.stroke();
        const izq = px + 180 > MUNDO.x + MUNDO.lado;
        texto(ctx, etiqueta, px + (izq ? -14 : 14), py + 4, { tam: 12, color, espacio: 1, alfa: f, alinear: izq ? "right" : "left" });
      } else {
        // Temperatura o luz: toda la placa.
        let tono = color;
        if (a.accion === "ajustar_temperatura") tono = (a.delta || 0) < 0 ? "#6fb6ff" : C.naranja;
        ctx.strokeStyle = rgba(tono, 0.7 * f); ctx.lineWidth = 3;
        const e = edad * 0.15;
        ctx.strokeRect(MUNDO.x - 8 - e, MUNDO.y - 8 - e, MUNDO.lado + 16 + 2 * e, MUNDO.lado + 16 + 2 * e);
        const detalle = a.accion === "ajustar_temperatura" && a.delta !== undefined
          ? `${a.delta > 0 ? "+" : ""}${num(a.delta, 1)} °C` : a.modo || "";
        texto(ctx, `${etiqueta} ${detalle}`, MUNDO.x + MUNDO.lado - 12, MUNDO.y + MUNDO.lado - 16,
          { tam: 13, color: tono, alinear: "right", espacio: 1, alfa: f });
      }
    }
  }

  function perturbacionActiva(partida, tick) {
    const evs = partida.entre(partida.eventos, tick - 4 * 1440, tick).filter((e) => e.tipo === "perturbacion");
    for (let i = evs.length - 1; i >= 0; i--) {
      const e = evs[i];
      const m = /,\s*([\d.]+)\s*h/.exec(e.detalle);
      const dur = m ? parseFloat(m[1]) * 60 : 180;
      if (tick < e.tick + Math.max(dur, 90)) {
        const tipo = e.detalle.split(" ")[0];
        return { nombre: NOMBRE_PERT[tipo] || tipo.toUpperCase(), quedan: Math.max(0, e.tick + dur - tick) };
      }
    }
    return null;
  }

  // ---------------------------------------------------------------- columna derecha
  function barra(ctx, x, y, ancho, valor, o) {
    ctx.fillStyle = C.fondoBarra; ctx.fillRect(x, y, ancho, 6);
    if (o.banda) { ctx.fillStyle = "#1f2c2e"; ctx.fillRect(x + ancho * o.banda[0], y, ancho * (o.banda[1] - o.banda[0]), 6); }
    const v = acotar(valor, 0, 1);
    ctx.fillStyle = rgba(o.color, 0.85); ctx.fillRect(x, y, ancho * v, 6);
    ctx.fillStyle = o.color; ctx.fillRect(x + ancho * v - 1.5, y - 3, 3, 12);
    if (o.ideal !== undefined) { ctx.fillStyle = C.blanco; ctx.fillRect(x + ancho * o.ideal - 0.5, y - 5, 1, 16); }
  }

  function fila(ctx, y, etiqueta, valor, zona, v, banda, x, ancho) {
    texto(ctx, etiqueta, x, y, { tam: 13, color: C.tenue, espacio: 2 });
    const color = ZONA[zona] || C.texto;
    texto(ctx, valor, x + ancho, y, { tam: 17, alinear: "right" });
    if (zona && NOMBRE_ZONA[zona]) {
      fuente(ctx, 17);
      const w = ctx.measureText(valor).width;
      texto(ctx, NOMBRE_ZONA[zona], x + ancho - w - 14, y, { tam: 12, color, alinear: "right", espacio: 1 });
    }
    barra(ctx, x, y + 12, ancho, v, { color, banda });
  }

  function dibujarSignos(ctx, partida, est, vista) {
    const x = DER.x, ancho = 380;
    titulo(ctx, "signos vitales", x, 70);
    if (!est) return;
    const z = partida.inicio.zonas, i = est.ind;
    const rango = (v, a, b) => (v - a) / (b - a);
    let y = 112;
    const paso = 42;
    fila(ctx, y, "TEMPERATURA", `${num(i.temperatura, 1)} °C`, est.z.temperatura, rango(i.temperatura, 12, 30),
      [rango(z.temperatura.seguro[0], 12, 30), rango(z.temperatura.seguro[1], 12, 30)], x, ancho); y += paso;
    fila(ctx, y, "COMIDA", num(i.comida, 2), est.z.comida, i.comida, z.comida.seguro, x, ancho); y += paso;
    fila(ctx, y, "SAL", num(i.sal, 2), est.z.sal, i.sal, z.sal.seguro, x, ancho); y += paso;
    fila(ctx, y, "DESECHOS", num(i.desechos, 2), est.z.desechos, i.desechos, [0, z.desechos.seguro[1]], x, ancho); y += paso;
    const dia = est.luz > 0.5;
    const luz = (dia ? "día" : "noche") + (est.modo_luz && est.modo_luz !== "normal" ? ` · ${est.modo_luz}` : "");
    fila(ctx, y, "LUZ", luz, est.z.luz, i.luz / 48, [0, 0.5], x, ancho); y += paso;
    texto(ctx, "ACTIVIDAD", x, y, { tam: 13, color: C.tenue, espacio: 2 });
    texto(ctx, `${Math.round(est.act * 100)} % · ${Math.round(est.giros_h)} giros/h`, x + ancho, y, { tam: 17, alinear: "right" });
    barra(ctx, x, y + 12, ancho, est.act, { color: C.amarillo }); y += paso;
    const tn = acotar(est.D / 0.3, 0, 1);
    const colorT = tn < 0.25 ? C.cian : tn < 0.6 ? "#ffb547" : C.rojo;
    texto(ctx, "TENSIÓN", x, y, { tam: 13, color: C.tenue, espacio: 2 });
    texto(ctx, num(est.D, 3), x + ancho, y, { tam: 17, alinear: "right", color: colorT });
    barra(ctx, x, y + 12, ancho, tn, { color: colorT });
  }

  function dibujarCriaturaPanel(ctx, partida, tick, est, vista) {
    const x = 1456, ancho = 400;
    titulo(ctx, "la criatura", x, 70);
    texto(ctx, "lo que siente · el agente no lo ve", x + ancho, 70, { tam: 12, color: C.muy, alinear: "right" });
    if (!est) return;
    const p = partida.pos(tick);
    const modo = est.viva === false ? "muerta" : (p ? p.modo : est.modo);
    glifo(ctx, modo, x + 14, 112, 11, null, vista.ahora || 0, 14);
    texto(ctx, NOMBRE_MODO[modo] || modo, x + 40, 119, { tam: 24, color: COLOR_MODO[modo] || C.texto });
    texto(ctx, `generación ${est.gen}`, x + ancho, 119, { tam: 14, color: C.tenue, alinear: "right" });
    const id = partida.inicio.ideales || {};
    const filas = [["ENERGÍA", "energia"], ["SAL INTERNA", "sal"], ["CANSANCIO", "cansancio"], ["ESTRÉS", "estres"], ["SALUD", "salud"]];
    let y = 164;
    for (const [nombre, k] of filas) {
      const v = est.oc[k];
      const lejos = k === "salud" ? 1 - v : Math.abs(v - id[k]) / 0.4;
      const color = est.viva === false ? C.muy : lejos < 0.25 ? C.cian : lejos < 0.6 ? "#ffb547" : C.rojo;
      texto(ctx, nombre, x, y, { tam: 13, color: C.tenue, espacio: 2 });
      texto(ctx, num(v, 2), x + ancho, y, { tam: 16, alinear: "right" });
      barra(ctx, x, y + 11, ancho, v, { color, ideal: k === "salud" ? undefined : id[k] });
      y += 38;
    }
  }

  function dibujarQuintas(ctx, est, vista) {
    const cx = 1700, cy = 538, r1 = 62, r2 = 104;
    const t = tonalidad(est);
    const ahora = vista.ahora || 0;
    const flash = vista.acorde ? acotar(1 - (ahora - vista.acorde.t) / 7, 0, 1) : 0;
    for (let i = 0; i < 12; i++) {
      const a0 = -Math.PI / 2 + (i - 0.5) * (Math.PI / 6) + 0.03, a1 = a0 + Math.PI / 6 - 0.06;
      ctx.beginPath(); ctx.arc(cx, cy, r2, a0, a1); ctx.arc(cx, cy, r1, a1, a0, true); ctx.closePath();
      const actual = i === t.indice;
      const esAcorde = vista.acorde && vista.acorde.indice === i && flash > 0;
      if (actual || esAcorde) {
        ctx.save();
        const color = ZONA[t.zona];
        if (esAcorde) { ctx.shadowColor = color; ctx.shadowBlur = 30 * flash; }
        ctx.fillStyle = rgba(color, 0.22 + 0.55 * flash); ctx.fill(); ctx.restore();
      }
      ctx.strokeStyle = actual ? rgba(ZONA[t.zona], 0.9) : "#2b2a27"; ctx.lineWidth = 1.2; ctx.stroke();
      const am = -Math.PI / 2 + i * (Math.PI / 6);
      texto(ctx, QUINTAS[i], cx + (r2 + 20) * Math.cos(am), cy + (r2 + 20) * Math.sin(am) + 5,
        { tam: 14, alinear: "center", color: actual ? C.texto : C.muy });
    }
    // Las notas del acorde, como puntos que brillan en el anillo interior.
    texto(ctx, t.nombre, cx, cy + 4, { tam: 30, alinear: "center", color: ZONA[t.zona] });
    texto(ctx, "tonalidad", cx, cy + 26, { tam: 11, alinear: "center", color: C.tenue, espacio: 2 });
    titulo(ctx, "quintas", 1456, 400);
    texto(ctx, "cada despertar", 1456, 424, { tam: 12, color: C.muy });
    texto(ctx, "suena un acorde", 1456, 442, { tam: 12, color: C.muy });
    texto(ctx, vista.sonido ? "sonido: sí" : "sonido: no", 1456, 680, { tam: 12, color: C.muy });
  }

  function accionTexto(a) {
    const n = NOMBRE_ACCION[a.accion] || a.accion;
    if (a.accion === "poner_comida") return `puso comida en (${a.x}, ${a.y})`;
    if (a.accion === "ajustar_temperatura") return `temperatura ${a.delta > 0 ? "+" : ""}${num(a.delta || 0, 1)} °C`;
    if (a.accion === "ajustar_sal") return `sal ${a.delta > 0 ? "+" : ""}${num(a.delta || 0, 2)} en sector (${a.sector})`;
    if (a.accion === "limpiar") return `limpió el sector (${a.sector})`;
    if (a.accion === "luz") return `luz ${a.modo}`;
    if (a.accion === "tocar_suave") return `la tocó: ${a.respuesta || ""}`;
    return n;
  }

  function dibujarAgente(ctx, partida, tick, vista) {
    const x = DER.x, ancho = 380;
    titulo(ctx, "el agente", x, 400);
    texto(ctx, partida.inicio.jugador || "", x + ancho, 400, { tam: 13, color: C.tenue, alinear: "right" });
    const d = partida.ultimoAntes(partida.despertares, tick);
    const tpd = partida.ticksPorDia;
    const piensa = partida.ultimoAntes(partida.pensando, tick);
    if (piensa && (!d || piensa.n > d.n)) {
      const a = 0.5 + 0.5 * Math.sin((vista.ahora || 0) * 4);
      texto(ctx, `pensando… despertar ${piensa.n} · ${hora(piensa.tick, tpd).texto}`, x, 436, { tam: 15, color: C.blanco, alfa: a });
      parrafo(ctx, piensa.motivos.join(" · "), x, 462, ancho, { tam: 14, color: C.tenue, max: 2, alto: 19 });
      return;
    }
    if (!d) { texto(ctx, "todavía no se despertó", x, 436, { tam: 15, color: C.muy }); return; }
    const h = hora(d.tick, tpd);
    texto(ctx, `despertar ${d.n} · ${h.texto}`, x, 436, { tam: 15 });
    texto(ctx, haceTexto(tick - d.tick), x + ancho, 436, { tam: 13, color: C.tenue, alinear: "right" });
    const quedan = d.quedan_hoy;
    let y = parrafo(ctx, d.motivos.join(" · "), x, 462, ancho, { tam: 14, color: C.tenue, max: 2, alto: 19 });
    y += 6;
    const acc = d.acciones || [];
    if (!acc.length) texto(ctx, "→ esperó, sin tocar nada", x, y + 4, { tam: 14, color: C.texto }), y += 22;
    for (const a of acc.slice(0, 3)) { texto(ctx, "→ " + accionTexto(a), x, y + 4, { tam: 14 }); y += 21; }
    if (acc.length > 3) { texto(ctx, `  y ${acc.length - 3} más`, x, y + 4, { tam: 13, color: C.tenue }); y += 20; }
    if (d.nota) { y = parrafo(ctx, `“${d.nota}”`, x, y + 10, ancho, { tam: 13, color: "#b9b5aa", max: 2, alto: 18 }); }
    const reglas = partida.reglasEn(tick);
    const max = partida.inicio.max_reglas || 6;
    let yr = Math.max(y + 22, 600);
    texto(ctx, `reglas activas ${reglas.length}/${max}`, x, yr, { tam: 13, color: C.regla, espacio: 1 });
    if (quedan !== undefined && hora(tick, tpd).dia === h.dia)
      texto(ctx, `despertares hoy: quedan ${quedan}`, x + ancho, yr, { tam: 12, color: C.muy, alinear: "right" });
    for (const r of reglas.slice(0, Math.max(0, Math.floor((672 - yr) / 18)))) {
      yr += 18;
      fuente(ctx, 12);
      let t = r.replace(/^#(\d+): si /, "#$1 ").replace(/ → /, " → ");
      while (ctx.measureText(t).width > ancho && t.length > 4) t = t.slice(0, -2);
      texto(ctx, t, x, yr, { tam: 12, color: rgba(C.regla, 0.75) });
    }
  }

  function dibujarTension(ctx, partida, tick, vista) {
    const x = DER.x, ancho = DER.ancho, y0 = 726, alto = 118, VENT = 48 * 60;
    titulo(ctx, "tensión · últimas 48 h", x, 706);
    const desde = tick - VENT, tpd = partida.ticksPorDia;
    const X = (t) => x + ((t - desde) / VENT) * ancho;
    const puntos = partida.entre(partida.est, desde, tick);
    let maxD = 0;
    for (const p of puntos) if (p.D > maxD) maxD = p.D;
    const ESC = Math.max(0.35, Math.min(0.7, maxD * 1.1)), Y = (d) => y0 + alto - acotar(d / ESC, 0, 1) * alto;
    // Noches.
    ctx.fillStyle = "#0b0b12";
    const am = (partida.inicio.amanecer || 6) * 60, an = (partida.inicio.anochecer || 18) * 60;
    for (let d = Math.floor(desde / tpd) - 1; d <= Math.floor(tick / tpd); d++) {
      const a = Math.max(desde, d * tpd + an), b = Math.min(tick, (d + 1) * tpd + am);
      if (b > a) ctx.fillRect(X(a), y0, X(b) - X(a), alto);
      const medianoche = d * tpd;
      if (medianoche > desde && medianoche <= tick) {
        ctx.fillStyle = "#24231f"; ctx.fillRect(X(medianoche), y0, 1, alto + 14);
        texto(ctx, `día ${d}`, X(medianoche) + 5, y0 + alto + 26, { tam: 11, color: C.muy });
        ctx.fillStyle = "#0b0b12";
      }
    }
    for (const v of ESC > 0.45 ? [0.2, 0.4, 0.6] : [0.1, 0.2, 0.3]) {
      if (v > ESC) continue;
      ctx.fillStyle = "#1a1917"; ctx.fillRect(x, Y(v), ancho, 1);
      texto(ctx, num(v, 1), x + ancho + 6, Y(v) + 4, { tam: 10, color: C.muy });
    }
    if (puntos.length > 1) {
      ctx.beginPath(); ctx.moveTo(X(puntos[0].tick), y0 + alto);
      for (const p of puntos) ctx.lineTo(X(p.tick), Y(p.D));
      ctx.lineTo(X(puntos[puntos.length - 1].tick), y0 + alto); ctx.closePath();
      const gr = ctx.createLinearGradient(0, y0, 0, y0 + alto);
      gr.addColorStop(0, rgba(C.rojo, 0.35)); gr.addColorStop(0.5, rgba("#ffb547", 0.18)); gr.addColorStop(1, rgba(C.cian, 0.05));
      ctx.fillStyle = gr; ctx.fill();
      ctx.beginPath();
      puntos.forEach((p, i) => (i ? ctx.lineTo(X(p.tick), Y(p.D)) : ctx.moveTo(X(p.tick), Y(p.D))));
      ctx.strokeStyle = C.cian; ctx.lineWidth = 1.6; ctx.stroke();
      // Franja de zonas.
      for (let i = 0; i < puntos.length - 1; i++) {
        ctx.fillStyle = rgba(ZONA[peorZona(puntos[i])], 0.8);
        ctx.fillRect(X(puntos[i].tick), y0 + alto + 3, Math.max(1, X(puntos[i + 1].tick) - X(puntos[i].tick)), 4);
      }
    }
    for (const a of partida.entre(partida.acciones, desde, tick)) {
      ctx.fillStyle = String(a.origen).startsWith("regla") ? C.regla : C.blanco;
      ctx.fillRect(X(a.tick) - 1, y0 + alto - 4, 2, 4);
    }
    for (const d of partida.entre(partida.despertares, desde, tick)) {
      const px = X(d.tick);
      ctx.fillStyle = C.blanco; poligono(ctx, px, y0 - 6, 4, 3, Math.PI / 2); ctx.fill();
      ctx.fillStyle = "rgba(255,255,255,0.12)"; ctx.fillRect(px, y0, 1, alto);
    }
    for (const e of partida.entre(partida.eventos, desde, tick)) {
      if (e.tipo === "muerte") { ctx.fillStyle = C.rojo; ctx.fillRect(X(e.tick) - 1, y0, 2, alto); }
      if (e.tipo === "perturbacion") texto(ctx, "⚡", X(e.tick), y0 + 14, { tam: 13, color: C.naranja, alinear: "center" });
    }
    ctx.fillStyle = C.texto; ctx.fillRect(x + ancho - 1, y0 - 4, 2, alto + 12);
  }

  function lineaBitacora(e, tpd) {
    const h = hora(e.tick, tpd).texto;
    if (e.t === "despertar") return { h, tipo: "DESPIERTA", color: C.blanco, txt: e.motivos.join(" · ") };
    if (e.t === "accion") {
      const regla = String(e.origen).startsWith("regla");
      return { h, tipo: regla ? e.origen.replace(/regla\s*/, "REGLA #").toUpperCase() : "AGENTE", color: regla ? C.regla : C.blanco, txt: accionTexto(e) };
    }
    const tipos = {
      perturbacion: ["PERTURBACIÓN", C.naranja], cambio_de_zona: ["ZONA", "#ffb547"], muerte: ["MUERTE", C.rojo],
      reaparicion: ["NACE", C.verde],
    };
    const [tipo, color] = tipos[e.tipo] || [e.tipo.toUpperCase(), C.tenue];
    let txt = e.detalle;
    if (e.tipo === "perturbacion") {
      const m = /^(\w+).*?,\s*([\d.]+)\s*h,\s*intensidad\s*([\d.]+)/.exec(txt);
      if (m) {
        const nombre = (NOMBRE_PERT[m[1]] || m[1]).toLowerCase();
        const int = parseFloat(m[3]);
        txt = `${nombre} · ${m[2]} h · ` + (m[1] === "ola_de_calor" ? `+${num(int, 1)} °C` : `intensidad ${num(int, 2)}`);
      }
    }
    if (e.tipo === "cambio_de_zona") txt = txt.replace(":", " →");
    return { h, tipo, color, txt };
  }

  function dibujarBitacora(ctx, partida, tick) {
    const x = DER.x, ancho = DER.ancho;
    titulo(ctx, "bitácora del mundo", x, 904);
    const evs = partida.entre(partida.eventos, tick - 3 * 1440, tick).filter((e) => e.tipo !== "efecto_listo")
      .concat(partida.entre(partida.despertares, tick - 3 * 1440, tick).map((d) => Object.assign({ t: "despertar" }, d)))
      .concat(partida.entre(partida.acciones, tick - 3 * 1440, tick));
    evs.sort((a, b) => b.tick - a.tick);
    let y = 934;
    evs.slice(0, 5).forEach((e, i) => {
      const l = lineaBitacora(e, partida.ticksPorDia);
      const alfa = 1 - i * 0.15;
      texto(ctx, l.h, x, y, { tam: 13, color: C.tenue, alfa });
      texto(ctx, l.tipo, x + 140, y, { tam: 12, color: l.color, espacio: 2, alfa });
      fuente(ctx, 14);
      let t = l.txt;
      while (ctx.measureText(t).width > ancho - 290 && t.length > 4) t = t.slice(0, -2);
      if (t !== l.txt) t = t.slice(0, -1) + "…";
      texto(ctx, t, x + 290, y, { tam: 14, alfa });
      y += 24;
    });
  }

  function dibujarEncabezado(ctx, partida, tick, est, vista) {
    const ini = partida.inicio;
    const h = hora(tick, partida.ticksPorDia);
    titulo(ctx, "SCAVENGERS", MUNDO.x, 60, C.texto);
    const modo = vista.vivo ? "mundo perpetuo" : "repetición";
    fuente(ctx, 13);
    if ("letterSpacing" in ctx) ctx.letterSpacing = "3px";
    const anchoTitulo = ctx.measureText("SCAVENGERS").width;
    if ("letterSpacing" in ctx) ctx.letterSpacing = "0px";
    texto(ctx, "· " + modo, MUNDO.x + anchoTitulo + 10, 60, { tam: 13, color: C.tenue, espacio: 2 });
    texto(ctx, ini.nombre || "", MUNDO.x, 108, { tam: 34 });
    if (vista.vivo) {
      const latido = 0.55 + 0.45 * Math.sin((vista.ahora || 0) * 2.4);
      ctx.fillStyle = rgba(C.rojo, latido); ctx.beginPath(); ctx.arc(MUNDO.x + MUNDO.lado - 92, 55, 5, 0, 2 * Math.PI); ctx.fill();
      texto(ctx, "EN VIVO", MUNDO.x + MUNDO.lado, 60, { tam: 13, color: C.rojo, alinear: "right", espacio: 3 });
    }
    const de_dia = est ? est.luz > 0.5 : true;
    texto(ctx, `DÍA ${h.dia}`, MUNDO.x + MUNDO.lado - 120, 108, { tam: 34, alinear: "right" });
    texto(ctx, `${String(h.hh).padStart(2, "0")}:${String(h.mm).padStart(2, "0")}`, MUNDO.x + MUNDO.lado, 108,
      { tam: 34, alinear: "right", color: de_dia ? C.amarillo : C.violeta });
    const pert = perturbacionActiva(partida, tick);
    if (pert) {
      const a = 0.65 + 0.35 * Math.sin((vista.ahora || 0) * 3);
      texto(ctx, `${pert.nombre}${pert.quedan > 0 ? ` · quedan ${Math.ceil(pert.quedan / 60)} h` : ""}`,
        MUNDO.x + 16, MUNDO.y + 30, { tam: 15, color: C.naranja, espacio: 3, alfa: a });
    }
    if (est && est.viva === false) {
      texto(ctx, ini.perpetuo ? "la criatura murió · otra aparece a las 24 h" : "la criatura murió",
        MUNDO.x + MUNDO.lado / 2, MUNDO.y + MUNDO.lado / 2, { tam: 20, color: C.tenue, alinear: "center", espacio: 2 });
    }
  }

  function dibujarPie(ctx, partida, vista) {
    const y = 1030;
    let x = MUNDO.x;
    for (const m of ["avanzar", "girar", "escapar", "pausa", "dormir"]) {
      glifo(ctx, m, x + 8, y - 5, 7, -Math.PI / 2, 0.4, 0);
      texto(ctx, NOMBRE_MODO[m], x + 22, y, { tam: 13, color: C.tenue });
      fuente(ctx, 13); x += 44 + ctx.measureText(NOMBRE_MODO[m]).width;
    }
    ctx.fillStyle = rgba(C.verde, 0.7); ctx.beginPath(); ctx.arc(x + 8, y - 5, 5, 0, 2 * Math.PI); ctx.fill();
    texto(ctx, "comida", x + 20, y, { tam: 13, color: C.tenue }); x += 92;
    ctx.strokeStyle = "#d678aa"; ctx.lineWidth = 1.5; ctx.beginPath(); ctx.moveTo(x + 3, y - 10); ctx.lineTo(x + 13, y);
    ctx.moveTo(x + 13, y - 10); ctx.lineTo(x + 3, y); ctx.stroke();
    texto(ctx, "desechos", x + 20, y, { tam: 13, color: C.tenue });
    if (vista.ayuda) texto(ctx, vista.ayuda, MUNDO.x, 1062, { tam: 12, color: C.muy });
  }

  function dibujar(ctx, partida, tick, vista) {
    vista = vista || {};
    ctx.save();
    ctx.fillStyle = "#000"; ctx.fillRect(0, 0, W, H);
    if (!partida || !partida.inicio) {
      texto(ctx, vista.mensaje || "esperando datos…", W / 2, H / 2, { tam: 20, color: C.tenue, alinear: "center", espacio: 2 });
      ctx.restore();
      return;
    }
    const est = partida.estEn(tick);
    ctx.save();
    ctx.beginPath(); ctx.rect(MUNDO.x - 30, MUNDO.y - 30, MUNDO.lado + 60, MUNDO.lado + 60); ctx.clip();
    dibujarPlaca(ctx, partida, tick, est, vista);
    dibujarSenales(ctx, partida, tick, vista);
    dibujarCriatura(ctx, partida, tick, est, vista);
    ctx.restore();
    dibujarEncabezado(ctx, partida, tick, est, vista);
    dibujarSignos(ctx, partida, est, vista);
    dibujarCriaturaPanel(ctx, partida, tick, est, vista);
    dibujarQuintas(ctx, est, vista);
    dibujarAgente(ctx, partida, tick, vista);
    dibujarTension(ctx, partida, tick, vista);
    dibujarBitacora(ctx, partida, tick);
    dibujarPie(ctx, partida, vista);
    if (vista.mensaje) texto(ctx, vista.mensaje, MUNDO.x + MUNDO.lado / 2, MUNDO.y + MUNDO.lado - 30,
      { tam: 16, color: C.texto, alinear: "center", espacio: 2 });
    ctx.restore();
  }

  // Zona de la línea de tensión (para saltar con un clic en una repetición).
  const ZONA_TENSION = { x: DER.x, y: 700, ancho: DER.ancho, alto: 170, ventana: 48 * 60 };

  Object.assign(SCV, { dibujar, tonalidad, peorZona, QUINTAS, W, H, ZONA_TENSION, hora });
  if (typeof module !== "undefined") module.exports = SCV;
})(typeof globalThis !== "undefined" ? globalThis : this);
