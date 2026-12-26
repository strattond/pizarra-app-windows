const {test} = require("node:test"), assert = require("node:assert/strict"), L = require("../web/assets/lupa.js");
const W = 1920, H = 1080, cerca = (a, b) => a.forEach((x, i) => assert.ok(Math.abs(x - b[i]) < 1e-6, `${a} ≠ ${b}`));

test("ampliar deja quieto el punto que se señala", () => {
  let l = {z: 1, x: 0, y: 0}; const u = .4, v = .6;
  for (const z of [2, 3.7, 8, 5]) { const p = L.aVideo(l, u, v, W, H); l = L.amplia(l, z, ...p, W, H); cerca(L.aVideo(l, u, v, W, H), p); }
});
test("nunca se sale de la imagen y al volver a 1 se ve entera", () => {
  const l = L.amplia({z: 1, x: 0, y: 0}, 99, W, H, W, H);
  assert.equal(l.z, L.MAX); cerca(L.aVideo(l, 1, 1, W, H), [W, H]);
  assert.deepEqual(L.amplia(l, .2, 700, 300, W, H), {z: 1, x: 0, y: 0});
  assert.deepEqual(L.ajusta({z: 2, x: -50, y: 9999}, W, H), {z: 2, x: 0, y: H / 2});
});
test("la lupa sigue a la mira solo si se va del recuadro", () => {
  const l = {z: 4, x: 400, y: 300};
  assert.deepEqual(L.sigue(l, 640, 435, W, H), l);
  const m = L.sigue(l, 1000, 435, W, H); assert.ok(m.x > l.x && 1000 < m.x + W / 4 && m.y === l.y);
});
