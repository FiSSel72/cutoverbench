// Fails on a raw colour anywhere in the dashboard's code but the colour tokens
// (CLAUDE.md "Design code"; ADR-0012). Colours live in src/styles/tokens/_color.scss only;
// everything else reads --cb-* custom properties.
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";

const ROOTS = ["src/components", "src/app", "src/styles"];
const COLOUR_TOKENS = join("src", "styles", "tokens", "_color.scss");
const RAW = /#[0-9a-fA-F]{3,8}\b|\brgba?\(|\bhsla?\(|\boklch\(/;
const problems = [];

function walk(dir) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) walk(path);
    else if (/\.(tsx?|s?css)$/.test(name) && relative(".", path) !== COLOUR_TOKENS) {
      readFileSync(path, "utf8")
        .split("\n")
        .forEach((line, i) => {
          // drop link targets and ids ("#greek_vat", `/defects/#${key}`) and Sass interpolation
          // (#{$kind}) so only real colour values are tested
          const rest = line.replace(/(?:href|id)=(?:"[^"]*"|\{`[^`]*`\}|\{[^}]*\})/g, "").replace(/#\{[^}]*\}/g, "");
          if (RAW.test(rest)) problems.push(`${path}:${i + 1}: ${line.trim()}`);
        });
    }
  }
}

ROOTS.forEach(walk);
if (problems.length) {
  console.error(`Raw colours found; use a --cb-* token (${COLOUR_TOKENS}):\n` + problems.join("\n"));
  process.exit(1);
}
console.log(`lint:tokens: no raw colours in ${ROOTS.join(", ")} outside ${COLOUR_TOKENS}`);
