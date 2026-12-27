// SCAVENGERS · visor: dibuja un cuadro de 1920×1080 en un canvas 2D.
// El mundo en sí (vista isométrica) está en escena.js; acá van los paneles.
// dibujar(ctx, partida, tick, vista) no guarda estado: el mismo tick da el mismo cuadro
// (salvo las animaciones que usan vista.ahora, en segundos reales).
(function (g) {
  "use strict";
  const SCV = g.SCV || (g.SCV = {});

  const W = 1920, H = 1080;
  const MONO = '"DejaVu Sans Mono", "JetBrains Mono", "SF Mono", Menlo, Consolas, monospace';

  const P = SCV.PALETA;
  const C = {
    texto: P.texto, tenue: P.tenue, muy: P.muy, linea: P.linea, fondoBarra: P.fondoBarra,
    claro: "#ffe2b8", rosa: P.rosa, bien: P.azul, menta: P.menta, comida: P.comida, violeta: P.violeta,
    naranja: P.naranja, rojo: P.rojo, ambar: P.ambar, blanco: P.blanco, regla: P.regla, desecho: P.desecho,
  };
  const ZONA = SCV.ZONA_COLOR;
  const NOMBRE_ZONA = { s: "seguro", r: "riesgo", c: "colapso" };
  const NIVEL = { s: 0, r: 1, c: 2 };

  const MUNDO = { x: 64, y: 138, lado: 856 };
  // Disposición grande (la de siempre ahora; &grande=0 vuelve a la vieja): mundo grande a la
  // izquierda y paneles achicados a la derecha.
  const ESCALA_PANELES = 0.72, X_PANELES = 1246, Y_PANELES = 24;
  const MUNDO_NORMAL = Object.assign({}, MUNDO), MUNDO_GRANDE = { x: 54, y: 138, lado: 1160 };
  const DER = { x: 1000, ancho: 856 };

  const COLOR_MODO = SCV.COLOR_MODO;
  const NOMBRE_MODO = {
    avanzar: "avanza", girar: "gira", escapar: "escapa", pausa: "en pausa",
    dormir: "duerme", dormir_estres: "duerme por estrés", muerta: "sin criatura",
  };
  const NOMBRE_MODO_CIANO = {
    avanzar: "se desliza", girar: "gira", escapar: "se repliega", pausa: "flota al sol",
    dormir: "reposa", dormir_estres: "enrollada por estrés", muerta: "sin filamento",
  };
  const NOMBRE_MODO_HIDRA = {
    avanzar: "se desliza", girar: "se reorienta", escapar: "se suelta", pausa: "fija al fondo",
    dormir: "contraída", dormir_estres: "en bolita por estrés", muerta: "sin hidra",
  };
  const NOMBRE_ACCION = {
    poner_comida: "comida", ajustar_sal: "sal", ajustar_temperatura: "temperatura",
    luz: "luz", limpiar: "limpieza", tocar_suave: "toque",
  };
  const NOMBRE_PERT = {
    ola_de_calor: "OLA DE CALOR", plaga: "PLAGA", evaporacion: "EVAPORACIÓN", contaminacion: "CONTAMINACIÓN",
  };

  function peorZona(est) {
    if (!est || !est.z) return "s";
    let peor = "s";
    for (const k in est.z) if (NIVEL[est.z[k]] > NIVEL[peor]) peor = est.z[k];
    if (est.viva === false) peor = "c";
    return peor;
  }

  // Ritmo y desafinación del sonido (compartido con sonido.js, que lo toca, y con el panel, que lo muestra).
  function ritmo(est) {
    const tn = est ? Math.min(1, Math.max(0, est.D / 0.3)) : 0;
    const z = peorZona(est);
    // Tempo de la música: de 72 (calma) a 100 pulsos por minuto; los pads se desafinan apenas
    // (un batido lento, sin dejar de ser consonantes).
    const extra = z === "c" ? 6 : z === "r" ? 3 : 0;
    return { tn, zona: z, bpm: Math.round(72 + 22 * tn + extra), cents: Math.round(2 + 10 * tn * tn + extra) };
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
    const paso = est.pob ? 34 : 42;
    fila(ctx, y, "TEMPERATURA", `${num(i.temperatura, 1)} °C`, est.z.temperatura, rango(i.temperatura, 12, 30),
      [rango(z.temperatura.seguro[0], 12, 30), rango(z.temperatura.seguro[1], 12, 30)], x, ancho); y += paso;
    fila(ctx, y, "COMIDA", num(i.comida, 2), est.z.comida, i.comida, z.comida.seguro, x, ancho); y += paso;
    // Sal en g/kg (barra de 0 a 20) y desechos en mg N/L (barra de 0 a 10): unidades físicas.
    fila(ctx, y, "SAL", `${num(i.sal, 1)} g/kg`, est.z.sal, i.sal / 20, z.sal.seguro.map(v => v / 20), x, ancho); y += paso;
    fila(ctx, y, "DESECHOS", `${num(i.desechos, 1)} mg/L`, est.z.desechos, i.desechos / 10, [0, z.desechos.seguro[1] / 10], x, ancho); y += paso;
    const dia = est.luz > 0.5;
    const luz = (dia ? "día" : "noche") + (est.modo_luz && est.modo_luz !== "normal" ? ` · ${est.modo_luz}` : "");
    if (est.tox) {
      // Microcistina, en lugar de la luz (el reloj ya dice si es de día): el sector peor contra la
      // guía de la OMS para bañarse (24 µg/L) y el colapso (100).
      const peor = est.tox[1], zt = peor > 100 ? "c" : peor > 24 ? "r" : "s";
      fila(ctx, y, "MICROCISTINA", `${num(peor, 0)} µg/L`, zt, peor / 120, [0, 24 / 120], x, ancho); y += paso;
    } else {
      fila(ctx, y, "LUZ", luz, est.z.luz, i.luz / 48, [0, 0.5], x, ancho); y += paso;
    }
    const colonia = (partida.criaturas > 1 || est.pob) && est.acts;
    const act = colonia ? est.acts.reduce((a, b) => a + b, 0) / Math.max(1, est.acts.length) : est.act;
    if (est.pob) {
      // Con reproducción, la actividad deja su lugar a la población de las últimas 48 h.
      dibujarPoblacion(ctx, partida, est, x, y, ancho); y += 86;
    } else {
      texto(ctx, colonia ? "ACTIVIDAD DE LA COLONIA" : "ACTIVIDAD", x, y, { tam: 13, color: C.tenue, espacio: 2 });
      texto(ctx, colonia ? `${Math.round(act * 100)} %` : `${Math.round(est.act * 100)} % · ${Math.round(est.giros_h)} giros/h`,
        x + ancho, y, { tam: 17, alinear: "right" });
      barra(ctx, x, y + 12, ancho, act, { color: C.claro }); y += paso;
    }
    const tn = acotar(est.D / 0.3, 0, 1);
    const colorT = tn < 0.25 ? C.bien : tn < 0.6 ? C.ambar : C.rojo;
    texto(ctx, colonia ? "TENSIÓN DE LA COLONIA" : "TENSIÓN", x, y, { tam: 13, color: C.tenue, espacio: 2 });
    texto(ctx, num(est.D, 3), x + ancho, y, { tam: 17, alinear: "right", color: colorT });
    barra(ctx, x, y + 12, ancho, tn, { color: colorT });
  }

  // La población en las últimas 48 h: crías abajo, hembras adultas al medio y machos arriba.
  function dibujarPoblacion(ctx, partida, est, x, y, ancho) {
    const p = est.pob;
    texto(ctx, "POBLACIÓN · 48 H", x, y, { tam: 13, color: C.tenue, espacio: 2 });
    texto(ctx, `${p.vivas} vivas`, x + ancho, y, { tam: 17, alinear: "right" });
    const y0 = y + 9, alto = 40, VENT = 48 * 60, desde = est.tick - VENT;
    ctx.fillStyle = C.fondoBarra; ctx.fillRect(x, y0, ancho, alto);
    const regs = partida.entre(partida.est, desde, est.tick).filter((r) => r.pob);
    const hembras = Math.max(0, p.vivas - p.machos - p.juveniles);
    const micro = partida.inicio.mundo === "microcystis";
    const ciano = micro || partida.inicio.mundo === "cianobacterias";
    // La leyenda, debajo, con los números de ahora.
    const ley = micro
      ? [[`${p.vivas} colonias`, C.claro], [`${p.efipios} en el sedimento`, C.desecho]]
      : ciano
      ? [[`${p.fijando || 0} con heterocistos`, C.menta], [`${p.vivas - (p.fijando || 0)} sin`, C.claro],
        [`${p.efipios} acinetos`, C.desecho]]
      : [[`${p.juveniles} crías`, C.menta], [`${hembras} hembras`, C.claro], [`${p.machos} machos`, C.violeta],
        [`${p.efipios} efipios`, C.desecho]];
    let lx = x;
    for (const [t, color] of ley) {
      ctx.fillStyle = color; ctx.fillRect(lx, y0 + alto + 7, 6, 6);
      texto(ctx, t, lx + 10, y0 + alto + 14, { tam: 12, color: C.tenue });
      fuente(ctx, 12); lx += 10 + ctx.measureText(t).width + 16;
    }
    if (!regs.length) return;
    let tope = 4;
    for (const r of regs) tope = Math.max(tope, r.pob.vivas);
    tope = Math.ceil(tope / 4) * 4;
    const X = (t) => x + ancho * (t - desde) / VENT, Y = (v) => y0 + alto - alto * Math.min(tope, v) / tope;
    const area = (f, color) => {
      ctx.fillStyle = color; ctx.beginPath(); ctx.moveTo(X(regs[0].tick), y0 + alto);
      for (const r of regs) ctx.lineTo(X(r.tick), Y(f(r.pob)));
      ctx.lineTo(X(regs[regs.length - 1].tick), y0 + alto); ctx.closePath(); ctx.fill();
    };
    // Apiladas: crías abajo, hembras adultas al medio y machos arriba. Cianobacterias: los
    // filamentos con heterocistos (fijan nitrógeno) abajo y el resto arriba.
    if (ciano) {
      area((q) => q.vivas, rgba(C.claro, 0.55));
      area((q) => q.fijando || 0, rgba(C.menta, 0.8));
    } else {
      area((q) => q.vivas, rgba(C.violeta, 0.7));
      area((q) => Math.max(q.juveniles, q.vivas - q.machos), rgba(C.claro, 0.55));
      area((q) => q.juveniles, rgba(C.menta, 0.8));
    }
    texto(ctx, String(tope), x - 4, y0 + 9, { tam: 10, color: C.muy, alinear: "right" });
  }

  function dibujarCriaturaPanel(ctx, partida, tick, est, vista) {
    const x = 1456, ancho = 400;
    const ids = est ? partida.idsEn(tick) : [];
    const total = ids.length, colonia = (partida.criaturas > 1 || (est && est.pob)) && est && est.ocs;
    const ordenEst = est && est.ids ? est.ids : ids;
    let id = colonia && ids.includes(vista.elegida) ? vista.elegida : (ids[0] || 1);
    const k = Math.max(0, ordenEst.indexOf(id));
    const ficha = partida.ficha ? partida.ficha(id) : null;
    const micro = partida.inicio.mundo === "microcystis";
    const ciano = micro || partida.inicio.mundo === "cianobacterias";
    const hidra = !!partida.inicio.hidra;
    titulo(ctx, colonia ? `${micro ? "colonia" : ciano ? "filamento" : hidra ? "hidra" : "criatura"} ${id}` + (est && est.pob ? "" : ` de ${total}`) : "la criatura", x, 70);
    texto(ctx, colonia ? "el agente no lo ve" : "lo que siente · el agente no lo ve", x + ancho, 70, { tam: 12, color: C.muy, alinear: "right" });
    if (!est) return;
    const viva = colonia ? est.vivas[k] !== false : est.viva !== false;
    const p = partida.pos(tick, id);
    const modo = !viva ? "muerta" : (p ? p.modo : est.modo);
    const tonoK = (j, idj) => (SCV.tonoCriatura ? SCV.tonoCriatura(partida, idj, j) : null);
    const colorDe = (m, idj, j) => (SCV.colorCriatura ? SCV.colorCriatura(m, colonia ? tonoK(j, idj) : null) : COLOR_MODO[m]);
    const colorModo = colorDe(modo, id, k);
    SCV.orbital(ctx, modo, x + 14, 112, 10, vista.ahora || 0, 14);
    texto(ctx, (hidra ? NOMBRE_MODO_HIDRA : ciano ? NOMBRE_MODO_CIANO : NOMBRE_MODO)[modo] || modo, x + 40, 119,
      { tam: ciano || hidra ? 19 : 24, color: colorModo || C.texto });
    let lado;
    if (est.pob && ficha && ciano) {
      lado = (micro ? "colonia" : est.het && est.het[k] ? "fija N2" : "toma N del agua") + ` · gen. ${ficha.generacion || 1}`;
    } else if (est.pob && ficha) {
      const sexo = ficha.sexo === "macho" ? "macho" : "hembra";
      const cria = est.cuerpos && est.cuerpos[k] !== undefined && est.cuerpos[k] < 0.6 * (ficha.sexo === "macho" ? 0.6 : 1);
      lado = `${cria ? "cría" : sexo} · gen. ${ficha.generacion || 1}` + (ficha.sexual ? " · sexual" : "");
    } else lado = colonia ? `${est.vivas.filter((v) => v).length} de ${total} vivas · gen. ${est.gen}` : `generación ${est.gen}`;
    texto(ctx, lado, x + ancho, 119, { tam: 14, color: C.tenue, alinear: "right" });
    let y = 164, paso = 38;
    if (colonia && total <= 6) {
      // Una ficha por criatura: su número en su tono, su modo y su tensión. La elegida, resaltada.
      const w = ancho / total;
      ids.forEach((idj, n) => {
        const j = ordenEst.indexOf(idj);
        const q = partida.pos(tick, idj), vk = est.vivas[j] !== false, mk = !vk ? "muerta" : (q ? q.modo : "pausa");
        const tono = tonoK(j, idj) || C.texto;
        const fx = x + n * w, tk = acotar((est.ds ? est.ds[j] : est.D) / 0.3, 0, 1);
        if (idj === id) { ctx.fillStyle = rgba(tono, 0.12); ctx.fillRect(fx + 1, 136, w - 2, 30); }
        texto(ctx, String(idj), fx + 8, 152, { tam: 13, color: tono, alfa: vk ? 1 : 0.4 });
        ctx.fillStyle = colorDe(mk, idj, j) || C.texto;
        ctx.beginPath(); ctx.arc(fx + 30, 148, 3.5, 0, 2 * Math.PI); ctx.fill();
        ctx.fillStyle = "#1a1926"; ctx.fillRect(fx + 40, 146, w - 48, 4);
        ctx.fillStyle = tk < 0.25 ? C.bien : tk < 0.6 ? C.ambar : C.rojo; ctx.fillRect(fx + 40, 146, (w - 48) * tk, 4);
      });
      y = 190; paso = 34;
    } else if (colonia) {
      // Muchas: una grilla de puntos en su tono, del tamaño de su cuerpo, con la tensión debajo.
      const porFila = 16, w = ancho / porFila;
      ids.slice(0, 32).forEach((idj, n) => {
        const j = ordenEst.indexOf(idj);
        const fx = x + (n % porFila) * w + w / 2, fy = 140 + Math.floor(n / porFila) * 24;
        const tono = tonoK(j, idj) || C.texto, vk = est.vivas[j] !== false;
        const r = 2.5 + 5 * acotar(est.cuerpos ? est.cuerpos[j] : 1, 0.2, 1.3) / 1.3;
        if (idj === id) { ctx.strokeStyle = C.blanco; ctx.lineWidth = 1; ctx.beginPath(); ctx.arc(fx, fy, r + 3, 0, 2 * Math.PI); ctx.stroke(); }
        ctx.fillStyle = vk ? tono : C.muy; ctx.beginPath(); ctx.arc(fx, fy, r, 0, 2 * Math.PI); ctx.fill();
        const tk = acotar((est.ds ? est.ds[j] : est.D) / 0.3, 0, 1);
        ctx.fillStyle = tk < 0.25 ? C.bien : tk < 0.6 ? C.ambar : C.rojo; ctx.fillRect(fx - w / 2 + 3, fy + 9, (w - 6) * tk, 2);
      });
      y = 140 + Math.ceil(Math.min(32, total) / porFila) * 24 + 12; paso = Math.min(34, (384 - y) / 5);
    }
    const oc = colonia ? SCV.ocDe(est, k) : est.oc;
    if (!oc) return;
    const ideal = partida.inicio.ideales || {};
    const filas = [["ENERGÍA", "energia"], ["SAL INTERNA", "sal"], ["CANSANCIO", "cansancio"], ["ESTRÉS", "estres"], ["SALUD", "salud"]];
    for (const [nombre, c] of filas) {
      const v = oc[c];
      const lejos = c === "salud" ? 1 - v : Math.abs(v - ideal[c]) / 0.4;
      const color = !viva ? C.muy : lejos < 0.25 ? C.bien : lejos < 0.6 ? C.ambar : C.rojo;
      texto(ctx, nombre, x, y, { tam: 13, color: C.tenue, espacio: 2 });
      texto(ctx, num(v, 2), x + ancho, y, { tam: 16, alinear: "right" });
      barra(ctx, x, y + 11, ancho, v, { color, ideal: c === "salud" ? undefined : ideal[c] });
      y += paso;
    }
  }

  // Lo que suena, a la vista: el pulso, la desafinación y un detector con las lecturas del agente.
  function dibujarPulso(ctx, partida, tick, est, vista) {
    const x = 1456, ancho = 400, ahora = vista.ahora || 0;
    titulo(ctx, "pulso y medición", x, 400);
    texto(ctx, vista.sonido ? "sonido: sí" : "sonido: no", x + ancho, 400, { tam: 12, color: C.muy, alinear: "right" });
    const r0 = ritmo(est);
    // El tempo de la música de este ecosistema (cada uno tiene su rango).
    const r = Object.assign({}, r0, { bpm: SCV.tempoMusica ? SCV.tempoMusica(r0, partida.inicio.mundo || "pulgas") : r0.bpm });
    const color = ZONA[r.zona];
    // Un punto que late al tempo del sonido.
    // Con sonido, late con las negras de la música que suena; sin sonido, a su tempo.
    const fase = vista.fasePulso !== undefined && vista.fasePulso !== null ? vista.fasePulso : (ahora * r.bpm / 60) % 1;
    const latido = Math.exp(-fase * 6);
    ctx.fillStyle = rgba(color, 0.25 + 0.75 * latido);
    ctx.beginPath(); ctx.arc(x + 12, 442, 5 + 5 * latido, 0, 2 * Math.PI); ctx.fill();
    texto(ctx, String(r.bpm), x + 34, 452, { tam: 30, color });
    texto(ctx, "pulsos/min", x + 34 + (r.bpm > 99 ? 58 : 40), 452, { tam: 12, color: C.tenue });
    texto(ctx, `${r.cents}`, x + 260, 452, { tam: 30, color: C.texto });
    texto(ctx, "cents", x + 260 + (r.cents > 9 ? 40 : 22), 452, { tam: 12, color: C.tenue });
    texto(ctx, "tempo", x + 34, 472, { tam: 11, color: C.muy, espacio: 2 });
    texto(ctx, "desafinación", x + 260, 472, { tam: 11, color: C.muy, espacio: 2 });

    // Detector: las últimas 12 h. Cada lectura del agente es un golpe: medir (exacta) alto,
    // las de ruido y los despertares medianos, las reglas cortos.
    const VENT = 12 * 60, y0 = 600, alto = 90, desde = tick - VENT;
    titulo(ctx, "detector · últimas 12 h", x, 506);
    ctx.fillStyle = "#1a1926"; ctx.fillRect(x, y0, ancho, 1);
    const X = (t) => x + ((t - desde) / VENT) * ancho;
    // El fondo "radiactivo": clics que se hacen más densos con la tensión (fijos por tick, no al azar).
    for (const e of partida.entre(partida.est, desde, tick)) {
      const t = SCV.ritmo(e).tn, n = Math.floor(AZAR_D((e.tick * 7) % 997) * (1 + 4 * t));
      for (let i = 0; i < n; i++) {
        const h = 4 + 18 * AZAR_D((e.tick + i * 31) % 997) * (0.3 + t);
        ctx.fillStyle = rgba(ZONA[peorZona(e)], 0.35);
        ctx.fillRect(X(e.tick + i), y0 - h, 1, h);
      }
    }
    const golpe = (t, h, color, ancho2) => { ctx.fillStyle = color; ctx.fillRect(X(t) - ancho2 / 2, y0 - h, ancho2, h); };
    for (const a of partida.entre(partida.acciones, desde, tick))
      golpe(a.tick, 22, String(a.origen).startsWith("regla") ? C.regla : C.blanco, 2);
    for (const d of partida.entre(partida.despertares, desde, tick)) golpe(d.tick, 48, C.blanco, 2);
    for (const l of partida.entre(partida.lecturas, desde, tick))
      golpe(l.tick, l.tipo === "medir" ? alto : 34, l.tipo === "medir" ? C.claro : C.violeta, l.tipo === "medir" ? 3 : 1.5);
    ctx.fillStyle = C.texto; ctx.fillRect(x + ancho - 1, y0 - alto, 2, alto + 6);
    const leyenda = [["medir", C.claro], ["leer", C.violeta], ["despierta", C.blanco], ["regla", C.regla]];
    let lx = x;
    for (const [nombre, col] of leyenda) {
      ctx.fillStyle = col; ctx.fillRect(lx, y0 + 12, 8, 2);
      texto(ctx, nombre, lx + 13, y0 + 18, { tam: 11, color: C.tenue });
      fuente(ctx, 11); lx += 32 + ctx.measureText(nombre).width;
    }
    const inc = SCV.incertidumbre(partida, tick);
    texto(ctx, `la última ${inc.exacta ? "medición exacta" : "observación"} fue ${haceTexto(inc.desde)}`, x, 660,
      { tam: 12, color: C.tenue });
  }

  const AZAR_D = (() => { const a = new Float32Array(997); let s = 3; for (let i = 0; i < a.length; i++) { s = (s * 1103515245 + 12345) & 0x7fffffff; a[i] = s / 0x7fffffff; } return (i) => a[i]; })();

  function accionTexto(a) {
    const n = NOMBRE_ACCION[a.accion] || a.accion;
    if (a.accion === "poner_comida") return `puso comida en (${a.x}, ${a.y})`;
    if (a.accion === "ajustar_temperatura") return `temperatura ${a.delta > 0 ? "+" : ""}${num(a.delta || 0, 1)} °C`;
    if (a.accion === "ajustar_sal") return `sal ${a.delta > 0 ? "+" : ""}${num(a.delta || 0, 1)} g/kg en sector (${a.sector})`;
    if (a.accion === "cambiar_agua") return `cambió ${Math.round((a.fraccion || 0) * 100)} % del agua`;
    if (a.accion === "aireador") return `aireador ${a.encendido ? "encendido" : "apagado"}`;
    if (a.accion === "limpiar") return `limpió el sector (${a.sector})`;
    if (a.accion === "luz") return `luz ${a.modo}`;
    if (a.accion === "tocar_suave") return `la tocó: ${a.respuesta || ""}`;
    return n;
  }

  function dibujarAgente(ctx, partida, tick, vista) {
    const x = DER.x, ancho = 380;
    titulo(ctx, "el agente", x, 400);
    texto(ctx, partida.inicio.jugador || "", x + ancho, 400, { tam: 13, color: C.tenue, alinear: "right" });
    if (vista.agenteHtml) {
      // En la web el panel es texto de verdad (más grande y con desplazamiento): acá solo se marca dónde va.
      const m = ctx.getTransform(), a = m.transformPoint(new DOMPoint(x - 4, 416)), b = m.transformPoint(new DOMPoint(x + ancho + 8, 684));
      SCV.zonaAgente = { x: a.x, y: a.y, w: b.x - a.x, h: b.y - a.y };
      return;
    }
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
    // La frase que el agente le cuenta a quien mira (agente único): va antes de su nota, más clara.
    if (d.frase) { y = parrafo(ctx, `dice: «${d.frase}»`, x, y + 12, ancho, { tam: 14, color: C.claro, max: 3, alto: 19 }); }
    if (d.nota) { y = parrafo(ctx, `“${d.nota}”`, x, y + 10, ancho, { tam: 13, color: "#b9b5aa", max: d.frase ? 1 : 2, alto: 18 }); }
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
    titulo(ctx, "tensión y signos vitales · 48 h", x, 706);
    const VITALES = [["energia", C.claro, "energía"], ["sal", C.comida, "sal"], ["cansancio", C.violeta, "cansancio"], ["estres", C.rosa, "estrés"], ["salud", C.menta, "salud"]];
    let lx = x + ancho;
    for (const [, col, nombre] of [...VITALES].reverse()) {
      fuente(ctx, 11); lx -= ctx.measureText(nombre).width;
      texto(ctx, nombre, lx, 706, { tam: 11, color: C.tenue });
      ctx.fillStyle = col; ctx.fillRect(lx - 12, 702, 8, 2); lx -= 24;
    }
    const desde = tick - VENT, tpd = partida.ticksPorDia;
    const X = (t) => x + ((t - desde) / VENT) * ancho, X_ = X;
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
      gr.addColorStop(0, rgba(C.rojo, 0.35)); gr.addColorStop(0.5, rgba(C.ambar, 0.18)); gr.addColorStop(1, rgba(C.bien, 0.05));
      ctx.fillStyle = gr; ctx.fill();
      ctx.beginPath();
      puntos.forEach((p, i) => (i ? ctx.lineTo(X(p.tick), Y(p.D)) : ctx.moveTo(X(p.tick), Y(p.D))));
      ctx.strokeStyle = C.bien; ctx.lineWidth = 1.6; ctx.stroke();
      // Signos vitales (estado oculto), cada uno de 0 a 1 sobre todo el alto.
      // De la criatura elegida (en una colonia): la línea se corta donde no estaba (antes de nacer o
      // después de morir).
      const ids = partida.idsEn(tick);
      const eleg = ids.includes(vista.elegida) ? vista.elegida : ids[0];
      const ocs = puntos.map((p) => {
        if (!p.ids) return p.oc;
        const j = p.ids.indexOf(eleg);
        return j >= 0 ? SCV.ocDe(p, j) : null;
      });
      for (const [k, col] of VITALES) {
        ctx.beginPath();
        let sigue = false;
        puntos.forEach((p, i) => {
          const o = ocs[i];
          if (!o) { sigue = false; return; }
          const X = X_(p.tick), Y = y0 + alto - acotar(o[k], 0, 1) * alto;
          if (sigue) ctx.lineTo(X, Y); else ctx.moveTo(X, Y);
          sigue = true;
        });
        ctx.strokeStyle = rgba(col, 0.55); ctx.lineWidth = 1; ctx.stroke();
      }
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
      perturbacion: ["PERTURBACIÓN", C.naranja], cambio_de_zona: ["ZONA", C.ambar], muerte: ["MUERTE", C.rojo],
      reaparicion: ["NACE", C.comida],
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

  // Nombre común y científico de cada mundo (los mismos que usa la simulación).
  const TITULOS_MUNDO = {
    fijo: { comun: "Colonia Fija", cientifico: "Daphnia magna" },
    hidra: { comun: "Hidra Verde y Chlorella", cientifico: "Hydra viridissima · Chlorella vulgaris · C. sorokiniana" },
    pulgas: { comun: "Pulgas de Agua", cientifico: "Daphnia magna" },
    cianobacterias: { comun: "Cianobacterias", cientifico: "Nodularia spumigena" },
    microcystis: { comun: "Microcystis en la Bahía", cientifico: "Microcystis aeruginosa" },
  };
  function tituloMundo(ini) {
    const m = ini.hidra ? "hidra" : ini.mundo || (ini.reproduccion === false ? "fijo" : "pulgas");
    const t = TITULOS_MUNDO[m] || { comun: ini.nombre_mundo || "", cientifico: "" };
    return { comun: t.comun, cientifico: ini.especie || t.cientifico };
  }

  function dibujarEncabezado(ctx, partida, tick, est, vista) {
    const ini = partida.inicio;
    const h = hora(tick, partida.ticksPorDia);
    titulo(ctx, "SCAVENGERS", MUNDO.x, 60, C.texto);
    const modo = (vista.vivo ? "ecosistema virtual perpetuo" : "repetición") + (ini.nombre ? ` · ${ini.nombre}` : "");
    fuente(ctx, 13);
    if ("letterSpacing" in ctx) ctx.letterSpacing = "3px";
    const anchoTitulo = ctx.measureText("SCAVENGERS").width;
    if ("letterSpacing" in ctx) ctx.letterSpacing = "0px";
    texto(ctx, "· " + modo, MUNDO.x + anchoTitulo + 10, 60, { tam: 13, color: C.tenue, espacio: 2 });
    // El título: el nombre común del mundo y, debajo, el científico en cursiva.
    const tit = tituloMundo(ini);
    texto(ctx, tit.comun, MUNDO.x, 108, { tam: 34 });
    texto(ctx, tit.cientifico, MUNDO.x, 140, { tam: 20, peso: "italic", color: C.claro });
    // También en los tramos del bucle: la transmisión es un reflejo del mundo, en diferido
    // (la descripción del canal lo explica).
    if (vista.vivo) {
      const latido = 0.55 + 0.45 * Math.sin((vista.ahora || 0) * 2.4);
      ctx.fillStyle = rgba(C.rojo, latido); ctx.beginPath(); ctx.arc(MUNDO.x + MUNDO.lado - 92, 55, 5, 0, 2 * Math.PI); ctx.fill();
      texto(ctx, "EN VIVO", MUNDO.x + MUNDO.lado, 60, { tam: 13, color: C.rojo, alinear: "right", espacio: 3 });
    }
    const de_dia = est ? est.luz > 0.5 : true;
    texto(ctx, `DÍA ${h.dia}`, MUNDO.x + MUNDO.lado - 120, 108, { tam: 34, alinear: "right" });
    texto(ctx, `${String(h.hh).padStart(2, "0")}:${String(h.mm).padStart(2, "0")}`, MUNDO.x + MUNDO.lado, 108,
      { tam: 34, alinear: "right", color: de_dia ? C.claro : C.violeta });
    const pert = perturbacionActiva(partida, tick);
    if (pert) {
      const a = 0.65 + 0.35 * Math.sin((vista.ahora || 0) * 3);
      texto(ctx, `${pert.nombre}${pert.quedan > 0 ? ` · quedan ${Math.ceil(pert.quedan / 60)} h` : ""}`,
        MUNDO.x + 16, MUNDO.y + 30, { tam: 15, color: C.naranja, espacio: 3, alfa: a });
    }
    if (est && est.viva === false) {
      const varias = partida.criaturas > 1;
      texto(ctx, varias ? (ini.perpetuo ? "murió toda la colonia · aparecen otras a las 24 h" : "murió toda la colonia")
        : ini.perpetuo ? "la criatura murió · otra aparece a las 24 h" : "la criatura murió",
        MUNDO.x + MUNDO.lado / 2, MUNDO.y + MUNDO.lado / 2, { tam: 20, color: C.tenue, alinear: "center", espacio: 2 });
    }
  }

  // Leyenda: una muestra de puntos por capa (las que traiga el registro), la criatura, la nube y las reglas.
  // Cartel fijo de la transmisión (&cartel=línea 1|línea 2), abajo a la derecha, bajo los paneles.
  // La hidra del canal, como firma del cartel (si todavía no cargó, el cartel sale sin ella).
  const EMBLEMA = typeof Image !== "undefined" ? Object.assign(new Image(), { src: "emblema.png" }) : null;

  function dibujarCartel(ctx, cartel) {
    const lineas = String(cartel).split("|").map((l) => l.trim()).filter(Boolean).slice(0, 3);
    if (!lineas.length) return;
    const x = X_PANELES, ancho = 1900 - X_PANELES, alto = 34 + lineas.length * 40, y = 1050 - alto;
    ctx.save();
    ctx.fillStyle = "rgba(10, 14, 22, 0.85)";
    ctx.fillRect(x, y, ancho, alto);
    ctx.strokeStyle = "rgba(170, 190, 255, 0.45)";
    ctx.lineWidth = 1.5;
    ctx.strokeRect(x + 0.5, y + 0.5, ancho - 1, alto - 1);
    let sangria = 22;
    if (EMBLEMA && EMBLEMA.complete && EMBLEMA.naturalWidth) {
      const lado = alto + 18;
      ctx.drawImage(EMBLEMA, x + 4, y + (alto - lado) / 2, lado, lado);
      sangria = lado + 10;
    }
    ctx.textAlign = "left"; ctx.textBaseline = "alphabetic";
    lineas.forEach((l, i) => {
      fuente(ctx, i === 0 ? 26 : 30, i === 0 ? "" : "bold");
      ctx.fillStyle = i === 0 ? "#d8dcea" : "#9fb4ff";
      ctx.fillText(l, x + sangria, y + 44 + i * 40, ancho - sangria - 22);
    });
    ctx.restore();
  }

  function dibujarPie(ctx, partida, vista, x0, y0) {
    const izq = x0 !== undefined ? x0 : MUNDO.x - 20;
    let y = y0 !== undefined ? y0 : 1022;
    let x = izq;
    const formas = SCV.CAPAS_FORMA || new Set();
    const muestra = (rgb, cx) => {
      for (let i = 0; i < 9; i++) {
        ctx.fillStyle = `rgba(${(rgb[0] * 255) | 0},${(rgb[1] * 255) | 0},${(rgb[2] * 255) | 0},0.9)`;
        ctx.fillRect(cx + 12 * AZAR_D(i * 3 + 7), y - 11 + 10 * AZAR_D(i * 3 + 8), 1.8, 1.8);
      }
    };
    partida.capas.forEach((c, l) => {
      if (formas.has(c.nombre)) return;
      const e = SCV.estiloDe(c.nombre, l);
      muestra(SCV.colorParticula(e, e.tipico), x);
      texto(ctx, c.nombre, x + 18, y, { tam: 12, color: C.tenue });
      fuente(ctx, 12); x += 30 + ctx.measureText(c.nombre).width;
    });
    // Segunda línea: el rastro y lo que crece de él, la criatura, la nube y las reglas.
    y += 22; x = izq;
    if (partida.capas.some((c) => formas.has(c.nombre))) {
      ctx.fillStyle = "#ffcf8a"; ctx.beginPath(); ctx.arc(x + 5, y - 5, 2.5, 0, 2 * Math.PI); ctx.fill();
      texto(ctx, "pellet", x + 14, y, { tam: 12, color: C.tenue }); x += 62;
      ctx.strokeStyle = "rgba(176,112,60,0.8)"; ctx.lineWidth = 1;
      ctx.beginPath(); ctx.ellipse(x + 7, y - 5, 7, 4, 0, 0, 2 * Math.PI); ctx.stroke();
      texto(ctx, "se pudre", x + 20, y, { tam: 12, color: C.tenue }); x += 84;
      ctx.strokeStyle = "#7dffb0"; ctx.beginPath(); ctx.moveTo(x + 4, y); ctx.lineTo(x + 5, y - 12); ctx.moveTo(x + 9, y); ctx.lineTo(x + 8, y - 9); ctx.stroke();
      texto(ctx, "planta", x + 16, y, { tam: 12, color: C.tenue }); x += 74;
    }
    ctx.strokeStyle = C.blanco; ctx.lineWidth = 1.2;
    ctx.beginPath(); ctx.moveTo(x + 2, y - 5); ctx.lineTo(x + 10, y - 5); ctx.moveTo(x + 6, y - 9); ctx.lineTo(x + 6, y - 1); ctx.stroke();
    ctx.beginPath(); ctx.arc(x + 13, y - 9, 2, 0, 2 * Math.PI); ctx.stroke();
    texto(ctx, "criatura", x + 20, y, { tam: 12, color: C.tenue }); x += 90;
    muestra([0.7, 0.65, 1], x);
    texto(ctx, "nube del agente", x + 18, y, { tam: 12, color: C.tenue }); x += 136;
    ctx.strokeStyle = C.regla; ctx.setLineDash([3, 4]); ctx.beginPath(); ctx.moveTo(x, y - 5); ctx.lineTo(x + 14, y - 5); ctx.stroke(); ctx.setLineDash([]);
    texto(ctx, "regla", x + 20, y, { tam: 12, color: C.tenue }); x += 66;
    if (partida.relieve) {
      ctx.strokeStyle = "#6b5cff"; ctx.setLineDash([3, 3]); ctx.beginPath(); ctx.moveTo(x, y - 5); ctx.lineTo(x + 14, y - 5); ctx.stroke(); ctx.setLineDash([]);
      texto(ctx, "curva de nivel (2 mm)", x + 20, y, { tam: 12, color: C.tenue });
    }
    if (vista.ayuda) texto(ctx, vista.ayuda, MUNDO.x, 1062, { tam: 12, color: C.muy });
  }

  function dibujar(ctx, partida, tick, vista) {
    vista = vista || {};
    ctx.save();
    ctx.fillStyle = "#000"; ctx.fillRect(0, 0, W, H);
    if (!partida || !partida.inicio) {
      if (vista.fondo) { ctx.restore(); return; }
      texto(ctx, vista.mensaje || "esperando datos…", W / 2, H / 2, { tam: 20, color: C.tenue, alinear: "center", espacio: 2 });
      ctx.restore();
      return;
    }
    const est = partida.estEn(tick);
    const grande = !!vista.grande;
    Object.assign(MUNDO, grande ? MUNDO_GRANDE : MUNDO_NORMAL);
    Object.assign(ZONA_TENSION, grande ? TENSION_GRANDE : TENSION_NORMAL);
    if (SCV.usarMundoGrande) SCV.usarMundoGrande(grande);
    SCV.dibujarEscena(ctx, partida, tick, est, vista);
    if (vista.fondo) { ctx.restore(); return; }   // portada de la web: solo la bandeja
    dibujarEncabezado(ctx, partida, tick, est, vista);
    if (grande) {   // los paneles, tal cual pero más chicos, arrimados a la derecha
      ctx.save();
      ctx.translate(X_PANELES - DER.x * ESCALA_PANELES, Y_PANELES);
      ctx.scale(ESCALA_PANELES, ESCALA_PANELES);
    }
    dibujarSignos(ctx, partida, est, vista);
    dibujarCriaturaPanel(ctx, partida, tick, est, vista);
    dibujarPulso(ctx, partida, tick, est, vista);
    dibujarAgente(ctx, partida, tick, vista);
    dibujarTension(ctx, partida, tick, vista);
    dibujarBitacora(ctx, partida, tick);
    if (grande) { dibujarPie(ctx, partida, vista, DER.x, 1119); ctx.restore(); }
    else dibujarPie(ctx, partida, vista);
    dibujarReflexion(ctx, partida, tick, vista);
    if (grande && vista.cartel) dibujarCartel(ctx, vista.cartel);
    if (vista.mensaje) texto(ctx, vista.mensaje, MUNDO.x + MUNDO.lado / 2, MUNDO.y + MUNDO.lado - 30,
      { tam: 16, color: C.texto, alinear: "center", espacio: 2 });
    ctx.restore();
  }

  // Qué opina el agente (cada 30 días de juego): una tarjeta sobre el mundo durante 8 horas de juego,
  // o cuando se pide con la tecla o (vista.verReflexion).
  const HORAS_REFLEXION = 8;
  function reflexionVisible(partida, tick, vista) {
    const rs = (partida.reflexiones || []).filter((r) => r.tick <= tick + 1);
    if (!rs.length) return null;
    const r = rs[rs.length - 1];
    return vista.verReflexion || tick - r.tick < HORAS_REFLEXION * 60 ? r : null;
  }
  function dibujarReflexion(ctx, partida, tick, vista) {
    const r = reflexionVisible(partida, tick, vista);
    if (!r) return;
    const x = MUNDO.x + 30, ancho = MUNDO.lado - 60;
    fuente(ctx, 17);
    const parrafos = String(r.texto || "").split(/\n+/).filter((l) => l.trim());
    const lineas = [];
    for (const p of parrafos) { lineas.push(...cortar(ctx, p, ancho - 48)); lineas.push(""); }
    if (lineas.length && lineas[lineas.length - 1] === "") lineas.pop();
    const visibles = lineas.slice(0, 26);
    const alto = 110 + visibles.length * 25;
    const y = MUNDO.y + Math.max(20, (MUNDO.lado - alto) / 2);
    ctx.save();
    ctx.fillStyle = "rgba(10,9,16,0.88)"; ctx.strokeStyle = rgba(C.violeta, 0.55); ctx.lineWidth = 1;
    ctx.beginPath();
    if (ctx.roundRect) ctx.roundRect(x, y, ancho, alto, 10); else ctx.rect(x, y, ancho, alto);
    ctx.fill(); ctx.stroke();
    titulo(ctx, `qué opina el agente · día ${r.dia}`, x + 24, y + 38, C.texto);
    texto(ctx, r.autor === "haiku" ? "escrito por Haiku" : "resumen sin API", x + ancho - 24, y + 38,
      { tam: 12, color: C.tenue, alinear: "right" });
    visibles.forEach((l, i) => texto(ctx, l, x + 24, y + 78 + i * 25, { tam: 17, color: C.texto }));
    texto(ctx, vista.verReflexion ? "o: cerrar" : "o: volver a verla", x + ancho - 24, y + alto - 16,
      { tam: 11, color: C.muy, alinear: "right" });
    ctx.restore();
  }

  // Zona de la línea de tensión (para saltar con un clic en una repetición).
  const ZONA_TENSION = { x: DER.x, y: 700, ancho: DER.ancho, alto: 170, ventana: 48 * 60 };
  const TENSION_NORMAL = Object.assign({}, ZONA_TENSION);
  // Con los paneles achicados, el clic en la tensión cae donde quedó dibujada.
  const TENSION_GRANDE = {
    x: X_PANELES, y: Y_PANELES + TENSION_NORMAL.y * ESCALA_PANELES,
    ancho: TENSION_NORMAL.ancho * ESCALA_PANELES, alto: TENSION_NORMAL.alto * ESCALA_PANELES, ventana: TENSION_NORMAL.ventana,
  };

  // El panel del agente como texto (web): los últimos despertares completos, el más nuevo arriba.
  const escHtml = (s) => String(s == null ? "" : s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  function htmlAgente(partida, tick) {
    const tpd = partida.ticksPorDia;
    const lista = (partida.despertares || []).filter((d) => d.tick <= tick).slice(-15).reverse();
    const piensa = partida.ultimoAntes(partida.pensando, tick);
    const reglas = partida.reglasEn(tick), max = partida.inicio.max_reglas || 6;
    let h = "";
    if (piensa && (!lista[0] || piensa.n > lista[0].n))
      h += `<div class="d"><div class="cab pensando">pensando… despertar ${piensa.n} · ${escHtml(hora(piensa.tick, tpd).texto)}</div><div class="mot">${escHtml(piensa.motivos.join(" · "))}</div></div>`;
    const q = lista[0] && lista[0].quedan_hoy;
    h += `<div class="reglas">reglas activas ${reglas.length}/${max}${q !== undefined && lista[0] && hora(tick, tpd).dia === hora(lista[0].tick, tpd).dia ? ` · quedan ${q} despertares hoy` : ""}`
      + (reglas.length ? "<ul>" + reglas.map((r) => `<li>${escHtml(r)}</li>`).join("") + "</ul>" : "") + "</div>";
    if (!lista.length) h += '<div class="d vacio">todavía no se despertó</div>';
    for (const d of lista) {
      const acc = d.acciones || [];
      h += `<div class="d"><div class="cab">despertar ${d.n} · ${escHtml(hora(d.tick, tpd).texto)} <span>${escHtml(haceTexto(tick - d.tick))}</span></div>`
        + `<div class="mot">${escHtml((d.motivos || []).join(" · "))}</div>`
        + (acc.length ? acc.map((a) => `<div class="acc">→ ${escHtml(accionTexto(a))}</div>`).join("") : '<div class="acc">→ esperó, sin tocar nada</div>')
        + (d.frase ? `<div class="frase">«${escHtml(d.frase)}»</div>` : "")
        + (d.nota ? `<div class="nota">“${escHtml(d.nota)}”</div>` : "") + "</div>";
    }
    return { firma: [lista[0] && lista[0].n, piensa && piensa.n, reglas.length, lista.length, Math.floor(tick / 15)].join("|"), html: h };
  }

  Object.assign(SCV, { htmlAgente, dibujar, ritmo, peorZona, W, H, ZONA_TENSION, hora, texto, NOMBRE_ACCION });
  if (typeof module !== "undefined") module.exports = SCV;
})(typeof globalThis !== "undefined" ? globalThis : this);
