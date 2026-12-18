// Budgets for the static export (architecture §11, ADR-0009). Run after `next build`:
//   node scripts/check-build.mjs
// Fails on: first-load JS, CSS, font or per-page HTML over budget; results.json content in
// client chunks; more client components than the two the design allows.
import { readFileSync, readdirSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { gzipSync } from "node:zlib";

const OUT = "out";
const KB = 1024;
const BUDGET = {
  jsPerPage: 190 * KB,
  css: 20 * KB,
  fonts: 80 * KB,
  htmlHome: 40 * KB,
  htmlOther: 20 * KB,
  clientComponents: 2,
};

const files = (dir) =>
  readdirSync(dir).flatMap((name) => {
    const p = join(dir, name);
    return statSync(p).isDirectory() ? files(p) : [p];
  });
const gz = (p) => gzipSync(readFileSync(p)).length;
const kb = (n) => `${(n / KB).toFixed(1)} KB`;

const failures = [];
const all = files(OUT);
const html = all.filter((p) => p.endsWith(".html"));

// first-load JS: every script a page loads, gzipped, summed per page
const seen = new Map();
let worstJs = { page: "", size: 0 };
for (const page of html) {
  const srcs = [...readFileSync(page, "utf8").matchAll(/<script[^>]+src="([^"]+\.js)"/g)].map((m) => m[1]);
  const size = [...new Set(srcs)].reduce((sum, src) => {
    const p = join(OUT, src.replace(/^\//, ""));
    if (!seen.has(p)) seen.set(p, gz(p));
    return sum + seen.get(p);
  }, 0);
  if (size > worstJs.size) worstJs = { page: relative(OUT, page), size };
  if (size > BUDGET.jsPerPage)
    failures.push(`${relative(OUT, page)}: first-load JS ${kb(size)} > ${kb(BUDGET.jsPerPage)}`);
}

// HTML per page: the home page carries the whole results table, so it gets more room
let worstHtml = { page: "", size: 0 };
for (const page of html) {
  const rel = relative(OUT, page).replaceAll("\\", "/");
  const size = gz(page);
  const limit = rel === "index.html" ? BUDGET.htmlHome : BUDGET.htmlOther;
  if (rel !== "index.html" && size > worstHtml.size) worstHtml = { page: rel, size };
  if (size > limit) failures.push(`${rel}: HTML ${kb(size)} > ${kb(limit)}`);
}

const css = all.filter((p) => p.endsWith(".css")).reduce((sum, p) => sum + gz(p), 0);
if (css > BUDGET.css) failures.push(`CSS ${kb(css)} > ${kb(BUDGET.css)}`);

// fonts are already compressed: count bytes as shipped
const fonts = all.filter((p) => p.endsWith(".woff2")).reduce((sum, p) => sum + statSync(p).size, 0);
if (fonts > BUDGET.fonts) failures.push(`fonts ${kb(fonts)} > ${kb(BUDGET.fonts)}`);

// the data lives in the HTML only: client chunks must not carry run ids or catalog text
const data = JSON.parse(readFileSync("data/results.json", "utf8"));
const needles = [
  ...data.runs.map((r) => r.id),
  ...data.catalog.defects.flatMap((d) => [d.looks_like, d.naive_does]),
  ...data.catalog.checks.map((c) => c.passes_when),
].filter((s) => typeof s === "string" && s.length >= 12);
const chunks = all.filter((p) => p.endsWith(".js"));
for (const chunk of chunks) {
  const text = readFileSync(chunk, "utf8");
  const hit = needles.find((n) => text.includes(n));
  if (hit) failures.push(`${relative(OUT, chunk)} contains results.json content: "${hit.slice(0, 40)}"`);
}

// client components: the nav and the "Show all" fold, nothing else
const client = files("src").filter(
  (p) => /\.(tsx?|jsx?)$/.test(p) && /^\s*["']use client["']/m.test(readFileSync(p, "utf8")),
);
if (client.length > BUDGET.clientComponents)
  failures.push(`${client.length} client components > ${BUDGET.clientComponents}: ${client.join(", ")}`);

console.log(
  [
    `first-load JS: largest ${kb(worstJs.size)} (${worstJs.page}), budget ${kb(BUDGET.jsPerPage)}`,
    `HTML: home ${kb(gz(join(OUT, "index.html")))} of ${kb(BUDGET.htmlHome)}; largest other ${kb(worstHtml.size)} (${worstHtml.page}) of ${kb(BUDGET.htmlOther)}`,
    `CSS ${kb(css)} of ${kb(BUDGET.css)}; fonts ${kb(fonts)} of ${kb(BUDGET.fonts)}`,
    `client chunks scanned: ${chunks.length}, for ${needles.length} strings from results.json`,
    `client components: ${client.length} of ${BUDGET.clientComponents}`,
  ].join("\n"),
);
if (failures.length) {
  console.error(`\nBudget failures:\n- ${failures.join("\n- ")}`);
  process.exit(1);
}
