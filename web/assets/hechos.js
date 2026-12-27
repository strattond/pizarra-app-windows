"use strict";
// «Lo que dicen los datos» del informe: frases con las cifras medidas de un equipo, sin interpretarlas. Funciones puras.
// Cada hecho lleva su cifra, la del rival si sirve de referencia y, si los hay, los momentos del vídeo donde verlo.
const Hechos = (() => {
  const CAIDA = 8;                       // % de cambio de ritmo entre tramos por debajo del cual no se dice nada
  const MIN_REACCIONES = 5;              // pérdidas medidas para hablar de la reacción del equipo
  const MIN_REPETIDO = 3;

  // parte de los fotogramas con datos en que a un equipo le salen más jugadores de los que puede tener
  function sobran(d) {
    if (d.sobran != null) return d.sobran;
    const n = d.meta.frames, tope = d.meta.profile?.players || 11;
    const c = { A: new Uint8Array(n), B: new Uint8Array(n) };
    for (const t of d.tracks) {
      const v = c[t.team];
      if (!v || t.role === "referee") continue;
      for (let i = 0; i < t.x.length; i++) if (t.x[i] != null && t.f0 + i < n) v[t.f0 + i]++;
      for (const [a, b] of t.est || []) for (let i = a; i <= b; i++) if (t.x[i] != null && t.f0 + i < n) v[t.f0 + i]--;   // solo lo medido
    }
    let con = 0, mal = 0;
    for (let f = 0; f < n; f++) if (c.A[f] || c.B[f]) { con++; if (c.A[f] > tope || c.B[f] > tope) mal++; }
    return (d.sobran = con ? mal / con : 0);
  }
  const SOBRAN_MAX = 0.25;               // medido: 1–14 % en los partidos bien repartidos, 53–60 % en los que no

  /** Momentos que se enseñan: los validados y los de más peso, con un máximo por tipo para que no salga cinco veces el mismo. */
  function variados(ms, n, porTipo, validado = () => false) {
    const orden = ms.slice().sort((a, b) => validado(b) - validado(a) || (b.kind === "fallo") - (a.kind === "fallo") || b.score - a.score);
    const cuenta = {}, out = [];
    for (const m of orden) {
      if (out.length >= n) break;
      if (!validado(m) && (cuenta[m.type] || 0) >= porTipo) continue;
      cuenta[m.type] = (cuenta[m.type] || 0) + 1; out.push(m);
    }
    return out.sort((a, b) => a.t - b.t);
  }

  /** ritmo: metros por minuto por tramos [{min0,min1,v}] del equipo; estilo: si se pueden dar territorio y llegadas. */
  function lista({ k, estilo, team_style: TS, phases, tiros, moments, ritmo, titulo }) {
    const o = k === "A" ? "B" : "A", out = [], yo = TS?.[k], el = TS?.[o];
    const donde = (xs) => xs.slice().sort((a, b) => (b.score || 0) - (a.score || 0)).slice(0, 3).sort((a, b) => a.t - b.t).map((x) => x.t);
    if (estilo && yo && el) {
      const area = (phases || []).filter((p) => p.type === "llegada_area" && p.team === k);
      out.push({ id: "llegadas", txt: `Llegó ${yo.box_entries} veces al área y ${yo.final_third_entries} al último tercio; el rival, ${el.box_entries} y ${el.final_third_entries}.`, ts: donde(area) });
      if (yo.field_tilt_pct != null) out.push({ id: "territorio",
        txt: `Del tiempo con balón cerca de una de las dos áreas, el ${Math.round(yo.field_tilt_pct)} % fue en ataque de este equipo y el ${Math.round(el.field_tilt_pct)} % en ataque del rival.`, ts: [] });
    }
    if (tiros?.length) {
      const de = (q) => tiros.filter((x) => x.team === q), dentro = (xs) => xs.filter((x) => x.outcome !== "fuera").length, a = de(k), b = de(o);
      out.push({ id: "tiros", txt: `Tiros vistos: ${a.length}, de ellos ${dentro(a)} a puerta; el rival, ${b.length} y ${dentro(b)}.`, ts: donde(a) });
    }
    const si = moments.filter((m) => m.type === "presion_inmediata"), no = moments.filter((m) => m.type === "sin_presion");
    if (si.length + no.length >= MIN_REACCIONES) out.push({ id: "reaccion",
      txt: `Tras perder el balón, ${si.length} veces fueron a por él 3 jugadores o más en 3 segundos; otras ${no.length}, uno o ninguno.`, ts: donde(no.length ? no : si) });
    const rep = {};
    for (const m of moments) if (m.kind === "fallo" && m.type !== "sin_presion") (rep[m.type] ||= []).push(m);
    const [tipo, ms] = Object.entries(rep).sort((a, b) => b[1].length - a[1].length)[0] || [];
    if (ms?.length >= MIN_REPETIDO) out.push({ id: "repetido", txt: `El aviso que más se repite es «${titulo(tipo)}»: ${ms.length} veces.`, ts: donde(ms) });
    const r = (ritmo || []).filter((x) => x.v != null);
    if (r.length >= 2) {
      const a = r[0], b = r[r.length - 1], p = Math.round((100 * (b.v - a.v)) / a.v);
      if (Math.abs(p) >= CAIDA) out.push({ id: "ritmo",
        txt: p < 0 ? `Corrió un ${-p} % menos por minuto en el último tramo medido (${b.min0}–${b.min1}') que en el primero (${a.min0}–${a.min1}').`
          : `Corrió un ${p} % más por minuto en el último tramo medido (${b.min0}–${b.min1}') que en el primero (${a.min0}–${a.min1}').`, ts: [] });
    }
    return out;
  }
  return { lista, sobran, variados, SOBRAN_MAX };
})();
if (typeof module !== "undefined") module.exports = Hechos;
