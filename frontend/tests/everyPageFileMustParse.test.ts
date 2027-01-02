/**
 * Every page and layout file must at least parse.
 *
 * On 17 December a merged commit put an import inside a multi-line import statement in
 * app/kinematics/page.tsx. The page did not parse, the full suite reported 221 files and 1816
 * tests passed, and the studio build failed while the API deployed - so master sat ahead of
 * production. The tests that cover that page read it as *text*; a file that does not parse
 * satisfies them, which is why the suite was green.
 *
 * This closes that hole without importing anything: the TypeScript parser is run over every
 * page, layout and lib module, and a syntactic error fails here. There is no allowlist, because
 * parsing does not need a browser, a database or a network - if a file cannot be parsed, nothing
 * else about it can be true.
 */
import { describe, expect, it } from "vitest";
import fs from "node:fs";
import path from "node:path";
import ts from "typescript";

const root = path.resolve(import.meta.dirname, "..");

function walk(dir: string, out: string[] = []): string[] {
  for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
    if (entry.name === "node_modules" || entry.name.startsWith(".")) continue;
    const full = path.join(dir, entry.name);
    if (entry.isDirectory()) walk(full, out);
    else if (/\.(ts|tsx)$/.test(entry.name) && !/\.d\.ts$/.test(entry.name)) out.push(full);
  }
  return out;
}

const FILES = [
  ...walk(path.join(root, "app")),
  ...walk(path.join(root, "components")),
  ...walk(path.join(root, "lib")),
  ...walk(path.join(root, "contexts")),
].sort();

describe("every source file the app ships parses", () => {
  it("finds the files it is supposed to be checking", () => {
    // A guard that silently checks nothing is worse than no guard.
    expect(FILES.length).toBeGreaterThan(150);
  });

  // The parse below runs over every page, layout and lib module, so its cost grows with the tree
  // by design. A 737-line addition to that tree pushed it past vitest's 5 s default and failed
  // the guard on time rather than on a syntax error, which says nothing about the files. The
  // timeout is the only thing raised here; the assertion and what it covers are untouched.
  it("has no syntactic error in any of them", () => {
    const failures: string[] = [];
    for (const file of FILES) {
      const source = fs.readFileSync(file, "utf8");
      const result = ts.transpileModule(source, {
        fileName: file,
        reportDiagnostics: true,
        compilerOptions: { jsx: ts.JsxEmit.Preserve, target: ts.ScriptTarget.ES2020, module: ts.ModuleKind.ESNext },
      });
      for (const diagnostic of result.diagnostics ?? []) {
        if (diagnostic.category !== ts.DiagnosticCategory.Error) continue;
        const { line, character } = diagnostic.file
          ? diagnostic.file.getLineAndCharacterOfPosition(diagnostic.start ?? 0)
          : { line: 0, character: 0 };
        failures.push(
          `${path.relative(root, file)}:${line + 1}:${character + 1} ${ts.flattenDiagnosticMessageText(diagnostic.messageText, " ")}`,
        );
      }
    }
    expect(failures).toEqual([]);
  }, 20_000);
});
