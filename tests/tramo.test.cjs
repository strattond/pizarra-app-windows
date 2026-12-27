const {test} = require("node:test"), assert = require("node:assert/strict"), fs = require("node:fs"), path = require("node:path");
const src = fs.readFileSync(path.join(__dirname, "..", "web", "assets", "common.js"), "utf8");
const trozo = src.slice(src.indexOf("/** «12:30» o «12»"), src.indexOf("/** Reloj del partido"));
const { segundosDe, tramoValido, fasesDelTramo } = new Function(trozo + "; return { segundosDe, tramoValido, fasesDelTramo };")();
test("Los minutos se escriben como 12:30 o 12", () => {
  assert.equal(segundosDe("12:30"), 750);
  assert.equal(segundosDe(" 12 "), 720);
  assert.equal(segundosDe("100:05"), 6005);
  for (const malo of ["", "abc", "12:75", "-3", "1:2:3", null]) assert.equal(segundosDe(malo), null);
});
test("El tramo sale ordenado, dentro del vídeo y nunca vacío", () => {
  assert.deepEqual(tramoValido(500, 100, 1000, 25), [100, 500]);
  assert.deepEqual(tramoValido(-50, 9999, 1000, 25), [0, 999]);
  assert.deepEqual(tramoValido(300, 301, 1000, 25), [300, 350]);
  assert.deepEqual(tramoValido(990, 999, 1000, 25), [949, 999]);
  assert.deepEqual(tramoValido(5, 6, 20, 25), [0, 19]);
});
test("Las fases del tramo cuentan solo lo que empieza dentro, y lo recibido es lo del rival", () => {
  const p = (type, team, start, outcome, dur = 1) => ({ type, team, start, outcome, dur });
  const f = [p("transicion_ofensiva", "A", 10, "area"), p("transicion_ofensiva", "B", 20, "perdida"), p("ataque_estatico", "A", 30, "area", 8),
    p("llegada_area", "A", 40, "area"), p("transicion_ofensiva", "B", 90, "area")];
  assert.deepEqual(fasesDelTramo(f, "A", [0, 50]), { static_attack_s: 8, transitions: 1, transitions_to_box: 1, transitions_received: 1, transitions_received_to_box: 0, box_entries: 1 });
  assert.equal(fasesDelTramo(f, "A", [0, 100]).transitions_received_to_box, 1);
  assert.equal(fasesDelTramo(null, "A", [0, 100]).transitions, 0);
});
