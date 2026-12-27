/* Actualizar Pizarra desde la propia app: aviso en la biblioteca, descarga con progreso, cambio y vuelta.
   El servidor hace el trabajo (analytics/actualizar.py). Los partidos y los vídeos no se tocan. */
(() => {
  const NO = "pizarra-no-buscar-actualizaciones", LUEGO = "pizarra-actualizacion-luego";
  const leer = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
  const poner = (k, v) => { try { v == null ? localStorage.removeItem(k) : localStorage.setItem(k, v); } catch { /* sin almacenamiento: se pregunta otra vez */ } };
  const num = (n) => new Intl.NumberFormat(window.PIZARRA_LANG === "en" ? "en" : "es", { maximumFractionDigits: 0 }).format(n);
  const mb = (b) => num(Math.max(1, b / 1e6));
  const post = (que) => api(`/api/update/${que}`, { method: "POST" });
  let st = null, caja = null, reloj = 0, reiniciando = false;

  /** Notas de la versión (Markdown de GitHub) en HTML: títulos, listas y negrita. Todo lo demás, como texto. */
  function notasHtml(md) {
    const linea = (t) => esc(t.replace(/\[([^\]]+)\]\([^)]*\)/g, "$1").replace(/`/g, "")).replace(/\*\*(.+?)\*\*/g, "<b>$1</b>");
    const out = []; let li = null, parr = null;
    for (const l of String(md || "").replace(/<[^>]*>/g, "").split(/\r?\n/)) {
      const m = /^\s*[-*]\s+(.*)/.exec(l), h = /^#+\s+(.*)/.exec(l);
      if (m) { li = { t: "li", x: m[1] }; parr = null; out.push(li); }
      else if (h) { li = parr = null; out.push({ t: "h3", x: h[1] }); }
      else if (!l.trim()) { li = parr = null; }
      else if (li) li.x += " " + l.trim();
      else if (parr) parr.x += " " + l.trim();
      else { parr = { t: "p", x: l.trim() }; out.push(parr); }
    }
    return out.map((o) => `<${o.t}>${linea(o.x)}</${o.t}>`).join("").replace(/(?:<li>.*?<\/li>)+/g, "<ul>$&</ul>");
  }

  function pie() {
    const foot = document.querySelector(".library-footer");
    if (!foot || foot.querySelector(".app-version")) return;
    foot.insertAdjacentHTML("beforeend", ` · <span class="app-version">Pizarra ${esc(st.version)}</span> · <button type="button" class="link" id="actBuscar">Buscar actualizaciones</button> · <a href="${esc(st.pagina)}" target="_blank" rel="noopener">Novedades</a>`);
    foot.querySelector("#actBuscar").onclick = async (e) => {
      const b = e.currentTarget; b.disabled = true;
      try {
        await cargar("?check&now");
        if (st.error) toast(st.error, 6000);
        else if (st.nueva || st.trabajo.estado === "lista") abrir();
        else toast("Ya tienes la última versión.", 4000);
      } catch (err) { toast(err.message, 6000); }
      b.disabled = false;
    };
  }

  const cargar = async (q = "") => { st = await api("/api/update" + q); return st; };
  const version = () => st.nueva?.version || st.trabajo.version;

  function aviso() {
    document.getElementById("actAviso")?.remove();
    if (!version() || leer(LUEGO) === version()) return;
    const el = document.createElement("div");
    el.id = "actAviso"; el.className = "act-aviso card"; el.setAttribute("role", "status");
    el.innerHTML = `<span><b>Hay una versión nueva de Pizarra</b> <span class="muted">${esc(version())}. Tus partidos se quedan como están.</span></span>
      <span class="act-botones"><button type="button" class="btn ghost sm" data-luego>Ahora no</button><button type="button" class="btn primary sm" data-ver>Ver y actualizar</button></span>`;
    el.querySelector("[data-luego]").onclick = () => { poner(LUEGO, version()); el.remove(); };
    el.querySelector("[data-ver]").onclick = abrir;
    (document.querySelector("main") || document.body).prepend(el);
  }

  function cerrar() { if (reiniciando) return; clearTimeout(reloj); caja?.remove(); caja = null; document.removeEventListener("keydown", tecla); }
  function tecla(e) { if (e.key === "Escape") cerrar(); }

  function abrir() {
    if (caja) return;
    const antes = document.activeElement;
    caja = document.createElement("div"); caja.className = "modal-bg";
    caja.innerHTML = `<div class="modal act" role="dialog" aria-modal="true" aria-labelledby="actT">
      <div class="modal-head"><h2 id="actT">Actualizar Pizarra</h2></div>
      <div class="modal-body">
        <p class="act-de"><b>${esc(st.version)}</b> → <b>${esc(version())}</b></p>
        ${st.nueva?.notas ? `<div class="act-notas" tabindex="0" role="region" aria-label="Novedades">${notasHtml(st.nueva.notas)}</div>` : ""}
        <p class="muted small">Tus partidos, vídeos, calibraciones, notas y modelos se quedan como están. Antes de cambiar nada se hace una copia de seguridad de los partidos y del cuaderno.</p>
        <div class="act-estado" aria-live="polite"></div>
        <label class="act-auto small"><input type="checkbox" ${leer(NO) ? "" : "checked"}> <span>Avisarme cuando haya una versión nueva</span></label>
      </div>
      <div class="modal-foot"><button type="button" class="btn ghost" data-x>Cerrar</button><button type="button" class="btn primary" data-ok></button></div></div>`;
    document.body.appendChild(caja);
    caja.onclick = (e) => { if (e.target === caja) cerrar(); };
    caja.querySelector("[data-x]").onclick = () => { cerrar(); antes?.focus?.(); };
    caja.querySelector(".act-auto input").onchange = (e) => poner(NO, e.target.checked ? null : "1");
    document.addEventListener("keydown", tecla);
    pintar(); caja.querySelector(st.impedimento ? "[data-x]" : "[data-ok]").focus();
  }

  function pintar() {
    if (!caja || reiniciando) return;
    const t = st.trabajo, e = caja.querySelector(".act-estado"), ok = caja.querySelector("[data-ok]");
    const boton = (txt, fn) => { ok.hidden = !txt; ok.disabled = false; ok.textContent = txt || ""; ok.onclick = fn || null; };
    if (st.impedimento) {
      e.innerHTML = `<p>${esc(st.impedimento)}</p><p><a href="${esc(st.pagina)}" target="_blank" rel="noopener">Abrir la página de descargas</a></p>`;
      return boton();
    }
    if (t.estado === "descargando" || t.estado === "preparando") {
      const p = t.total ? Math.min(100, 100 * t.done / t.total) : 0;
      e.innerHTML = t.estado === "preparando" ? `<p>Preparando la versión nueva…</p><div class="bar"><i style="width:100%"></i></div>`
        : `<p>Descargando: ${mb(t.done)} de ${mb(t.total)} MB. Puedes seguir usando Pizarra.</p><div class="bar"><i style="width:${p.toFixed(1)}%"></i></div>`;
      boton();
      clearTimeout(reloj); reloj = setTimeout(seguir, 700);
    } else if (t.estado === "lista") {
      e.innerHTML = st.ocupada ? `<p>${esc(st.ocupada)}</p>` : `<p>Todo listo. Pizarra se cerrará y volverá a abrirse sola; suele tardar menos de un minuto.</p>`;
      boton("Reiniciar y actualizar", instalar); ok.disabled = !!st.ocupada;
      if (st.ocupada) { clearTimeout(reloj); reloj = setTimeout(seguir, 5000); }
    } else {
      e.innerHTML = t.estado === "error" ? `<p class="act-mal">${esc(t.error)}</p>` : `<p>Se descargarán ${mb(st.nueva?.bytes || 0)} MB.</p>`;
      boton(t.estado === "error" ? "Reintentar" : "Descargar", async () => {
        ok.disabled = true;
        try { await post("descargar"); await cargar(); } catch (err) { toast(err.message, 6000); }
        pintar();
      });
    }
  }

  async function seguir() {
    const nueva = st.nueva;
    try { await cargar(); st.nueva ||= nueva; } catch { /* un corte suelto: se vuelve a preguntar */ }
    pintar();
  }

  async function instalar() {
    try { await post("instalar"); } catch (err) { toast(err.message, 6000); return seguir(); }
    reiniciando = true;
    const vieja = st.version;
    caja.querySelector(".act-estado").innerHTML = `<p>Actualizando… Pizarra vuelve a abrirse sola. Si trae librerías nuevas puede tardar varios minutos.</p><div class="bar act-va"><i></i></div>`;
    caja.querySelector(".modal-foot").hidden = true; caja.querySelector(".act-auto").hidden = true;
    if (window.pywebview?.api?.cerrar) { window.pywebview.api.cerrar(); return; }
    await new Promise((r) => setTimeout(r, 2500));
    for (;;) {                                             // la misma página espera a la versión nueva (o a la de antes, si no se pudo)
      try {
        const v = await (await fetch("/api/version", { cache: "no-store" })).json();
        if (v.version !== vieja || (await cargar()).resultado) { location.reload(); return; }
      } catch { /* todavía cerrada */ }
      await new Promise((r) => setTimeout(r, 1000));
    }
  }

  function contar(r) {
    if (!r) return;
    toast(r.ok ? `Pizarra se ha actualizado a la versión ${r.version}. Tus partidos siguen aquí.`
      : "No se pudo actualizar y sigue la versión de antes. Tus partidos están bien; puedes volver a intentarlo.", 9000);
    post("visto").catch(() => {});
  }

  window.pizarraActualizar = { notasHtml };
  cargar().then(async () => {
    pie(); contar(st.resultado);
    if (!st.resultado) setTimeout(async () => { try { contar((await api("/api/update")).resultado); } catch { /* otra vez será */ } }, 5000);   // recién abierta
    if (st.trabajo.estado === "lista") return aviso();
    if (leer(NO) || st.impedimento?.includes("git")) return;
    await cargar("?check"); aviso();
  }).catch(() => {});
})();
