#!/usr/bin/env python3
"""Audit every numeric assertion in tests/ for what its expected value actually rests on.

Run from the repo root:  python3 scripts/audit/numeric_assertions.py [--json]

DEFINITIONS (the whole audit is these four rules, applied mechanically)

  numeric assertion
      An assert that compares a computed expression against a numeric literal,
      against pytest.approx(<literal>), or against another computed expression.
      Tolerance literals inside approx(rel=/abs=) are not counted as expectations.
      unittest assertEqual/assertAlmostEqual/assertGreater/assertLess count too.

  grounded (tier A, counted)
      The expected value is reproduced outside the code under test, inside the test:
        computed   - a closed-form expression (math./np. call) or a name that says
                     it is derived (expected, analytic, closed_form, by_hand, ...)
        dataset    - loaded from a data file in the same test (read_csv, loadtxt, json.load)
        arithmetic - a plain arithmetic expression over inputs (p.a + p.b, 2 * m * g)
      Everything else is not counted as grounded, whatever a comment says.

  citation (tier B, reported separately, NOT counted)
      A named source (measured, NHTSA, ISO, SAE, Milliken, textbook, DOI, dataset,
      closed form, eigen, ...) appears in the test function or file. This is a claim,
      not a check: nothing verifies that the source produces that number, and the
      markers fire on docstring language as often as on a real reference.

  circular
      The expected value was produced by the code under test and nothing outside
      that code can produce it independently. Detected two ways:
        recorded-constant - the expected value is a module-level constant whose name
                            says it is a recording (BASELINE_*, GOLDEN_*, RECORDED_*,
                            PINNED_*), pinned at an exact tolerance
        golden-file       - a test whose function or path says "golden" compares a
                            fresh run against a stored record, with no literal in the
                            assert to ground
      A sha256 of a source file is not a numeric assertion about behaviour and is
      not counted here: it asserts that code text is unchanged, not that a number
      is right. See pre_phase4_3_hashes.json and tests/test_hygiene_wave66_followups.py.

  ungrounded
      A computed value compared to a literal with no computation, dataset or
      recording behind it: a band, a threshold, a semantic zero, or a config value.

Every count printed below is produced by this file alone, from the working tree.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TESTS = ROOT / "tests"

DERIV_NAMES = re.compile(
    r"^(expected|expect|analytic|analytical|theory|theoretical|ref|reference|"
    r"hand|by_hand|closed_form|closedform|exact|predicted|prediction|"
    r"ideal|nominal_ref|calc|calculated|derive|derived|solution|truth|benchmark_ref)",
    re.I,
)
DATA_LOAD = re.compile(r"read_csv|loadtxt|json\.load|from_csv|read_json|np\.genfromtxt", re.I)
MARKERS = re.compile(
    r"measured|nhtsa|stanford|\bkit\b|ku leuven|published|paper\b|doi\b|journal|"
    r"textbook|milliken|dixon|pacejka|analytic|closed[- ]form|\bexact\b|"
    r"hand[- ]calc|by hand|first[- ]principles|iso \d|sae |conservation|"
    r"energy balance|characteristic polynomial|eigen|richardson|"
    r"newton'?s|free[- ]body|derived from|derivation|theory|"
    r"measured on|dyno|rig test|track data|dataset",
    re.I,
)
RECORDING_NAME = re.compile(r"^(BASELINE|GOLDEN|RECORDED|PINNED)_", re.I)
STRUCTURAL = re.compile(
    r"\blen\(|\.shape|\.dtype|isnan|isinf|isnull|hasattr|is None|is not None|"
    r"isinstance\(|startswith|endswith|\.keys\(\)|in \[|== \[|!= \[|"
    r"status_code|returncode|n_samples|n_points|_count\b|\.count\b|tests_total|num_\w+\s*==|"
    r"\.ndim|\.size\b|\.empty\b|\.columns\b|\.index\b",
)
FORMULA_CALLS = re.compile(
    r"\b(math|np|numpy|cmath)\.(sqrt|pi|exp|log|sin|cos|tan|tanh|sinh|cosh|arctan|"
    r"arcsin|arccos|power|hypot|radians|degrees|abs|max|min|mean|sum|std)\b"
)


def is_num(n):
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool):
        return True
    if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.USub) and is_num(n.operand):
        return True
    return False


def num(n):
    if isinstance(n, ast.Constant):
        return n.value
    if isinstance(n, ast.UnaryOp):
        v = num(n.operand)
        return -v if v is not None else None
    return None


def is_approx(n):
    for x in ast.walk(n):
        if isinstance(x, ast.Attribute) and x.attr == "approx":
            return True
        if isinstance(x, ast.Name) and x.id == "approx":
            return True
    return False


def approx_expected(n, recordings=None):
    recordings = recordings or {}
    for x in ast.walk(n):
        if isinstance(x, ast.Call):
            fn = x.func
            name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
            if name == "approx" and x.args:
                if is_num(x.args[0]):
                    return num(x.args[0])
                if isinstance(x.args[0], ast.Name) and x.args[0].id in recordings:
                    return recordings[x.args[0].id]
    return None


def computed(n):
    for x in ast.walk(n):
        if isinstance(x, (ast.Call, ast.Subscript, ast.Attribute, ast.BinOp)):
            return True
    return False


def has_diff(n):
    for x in ast.walk(n):
        if isinstance(x, ast.BinOp) and isinstance(x.op, (ast.Sub, ast.Div)):
            return True
    return False


def seg(node, lines):
    try:
        s = ast.get_source_segment("\n".join(lines), node)
    except Exception:
        s = None
    return " ".join(s.split()) if s else ast.dump(node)[:120]


def module_recordings(tree):
    """Module-level numeric constants whose name says they are a recording."""
    out = {}
    for node in tree.body:
        if not isinstance(node, ast.Assign):
            continue
        for tgt in node.targets:
            if isinstance(tgt, ast.Name) and RECORDING_NAME.match(tgt.id) and is_num(node.value):
                out[tgt.id] = num(node.value)
    return out


def physics_file(tree, text):
    """True when the module imports suspensionlab.physics (strict, no interop/telemetry)."""
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.startswith("suspensionlab.physics"):
            return True
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name.startswith("suspensionlab.physics"):
                    return True
    return False


def non_assert_literals(func):
    """Numeric literals in the function outside any assert: the inputs it feeds."""
    out = set()

    def walk(node):
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.Assert):
                continue
            if isinstance(child, ast.Constant) and isinstance(child.value, (int, float)) \
                    and not isinstance(child.value, bool):
                out.add(float(child.value))
            elif isinstance(child, ast.UnaryOp) and isinstance(child.op, ast.USub) and is_num(child.operand):
                out.add(float(num(child)))
            walk(child)

    walk(func)
    return out


class FileScan(ast.NodeVisitor):
    def __init__(self, path, text):
        self.path = path
        self.text = text
        self.lines = text.split("\n")
        self.stack = []
        self.recs = []
        self.recordings = module_recordings(ast.parse(text))

    def visit_FunctionDef(self, node):
        self.stack.append(node)
        self.generic_visit(node)
        self.stack.pop()

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_ClassDef(self, node):
        self.stack.append(node)
        self.generic_visit(node)
        self.stack.pop()

    def visit_Assert(self, node):
        if self.stack and isinstance(self.stack[-1], (ast.FunctionDef, ast.AsyncFunctionDef)):
            self._record(node.test, node.lineno, self.stack[-1])
        self.generic_visit(node)

    def visit_Call(self, node):
        fn = node.func
        name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
        if name in ("assertEqual", "assertAlmostEqual", "assertGreater", "assertLess",
                    "assertGreaterEqual", "assertLessEqual") and len(node.args) >= 2:
            fake = ast.Compare(left=node.args[0], ops=[ast.Eq()], comparators=[node.args[1]])
            if self.stack and isinstance(self.stack[-1], (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._record(fake, node.lineno, self.stack[-1], kind=name)
        self.generic_visit(node)

    def _side_computed(self, node, func):
        """A side is a computed value if it is an expression, or a name this test assigned."""
        if computed(node):
            return True
        if isinstance(node, ast.Name):
            assigns = getattr(self, "_assign_cache", None)
            if assigns is None or assigns[0] is not func:
                assigns = (func, self._local_assigns(func))
                self._assign_cache = assigns
            return node.id in assigns[1]
        return False

    def _record(self, test, lineno, func, kind="assert"):
        if not isinstance(test, ast.Compare):
            if is_approx(test):
                exp = approx_expected(test, self.recordings)
                if exp is not None:
                    self._emit(lineno, func, "pinned", [exp], test, kind, approx=True)
            return
        ops = test.ops
        sides = [test.left] + list(test.comparators)
        roles = []
        for i, op in enumerate(ops):
            a, b = sides[i], sides[i + 1]
            if isinstance(op, (ast.Eq, ast.NotEq)):
                if is_num(b) and self._side_computed(a, func):
                    roles.append(("pinned", num(b), a))
                elif is_num(a) and self._side_computed(b, func):
                    roles.append(("pinned", num(a), b))
                elif is_approx(b) and self._side_computed(a, func):
                    e = approx_expected(b, self.recordings)
                    if e is not None:
                        roles.append(("pinned", e, a))
                    elif self._side_computed(b, func):
                        roles.append(("consistency", None, a))
                elif is_approx(a) and self._side_computed(b, func):
                    e = approx_expected(a, self.recordings)
                    if e is not None:
                        roles.append(("pinned", e, b))
                    elif self._side_computed(a, func):
                        roles.append(("consistency", None, b))
                elif self._side_computed(a, func) and self._side_computed(b, func):
                    roles.append(("consistency", None, a))
            else:
                if is_num(b) and self._side_computed(a, func):
                    roles.append(("bound" if has_diff(a) else "threshold", num(b), a))
                elif is_num(a) and self._side_computed(b, func):
                    roles.append(("bound" if has_diff(b) else "threshold", num(a), b))
        for role, lit, expr in roles:
            self._emit(lineno, func, role, [lit] if lit is not None else [], test, kind, expr=expr)

    def _local_assigns(self, func):
        """name -> the expression it is assigned from, inside this function."""
        out = {}
        for node in ast.walk(func):
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                out[node.targets[0].id] = node.value
            elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name) and node.value is not None:
                out[node.target.id] = node.value
        return out

    def _emit(self, lineno, func, role, lits, test, kind, approx=False, expr=None):
        body = "\n".join(self.lines[func.lineno - 1: func.end_lineno])
        body_lines = self.lines[func.lineno - 1: func.end_lineno]
        inputs = non_assert_literals(func)
        echoes = [l for l in lits if float(l) in inputs]
        names = {n.id for n in ast.walk(test) if isinstance(n, ast.Name)}
        src = seg(test, self.lines)
        expr_src = seg(expr, self.lines) if expr is not None else ""
        deriv_in_expr = bool(expr is not None and any(
            isinstance(n, ast.Name) and DERIV_NAMES.match(n.id) for n in ast.walk(expr)))
        # a bare name that this test computed from a formula two lines up is grounded too
        assigns = self._local_assigns(func)
        expr_from_formula = False
        seen = set()
        node = expr
        while isinstance(node, ast.Name) and node.id in assigns and node.id not in seen:
            seen.add(node.id)
            node = assigns[node.id]
            if FORMULA_CALLS.search(seg(node, self.lines)):
                expr_from_formula = True
                break
        self.recs.append({
            "file": str(self.path.relative_to(ROOT)),
            "func": func.name,
            "line": lineno,
            "kind": kind,
            "role": role,
            "literals": lits,
            "echo": bool(echoes) and len(echoes) == len(lits),
            "approx": approx,
            "src": src[:300],
            "func_body": body[:3000],
            "recorded_names": sorted(names & set(self.recordings)),
            "markers": sorted({m.group(0).lower() for m in MARKERS.finditer(body)}),
            "deriv_names": sorted({n.id for n in ast.walk(func) if isinstance(n, ast.Name) and DERIV_NAMES.match(n.id)}),
            "deriv_in_expr": deriv_in_expr,
            "expr_from_formula": expr_from_formula,
            "data_load": bool(DATA_LOAD.search(body)),
            "formula": bool(FORMULA_CALLS.search(expr_src)),
            "expr_src": expr_src[:200],
            "expr_is_name": isinstance(expr, ast.Name),
            "expr_is_binop": isinstance(expr, ast.BinOp),
            "expr_is_sub": isinstance(expr, (ast.Subscript, ast.Attribute)),
            "golden": bool({"old", "golden", "stored"} & names),
            "binop": isinstance(expr, ast.BinOp),
        })


def classify(rec):
    """One rule, applied in this order; the order is part of the definition."""
    if STRUCTURAL.search(rec["src"]):
        return "structural"
    if rec["recorded_names"] and rec["role"] in ("pinned", "bound"):
        return "circular"
    if rec["role"] == "consistency":
        return "circular" if rec["golden"] else "self-consistency"
    if rec["echo"]:
        return "echo"
    if rec["formula"] or rec["deriv_in_expr"] or rec["expr_from_formula"]:
        return "grounded-computed"
    if rec["data_load"] and rec["expr_is_sub"]:
        return "grounded-dataset"
    if rec["expr_is_binop"]:
        return "grounded-arithmetic"
    if rec["markers"]:
        return "citation"
    return "ungrounded"


TITLE = "# What the numeric assertions in this suite actually rest on"
DOC_HEADER = "Measured on"
BEGIN = "<!-- BEGIN GENERATED TABLE -->"
END = "<!-- END GENERATED TABLE -->"
# The buckets that are neither grounded nor structural: a named source nothing verifies, a value
# produced by the code under test, and a literal with nothing behind it.
CEILING_BUCKETS = ("citation", "circular", "ungrounded")
CEILING_RE = re.compile(r"ungrounded ceiling:\s*(\d+)")
ORDER = ("structural", "echo", "self-consistency", "grounded-computed",
         "grounded-dataset", "grounded-arithmetic", "citation", "circular", "ungrounded")


def render_table(recs, files, commit, date):
    """The generated part of the page: the bucket table and its footer."""
    c = Counter(r["cls"] for r in recs)
    out = [
        BEGIN,
        "",
        f"{DOC_HEADER} `{commit}` on {date} by `scripts/audit/numeric_assertions.py`.",
        "",
        "A grounded assertion is one whose expected value is reproduced outside the code",
        "under test, inside the test itself: a closed-form expression, a value loaded from a",
        "data file, or plain arithmetic over the inputs. Everything else is a band, a",
        "threshold, a recording, or a named source that nothing checks.",
        "",
        "| class | assertions |",
        "|---|---|",
    ]
    for k in ORDER:
        out.append(f"| {k} | {c.get(k, 0)} |")
    out += ["", f"Test files scanned: {files}. Total numeric assertions: {len(recs)}.", "", END]
    return "\n".join(out)


def ungrounded_counts(recs):
    """(counts by class, the total the declared ceiling governs)."""
    c = Counter(r["cls"] for r in recs)
    return c, sum(c.get(b, 0) for b in CEILING_BUCKETS)


def write_doc(recs, files, path, commit, date):
    """Regenerate the table and leave the declared ceiling, and the reason for it, alone."""
    p = Path(path)
    table = render_table(recs, files, commit, date)
    if not p.exists():
        p.write_text(TITLE + "\n\n" + table + "\n", encoding="utf-8")
        return
    text = p.read_text(encoding="utf-8")
    if BEGIN in text and END in text:
        head = text.split(BEGIN, 1)[0]
        tail = text.split(END, 1)[1]
        p.write_text(head + table + tail, encoding="utf-8")
        return
    p.write_text(text.rstrip() + "\n\n" + table + "\n", encoding="utf-8")


def _test_files():
    """The test files to scan: the ones git knows about.

    The scan used to walk the filesystem, so the number depended on whatever happened to be lying
    in the tree: a probe test someone left behind, a file from a half-finished run, or a copy of
    this scanner invoked from a different checkout (ROOT comes from this file's own location, not
    from the working directory). The same commit then measured differently in different worktrees.
    Reading the file list from git makes the count a property of the commit.
    """
    try:
        out = subprocess.run(["git", "ls-files", "-z", "--", "tests"], cwd=ROOT,
                             capture_output=True, text=True, check=True)
    except Exception as exc:  # git missing, or not a repository
        print(f"warning: cannot read the tracked file list ({exc}); the scan includes untracked "
              "files, so this count may not be reproducible from the commit alone")
        return sorted(TESTS.rglob("*.py"))
    paths = [ROOT / rel for rel in out.stdout.split("\0") if rel.endswith(".py")]
    return sorted(path for path in paths if path.is_file())


def _tally(recs):
    """The two numbers the delta gate compares, and where the ungrounded ones are."""
    c = Counter(r["cls"] for r in recs)
    u = sum(c.get(b, 0) for b in CEILING_BUCKETS)
    per_file = Counter(r["file"] for r in recs if r["cls"] in CEILING_BUCKETS)
    return {
        "ungrounded": u,
        "grounded": len(recs) - u,
        "buckets": {b: c.get(b, 0) for b in CEILING_BUCKETS},
        "per_file": dict(per_file),
    }


def delta_verdict(head, base, ceiling):
    """The three clauses of the gate, as arithmetic, so they can be tested without a repo.

    1. ungrounded may not rise above the merge base,
    2. grounded may not fall below it, which is what stops a branch buying room by deleting
       a grounded assertion to make space for an ungrounded one,
    3. the documented ceiling must equal what the branch measures, so the ratchet tightens in
       the same PR that lowers the count instead of relying on someone remembering to.
    """
    fails = []
    if head["ungrounded"] > base["ungrounded"]:
        fails.append(("ungrounded", head["ungrounded"] - base["ungrounded"],
                      f"ungrounded assertions rose by {head['ungrounded'] - base['ungrounded']} "
                      f"above the merge base ({base['ungrounded']} -> {head['ungrounded']})"))
    if head["grounded"] < base["grounded"]:
        fails.append(("grounded", base["grounded"] - head["grounded"],
                      f"grounded assertions fell by {base['grounded'] - head['grounded']} "
                      f"({base['grounded']} -> {head['grounded']}); a new ungrounded assertion "
                      "cannot be paid for by deleting one that was grounded"))
    if ceiling != head["ungrounded"]:
        direction = "behind" if ceiling > head["ungrounded"] else "ahead of"
        fails.append(("ceiling", abs(ceiling - head["ungrounded"]),
                      f"the documented ceiling {ceiling} is {direction} the tree's "
                      f"{head['ungrounded']} by {abs(ceiling - head['ungrounded'])}; "
                      "update the number in the same PR that moved it"))
    return fails


def check_ceiling_delta(recs, path, base_ref):
    """The delta gate: this branch may not make the traceability debt worse than its base."""
    p = Path(path)
    if not p.exists():
        print(f"{path} is missing; it has to declare the ceiling")
        return False
    m = CEILING_RE.search(p.read_text(encoding="utf-8"))
    if not m:
        print(f"{path} has no parseable 'ungrounded ceiling: N' line, so the check cannot run")
        return False
    ceiling = int(m.group(1))

    base_sha = subprocess.run(["git", "merge-base", "HEAD", base_ref], cwd=ROOT,
                              capture_output=True, text=True)
    if base_sha.returncode != 0:
        print(f"cannot resolve the merge base with {base_ref}: {base_sha.stderr.strip()}")
        return False
    base_sha = base_sha.stdout.strip()

    with tempfile.TemporaryDirectory() as tmp:
        wt = os.path.join(tmp, "base")
        add = subprocess.run(["git", "worktree", "add", "--detach", wt, base_sha],
                             cwd=ROOT, capture_output=True, text=True)
        if add.returncode != 0:
            print(f"cannot read the merge base tree: {add.stderr.strip()}")
            return False
        # Run this branch's scanner over the base tree, so both sides are measured by the same
        # rules. The base tree's own copy may predate the flag.
        import shutil
        shutil.copy(Path(__file__).resolve(),
                    os.path.join(wt, "scripts", "audit", "numeric_assertions.py"))
        try:
            out = subprocess.run([sys.executable, os.path.join(wt, "scripts", "audit",
                                                               "numeric_assertions.py"),
                                  "--tally-json"], cwd=wt, capture_output=True, text=True)
            if out.returncode != 0:
                print(f"the base tree's scanner failed: {out.stderr.strip()}")
                return False
            base = json.loads(out.stdout)
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", wt], cwd=ROOT,
                           capture_output=True, text=True)

    head = _tally(recs)
    fails = delta_verdict(head, base, ceiling)
    parts = ", ".join(f"{b} {head['buckets'][b]}" for b in CEILING_BUCKETS)
    print(f"delta gate against merge base {base_sha[:12]} ({base_ref})")
    print(f"  base: ungrounded {base['ungrounded']}, grounded {base['grounded']}")
    print(f"  head: ungrounded {head['ungrounded']} ({parts}), grounded {head['grounded']}")
    print(f"  declared ceiling: {ceiling}")
    if fails:
        for _, _, message in fails:
            print(f"  FAIL: {message}")
        rose = {f: n for f, n in head["per_file"].items() if n > base["per_file"].get(f, 0)}
        if rose:
            print("  files that gained ungrounded assertions:")
            for f, n in sorted(rose.items(), key=lambda kv: -kv[1]):
                print(f"    {f}: {base['per_file'].get(f, 0)} -> {n}")
        return False
    print("  all three clauses hold: no rise above the base, no grounded assertion lost, "
          "and the ceiling matches the tree")
    return True


def check_ceiling(recs, path):
    """True when the tree's ungrounded count is inside the ceiling the page declares.

    A stale table is not a failure: the table is what people read, the ceiling is what has to be
    true. Only a tree that exceeds its own declared ceiling fails, and it says by how much and of
    which buckets, so the message names the work rather than the file that happened to change.
    """
    p = Path(path)
    if not p.exists():
        print(f"{path} is missing; it has to declare the ceiling")
        return False
    m = CEILING_RE.search(p.read_text(encoding="utf-8"))
    if not m:
        print(f"{path} has no parseable 'ungrounded ceiling: N' line, so the check cannot run")
        return False
    ceiling = int(m.group(1))
    c, total = ungrounded_counts(recs)
    parts = ", ".join(f"{b} {c.get(b, 0)}" for b in CEILING_BUCKETS)
    if total > ceiling:
        print(f"{path}: {total} assertions are neither grounded nor structural, which is "
              f"{total - ceiling} over the declared ceiling of {ceiling}.")
        print(f"  {parts} = {total}")
        print("  An assertion with nothing behind it needs a real expectation, or a written reason "
              "next to the ceiling in this file.")
        return False
    print(f"{path}: {total} assertions neither grounded nor structural ({parts}) "
          f"against a ceiling of {ceiling}.")
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true", help="dump every record")
    ap.add_argument("--write-doc", metavar="PATH", help="regenerate the committed bucket table")
    ap.add_argument("--check-ceiling", metavar="PATH",
                    help="fail when the tree exceeds the ceiling that page declares")
    ap.add_argument("--check-ceiling-delta", nargs=2, metavar=("PATH", "BASE_REF"),
                    help="fail when this branch makes the count worse than its merge base, or "
                         "leaves the declared ceiling stale")
    ap.add_argument("--tally-json", action="store_true",
                    help="print only the gate's two numbers, for the delta check's base run")
    args = ap.parse_args()

    recs = []
    files = 0
    phys_files = set()
    for p in _test_files():
        try:
            text = p.read_text(encoding="utf-8-sig", errors="replace")
            tree = ast.parse(text)
        except SyntaxError:
            continue
        files += 1
        fs = FileScan(p, text)
        fs.visit(tree)
        if physics_file(tree, text):
            phys_files.add(str(p.relative_to(ROOT)))
        recs += fs.recs

    for r in recs:
        r["cls"] = classify(r)
        r["physics"] = r["file"] in phys_files

    if args.tally_json:
        # The delta gate's base run needs the two numbers and nothing else on stdout.
        print(json.dumps(_tally(recs)))
        return 0

    if args.json:
        json.dump(recs, open("/tmp/numeric_assertions.json", "w"), indent=1)

    if args.check_ceiling_delta:
        path, base_ref = args.check_ceiling_delta
        if not check_ceiling_delta(recs, path, base_ref):
            raise SystemExit(1)
        return 0

    if args.write_doc or args.check_ceiling:
        import subprocess
        from datetime import datetime, timezone
        try:
            commit = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                                    capture_output=True, text=True).stdout.strip() or "unknown"
        except Exception:
            commit = "unknown"
        date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if args.write_doc:
            write_doc(recs, files, args.write_doc, commit, date)
            print(f"wrote {args.write_doc}")
        if args.check_ceiling and not check_ceiling(recs, args.check_ceiling):
            raise SystemExit(1)

    phys = [r for r in recs if r["physics"]]
    c = Counter(r["cls"] for r in recs)
    cp = Counter(r["cls"] for r in phys)

    print(f"tree scanned                  {ROOT}")
    print(f"test files scanned            {files}")
    print(f"files importing physics       {len(phys_files)}")
    print(f"numeric assertions, all       {len(recs)}")
    print(f"  in physics files            {len(phys)}")
    print()
    print(f"  {'class':22s} {'all':>5s} {'physics':>8s}")
    for k in ("structural", "echo", "self-consistency", "grounded-computed",
              "grounded-dataset", "grounded-arithmetic", "citation", "circular", "ungrounded"):
        print(f"  {k:22s} {c.get(k,0):5d} {cp.get(k,0):8d}")
    print()
    circ = [x for x in recs if x["cls"] == "circular"]
    print(f"circular: {len(circ)} assertions in {len({x['file'] for x in circ})} tests")
    print("circular, named:")
    for r in [x for x in phys if x["cls"] == "circular"]:
        lit = r["literals"][0] if r["literals"] else "stored record"
        print(f"  {r['file']}:{r['line']}  {r['func']}  ->  {lit}   ({r['src'][:70]})")
    print()
    print("ungrounded by shape (machine-tagged):")
    shape = defaultdict(int)
    for r in phys:
        if r["cls"] != "ungrounded":
            continue
        s = r["src"]
        if r["role"] == "bound":
            key = "difference band" if "abs(" in s else "range band"
        elif r["literals"] and r["literals"][0] in (0, 0.0):
            key = "semantic zero"
        elif r["role"] == "threshold":
            key = "one-sided threshold"
        else:
            key = "pinned literal"
        shape[key] += 1
    for k, v in sorted(shape.items(), key=lambda kv: -kv[1]):
        print(f"  {k:22s} {v:5d}")


if __name__ == "__main__":
    main()
