"use strict";

const $ = (s) => document.querySelector(s);
const esc = (t) => String(t ?? "").replace(/[&<>"']/g, (c) => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"}[c]));
const mb = (x) => (x == null ? "" : `${x.toLocaleString("es-CL", {maximumFractionDigits: 1})} MB`);

let api = null;
let vista = "mis";
let seleccion = null;
let espera = null;
let teclado = {estado: "sin_teclado", texto: ""};

function estado(texto) { $("#estado").textContent = texto; }

function preguntar(texto) {
  return new Promise((resolver) => {
    $("#dialogo-texto").textContent = texto;
    $("#dialogo").classList.remove("oculto");
    const cerrar = (r) => { $("#dialogo").classList.add("oculto"); resolver(r); };
    $("#dialogo-si").onclick = () => cerrar(true);
    $("#dialogo-no").onclick = () => cerrar(false);
  });
}

async function llamar(metodo, ...args) {
  const r = await api[metodo](...args);
  if (r && r.error) { estado(`Error: ${r.error}`); throw new Error(r.error); }
  return r;
}

function filaSonido(s, meta) {
  const aviso = s.incompleto ? ' <span class="aviso" title="Le faltan waveforms">⚠</span>' : "";
  const mas = s.incluible === false
    ? `<button class="mas" disabled title="${esc(s.motivo)}">+</button>`
    : `<button class="mas" data-agregar="${s.id}" title="Agregar a Mi librería">+</button>`;
  return `<div class="fila${seleccion === s.id ? " sel" : ""}" data-id="${s.id}">
    <span class="nombre" title="Doble clic para cambiar el nombre">${textoNombre(s)}${aviso}</span>
    <span class="meta">${meta}</span>${mas}</div>`;
}

function textoNombre(s) {
  const marca = s.original ? ` <span class="renombrado" title="Nombre original: ${esc(s.original)}">✎</span>` : "";
  return `<span class="texto-nombre" data-valor="${esc(s.nombre)}">${esc(s.nombre)}</span>${marca}`;
}

function editarEnLista(fila) {
  const texto = fila.querySelector(".texto-nombre");
  if (!texto) return;
  const id = Number(fila.dataset.id);
  const campo = document.createElement("input");
  campo.type = "text";
  campo.maxLength = 20;                // el MONTAGE admite hasta 20 caracteres
  campo.className = "nombre-sonido";
  campo.value = texto.dataset.valor;
  const marca = fila.querySelector(".renombrado");
  if (marca) marca.remove();
  texto.replaceWith(campo);
  campo.focus();
  campo.select();
  let listo = false;
  const terminar = async (guardar) => {
    if (listo) return;
    listo = true;
    let s = null;
    if (guardar && campo.value.trim() !== texto.dataset.valor) {
      try {
        s = await llamar("renombrar", id, campo.value);
        estado(s.original ? `«${s.original}» se llamará «${s.nombre}» en tus librerías (el original no cambia).`
                          : `«${s.nombre}» vuelve a su nombre original.`);
        refrescarMia();
        const mensaje = $("#estado").textContent;
        await refrescar();                 // la lista se reordena y busca por el nombre nuevo
        estado(mensaje);
        return;
      } catch (e) { /* el motivo ya está en la barra de estado */ }
    }
    const tmp = document.createElement("span");
    tmp.innerHTML = s ? textoNombre(s) : texto.outerHTML + (marca ? marca.outerHTML : "");
    campo.replaceWith(...tmp.childNodes);
  };
  campo.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") terminar(true);
    else if (ev.key === "Escape") terminar(false);
  });
  campo.addEventListener("blur", () => terminar(true));
  campo.addEventListener("click", (ev) => ev.stopPropagation());   // escribir no abre el detalle
}

