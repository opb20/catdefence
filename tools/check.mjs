// Pulls every inline <script> out of the HTML file and checks it parses.
import { readFileSync } from "node:fs";
import vm from "node:vm";

const file = process.argv[2] ?? "index.html";
const html = readFileSync(file, "utf8");
const scripts = [...html.matchAll(/<script(?![^>]*\bsrc=)[^>]*>([\s\S]*?)<\/script>/gi)].map((m) => m[1]);
if (!scripts.length) {
  console.error(`No inline scripts found in ${file}`);
  process.exit(1);
}
scripts.forEach((code, i) => {
  new vm.Script(code, { filename: `${file} <script #${i + 1}>` });
});
console.log(`${file}: ${scripts.length} script(s) parsed OK`);
