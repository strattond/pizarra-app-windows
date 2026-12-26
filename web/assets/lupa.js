"use strict";
/* Ampliar una imagen para marcar puntos con más precisión. La lupa es {z, x, y}: aumento y esquina superior izquierda de lo que
   se ve, en píxeles del vídeo. Solo cuentas, sin tocar la página (tests/lupa.test.cjs). */
const Lupa = {
  MAX: 8,
  /** Lupa válida: entre 1 y MAX aumentos y sin salirse de la imagen. */
  ajusta({ z, x, y }, w, h) {
    z = Math.min(Lupa.MAX, Math.max(1, z));
    const lim = (v, t) => Math.max(0, Math.min(t - t / z, v));
    return { z, x: lim(x, w), y: lim(y, h) };
  },
  /** Cambia el aumento dejando quieto en la pantalla el punto (px, py) del vídeo. */
  amplia(l, z, px, py, w, h) {
    z = Math.min(Lupa.MAX, Math.max(1, z));
    return Lupa.ajusta({ z, x: px - (px - l.x) * l.z / z, y: py - (py - l.y) * l.z / z }, w, h);
  },
  /** De un sitio del recuadro (0–1 de ancho y de alto) al píxel del vídeo. */
  aVideo: (l, u, v, w, h) => [l.x + u * w / l.z, l.y + v * h / l.z],
  /** Mueve la lupa lo justo para que (px, py) quede dentro, con un margen. */
  sigue(l, px, py, w, h) {
    const eje = (o, p, t) => { const a = t / l.z, m = a * .12; return p < o + m ? p - m : p > o + a - m ? p - a + m : o; };
    return Lupa.ajusta({ z: l.z, x: eje(l.x, px, w), y: eje(l.y, py, h) }, w, h);
  },
  css: (l, w, h) => (l.z === 1 ? "" : `translate(${-100 * l.x * l.z / w}%, ${-100 * l.y * l.z / h}%) scale(${l.z})`),
};
if (typeof module !== "undefined") module.exports = Lupa;