// --- Mi librería -------------------------------------------------------------------------
function pintarMia(b) {
  const nombre = $("#mia-nombre");
  if (document.activeElement !== nombre) nombre.value = b.nombre;
  const n = b.sonidos.length;
  $("#mia-resumen").textContent =
    `${n} ${n === 1 ? "sonido" : "sonidos"} · ${b.n_waveforms} waveforms · ${mb(b.mb)}`;
  const pct = Math.min(100, (100 * b.mb) / b.capacidad_mb);
  $("#mia-barra").style.width = `${pct}%`;
  $("#mia-barra").classList.toggle("excede", b.libre_hoy_mb != null && b.mb > b.libre_hoy_mb);
  $("#mia-libre").textContent = b.libre_hoy_mb == null
    ? `Capacidad de librerías: ${mb(b.capacidad_mb)}`
    : `Libre hoy según tu respaldo: ${mb(b.libre_hoy_mb)} de ${mb(b.capacidad_mb)}`;
  $("#mia-sonidos").innerHTML = n ? b.sonidos.map((s) => `<li class="${s.existe ? "" : "perdido"}">
      <span class="nombre"><span class="editable" data-renombrar="${s.posicion}" data-valor="${esc(s.nombre)}"
        title="Clic para cambiar el nombre en esta librería">${esc(s.nombre)}</span>
        <span class="meta">${esc(s.archivo)}${s.original ? ` · antes: ${esc(s.original)}` : ""}</span></span>
      <button class="quitar" data-quitar="${s.posicion}" title="Quitar de la librería">✕</button></li>`).join("")
    : '<li class="vacio-mia">Agrega sonidos con el botón + de cada fila.</li>';
  $("#mia-motivos").innerHTML = b.motivos.map((m) => `<p class="aviso-mia">${esc(m)}</p>`).join("");
  $("#generar").disabled = !b.puede_generar;
}

function editarNombre(span) {
  const pos = Number(span.dataset.renombrar);
  const campo = document.createElement("input");
  campo.type = "text";
  campo.maxLength = 20;                // el MONTAGE admite hasta 20 caracteres
  campo.className = "nombre-sonido";
  campo.value = span.dataset.valor;
  span.replaceWith(campo);
  campo.focus();
  campo.select();
  let listo = false;
  const terminar = async (guardar) => {
    if (listo) return;
    listo = true;
    if (guardar && campo.value.trim() !== span.dataset.valor) {
      try {
        pintarMia(await llamar("renombrar_sonido", pos, campo.value));
        estado("Nombre cambiado: se aplicará al generar la librería.");
        return;
      } catch (e) { /* el motivo ya está en la barra de estado */ }
    }
    await refrescarMia();
  };
  campo.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter") terminar(true);
    else if (ev.key === "Escape") terminar(false);
  });
  campo.addEventListener("blur", () => terminar(true));
}

async function refrescarMia() {
  try { pintarMia(await llamar("borrador")); } catch (e) { /* ya se mostró */ }
}

async function agregar(id) {
  estado("Revisando el sonido…");
  const b = await llamar("agregar_al_borrador", id);
  pintarMia(b);
  estado(`Agregado. Mi librería: ${b.sonidos.length} sonidos.`);
}

async function generar() {
  const boton = $("#generar");
  if (boton.disabled) return;
  boton.disabled = true;
  try {
    estado("Generando la librería… (copia las waveforms; puede tardar)");
    let r = await llamar("generar_borrador", false);
    if (r.existe) {
      const ok = await preguntar(`Ya existe ${r.ruta}. ¿Reemplazarlo?`);
      if (!ok) { estado("No se generó: el archivo existente quedó igual."); return; }
      r = await llamar("generar_borrador", true);
    }
    const inf = r.informe;
    $("#detalle").innerHTML = `
      <h2>Librería generada</h2>
      <div class="origen">${esc(r.ruta)}</div>
      <p>${inf.performances.length} sonidos · ${inf.waveforms.length} waveforms · ${mb(inf.mb)} de muestras.</p>
      ${inf.avisos.map((a) => `<p class="nota-chica">${esc(a)}</p>`).join("")}
      <h3 style="margin-left:0">Sonidos</h3>
      <ol>${inf.performances.map((p) => `<li>${esc(p)}</li>`).join("")}</ol>`;
    estado(`Librería generada: ${r.ruta}`);
  } finally {
    await refrescarMia();
  }
}

