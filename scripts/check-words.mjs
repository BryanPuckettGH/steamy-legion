// Does every language in src/strings say everything the English one says? TypeScript already
// checks the names of the entries. This checks what is in them.
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";
import ts from "typescript";

const from = fileURLToPath(new URL("../src/strings/", import.meta.url));
const to = fs.mkdtempSync(path.join(os.tmpdir(), "words-"));
fs.writeFileSync(path.join(to, "package.json"), '{"type":"module"}');
const languages = {};
for (const file of fs.readdirSync(from).filter((f) => f !== "index.ts")) {
  const id = path.basename(file, ".ts");
  const js = path.join(to, `${id}.js`);
  const options = { module: ts.ModuleKind.ESNext, target: ts.ScriptTarget.ES2022 };
  fs.writeFileSync(js, ts.transpileModule(fs.readFileSync(from + file, "utf8"), { compilerOptions: options }).outputText);
  languages[id] = (await import(pathToFileURL(js)))[id];
}
fs.rmSync(to, { recursive: true });

const faults = [];
const TRY = ["left", "right", true, false, 0, 1, 7];
const text = (f, places) => [f(...places)].flat().join("\n");
/** Which of the names and numbers that go in make a difference to what comes out? */
const used = (f) => [0, 1, 2].filter((i) => new Set(TRY.map((v) => text(f, TRY.slice(4).map((w, n) => (n === i ? v : w))))).size > 1).join();
const isId = (v) => /^[a-z0-9_]+$|^#/.test(v);        // "ls_up", "0" or a color: the program reads these

function compare(id, where, english, other) {
  const fault = (what) => faults.push(`${id}: ${where} ${what}`);
  if (typeof english === "function") {
    if (used(english) !== used(other)) fault(`leaves out a name or number: ${text(other, TRY)}`);
  } else if (Array.isArray(english)) {
    if (english.length !== other.length) fault(`has ${other.length} entries instead of ${english.length}`);
    english.forEach((v, i) => compare(id, `${where}[${i}]`, v, other[i]));
    if (typeof english[0] === "string" && english.length > 1 && isId(english[0]) && english[0] !== other[0]) fault(`is "${other[0]}" instead of "${english[0]}"`);
  } else if (english && typeof english === "object") {
    for (const k of new Set([...Object.keys(english), ...Object.keys(other)])) {
      if (!(k in english) || !(k in other)) fault(`${k in english ? "misses" : "does not need"} "${k}"`);
      else compare(id, where ? `${where}.${k}` : k, english[k], other[k]);
    }
  } else if (english && !other?.trim()) fault("is empty");
  else if (english === other && english.split(" ").length > 3) fault(`is still English: ${english}`);
}

for (const [id, words] of Object.entries(languages)) if (id !== "en") compare(id, "", languages.en, words);
console.log(faults.length ? faults.join("\n") : `${Object.keys(languages).join(", ")}: all complete`);
process.exit(faults.length ? 1 : 0);
