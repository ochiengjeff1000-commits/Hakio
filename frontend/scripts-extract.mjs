import { readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { join } from "node:path";

const walk = (d) => readdirSync(d).flatMap((f) => { const p = join(d, f); return statSync(p).isDirectory() ? (f === "test" || f === "locales" ? [] : walk(p)) : /\.(tsx?|ts)$/.test(f) ? [p] : []; });
const RX = /\btt?\(\s*(["'])((?:\\.|(?!\1)[^\\])*)\1/g;
const keys = new Set();
for (const f of walk("src")) {
  const src = readFileSync(f, "utf8");
  for (const m of src.matchAll(RX)) keys.add(JSON.parse(`"${m[2].replace(/\\'/g, "'").replace(/"/g, '\\"').replace(/\\\\"/g, '\\"')}"`));
}
const sorted = [...keys].sort((a, b) => a.localeCompare(b));
const out = Object.fromEntries(sorted.map((k) => [k, k]));
writeFileSync("src/i18n/en.json", JSON.stringify(out, null, 2) + "\n");
writeFileSync("../backend/apps/ai/locales/en.json", JSON.stringify(out, null, 2) + "\n");
console.log(`${sorted.length} strings`);
