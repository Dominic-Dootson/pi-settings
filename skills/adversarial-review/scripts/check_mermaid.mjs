// Parse Mermaid diagrams with the real Mermaid parser (no rendering).
// Usage: node check_mermaid.mjs FILE...   (.mmd = one diagram; .md = every mermaid fence)
// A .md fence is ```mermaid or ~~~mermaid (LF or CRLF, trailing whitespace allowed).
// Prints OK/FAIL per diagram; a .md file with no mermaid blocks prints FAIL.
// Exit codes: 0 all parse, 1 a diagram failed or no blocks found,
//   2 usage error or unreadable input file, 3 cannot run (mermaid/jsdom import failed).
import fs from "node:fs";

function die(code, msg) {
  console.error(`check_mermaid: ${msg}`);
  process.exit(code);
}

const files = process.argv.slice(2);
if (files.length === 0) die(2, "usage: check_mermaid.sh FILE...");

const texts = new Map();
for (const path of files) {
  try {
    texts.set(path, fs.readFileSync(path, "utf8"));
  } catch (e) {
    die(2, `cannot read ${path}: ${e.code || e.message}`);
  }
}

let mermaid;
try {
  const { JSDOM } = await import("jsdom");
  const dom = new JSDOM("<!doctype html><html><body></body></html>");
  globalThis.window = dom.window;
  globalThis.document = dom.window.document;
  globalThis.DOMParser = dom.window.DOMParser;
  globalThis.Element = dom.window.Element;
  ({ default: mermaid } = await import("mermaid"));
  mermaid.initialize({ startOnLoad: false });
} catch (e) {
  die(3, `cannot load mermaid/jsdom: ${String(e.message || e).split("\n")[0]}`);
}

function diagrams(path) {
  const text = texts.get(path);
  if (!path.endsWith(".md")) return [[path, text]];
  const out = [];
  const re = /^(```|~~~)mermaid[ \t]*\r?\n([\s\S]*?)^\1[ \t]*\r?$/gm;
  let m, i = 0;
  while ((m = re.exec(text)) !== null) out.push([`${path}#${++i}`, m[2]]);
  return out;
}

let failed = 0;
for (const path of files) {
  const list = diagrams(path);
  if (list.length === 0) {
    failed++;
    console.log(`FAIL ${path}: no mermaid blocks found`);
    continue;
  }
  for (const [name, src] of list) {
    try {
      await mermaid.parse(src);
      console.log(`OK   ${name}`);
    } catch (e) {
      failed++;
      console.log(`FAIL ${name}: ${String(e.message || e).split("\n").slice(0, 3).join(" | ")}`);
    }
  }
}
process.exit(failed ? 1 : 0);