async function verMis() {
  const r = await llamar("mis_sonidos", $("#busqueda").value);
  const abiertos = $("#busqueda").value.trim() !== "";
  const html = r.temas.map((t) => {
    // un tema con una sola versión no necesita grupo: se muestra como fila directa
    if (t.sonidos.length === 1) return `<div class="suelto">${filaSonido(t.sonidos[0], esc(t.sonidos[0].archivo))}</div>`;
    const incompletos = t.sonidos.some((s) => s.incompleto) ? ' <span class="aviso">⚠</span>' : "";
    return `<details class="grupo"${abiertos ? " open" : ""}><summary>${esc(t.tema)}${incompletos}
      <span class="cuenta">${t.sonidos.length}</span></summary>
      ${t.sonidos.map((s) => filaSonido(s, esc(s.archivo))).join("")}</details>`;
  }).join("");
  const n = r.temas.reduce((a, t) => a + t.sonidos.length, 0);
  $("#lista").innerHTML = (html || '<p class="nota">No hay sonidos con tu prefijo.</p>') +
    `<p class="nota">Otros sonidos en User (sin tu prefijo): ${r.otros_user}</p>`;
  estado(`${n} sonidos propios en ${r.temas.length} temas`);
}

let librerias = [];

function filasDeLibreria(g) {
  return g.sonidos.map((s) => filaSonido(s,
    s.n_waveforms ? `${s.n_waveforms} wf · ${mb(s.mb)}` : "fábrica")).join("");
}

async function verCatalogo() {
  const busq = $("#busqueda").value;
  const r = await llamar("catalogo_por_libreria", busq);
  librerias = r.librerias;
  const abiertos = busq.trim() !== "";
  // las filas de un grupo se arman al abrirlo: así la lista completa (miles de sonidos) no se pone lenta
  const html = librerias.map((g, i) => {
    const incompletos = g.sonidos.some((s) => s.incompleto) ? ' <span class="aviso">⚠</span>' : "";
    return `<details class="grupo" data-libreria="${i}"${abiertos ? " open" : ""}><summary>${esc(g.nombre)}${incompletos}
      <span class="cuenta">${g.sonidos.length}</span></summary>${abiertos ? filasDeLibreria(g) : ""}</details>`;
  }).join("");
  $("#lista").innerHTML = html || '<p class="nota">Sin resultados.</p>';
  estado(`${r.total.toLocaleString("es-CL")} sonidos en ${librerias.length} grupos`);
}

function abrirLibreria(det) {
  if (!det.open || det.dataset.cargado) return;
  const g = librerias[Number(det.dataset.libreria)];
  if (!g || det.querySelector(".fila")) return;
  det.insertAdjacentHTML("beforeend", filasDeLibreria(g));
  det.dataset.cargado = "1";
}

async function verArchivos() {
  const r = await llamar("archivos");
  const busq = $("#busqueda").value.trim().toLowerCase();
  const filas = r.archivos.filter((a) => !busq || a.nombre.toLowerCase().includes(busq)).map((a) => `<tr>
      <td>${esc(a.nombre)}${a.error ? `<div class="aviso">${esc(a.error)}</div>` : ""}</td>
      <td>${esc(a.tipo || "—")}</td><td>${esc(a.version || "")}</td>
      <td class="num">${mb(a.mb)}</td><td class="num">${a.n_sonidos}</td><td class="num">${a.n_waveforms}</td></tr>`).join("");
  const ranuras = r.ranuras.map((x) => `<tr><td class="num">${x.numero_ranura}</td>
      <td>${x.nombre_archivo ? esc(x.nombre_archivo) : '<span class="aviso">No identificada: no hay copia en tus carpetas</span>'}</td>
      <td class="num">${x.n_waveforms}</td><td class="num">${mb(x.mb)}</td></tr>`).join("");
  const dup = r.duplicados.map((g) => `<li>${g.map(esc).join(" = ")}</li>`).join("");
  $("#lista").innerHTML = `
    <h3>Ranuras de librería en el respaldo más reciente</h3>
    ${ranuras ? `<table><tr><th class="num">Ranura</th><th>Librería</th><th class="num">Waveforms</th><th class="num">Tamaño</th></tr>${ranuras}</table>`
              : '<p class="nota">No hay un respaldo .X7A indexado.</p>'}
    <h3>Archivos con el mismo contenido</h3>
    ${dup ? `<ul>${dup}</ul>` : '<p class="nota">Ninguno.</p>'}
    <h3>Archivos</h3>
    <table><tr><th>Archivo</th><th>Tipo</th><th>Versión</th><th class="num">Tamaño</th><th class="num">Sonidos</th><th class="num">Waveforms</th></tr>${filas}</table>`;
  estado(`${r.archivos.length} archivos`);
}

