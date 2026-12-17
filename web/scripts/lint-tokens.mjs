// Fails on a raw colour in components or routes (CLAUDE.md "Design code"; ADR-0007).
// Colours live in src/styles/tokens.css only; components use base.css classes or token utilities.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

const ROOTS = ["src/components", "src/app"];
const RAW = /#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(|\boklch\(/;
const problems = [];

function walk(dir) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path);
    else if (/\.(tsx?|css)$/.test(name)) {
      readFileSync(path, "utf8")
        .split("\n")
        .forEach((line, i) => {
          // drop link targets and ids ("#greek_vat", `/defects/#${key}`) so only real colour values are tested
          const rest = line.replace(/(?:href|id)=(?:"[^"]*"|\{`[^`]*`\}|\{[^}]*\})/g, "");
          if (RAW.test(rest)) problems.push(`${path}:${i + 1}: ${line.trim()}`);
        });
    }
  }
}

ROOTS.forEach(walk);
if (problems.length) {
  console.error("Raw colours found; use tokens (src/styles/tokens.css):\n" + problems.join("\n"));
  process.exit(1);
}
console.log(`lint:tokens: no raw colours in ${ROOTS.join(", ")}`);
