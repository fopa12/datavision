// Chaque message français de l'API doit avoir sa traduction. Ce test lit le code Python : un message oublié le fait échouer.
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { translateError } from "../src/errors.js";

const app = new URL("../../backend/app/", import.meta.url);
const python = (folder) => readdirSync(new URL(folder, app)).filter((f) => f.endsWith(".py")).map((f) => [f, readFileSync(new URL(folder + f, app), "utf8")]);

// HTTPException(..., "message"), FileError("message"), SyncError("message") et notes.append("message")
const MESSAGE = /(?:HTTPException\(\s*status\.\w+,|FileError\(|SyncError\(|notes\.append\(|found\.append\()\s*(f?)"((?:[^"\\]|\\.)*)"/g;

const messages = [...python("routers/"), ...python("services/"), ["deps.py", readFileSync(new URL("deps.py", app), "utf8")]]
  .flatMap(([file, code]) => [...code.matchAll(MESSAGE)].map((m) => [file, m[1] ? m[2].replace(/\{([^{}]*)\}/g, (_, what) => (/len|MAX|lost|skipped|twice|status_code|minutes|wait|:/.test(what) ? "3" : what === "what" ? "des e-mails" : "Exemple")) : m[2]]));

test("les messages de l'API existent en anglais", () => {
  assert.ok(messages.length > 25, `seulement ${messages.length} messages lus : ${fileURLToPath(app)}`);
  const missing = messages.filter(([, text]) => translateError(text, "en") === text);
  assert.deepEqual(missing, []);
});

test("le français garde le message, sauf la panne de serveur, expliquée", () => {
  assert.equal(translateError("Rapport introuvable", "fr"), "Rapport introuvable");
  assert.match(translateError("Serveur injoignable", "fr"), /démarré/);
});

test("un champ refusé est nommé, et une réponse inconnue reste lisible", () => {
  assert.equal(translateError([{ loc: ["body", "email"] }], "fr"), "Vérifie ce champ : E-mail");
  assert.equal(translateError([{ loc: ["body", "email"] }], "en"), "Check this field: Email");
  assert.equal(translateError(null, "en"), "Something went wrong. Try again.");
});
