// Symbols of TS, TSX, JS and CSS files for spec_verify_citations.py, which hashes Python with
// `ast` itself. Run from the project root: `node spec_verify_symbols.mjs <path>...` prints
// {"<path>": [[key, first line, last line, hash], ...] | null}; null means "hash the whole file".
// Scripts are parsed with the project's own Vite (parseSync, oxc), so a project without Vite in
// node_modules gets whole-file hashes for them. Every top-level statement, function body statement
// or CSS rule is compared by AST or normalized text, so comments and formatting do not count.

import { createHash } from "node:crypto";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { pathToFileURL } from "node:url";

const PARSED = /\.(?:tsx?|mjs|js|jsx)$/;
// The AST hash ignores positions and how a literal was spelled (quotes, escapes).
const IGNORED_KEYS = new Set(["start", "end", "range", "loc", "raw"]);

const shortHash = (text) => createHash("sha256").update(text).digest("hex").slice(0, 12);
const collapse = (text) => text.split(/\s+/).filter(Boolean).join(" ");

async function projectParser() {
  try {
    const vite = createRequire(join(process.cwd(), "package.json")).resolve("vite");
    return (await import(pathToFileURL(vite).href)).parseSync ?? null;
  } catch {
    return null;
  }
}

function lineOf(source) {
  const starts = [0];
  for (let index = 0; index < source.length; index += 1) {
    if (source[index] === "\n") starts.push(index + 1);
  }
  return (offset) => {
    let low = 0;
    let high = starts.length - 1;
    while (low < high) {
      const middle = (low + high + 1) >> 1;
      if (starts[middle] <= offset) low = middle;
      else high = middle - 1;
    }
    return low + 1;
  };
}

const astHash = (node) =>
  shortHash(
    JSON.stringify(node, (key, value) => {
      if (IGNORED_KEYS.has(key)) return undefined;
      // JSX text is re-indented by formatting; React drops whitespace that spans lines.
      if (key === "children" && Array.isArray(value)) {
        return value.filter((child) => !(child?.type === "JSXText" && /^\s*\n\s*$/.test(child.value)));
      }
      if (value && value.type === "JSXText") return { type: "JSXText", value: collapse(value.value) };
      return value;
    }),
  );

/** A name that survives the statement moving: what it declares, or its own hash. */
function statementKey(statement, source) {
  const declared = statement.declaration ?? statement;
  if (declared.type === "VariableDeclaration") {
    return "=" + declared.declarations.map((part) => collapse(source.slice(part.id.start, part.id.end))).join(",");
  }
  if (declared.id?.name) return declared.id.name;
  return "@" + astHash(statement);
}

/** The function a top-level statement declares, if any: `function F` or `const F = () => {}`. */
function declaredFunction(statement) {
  const declared = statement.declaration ?? statement;
  if (declared.type === "FunctionDeclaration") return declared;
  if (declared.type === "VariableDeclaration" && declared.declarations.length === 1) {
    const init = declared.declarations[0].init;
    if (init && /^(ArrowFunctionExpression|FunctionExpression)$/.test(init.type)) return init;
  }
  return null;
}

function scriptSymbols(parseSync, path, source) {
  const { program, errors } = parseSync(path, source, { preserveParens: false });
  if (errors.length) return null;
  const line = lineOf(source);
  const symbols = [];
  for (const statement of program.body) {
    const key = statementKey(statement, source);
    const fn = declaredFunction(statement);
    if (!fn || fn.body?.type !== "BlockStatement") {
      symbols.push([key, line(statement.start), line(statement.end), astHash(statement)]);
      continue;
    }
    // A component or helper: each body statement is its own symbol, like a class's methods.
    for (const inner of fn.body.body) {
      symbols.push([`${key}.${statementKey(inner, source)}`, line(inner.start), line(inner.end), astHash(inner)]);
    }
    // The function's own lines: its name, parameters and types; not its body.
    const body = fn.body;
    fn.body = null;
    symbols.push([key, line(statement.start), line(statement.end), astHash(statement)]);
    fn.body = body;
  }
  return symbols;
}

/** Each top-level rule or at-rule; a selector that repeats gets `#2`, `#3`. */
function cssSymbols(source) {
  const text = source.replace(/\/\*[\s\S]*?\*\//g, (comment) => comment.replace(/[^\n]/g, " "));
  const line = lineOf(text);
  const symbols = [];
  const seen = new Map();
  let depth = 0;
  let start = -1;
  for (let index = 0; index < text.length; index += 1) {
    const character = text[index];
    if (start === -1 && depth === 0 && /\S/.test(character)) start = index;
    if (character === "{") depth += 1;
    if (character === "}") depth -= 1;
    if (start !== -1 && depth === 0 && (character === "}" || character === ";")) {
      const rule = text.slice(start, index + 1);
      const prelude = collapse(rule.split(/[{;]/)[0]);
      const count = (seen.get(prelude) ?? 0) + 1;
      seen.set(prelude, count);
      const normalized = collapse(rule).replace(/\s*([{}:;,>])\s*/g, "$1").replace(/;}/g, "}");
      symbols.push([count > 1 ? `${prelude}#${count}` : prelude, line(start), line(index), shortHash(normalized)]);
      start = -1;
    }
  }
  return symbols;
}

const paths = process.argv.slice(2);
const parseSync = paths.some((path) => PARSED.test(path)) ? await projectParser() : null;
const result = {};
for (const path of paths) {
  const source = readFileSync(path, "utf8");
  if (path.endsWith(".css")) result[path] = cssSymbols(source);
  else if (PARSED.test(path) && parseSync) result[path] = scriptSymbols(parseSync, path, source);
  else result[path] = null;
}
process.stdout.write(JSON.stringify(result));
