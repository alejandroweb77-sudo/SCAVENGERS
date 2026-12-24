// SCAVENGERS · visor: música generativa con Web Audio. Ambient electrónico armónico.
//
// Pensada para que suene bien, con lo que se sabe de por qué algo suena consonante:
// - Afinación justa: todas las notas son razones simples de una misma fundamental
//   (1, 9/8, 5/4, 4/3, 3/2, 5/3, 15/8). Los armónicos de notas así coinciden, y el
//   oído lo oye como consonancia (Helmholtz; Plomp y Levelt 1965).
// - Escala pentatónica para la melodía: no tiene semitonos, así que dos notas
//   cualesquiera combinan.
// - Ritmos euclidianos (Toussaint 2005): los golpes repartidos lo más parejo posible,
//   como en muchos ritmos tradicionales.
// - Melodía en paseo aleatorio con pasos chicos casi siempre y saltos a veces
//   (parecido al ruido 1/f de la música, Voss y Clarke 1975).
// - Tempo entre 70 y 100 pulsos por minuto, el rango del pulso en reposo.
//
// Capas: pads largos con acordes que cambian cada dos compases, un bajo suave, un
// pulso de bombo blando y shaker, y un arpegio pentatónico con eco y reverberación.
//
// El mundo la mueve: con más tensión el tempo sube un poco, la armonía pasa a los acordes
// menores, los pads se desafinan apenas (un batido lento) y el arpegio se hace más denso.
// De noche baja de registro, se va el bombo y queda casi solo el pad. Los nacimientos
// suenan como campanas, un efipio como una quinta, la medición como un cristal y la
// muerte como una nota grave que se apaga.
//
// En el mundo de las cianobacterias la música toma su biología: los heterocistos aparecen
// cada unas 9 células del filamento, así que un ciclo de 9 pasos marca un acento de campana;
// la melodía sube en espiral de quintas (3/2), como la hélice de un filamento; y de día, con
// la fotosíntesis, suben burbujas de oxígeno: gotas agudas, más seguidas cuanto más fotosintetizan.
// Con Microcystis (sin heterocistos) quedan solo las burbujas.
//
// Cada ecosistema tiene su propio carácter (PERFILES): tempo, escala, acordes, ritmo y timbre.
// - Pulgas de agua: house saltarín, 116–128 pulsos, mayor, bombo en negras, bajo a contratiempo,
//   arpegio de onda cuadrada y "saltos" (un blip que sube, como el salto de una Daphnia).
// - Hidra verde: downtempo broken beat, 88–100 pulsos, dórico: bombo quebrado y caja atrasada con
//   swing, acordes cortos que se repiten en un eco largo, bajo profundo y chasquidos agudos (los
//   nematocistos de los tentáculos).
// - Cianobacterias (Nodularia): minimal en polirritmia, 120–132 pulsos, acordes de quintas
//   apiladas y escala lidia; el bajo da vueltas de 12 pasos sobre compases de 16, y siguen el
//   acento del heterocisto cada 9 pasos y las burbujas.
// - Microcystis: breakbeat oscuro, 136–150 pulsos, frigio (la segunda menor tensa), caja y
//   bombo quebrados, y un bajo de dos sierras desafinadas que se abre con la microcistina.
(function (g) {
  "use strict";
  const SCV = g.SCV || (g.SCV = {});

  const RAIZ = 110;   // Hz: La2. Todo es una razón simple de esta nota.
  // Acordes en afinación justa (razones sobre RAIZ), ya con su disposición.
  const ACORDES = {
    I: [1, 3 / 2, 9 / 4, 5 / 2, 15 / 4],          // La add9 (A E B C# G#)
    IV: [4 / 3, 2, 3, 10 / 3, 4],                 // Re add9 (D A E F# A)
    vi: [5 / 6, 5 / 4, 5 / 3, 5 / 2, 3],          // Fa#m7 (F# C# F# C# E) – un menor suave
    V: [3 / 4, 9 / 8, 3 / 2, 9 / 4, 15 / 4],      // Mi sus (E B E B G#)
    iii: [5 / 8, 15 / 16, 5 / 4, 15 / 8, 5 / 2],  // Do#m (C# G# C# G# C#) – oscuro pero consonante
  };
  // Progresiones según cómo está el mundo.
  const PROGRESIONES = {
    s: ["I", "IV", "vi", "IV", "I", "IV", "V", "IV"],
    r: ["vi", "IV", "I", "V", "vi", "IV", "V", "V"],
    c: ["vi", "iii", "IV", "V", "vi", "iii", "V", "V"],
    noche: ["I", "vi", "IV", "I"],
  };
  // Pentatónica mayor de La en afinación justa, dos octavas y media (para el arpegio).
  const PENTA = [1, 9 / 8, 5 / 4, 3 / 2, 5 / 3];
  const ESCALA = [];
  for (const oct of [2, 4, 8]) for (const r of PENTA) ESCALA.push(r * oct);

  // Ritmo euclidiano: k golpes repartidos en n pasos, rotado.
  function euclides(k, n, rot) {
    const p = [];
    for (let i = 0; i < n; i++) p.push(((i + (rot || 0)) * k) % n < k);
    return p;
  }

  const en = (lista) => { const p = new Array(16).fill(false); for (const i of lista) p[i] = true; return p; };
  // Los acordes y escalas de cada ecosistema, en afinación justa sobre RAIZ.
  // Estilos alternativos: cambian solo lo que dicen y heredan el resto del perfil del mundo.
  // Los cuatro mundos suenan ambient por defecto (más colchón, más reverberación, la batería a la
  // mitad); su versión anterior, más rítmica, quedó guardada como estilo con su nombre.
  const SECO = { reverb: 0, zumbidoMinimo: 0, bateria: 1 };
  const ESTILOS = {
    pulgas: { house: { ...SECO, arpeCaida: 0.22, pad: 0.11, ecoVuelta: 0.3 } },
    cianobacterias: { minimal: { ...SECO, arpeCaida: 0.7, pad: 0.1, ecoVuelta: 0.4 } },
    microcystis: { breakbeat: { ...SECO, arpeCaida: 0.14, pad: 0.08, ecoVuelta: 0.35 } },
    fijo: {
      "broken beat": {
        arpe: (tn) => euclides(Math.round(2 + 2 * tn), 16, 5), arpeCaida: 1.6, arpeVol: 0.035,
        pad: 0.09, ecoVuelta: 0.58, reverb: 0, zumbidoMinimo: 0, bateria: 1,
      },
    },
  };

  // Cuánto empuja cada cosa que pasa hacia el ritmo. El agente pesa más que el mundo.
  const PESO_INTERACCION = {
    despertar: 0.5, pensando: 0.12, accion: 0.3, medir: 0.1, leer: 0.08, reflexion: 0.2,
    nacimiento: 0.2, muerte: 0.25, perturbacion: 0.35, cambio_de_zona: 0.1, encuentro: 0.06, modo: 0.02,
  };

  // Cuánto tiene que moverse cada indicador químico para escribir una nota.
  const UMBRALES_QUIMICA = [["temperatura", 0.3], ["oxigeno", 0.3], ["ph", 0.05], ["amoniaco", 0.01], ["nitrito", 0.02], ["nitrato", 0.05], ["comida", 0.08], ["sal", 0.3]];

  const PERFILES = {
    pulgas: {
      acordes: ACORDES, progresiones: PROGRESIONES, escala: PENTA, swing: 0.14,
      bombo: en([0, 4, 8, 12]), palmas: en([4, 12]), hat: en([2, 6, 10, 14]), hatExtra: 0.5,
      bajo: en([2, 6, 10, 14]), bajoTipo: "square", bajoOct: 0.5, bajoCaida: 0.18,
      arpe: (tn) => euclides(Math.round(6 + 4 * tn), 16, 1), arpeTipo: "square", arpeCaida: 0.45, arpeVol: 0.04,
      pad: 0.165, ecoPasos: 3, ecoVuelta: 0.45, reverb: 0.8, zumbidoMinimo: 0.45, bateria: 0.5,   // ambient
      voz: { tipo: "square", armonico: 2, caida: 0.3, vol: 0.045 },        // eventos: plucks cortos
    },
    fijo: {
      acordes: {
        im7: [1, 3 / 2, 12 / 5, 3, 18 / 5], IV: [4 / 3, 5 / 3, 2, 8 / 3, 10 / 3],
        VII: [9 / 10, 9 / 5, 9 / 4, 27 / 10, 18 / 5], v: [3 / 4, 3 / 2, 9 / 5, 9 / 4, 3],
      },
      progresiones: { s: ["im7", "im7", "IV", "im7"], r: ["im7", "VII", "IV", "v"], c: ["v", "VII", "im7", "v"], noche: ["im7", "IV"] },
      escala: [1, 9 / 8, 6 / 5, 3 / 2, 5 / 3, 9 / 5], swing: 0.12,
      // Downtempo broken beat: la batería quebrada va en la base (_base), que suena siempre.
      bombo: en([]), hat: en([]), hatExtra: 0.1, stab: en([2, 10]),
      bajo: en([0, 3, 10]), bajoTipo: "sine", bajoOct: 0.25, bajoCaida: 0.55,
      arpe: (tn) => euclides(Math.round(3 + 2 * tn), 16, 5), arpeTipo: "triangle", arpeCaida: 2.4, arpeVol: 0.04,
      // Un 50 % más ambient: más pad, más reverberación y la batería a la mitad.
      pad: 0.135, ecoPasos: 3, ecoVuelta: 0.6, reverb: 0.8, zumbidoMinimo: 0.45, bateria: 0.5,
      voz: { tipo: "sine", armonico: 3, caida: 1.4, vol: 0.06 },          // eventos: gotas que se van en el eco
    },
    cianobacterias: {
      acordes: {   // quintas apiladas: el acorde es una espiral de 3/2
        Q1: [1, 3 / 2, 9 / 4, 27 / 8, 81 / 16], Q2: [4 / 3, 2, 3, 9 / 2], Q3: [9 / 8, 27 / 16, 81 / 32, 15 / 4], Q4: [5 / 6, 5 / 4, 15 / 8, 45 / 16],
      },
      progresiones: { s: ["Q1", "Q2", "Q1", "Q3"], r: ["Q1", "Q4", "Q2", "Q3"], c: ["Q4", "Q3", "Q4", "Q1"], noche: ["Q1", "Q2"] },
      escala: [1, 9 / 8, 5 / 4, 45 / 32, 3 / 2, 15 / 8], swing: 0,
      bombo: euclides(5, 16, 0), hat: euclides(7, 16, 3), hatExtra: 0.3, rim: euclides(3, 16, 6),
      bajoCiclo: [0, 3, 7], bajoTipo: "triangle", bajoOct: 0.5, bajoCaida: 0.3,      // 12 pasos sobre 16
      arpe: (tn) => euclides(Math.round(7 + 4 * tn), 16, 2), arpeTipo: "sine", arpeArmonico: 2.76, arpeCaida: 1.2, arpeVol: 0.05,
      pad: 0.15, ecoPasos: 2, ecoVuelta: 0.55, reverb: 0.8, bateria: 0.5,   // ambient
      voz: { tipo: "sine", armonico: 2.76, caida: 1.1, vol: 0.06 },       // eventos: campanas
    },
    microcystis: {
      acordes: {
        i: [1, 3 / 2, 12 / 5, 3, 18 / 5], bII: [16 / 15, 8 / 5, 32 / 15, 8 / 3, 16 / 5],
        iv: [2 / 3, 4 / 3, 8 / 5, 2, 8 / 3], VII: [9 / 10, 9 / 5, 9 / 4, 27 / 10],
      },
      progresiones: { s: ["i", "i", "VII", "i"], r: ["i", "bII", "VII", "i"], c: ["i", "bII", "iv", "bII"], noche: ["i", "iv"] },
      escala: [1, 16 / 15, 6 / 5, 4 / 3, 3 / 2, 8 / 5, 9 / 5], swing: 0.08,
      bombo: en([0, 10]), caja: en([4, 12]), fantasma: en([7, 9, 15]), hat: en([0, 2, 4, 6, 8, 10, 12, 14]), hatExtra: 0.6,
      reese: true,
      arpe: (tn) => euclides(Math.round(4 + 4 * tn), 16, 3), arpeTipo: "sawtooth", arpeCaida: 0.3, arpeVol: 0.025,
      pad: 0.12, ecoPasos: 3, ecoVuelta: 0.5, reverb: 0.8, zumbidoMinimo: 0.45, bateria: 0.5,   // ambient
      voz: { tipo: "sawtooth", armonico: 1.5, caida: 0.2, vol: 0.03 },    // eventos: glitches ásperos
    },
  };
  // Tempo de la música en cada ecosistema: el rango sube con la tensión (ritmo da 72 a 100).
  const TEMPOS = { pulgas: [116, 128], fijo: [88, 100], cianobacterias: [120, 132], microcystis: [136, 150] };
  function tempoMusica(r, especie) {
    const [lo, hi] = TEMPOS[especie] || TEMPOS.pulgas;
    const f = Math.min(1.2, Math.max(0, ((r ? r.bpm : 72) - 72) / 28));
    return Math.round(lo + (hi - lo) * f);
  }

  class Sonido {
    constructor() {
      this.estilos = {};   // por mundo: null = automático, "ambient" o el nombre de su estilo rítmico
      this.intensidad = 0; this.mezcla = 0;   // 0 = ambient, 1 = el estilo rítmico del mundo
      this._motivo = []; this._iMotivo = 0; this._huella = {};   // la melodía que escribe el ecosistema
      this.ctx = null; this.activo = false; this.silencio = false;
      this.r = { tn: 0, bpm: 72, cents: 2, zona: "s" };
      this.noche = false;
      this._paso = 0; this._proximoPaso = 0;
      this._acorde = null; this._voces = []; this._prog = 0; this._grado = 7;
      this.especie = "pulgas"; this.burbujas = 0; this._espiral = 0; this.toxina = 0;
      this._cola = [];   // eventos del mundo que esperan su paso del compás
      this.zumbido = 0.3; this.amontonadas = 0;   // el colchón de fondo, atado a un evento de cada mundo
    }

    // ``externo``: un contexto ya armado (el generador de música adelantada usa uno
    // OfflineAudioContext y llama a _programar él mismo, al ritmo del mundo).
    iniciar(externo) {
      if (externo) return this._armar(externo, true, true);
      if (this.ctx) {
        if (this.ctx.state === "suspended") this.ctx.resume();
        return this.ctx.state !== "suspended";
      }
      const AC = g.AudioContext || g.webkitAudioContext;
      if (!AC) return false;
      // iPhone: que suene aunque esté la llave de silencio (Safari 17+).
      try { if (g.navigator && g.navigator.audioSession) g.navigator.audioSession.type = "playback"; } catch (_) { /* nada */ }
      // En la transmisión (?transmision) nadie toca la pantalla: se prioriza que el sonido no se
      // corte sobre que responda rápido. Búfer de audio más grande y notas programadas con más
      // adelanto, para que un tirón del navegador (sin GPU, en un servidor) no deje huecos.
      const enVivo = /[?&]transmision(&|=|$)/.test((g.location && g.location.search) || "");
      this._adelanto = enVivo ? 1.0 : 0.25;
      const ctx = (this.ctx = enVivo ? new AC({ latencyHint: "playback" }) : new AC());
      // iPhone: Safari solo destraba el audio si suena algo dentro del toque. Un instante de silencio alcanza.
      try {
        const vacio = ctx.createBufferSource();
        vacio.buffer = ctx.createBuffer(1, 1, 22050); vacio.connect(ctx.destination); vacio.start(0);
        if (ctx.state === "suspended") ctx.resume();
      } catch (_) { /* nada */ }
      return this._armar(ctx, enVivo, false);
    }

    _armar(ctx, enVivo, externo) {
      this.ctx = ctx;
      if (externo) this._adelanto = 0.6;
      const t = ctx.currentTime;

      // Salida: maestro → compresor suave → parlantes.
      this.maestro = ctx.createGain(); this.maestro.gain.setValueAtTime(0, t);
      this.maestro.gain.linearRampToValueAtTime(this.silencio ? 0 : 0.85, t + 3);
      const comp = ctx.createDynamicsCompressor();
      comp.threshold.value = -18; comp.knee.value = 12; comp.ratio.value = 3; comp.attack.value = 0.01; comp.release.value = 0.3;
      this.maestro.connect(comp).connect(this.salida || ctx.destination);

      // Reverberación: una respuesta al impulso de ruido que decae (unos 4 s), en estéreo.
      this.reverb = ctx.createConvolver();
      // En la transmisión, una cola más corta: calcularla es lo más pesado de la música y en el
      // servidor el hilo de audio no llegaba a tiempo (huecos de silencio en el vivo).
      this.reverb.buffer = this._impulso(enVivo ? 1.8 : 4.2);
      this.envioRev = ctx.createGain(); this.envioRev.gain.value = 0.55;
      this.envioRev.connect(this.reverb).connect(this.maestro);

      // Eco a corchea con puntillo, con filtro para que cada repetición sea más oscura.
      this.eco = ctx.createDelay(2.0);
      this.ecoVuelta = ctx.createGain(); this.ecoVuelta.gain.value = 0.38;
      const ecoFiltro = ctx.createBiquadFilter(); ecoFiltro.type = "lowpass"; ecoFiltro.frequency.value = 2600;
      this.eco.connect(ecoFiltro).connect(this.ecoVuelta).connect(this.eco);
      this.envioEco = ctx.createGain(); this.envioEco.gain.value = 0.35;
      this.envioEco.connect(this.eco);
      ecoFiltro.connect(this.maestro); ecoFiltro.connect(this.envioRev);

      // Bus de los pads: un filtro que se abre de día y con calma, y se cierra de noche.
      this.filtroPad = ctx.createBiquadFilter(); this.filtroPad.type = "lowpass";
      this.filtroPad.frequency.value = 1400; this.filtroPad.Q.value = 0.5;
      this.busPad = ctx.createGain(); this.busPad.gain.value = 0.16;
      this.busPad.connect(this.filtroPad);
      this.filtroPad.connect(this.maestro); this.filtroPad.connect(this.envioRev);
      // Un vaivén muy lento del filtro: el pad "respira".
      const lfo = ctx.createOscillator(); lfo.frequency.value = 0.05;
      const prof = ctx.createGain(); prof.gain.value = 350;
      lfo.connect(prof).connect(this.filtroPad.frequency); lfo.start();

      // Ruido blanco compartido (shaker, aire, madera).
      const largo = ctx.sampleRate, buf = ctx.createBuffer(1, largo, ctx.sampleRate), d = buf.getChannelData(0);
      for (let i = 0; i < largo; i++) d[i] = Math.random() * 2 - 1;
      this.ruido = buf;

      this._proximoPaso = ctx.currentTime + 0.3;
      this._cambiarAcorde(ctx.currentTime + 0.1);
      if (!externo) this._reloj = setInterval(() => this._programar(), 50);
      this.activo = true;
      return externo || ctx.state !== "suspended";
    }

    // Un mundo puede tener más de un estilo; el primero de ESTILOS es el que suena si no se elige otro.
    // El perfil que suena: entre el ambient (mezcla 0) y el estilo rítmico del mundo (mezcla 1).
    // Lo numérico se interpola; lo demás (como el patrón del arpegio) cambia a mitad de camino.
    get perfil() {
      const base = PERFILES[this.especie] || PERFILES.pulgas, v = ESTILOS[this.especie];
      if (!v) return base;
      const nombre = Object.keys(v)[0], m = Math.round(this.mezclaDe(this.especie) * 50) / 50;
      if (m === 0) return base;
      const clave = this.especie + m;
      if (this._perfilClave === clave) return this._perfilCache;
      const r = Object.assign({}, base);
      for (const [k, valor] of Object.entries(v[nombre])) {
        const desde = k === "reverb" ? (base.reverb || 0.55) : (base[k] === undefined ? 0 : base[k]);
        const hasta = k === "reverb" && !valor ? 0.55 : valor;
        r[k] = typeof hasta === "number" && typeof desde === "number" ? desde + (hasta - desde) * m : (m >= 0.5 ? hasta : desde);
      }
      this._perfilClave = clave; this._perfilCache = r;
      return r;
    }

    // Cuánto ritmo lleva un mundo: el elegido a mano, o el que dan las interacciones.
    mezclaDe(especie) {
      const e = this.estilos[especie];
      if (e === "ambient") return 0;
      if (e) return 1;
      return especie === this.especie ? this.mezcla : 0;
    }

    // Tecla b: automático (sube con las interacciones) → siempre ambient → siempre el estilo rítmico.
    siguienteEstilo() {
      const v = ESTILOS[this.especie];
      if (!v) return null;
      const opciones = [null, "ambient", Object.keys(v)[0]];
      const n = opciones[(opciones.indexOf(this.estilos[this.especie] || null) + 1) % 3];
      this.estilos[this.especie] = n;
      return n || "automático";
    }

    // Las interacciones del ecosistema suben el ritmo; cuando todo se calma, vuelve al ambient.
    // Cada evento suma intensidad, que se va apagando sola (vida media de un minuto real); los
    // encuentros en curso también cuentan. Al despertar el agente hay un salto claro y un redoble.
    _interaccion(tipo, datos) {
      const peso = PESO_INTERACCION[tipo] || 0.05;
      this.intensidad += peso;
      this._enCompas = (this._enCompas || 0) + 1;
      this._anotar(this._gradoDeEvento(tipo, datos || {}));
      if (tipo === "despertar") { this.mezcla = Math.min(1, this.mezcla + 0.35); this._redobleEn = true; }
    }

    // La melodía del ecosistema: el arpegio toca, en orden, las últimas 8 cosas que pasaron. Cada
    // interacción (quién, qué hizo, con quién) y cada cambio real de la química escribe una nota
    // nueva y borra la más vieja, así que la melodía cambia con el mundo y no vuelve a ser igual.
    _gradoDeEvento(tipo, d) {
      const n = this.perfil.escala.length, ultimo = this._motivo.length ? this._motivo[this._motivo.length - 1] : n + 2;
      const id = d.id !== undefined ? d.id : (d.a !== undefined ? d.a + 3 * (d.b || 0) : 0);
      const hash = (x) => { let h = 0; for (const c of String(x)) h = (h * 31 + c.charCodeAt(0)) % 997; return h; };
      switch (tipo) {
        case "despertar": return 2 * n;                              // el agente entra: la raíz arriba
        case "pensando": return ultimo + 1;
        case "accion": return n + hash(d.accion) % n;
        case "nacimiento": return n + (id * 3 + 2) % n;
        case "muerte": return ultimo - 3;
        case "encuentro": return n + (id % n);
        case "modo": return n + (id * 3 + hash(d.modo)) % n;
        default: return n + hash(tipo + (d.detalle || "")) % n;
      }
    }

    _anotar(grado) {
      const largo = this.perfil.escala.length * 3;
      this._motivo.push(Math.max(0, Math.min(largo - 1, Math.round(grado))));
      if (this._motivo.length > 8) this._motivo.shift();
    }

    // La química también escribe: si un indicador se movió de verdad, la melodía sube o baja con él.
    _anotarQuimica(ind) {
      if (!ind) return;
      const n = this.perfil.escala.length;
      for (const [k, umbral] of UMBRALES_QUIMICA) {
        const v = ind[k];
        if (typeof v !== "number") continue;
        const antes = this._huella[k];
        if (antes === undefined) { this._huella[k] = v; continue; }
        const cambio = (v - antes) / umbral;
        if (Math.abs(cambio) < 1) continue;
        this._huella[k] = v;
        const ultimo = this._motivo.length ? this._motivo[this._motivo.length - 1] : n + 2;
        this._anotar(ultimo + Math.sign(cambio) * Math.min(3, Math.floor(Math.abs(cambio))));
      }
    }

    _seguirMezcla() {
      const ahora = this.ctx.currentTime, dt = Math.max(0, Math.min(1, ahora - (this._ultimoSeguir || ahora)));
      this._ultimoSeguir = ahora;
      this.intensidad *= Math.exp(-dt * Math.LN2 / 60);
      const meta = 1 - Math.exp(-(this.intensidad + (this.amontonadas || 0)));
      const tau = meta > this.mezcla ? 6 : 25;          // sube en segundos, baja despacio
      this.mezcla += (meta - this.mezcla) * (1 - Math.exp(-dt / tau));
    }

    // En qué parte de la negra va la música (0 = el golpe), para que el pulso del panel lata justo
    // con lo que suena. null si no está sonando.
    fase() {
      if (!this.activo || !this._negra) return null;
      const f = (this.ctx.currentTime - this._negraEn) / this._negra;
      return ((f % 1) + 1) % 1;
    }

    _impulso(seg) {
      const ctx = this.ctx, n = Math.floor(seg * ctx.sampleRate), b = ctx.createBuffer(2, n, ctx.sampleRate);
      for (let c = 0; c < 2; c++) {
        const d = b.getChannelData(c);
        for (let i = 0; i < n; i++) d[i] = (Math.random() * 2 - 1) * Math.pow(1 - i / n, 3);
      }
      return b;
    }

    alternarSilencio() {
      this.silencio = !this.silencio;
      if (this.ctx) this.maestro.gain.setTargetAtTime(this.silencio ? 0 : 0.85, this.ctx.currentTime, 0.3);
      return this.silencio;
    }

    // El zumbido de fondo (el colchón de acordes) ya no suena siempre: sube y baja con algo que
    // pasa en cada ecosistema, así en unos suena mucho y en otros casi nada.
    // - cianobacterias: la fotosíntesis de la floración (casi siempre);
    // - hidra verde: la luz que les llega a sus algas internas (de día sí, de noche no);
    // - pulgas de agua: cuántas están amontonadas (solo cuando la colonia crece y se juntan);
    // - Microcystis: la microcistina del agua (con el agua limpia casi no suena).
    _nivelZumbido(est) {
      const media = (l) => (l && l.length ? l.reduce((a, b) => a + b, 0) / l.length : 0);
      const vivas = est.vivas ? est.vivas.filter((v) => v).length / Math.max(1, est.vivas.length) : 1;
      return Math.max(this.perfil.zumbidoMinimo || 0, this._zumbidoDelEvento(est, media, vivas));
    }

    _zumbidoDelEvento(est, media, vivas) {
      switch (this.especie) {
        case "cianobacterias": return Math.max(0.75, Math.min(1, media(est.foto) / 1.2));   // su base: siempre
        case "fijo": return Math.min(1, (est.luz || 0) * vivas);
        case "microcystis": return Math.min(1, est.tox ? (est.tox[1] || 0) / 24 : 0);
        default: return Math.min(1, this.amontonadas * 2);
      }
    }

    // Llamar unas veces por segundo con el estado actual.
    actualizar(est) {
      if (!this.activo || !est) return;
      const r = SCV.ritmo(est), t = this.ctx.currentTime;
      const noche = (est.luz !== undefined ? est.luz : 1) < 0.5;
      if (Math.abs(r.tn - this.r.tn) > 0.01 || r.zona !== this.r.zona || noche !== this.noche) {
        const brillo = noche ? 700 : 1500 - 500 * r.tn;
        this.filtroPad.frequency.setTargetAtTime(brillo, t, 3);
        this.envioRev.gain.setTargetAtTime(noche ? 0.75 : 0.55, t, 4);
        for (const v of this._voces) for (const o of v.osc) o.detune.setTargetAtTime(o._lado * r.cents, t, 3);
      }
      this.r = r; this.noche = noche;
      if (est.foto && est.foto.length) this.burbujas = est.foto.reduce((a, b) => a + b, 0) / est.foto.length;
      if (est.tox) this.toxina = Math.min(1, (est.tox[1] || est.tox[0] || 0) / 50);   // el sector peor, µg/L
      this.zumbido = this._nivelZumbido(est);
      this._anotarQuimica(est.ind);
    }

    // ---------------------------------------------------------------- piezas
    _nota(t, frec, o) {
      // Una nota con dos osciladores: o = {tipo, vol, ataque, caida, destino, armonico}.
      const ctx = this.ctx, gn = ctx.createGain();
      gn.gain.setValueAtTime(0, t);
      gn.gain.linearRampToValueAtTime(o.vol, t + (o.ataque || 0.005));
      gn.gain.exponentialRampToValueAtTime(0.0001, t + (o.ataque || 0.005) + o.caida);
      const a = ctx.createOscillator(); a.type = o.tipo || "sine"; a.frequency.value = frec;
      a.connect(gn);
      let b = null;
      if (o.armonico) {
        b = ctx.createOscillator(); b.type = "sine"; b.frequency.value = frec * o.armonico;
        const gb = ctx.createGain(); gb.gain.value = 0.25; b.connect(gb).connect(gn);
      }
      for (const dest of o.destino || [this.maestro]) gn.connect(dest);
      const fin = t + (o.ataque || 0.005) + o.caida + 0.1;
      a.start(t); a.stop(fin);
      if (b) { b.start(t); b.stop(fin); }
    }

    _ruido(t, dur, filtro, frec, q, vol, ataque, destino) {
      const ctx = this.ctx, s = ctx.createBufferSource(); s.buffer = this.ruido;
      const f = ctx.createBiquadFilter(); f.type = filtro; f.frequency.value = frec; f.Q.value = q;
      const gn = ctx.createGain();
      gn.gain.setValueAtTime(0, t); gn.gain.linearRampToValueAtTime(vol, t + (ataque || 0.002));
      gn.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      s.connect(f).connect(gn).connect(destino || this.maestro);
      s.start(t, Math.random() * 0.5); s.stop(t + dur + 0.05);
    }

    _bombo(t, vol) {   // blando: un seno que cae de 120 a 50 Hz, con un armónico para los parlantes chicos
      const ctx = this.ctx, o = ctx.createOscillator(), gn = ctx.createGain();
      o.frequency.setValueAtTime(120, t); o.frequency.exponentialRampToValueAtTime(50, t + 0.18);
      gn.gain.setValueAtTime(0, t); gn.gain.linearRampToValueAtTime(vol, t + 0.006);
      gn.gain.exponentialRampToValueAtTime(0.0001, t + 0.45);
      o.connect(gn).connect(this.maestro); o.start(t); o.stop(t + 0.5);
      this._nota(t, 220, { tipo: "sine", vol: vol * 0.25, caida: 0.12 });
    }

    // Un acorde nuevo: las voces viejas se apagan despacio mientras entran las nuevas.
    _cambiarAcorde(t) {
      const ctx = this.ctx;
      const P = this.perfil, progs = P.progresiones;
      const prog = this.noche ? progs.noche : progs[this.r.zona] || progs.s;
      const nombre = prog[this._prog % prog.length];
      // Lo que pasó en el último compás decide cuánto avanza la progresión: nunca da la misma vuelta.
      const hubo = this._enCompas || 0;
      this._prog += 1 + (prog.length > 2 ? hubo % (prog.length - 1) : 0);
      this._rotacion = hubo % 16; this._enCompas = 0;
      this._acorde = nombre; this._acordes = P.acordes;
      const notas = P.acordes[nombre].map((r) => RAIZ * r * (this.noche ? 0.5 : 1));
      const subida = 2.5, bajada = 5;
      for (const v of this._voces) {
        if (v.gn.gain.cancelAndHoldAtTime) v.gn.gain.cancelAndHoldAtTime(t);
        else { v.gn.gain.cancelScheduledValues(t); v.gn.gain.setValueAtTime(v.gn.gain.value, t); }
        v.gn.gain.linearRampToValueAtTime(0.0001, t + bajada);
        for (const o of v.osc) o.stop(t + bajada + 0.1);
      }
      this._voces = notas.map((f, i) => {
        const gn = ctx.createGain();
        gn.gain.setValueAtTime(0.0001, t);
        gn.gain.linearRampToValueAtTime(i === 0 ? 0.9 : 0.6 / Math.sqrt(i), t + subida);
        gn.connect(this.busPad);
        // Dos osciladores apenas desafinados entre sí: el coro suave de un pad.
        const osc = [["triangle", -1], ["sawtooth", 1]].map(([tipo, lado]) => {
          const o = ctx.createOscillator(); o.type = tipo; o.frequency.value = f;
          o._lado = lado; o.detune.value = lado * this.r.cents;
          const gv = ctx.createGain(); gv.gain.value = tipo === "sawtooth" ? 0.22 : 0.5;
          o.connect(gv).connect(gn); o.start(t);
          return o;
        });
        return { gn, osc };
      });
      // El bajo: la nota más grave del acorde, una octava abajo, que entra con el acorde.
      if (!this.noche && !P.reese && this.zumbido > 0.05)
        this._nota(t, notas[0] / 2, { tipo: "sine", vol: 0.12 * this.zumbido, ataque: 0.4, caida: 6, armonico: 2 });
    }

    // Una nota del arpegio: paseo por la pentatónica, con pasos chicos casi siempre.
    _arpegio(t, vol) {
      const P = this.perfil, escala = [];
      for (const oct of [2, 4, 8]) for (const r of P.escala) escala.push(r * oct);
      const pasos = [-2, -1, -1, 1, 1, 2, 3, -3];
      let k = this._motivo.length
        ? this._motivo[this._iMotivo++ % this._motivo.length] + (Math.random() < 0.15 ? (Math.random() < 0.5 ? -1 : 1) : 0)
        : this._grado + pasos[Math.floor(Math.random() * pasos.length)];
      if (k < 0) k = 1;
      if (k >= escala.length) k = escala.length - 2;
      this._grado = k;
      const f = RAIZ * escala[k] * (this.noche ? 0.5 : 1);
      this._nota(t, f, { tipo: P.arpeTipo || "triangle", vol, caida: P.arpeCaida || 0.9, armonico: P.arpeArmonico || 2,
        destino: [this.maestro, this.envioEco, this.envioRev] });
    }

    // La raíz del acorde que suena ahora.
    _raiz() { const a = (this._acordes || ACORDES)[this._acorde] || [1]; return RAIZ * a[0]; }

    _caja(t, vol) {   // caja: ruido con cuerpo, más un tono corto
      this._ruido(t, 0.16, "bandpass", 1800, 0.9, vol, 0.002, this.maestro);
      this._ruido(t, 0.3, "bandpass", 1800, 0.9, vol * 0.4, 0.002, this.envioRev);
      this._nota(t, 190, { tipo: "sine", vol: vol * 0.6, caida: 0.08 });
    }

    _palmas(t, vol) {   // palmas: tres ruidos muy juntos
      for (let i = 0; i < 3; i++) this._ruido(t + i * 0.011, 0.09, "bandpass", 1300, 1.2, vol, 0.002, i === 2 ? this.envioRev : this.maestro);
    }

    _rim(t, vol) {   // aro: un golpe de madera corto y agudo
      this._ruido(t, 0.03, "bandpass", 2600, 9, vol, 0.001, this.maestro);
      this._nota(t, this._raiz() * 8, { tipo: "sine", vol: vol * 0.3, caida: 0.04 });
    }

    _stab(t) {   // dub: el acorde cortito, filtrado, que sigue sonando en el eco largo
      const a = (this._acordes || ACORDES)[this._acorde] || [1, 3 / 2];
      for (const r of a.slice(1, 4))
        this._nota(t, RAIZ * r * 2, { tipo: "sawtooth", vol: 0.018, ataque: 0.004, caida: 0.22, destino: [this.envioEco, this.envioRev, this.filtroPad] });
    }

    _reese(t, frec, dur) {   // dos sierras desafinadas por un filtro que se abre con la microcistina
      const ctx = this.ctx, f = ctx.createBiquadFilter(), gn = ctx.createGain();
      f.type = "lowpass"; f.Q.value = 4 + 6 * this.toxina;
      f.frequency.setValueAtTime(180 + 900 * this.toxina + 500 * this.r.tn, t);
      f.frequency.exponentialRampToValueAtTime(140 + 300 * this.toxina, t + dur);
      gn.gain.setValueAtTime(0, t); gn.gain.linearRampToValueAtTime(0.09, t + 0.03);
      gn.gain.exponentialRampToValueAtTime(0.0001, t + dur);
      f.connect(gn).connect(this.maestro);
      for (const lado of [-1, 1]) {
        const o = ctx.createOscillator(); o.type = "sawtooth"; o.frequency.value = frec; o.detune.value = lado * (9 + 14 * this.toxina);
        o.connect(f); o.start(t); o.stop(t + dur + 0.05);
      }
    }

    _salto(t) {   // pulgas: un blip que sube, como el salto de una Daphnia
      const ctx = this.ctx, o = ctx.createOscillator(), gn = ctx.createGain(), f = this._raiz() * 4;
      o.type = "square"; o.frequency.setValueAtTime(f, t); o.frequency.exponentialRampToValueAtTime(f * 2, t + 0.07);
      gn.gain.setValueAtTime(0, t); gn.gain.linearRampToValueAtTime(0.022, t + 0.004);
      gn.gain.exponentialRampToValueAtTime(0.0001, t + 0.12);
      o.connect(gn); gn.connect(this.maestro); gn.connect(this.envioEco);
      o.start(t); o.stop(t + 0.15);
    }

    _picadura(t) {   // hidra: el chasquido de un nematocisto, agudo y seco
      this._ruido(t, 0.018, "highpass", 7500, 0.8, 0.05, 0.0005, this.maestro);
      this._nota(t, this._raiz() * 16, { tipo: "sine", vol: 0.012, caida: 0.05, destino: [this.envioEco] });
    }

    _campana(t, frec, vol, caida) {
      this._nota(t, frec, { tipo: "sine", vol, caida: caida || 2.5, armonico: 2.76, destino: [this.maestro, this.envioRev, this.envioEco] });
    }

    // Programa los pasos (semicorcheas) un poco por adelantado con el reloj del audio.
    _programar() {
      if (!this.activo) return;
      this._seguirMezcla();
      const ctx = this.ctx, hasta = ctx.currentTime + (this._adelanto || 0.25), r = this.r, noche = this.noche, P = this.perfil;
      const bpm = tempoMusica(r, this.especie) * (noche ? 0.85 : 1) * (1 + 0.06 * this.mezclaDe(this.especie));
      const semi = 60 / bpm / 4;
      this.eco.delayTime.setTargetAtTime(semi * (P.ecoPasos || 3), ctx.currentTime, 0.5);
      this.ecoVuelta.gain.setTargetAtTime(P.ecoVuelta || 0.38, ctx.currentTime, 1);
      this.busPad.gain.setTargetAtTime((P.pad || 0.14) * (0.04 + 0.96 * this.zumbido), ctx.currentTime, 3);
      const rev = P.reverb || 0.55;
      this.envioRev.gain.setTargetAtTime(noche ? Math.max(0.75, rev) : rev, ctx.currentTime, 3);
      const arpe = P.arpe(noche ? 0 : r.tn), bt = P.bateria || 1;
      while (this._proximoPaso < hasta) {
        const t0 = this._proximoPaso, paso = this._paso++, p = paso % 32, s = p % 16;
        const t = t0 + (s % 2 ? (P.swing || 0) * semi : 0);       // el swing atrasa las semicorcheas impares
        if (p === 0 && this._paso > 1) this._cambiarAcorde(t);
        if (s % 4 === 0) { this._negraEn = t0; this._negra = semi * 4; }   // para que el pulso del panel lata con la música
        // El agente se despierta: un redoble de caja que entra en el próximo tiempo fuerte.
        if (this._redobleEn && s % 4 === 0) {
          this._redobleEn = false;
          for (let i = 0; i < 4; i++) this._caja(t + i * semi / 2, (0.05 + 0.03 * i) * (noche ? 0.6 : 1));
        }
        if (!noche) {
          if (P.bombo[s] && (s === 0 || r.tn > 0.05 || s === 8 || !P.bombo[4])) this._bombo(t, (s === 0 ? 0.42 : 0.32) * bt);
          if (P.caja && P.caja[s]) this._caja(t, (0.16 + 0.06 * r.tn) * bt);
          if (P.fantasma && P.fantasma[s] && Math.random() < 0.35 + 0.4 * r.tn) this._caja(t, 0.05 * bt);
          if (P.palmas && P.palmas[s]) this._palmas(t, 0.07 * bt);
          if (P.rim && P.rim[s]) this._rim(t, 0.08 * bt);
          if (P.hat[s] || Math.random() < P.hatExtra * (0.2 + r.tn) * 0.5)
            this._ruido(t, P.hat[s] ? 0.07 : 0.03, "highpass", 7000, 0.7, ((P.hat[s] ? 0.05 : 0.025) + 0.03 * r.tn) * bt, 0.003);
          if (P.stab && P.stab[s]) this._stab(t);
          if (P.bajo && P.bajo[s])
            this._nota(t, this._raiz() * P.bajoOct, { tipo: P.bajoTipo, vol: P.bajoTipo === "square" ? 0.05 : 0.14, caida: P.bajoCaida, armonico: 2 });
          if (P.bajoCiclo && P.bajoCiclo.includes(paso % 12))       // 12 pasos contra 16: polirritmia
            this._nota(t, this._raiz() * P.bajoOct * (paso % 24 < 12 ? 1 : 3 / 2), { tipo: P.bajoTipo, vol: 0.12, caida: P.bajoCaida, armonico: 2 });
          if (P.reese && (s === 0 || s === 8 || (s === 14 && r.tn > 0.3)))
            this._reese(t, this._raiz() / 2 * (s === 14 ? 3 / 2 : 1), semi * (s === 14 ? 2 : 7.5));
          if (this.especie === "pulgas" && Math.random() < 0.025 + 0.08 * r.tn) this._salto(t);
          if (this.especie === "fijo" && Math.random() < 0.03 + 0.06 * r.tn) this._picadura(t);
        }
        if (arpe[(s + (this._rotacion || 0)) % 16] && Math.random() < (noche ? 0.5 : 0.85)) this._arpegio(t, (s % 4 === 0 ? 1.4 : 1) * P.arpeVol * (noche ? 0.7 : 1));
        // Un respiro de aire cada compás, que se abre con la tensión.
        if (s === 12 && !noche) this._ruido(t, 1.6, "bandpass", 900 + 1500 * r.tn, 0.8, 0.02, 0.6, this.envioRev);
        if (this.especie === "cianobacterias" || this.especie === "microcystis") this._ciano(t, this._paso, noche);
        this._base(t, s, paso, noche);
        // Los eventos del mundo suenan en el compás: uno o dos por paso (uno de noche), para que
        // muchos juntos no se vuelvan ruido.
        for (let n = noche ? 1 : 2; n > 0 && this._cola.length; n--) this._tocarEvento(t, this._cola.shift(), semi);
        this._proximoPaso += semi;
      }
    }

    // La base de fondo de cada ecosistema: suena siempre, también de noche (más suave), como antes
    // el zumbido. En las cianobacterias la base es el zumbido mismo (el colchón de acordes, que ahí
    // queda siempre encendido); en los otros tres es un pulso rítmico propio.
    _base(t, s, paso, noche) {
      let k = noche ? 0.6 : 1;
      const raiz = this._raiz();
      const a = (this._acordes || ACORDES)[this._acorde] || ACORDES.I;
      switch (this.especie) {
        case "pulgas":   // el acorde en corcheas cortitas, como un pad que bombea
          if (s % 2 === 0)
            for (const r of a.slice(1, 3))
              this._nota(t, RAIZ * r * (noche ? 1 : 2), { tipo: "triangle", vol: 0.016 * k * (s % 4 === 0 ? 1 : 0.6), ataque: 0.01,
                caida: 0.16, destino: [this.filtroPad, this.envioEco] });
          break;
        case "fijo": {   // downtempo broken beat: bombo quebrado, caja atrasada, fantasmas y hats con swing
          const tn = this.r.tn, b = this.perfil.bateria || 1;
          k *= b;
          if (s === 0 || s === 7 || (s === 10 && paso % 32 >= 16)) this._bombo(t, (s === 0 ? 0.36 : 0.26) * k);
          if (s === 4 || s === 12) this._caja(t, 0.11 * k);
          if ((s === 14 || (s === 9 && paso % 32 < 16)) && Math.random() < 0.6 + 0.3 * tn) this._caja(t, 0.035 * k);
          if (s % 2 === 0 || Math.random() < 0.15 + 0.3 * tn)
            this._ruido(t, s % 4 === 2 ? 0.09 : 0.04, "highpass", 6800, 0.7, (s % 4 === 2 ? 0.04 : 0.02) * k, 0.003);
          if (s === 6 && paso % 64 >= 32) this._rim(t, 0.06 * k);
          break;
        }
        case "microcystis": {   // un ostinato grave en semicorcheas que no para
          const patron = [1, 1, 3 / 2, 1, 2, 1, 6 / 5, 1];
          this._nota(t, raiz / 2 * patron[paso % 8], { tipo: "sine", armonico: 2, vol: (s % 4 === 0 ? 0.05 : 0.032) * k, ataque: 0.004, caida: 0.11 });
          break;
        }
        default: break;   // cianobacterias: el zumbido (ver _nivelZumbido)
      }
    }

    // Cianobacterias: el acento del heterocisto cada 9 pasos, la espiral de quintas y las burbujas.
    _ciano(t, paso, noche) {
      if (paso % 9 === 0 && this.especie === "cianobacterias") {
        // Espiral de quintas: cada acento sube una quinta (3/2), plegada a una octava y media.
        let r = Math.pow(1.5, this._espiral++ % 5);
        while (r > 3) r /= 2;
        this._campana(t, RAIZ * 2 * r * (noche ? 0.5 : 1), 0.05, 2.2);
      }
      if (!noche && Math.random() < Math.min(0.5, 0.12 * this.burbujas)) {
        const f = RAIZ * PENTA[Math.floor(Math.random() * 5)] * 16;
        this._nota(t, f, { tipo: "sine", vol: 0.025, caida: 0.18, destino: [this.maestro, this.envioRev] });
      }
    }

    // ---------------------------------------------------------------- eventos del mundo
    // Todo lo que pasa suena con su tono, en la escala, el timbre (voz) y el compás de su
    // ecosistema. Cada criatura tiene su nota (un grado de la escala según su número), así que su
    // nacimiento, sus cambios de conducta, sus encuentros y su muerte suenan con la misma nota.
    // Los eventos esperan en una cola y se tocan en el próximo paso; si se juntan muchos, quedan
    // los últimos 10.
    evento(tipo, datos) {
      if (!this.activo) return;
      this._interaccion(tipo, datos);
      this._cola.push({ tipo, datos: datos || {} });
      if (this._cola.length > 10) this._cola.splice(0, this._cola.length - 10);
    }

    _escalaEv() {
      const P = this.perfil, e = [];
      for (const oct of [1, 2, 4, 8]) for (const r of P.escala) e.push(r * oct);
      return e;
    }
    _gradoDe(id) { const n = this.perfil.escala.length; return ((id || 0) * 3) % n + n; }   // segunda octava
    _tono(k) { const e = this._escalaEv(); return RAIZ * e[Math.max(0, Math.min(e.length - 1, k))] * (this.noche ? 0.5 : 1); }
    _voz(t, k, o) {
      const V = this.perfil.voz || { tipo: "triangle", armonico: 2, caida: 0.6, vol: 0.05 };
      o = o || {};
      this._nota(t, o.frec || this._tono(k), { tipo: o.tipo || V.tipo, armonico: o.armonico || V.armonico,
        caida: o.caida || V.caida, vol: (o.vol || 1) * V.vol, ataque: o.ataque,
        destino: [this.maestro, this.envioEco, this.envioRev] });
    }

    _tocarEvento(t, ev, semi) {
      const d = ev.datos, n = this.perfil.escala.length, mio = this._gradoDe(d.id);
      switch (ev.tipo) {
        case "accion": {
          const suave = String(d.origen || "").startsWith("regla") ? 0.6 : 1;
          switch (d.accion) {
            case "poner_comida": [0, 2, 4].forEach((i, j) => this._voz(t + j * semi / 2, n + i, { vol: 0.8 * suave })); break;
            case "ajustar_sal": this._voz(t, 3 * n + 1, { tipo: "sine", armonico: 3, caida: 1.2, vol: 0.7 * suave }); break;
            case "ajustar_temperatura": {
              const sube = (d.delta || 0) >= 0;
              this._voz(t, n + (sube ? 1 : 4), { vol: 0.8 * suave });
              this._voz(t + semi, n + (sube ? 4 : 1), { vol: 0.8 * suave });
              break;
            }
            case "luz": this._voz(t, 3 * n, { tipo: "sine", armonico: 2.76, caida: 2, vol: suave }); this._voz(t, 3 * n + 2, { tipo: "sine", caida: 2, vol: 0.6 * suave }); break;
            case "limpiar": this._ruido(t, 0.5, "bandpass", 700 + Math.random() * 2000, 2, 0.06 * suave, 0.05, this.envioEco); break;
            case "cambiar_agua": this._ruido(t, 1.4, "lowpass", 900, 0.7, 0.07 * suave, 0.3, this.envioRev); this._voz(t, n, { caida: 1.5, vol: 0.7 * suave }); break;
            case "aireador": for (let b = 0; b < 4; b++) this._voz(t + b * semi / 2, 3 * n + ((b * 2) % n), { tipo: "sine", caida: 0.15, vol: 0.5 }); break;
            case "tocar_suave": this._voz(t, d.criatura ? this._gradoDe(d.criatura) : n, { caida: 0.5, vol: 0.6 }); break;
            default: this._rim(t, 0.08 * suave);
          }
          break;
        }
        case "despertar": {   // el agente se despierta: el acorde subiendo
          const a = (this._acordes || ACORDES)[this._acorde] || ACORDES.I;
          a.slice(1).forEach((r, i) => this._campana(t + i * 0.14, RAIZ * r * 2, 0.06, 2.2));
          break;
        }
        case "pensando": this._voz(t, 2 * n + 4, { tipo: "sine", caida: 0.4, vol: 0.5 }); this._voz(t + semi * 2, 2 * n + 4, { tipo: "sine", caida: 0.4, vol: 0.35 }); break;
        case "medir":   // un cristal: la quinta y la octava juntas
          this._campana(t, RAIZ * 12, 0.09, 1.4); this._campana(t + 0.04, RAIZ * 8, 0.07, 1.8);
          this._ruido(t, 0.01, "highpass", 4000, 0.7, 0.12);
          break;
        case "leer":
          for (let i = 0; i < 3; i++) this._voz(t + i * semi, 3 * n + ((i * 2) % n), { tipo: "sine", caida: 0.8, vol: 0.5 });
          break;
        case "nacimiento": case "eclosion":
          this._voz(t, mio + n, { caida: 2.5, vol: 1.1 });
          if (ev.tipo === "eclosion" || d.sexual) this._voz(t + semi, mio + n + 2, { caida: 2.5, vol: 0.9 });
          break;
        case "efipio":
          this._nota(t, RAIZ, { tipo: "sine", vol: 0.08, ataque: 0.3, caida: 3.5, destino: [this.maestro, this.envioRev] });
          this._nota(t + 0.2, RAIZ * 3 / 2, { tipo: "sine", vol: 0.06, ataque: 0.3, caida: 3.5, destino: [this.maestro, this.envioRev] });
          break;
        case "muerte": this._voz(t, mio - n, { tipo: "triangle", ataque: 0.05, caida: 5, vol: 1.6 }); break;
        case "cambio_de_zona": {
          const mejora = /seguro\s*$/.test(String(d.detalle || ""));
          if (mejora) { this._voz(t, 2 * n, { vol: 0.8 }); this._voz(t + semi, 2 * n + 2, { vol: 0.8 }); }
          else { this._voz(t, 2 * n + 1, { vol: 0.8 }); this._voz(t + semi, 2 * n, { vol: 0.8, tipo: "sawtooth" }); }
          break;
        }
        case "perturbacion":
          this._ruido(t, 2.5, "lowpass", 220, 1, 0.12, 0.6, this.envioRev);
          this._nota(t, this._raiz() / 2, { tipo: "triangle", vol: 0.1, ataque: 0.5, caida: 4, destino: [this.maestro, this.envioRev] });
          break;
        case "efecto_listo": this._voz(t, 2 * n + 3, { tipo: "sine", caida: 0.12, vol: 0.4 }); break;
        case "reaparicion": this._voz(t, mio, { caida: 1.5 }); this._voz(t + semi * 2, mio + 4, { caida: 1.5 }); break;
        case "modo": {   // una criatura cambia de conducta: su nota, con el gesto de esa conducta
          const m = d.modo;
          if (m === "escapar") { this._voz(t, mio, { caida: 0.12, vol: 0.6 }); this._voz(t + semi / 2, mio + 2, { caida: 0.2, vol: 0.6 }); }
          else if (m === "dormir") this._voz(t, mio - n, { tipo: "sine", caida: 1.2, vol: 0.5, ataque: 0.15 });
          else if (m === "dormir_estres") this._voz(t, mio - n + 1, { tipo: "triangle", caida: 0.9, vol: 0.55 });
          else if (m === "girar") this._voz(t, mio + n, { tipo: "sine", caida: 0.06, vol: 0.35 });
          else this._voz(t, mio, { caida: 0.25, vol: 0.45 });
          break;
        }
        case "encuentro":   // dos criaturas se juntan: sus dos notas a la vez
          this._voz(t, this._gradoDe(d.a), { vol: 0.6 }); this._voz(t, this._gradoDe(d.b), { vol: 0.6 });
          break;
        case "reflexion": {   // el agente opina: el acorde entero, despacio
          const a = (this._acordes || ACORDES)[this._acorde] || ACORDES.I;
          a.forEach((r, i) => this._nota(t + i * 0.3, RAIZ * r * 2, { tipo: "sine", vol: 0.05, ataque: 1, caida: 6, destino: [this.maestro, this.envioRev] }));
          break;
        }
        default: break;
      }
    }

    // Los nombres de antes, para quien los llame: ahora van a la cola.
    medicion() { this.evento("medir"); }
    lecturaRuidosa() { this.evento("leer"); }
    despertar() { this.evento("despertar"); }
    regla() { this.evento("accion", { accion: "regla", origen: "regla" }); }
    nacimiento(sexual) { this.evento("nacimiento", { sexual }); }
    efipio() { this.evento("efipio"); }
    muerte() { this.evento("muerte"); }

    _tonoAcorde(oct) {
      const a = (this._acordes || ACORDES)[this._acorde] || ACORDES.I;
      return RAIZ * a[Math.floor(Math.random() * a.length)] * (oct || 1);
    }
  }

  SCV.Sonido = Sonido;
  SCV.ACORDES = ACORDES;
  SCV.euclides = euclides;
  SCV.PERFILES_MUSICA = PERFILES;
  SCV.ESTILOS_MUSICA = ESTILOS;
  SCV.tempoMusica = tempoMusica;
  if (typeof module !== "undefined") module.exports = SCV;
})(typeof globalThis !== "undefined" ? globalThis : this);
