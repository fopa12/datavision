// Tests de l'interface, avec l'outil inclus dans Node : rien à installer.  npm test
import assert from "node:assert/strict";
import { test } from "node:test";
import { addDays, firstDay, lastMonth } from "../src/dates.js";
import { scale } from "../src/scale.js";

test("les périodes toutes faites", () => {
  assert.equal(firstDay("7", "2026-12-30"), "2026-12-24"); // 7 jours, aujourd'hui compris
  assert.equal(firstDay("30", "2026-12-30"), "2026-12-01");
  assert.equal(firstDay("mois", "2026-12-30"), "2026-12-01");
  assert.equal(firstDay("annee", "2027-01-01"), "2027-01-01");
});

test("le changement d'heure et le 29 février ne décalent rien", () => {
  assert.equal(addDays("2026-11-02", -1), "2026-11-01");
  assert.equal(addDays("2028-03-01", -1), "2028-02-29");
});

test("le mois dernier", () => {
  assert.deepEqual(lastMonth("2027-01-15"), ["2026-12-01", "2026-12-31"]); // en janvier, c'est l'année d'avant
  assert.deepEqual(lastMonth("2026-03-31"), ["2026-02-01", "2026-02-28"]);
});

test("les graduations du graphique sont rondes et couvrent toutes les valeurs", () => {
  assert.deepEqual(scale(0, 1280), [0, 500, 1000, 1500]);
  assert.deepEqual(scale(0, 0), [0, 1]); // aucune vente : le graphique ne plante pas
  assert.deepEqual(scale(-30, 150), [-50, 0, 50, 100, 150]);
  for (const [low, high] of [[0, 1], [0, 7], [0, 99.99], [-80, 70], [-1234, 0], [0, 25_178_000]]) {
    const marks = scale(low, high);
    assert.ok(marks[0] <= low && marks.at(-1) >= high && marks.includes(0), `${low} à ${high} : ${marks}`);
    assert.ok(marks.length <= 10, `trop de lignes : ${marks}`);
  }
});