async function verDetalle(id) {
  seleccion = id;
  document.querySelectorAll(".fila").forEach((f) => f.classList.toggle("sel", Number(f.dataset.id) === id));
  const d = await llamar("detalle", id);
  const wfs = d.waveforms.map((w) => {
    if (w.estado === "falta") {
      const donde = w.ranura ? `Ranura ${w.ranura} · nº ${w.numero}` : `Banco ${w.banco} · nº ${w.numero}`;
      const cand = w.candidatos.length
        ? `Puede estar en: ${w.candidatos.map(esc).join(", ")}`
        : "Ninguna librería de tus carpetas la tiene.";
      return `<div class="wf falta"><div class="titulo">✖ ${donde} — falta</div><div class="sub">${cand}</div></div>`;
    }
    const donde = w.ranura ? `Ranura ${w.ranura}` : "Propia del archivo";
    return `<div class="wf"><div class="titulo"><span class="ok">✔</span> ${esc(w.nombre)}</div>
      <div class="sub">${donde} · nº ${w.numero} · ${mb(w.mb)}</div></div>`;
  }).join("");
  $("#detalle").innerHTML = `
    <h2>${esc(d.nombre)}${d.incompleto ? '<span class="etiqueta-aviso">⚠ incompleto</span>' : ""}</h2>
    <div class="origen">${esc(d.archivo)} · ${esc(d.origen)}</div>
    <div class="acciones"><button id="escuchar" data-id="${d.id}">Escuchar en el teclado</button>
      <span id="escuchar-nota" class="nota-chica"></span></div>
    ${d.solo_fabrica ? '<p>Solo usa waveforms de fábrica: no ocupa espacio de librería.</p>' : `<h3 style="margin-left:0">Waveforms</h3>${wfs}`}
    <p class="vacio">Las waveforms de fábrica no se listan.</p>`;
  pintarBotonEscuchar();
}

// --- teclado -------------------------------------------------------------------------------
function pintarTeclado(e) {
  teclado = e;
  const b = $("#teclado");
  b.dataset.estado = e.estado;
  $("#teclado-texto").textContent =
    e.estado === "conectado" ? "MONTAGE conectado" : e.estado === "ocupado" ? "MONTAGE ocupado" : "Sin teclado";
  b.title = `${e.texto}\nClic para volver a revisar la conexión y las librerías cargadas.`;
  pintarBotonEscuchar();
}

function pintarBotonEscuchar() {
  const boton = $("#escuchar");
  if (!boton || boton.dataset.enviando) return;
  boton.disabled = teclado.estado !== "conectado";
  $("#escuchar-nota").textContent = teclado.estado === "conectado"
    ? "Lo carga en el edit buffer: no cambia nada guardado." : teclado.texto;
}

async function revisarTeclado(probar = false) {
  try { pintarTeclado(await llamar("teclado_estado", probar)); } catch (e) { /* ya se mostró */ }
}

async function escuchar(boton) {
  const id = Number(boton.dataset.id);
  boton.disabled = true;
  boton.dataset.enviando = "1";
  try {
    estado("Preparando el sonido… (la primera vez lee qué librerías tiene cargadas el teclado)");
    let r = await llamar("escuchar", id, false);
    if (r.avisos) {
      const ok = await preguntar(`«${r.nombre}»:\n\n${r.avisos.join("\n")}\n\n¿Enviarlo igual?`);
      if (!ok) { estado("No se envió."); return; }
      estado("Enviando…");
      r = await llamar("escuchar", id, true);
    }
    estado(r.diferencias
      ? `«${r.nombre}» está en el edit buffer, pero el teclado guardó ${r.diferencias} bloque(s) distinto(s) de lo enviado.`
      : `«${r.nombre}» está en el edit buffer: ya puedes tocarlo. No se guardó nada en el teclado.`);
  } catch (e) {
    revisarTeclado(true);
  } finally {
    delete boton.dataset.enviando;
    pintarBotonEscuchar();
  }
}

