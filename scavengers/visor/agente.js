// El cajón del agente (solo en la web): todos los despertares del mundo en pantalla, completos,
// con letra grande y desplazamiento. En el lienzo el panel del agente corta los textos para que
// entren; acá se leen enteros. Lee los datos que ya tiene el visor (SCV.estadoVisor).
(function () {
  "use strict";
  const cajon = document.getElementById("cajon");
  const lista = document.getElementById("cajon-lista");
  const boton = document.getElementById("boton-agente");
  if (!cajon || !lista || !boton) return;

  const NOMBRES = (window.SCV && SCV.NOMBRE_ACCION) || {};
  const num = (v, d) => Number(v).toLocaleString("es", { minimumFractionDigits: d, maximumFractionDigits: d });
  function accionTexto(a) {
    if (a.accion === "poner_comida") return `puso comida en (${a.x}, ${a.y})`;
    if (a.accion === "ajustar_temperatura") return `temperatura ${a.delta > 0 ? "+" : ""}${num(a.delta || 0, 1)} °C`;
    if (a.accion === "ajustar_sal") return `sal ${a.delta > 0 ? "+" : ""}${num(a.delta || 0, 1)} g/kg en el sector (${a.sector})`;
    if (a.accion === "cambiar_agua") return `cambió el ${Math.round((a.fraccion || 0) * 100)} % del agua`;
    if (a.accion === "aireador") return `aireador ${a.encendido ? "encendido" : "apagado"}`;
    if (a.accion === "limpiar") return `limpió el sector (${a.sector})`;
    if (a.accion === "luz") return `luz: ${a.modo}`;
    if (a.accion === "tocar_suave") return `tocó una criatura: ${a.respuesta || ""}`;
    return NOMBRES[a.accion] || a.accion;
  }
  function nodo(tag, clase, txt) {
    const n = document.createElement(tag);
    if (clase) n.className = clase;
    if (txt !== undefined) n.textContent = txt;
    return n;
  }

  let firma = "";
  function pintar() {
    const est = window.SCV && SCV.estadoVisor && SCV.estadoVisor();
    const p = est && est.partida;
    if (!p || !p.inicio) { lista.replaceChildren(nodo("p", "vacio", "Cargando el mundo…")); firma = ""; return; }
    const tpd = p.ticksPorDia;
    const visibles = p.despertares.filter((d) => d.tick <= est.tick);
    const nueva = `${p.inicio.mundo}|${visibles.length}|${visibles.length ? visibles[visibles.length - 1].n : 0}`;
    if (nueva === firma) return;          // nada nuevo: no tocar el scroll de quien lee
    firma = nueva;
    const sel = document.getElementById("mundo");
    document.getElementById("cajon-mundo").textContent = (sel && sel.selectedOptions[0] && sel.selectedOptions[0].text) || p.inicio.mundo || "";
    if (!visibles.length) { lista.replaceChildren(nodo("p", "vacio", "El agente todavía no se despertó en este mundo.")); return; }
    const frag = document.createDocumentFragment();
    for (const d of visibles.slice().reverse()) {
      const art = nodo("article", "despertar");
      const cab = nodo("div", "cuando");
      cab.append(nodo("strong", "", `Despertar ${d.n}`), ` · ${SCV.hora(d.tick, tpd).texto}`);
      art.append(cab);
      if (d.motivos && d.motivos.length) art.append(nodo("p", "motivo", "Motivo: " + d.motivos.join(" · ")));
      const acc = d.acciones || [];
      const ul = nodo("ul", "acciones");
      if (!acc.length) ul.append(nodo("li", "espera", "Esperó, sin tocar nada."));
      for (const a of acc) ul.append(nodo("li", "", accionTexto(a)));
      art.append(ul);
      if (d.frase) art.append(nodo("p", "frase", `«${d.frase}»`));
      if (d.nota) art.append(nodo("p", "nota", d.nota));
      if (d.quedan_hoy !== undefined) art.append(nodo("p", "cupo", `Despertares que le quedaban ese día: ${d.quedan_hoy}`));
      frag.append(art);
    }
    lista.replaceChildren(frag);
  }

  let reloj = null;
  function abrir(si) {
    cajon.hidden = !si;
    boton.setAttribute("aria-expanded", String(si));
    if (si) { firma = ""; pintar(); reloj = setInterval(pintar, 4000); }
    else { clearInterval(reloj); reloj = null; }
  }
  boton.addEventListener("click", () => abrir(cajon.hidden));
  document.getElementById("cajon-cerrar").addEventListener("click", () => abrir(false));
  // Que los clics, la rueda y las teclas dentro del cajón no muevan la cámara ni la lupa.
  for (const t of ["pointerdown", "pointerup", "pointermove", "wheel", "click", "touchstart", "touchmove", "keydown"])
    cajon.addEventListener(t, (e) => { e.stopPropagation(); if (t === "keydown" && e.key === "Escape") abrir(false); }, { passive: true });
  if (new URLSearchParams(location.search).has("agente")) abrir(true);
})();