async function refrescar() {
  $("main").classList.toggle("ancha", vista === "archivos");
  try {
    if (vista === "mis") await verMis();
    else if (vista === "catalogo") await verCatalogo();
    else await verArchivos();
  } catch (e) { /* el error ya se mostró en la barra de estado */ }
}

async function reindexar() {
  const boton = $("#reindexar");
  if (boton.disabled) return;
  boton.disabled = true;
  try {
    const p = await llamar("preparar_indexacion");
    if (p.mb_nube > 0) {
      const ok = await preguntar(`Se descargarán ${mb(p.mb_nube)} de OneDrive para leer ${p.archivos} archivos. ¿Continuar?`);
      if (!ok) return;
    }
    estado("Indexando… (puede tardar si hay que descargar archivos)");
    const r = await llamar("indexar");
    estado(`Listo: ${r.nuevos} nuevos, ${r.actualizados} actualizados, ${r.sin_cambios} sin cambios, ${r.eliminados} eliminados, ${r.con_error} con error`);
    seleccion = null;
    $("#detalle").innerHTML = '<p class="vacio">Elige un sonido para ver sus waveforms.</p>';
    await refrescar();
    await refrescarMia();          // un sonido del borrador puede haber desaparecido
  } finally {
    boton.disabled = false;
  }
}

function iniciar() {
  api = window.pywebview.api;
  document.querySelectorAll(".pestana").forEach((b) => b.addEventListener("click", () => {
    document.querySelectorAll(".pestana").forEach((x) => x.classList.toggle("activa", x === b));
    vista = b.dataset.vista;
    refrescar();
  }));
  $("#busqueda").addEventListener("input", () => { clearTimeout(espera); espera = setTimeout(refrescar, 250); });
  $("#lista").addEventListener("click", (ev) => {
    const mas = ev.target.closest(".mas");
    if (mas) {                     // el + no abre el detalle
      if (mas.dataset.agregar) agregar(Number(mas.dataset.agregar)).catch(() => {});
      return;
    }
    if (ev.target.closest("input")) return;
    const f = ev.target.closest(".fila");
    if (f) verDetalle(Number(f.dataset.id)).catch(() => {});
  });
  $("#lista").addEventListener("toggle", (ev) => {
    if (ev.target.matches("details[data-libreria]")) abrirLibreria(ev.target);
  }, true);                          // toggle no burbujea: se escucha en captura
  $("#lista").addEventListener("dblclick", (ev) => {
    const n = ev.target.closest(".fila .nombre");
    if (n && !n.querySelector("input")) editarEnLista(n.closest(".fila"));
  });
  $("#mia-sonidos").addEventListener("click", (ev) => {
    const q = ev.target.closest("[data-quitar]");
    if (q) { llamar("quitar_del_borrador", Number(q.dataset.quitar)).then(pintarMia).catch(() => {}); return; }
    const r = ev.target.closest("[data-renombrar]");
    if (r) editarNombre(r);
  });
  $("#mia-nombre").addEventListener("change", (ev) => {
    llamar("renombrar_borrador", ev.target.value).then(pintarMia).catch(() => {});
  });
  $("#generar").addEventListener("click", () => generar().catch(() => {}));
  $("#reindexar").addEventListener("click", () => reindexar().catch(() => {}));
  $("#detalle").addEventListener("click", (ev) => {
    const b = ev.target.closest("#escuchar");
    if (b && !b.disabled) escuchar(b);
  });
  $("#teclado").addEventListener("click", async () => {
    await llamar("releer_ranuras").catch(() => {});
    await revisarTeclado(true);
    estado(teclado.estado === "conectado"
      ? "MONTAGE conectado. Las librerías cargadas se vuelven a leer en el próximo envío." : teclado.texto);
  });
  refrescar();
  refrescarMia();
  revisarTeclado(false);
  setInterval(() => revisarTeclado(false), 5000);   // solo mira los puertos: no los abre
}

window.addEventListener("pywebviewready", iniciar);
