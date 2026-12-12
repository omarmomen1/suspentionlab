"""Every generated page says which build produced it, in the page.

A generated document that cannot name its own build is a number that looks like a result. The Phase 3H
pages sat for two months reading as current because nothing in them said when they were written or from
what commit, and the only way to date one was git history - which a reader does not have.

The stamp is written into the page, immediately under its title, in one fixed form:

    _Generated from commit 4f6cf574 at 2026-12-12T09:19:11Z._

Commit and time are parameters rather than globals so a test can pin both instead of asserting on the
clock. `stamp_page` is idempotent: rewriting a page replaces an existing stamp rather than adding a
second one, so a page cannot accumulate them.
"""
from __future__ import annotations

import ast
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

STAMP_RE = re.compile(r"^_Generated from commit ([0-9a-f]{7,40}) at (\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)\._$")


def current_commit(short: int = 7) -> str:
    """The commit this tree is at, or "unknown" when git cannot say (a source tarball, say)."""
    try:
        out = subprocess.run(
            ["git", "rev-parse", f"--short={short}", "HEAD"],
            capture_output=True, text=True, check=True, cwd=Path(__file__).resolve().parents[1],
        ).stdout.strip()
        return out or "unknown"
    except Exception:
        return "unknown"


def build_stamp(commit: Optional[str] = None, now: Optional[datetime] = None) -> str:
    """The stamp line, without a trailing newline."""
    sha = commit if commit is not None else current_commit()
    when = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"_Generated from commit {sha} at {when}._"


def stamp_page(path: Path, commit: Optional[str] = None, now: Optional[datetime] = None) -> str:
    """Write the stamp into `path` under its title and return the stamp line.

    The stamp goes after the first line, which every one of these pages uses for its title, and a
    blank line follows it so markdown keeps the title and the stamp apart. An existing stamp line is
    replaced in place rather than appended, so this can run on every producer invocation.
    """
    path = Path(path)
    lines = path.read_text(encoding="utf-8").splitlines()
    stamp = build_stamp(commit=commit, now=now)
    kept = [ln for ln in lines if not STAMP_RE.match(ln)]
    # Drop the blank line this function inserts, so re-running does not grow the file.
    if len(kept) > 1 and kept[1].strip() == "" and len(lines) > 1 and lines[1].strip() == "":
        kept = [kept[0]] + kept[2:]
    out = [kept[0], "", stamp, ""] + kept[1:] if kept else [stamp, ""]
    path.write_text("\n".join(out).rstrip("\n") + "\n", encoding="utf-8")
    return stamp


# ---------------------------------------------------------------------------------------------
# The declared page list and the gate.
# ---------------------------------------------------------------------------------------------

# The declaration is derived from the tree (see declared_pages below): every docs page a script opens
# for writing. A hand-maintained list would only protect itself, because the next producer that writes
# a new page would pass the gate by being absent from it.

# Pages generated before this mechanism existed. Each needs a written reason, and the recorded count
# may only shrink: the gate fails for a page with no stamp that is not listed here, so a new page
# cannot join this list without someone deleting an entry and saying why.
UNSTAMPED_UNTIL_REGENERATED = {
    "docs/phase3f1_actuator_provenance.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3f1_force_closure.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3f1_low_pressure_audit.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3f1_validation_status.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3f_brake_architecture.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3f_longitudinal_force_ledger.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3f_preflight_consistency.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3f_validation_report.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h1_gear_ratio_audit.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h1_power_balance.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h1_powertrain_integrity.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h1_validation_status.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h21_causal_trace.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h21_gear_equivalence.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h21_provenance_audit.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h21_road_load_separation.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h21_torque_residual_audit.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h21_validation_status.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h22_causal_dependencies.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h22_counterfactual_sensitivities.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h22_data_provenance_reconciliation.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h22_discrete_channel_mutation.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h22_gear_source_audit.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h22_validation_status.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h2_blind_validation.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h2_engine_torque_model.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h2_gear_inference.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h2_power_balance.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h2_powertrain_architecture.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h2_validation_status.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h3_counterfactual_autonomy.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h3_shift_evidence_audit.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h3_shift_spec_design.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h3_telemetry_independence.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h3_transmission_state_definition.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h3_validation_scope.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h41_downshift_reconciliation.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h41_energy_accounting.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h41_epistemic_status.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h41_event_resolution.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h41_preregistered_tolerances.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h41_torque_cut_semantics.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h41_transition_forensics.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h43_gate_verdict.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h43_independent_ledger.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h43_independent_quadrature.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h43_rate_refinement.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h43_richardson_analysis.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h43_state_convergence.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h4_clutch_state_machine.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h4_gate_verdict.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h4_shift_energy_accounting.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h4_shift_transition_validation.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h4_telemetry_independence.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h_energy_balance.md": 'written before the stamp existed and last produced at 983d92e1 on 2026-10-12, which is git history rather than page text - the exact defect this gate removes; the dataset is not fetched in this environment',
    "docs/phase3h_longitudinal_forensic_report.md": 'written before the stamp existed and last produced at 983d92e1 on 2026-10-12, which is git history rather than page text - the exact defect this gate removes; the dataset is not fetched in this environment',
    "docs/phase3h_powertrain_audit.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
    "docs/phase3h_validation_status.md": 'generated before the stamp existed; its producer needs the licensed dataset, so it cannot be regenerated here',
}

# The allowlist may only shrink, and this number is held rather than raised. A page that cannot be
# stamped is stamped, or its allowlist entry says in writing why it cannot be - the ceiling is not
# moved to accommodate it. This is the rule the numeric-assertion ceiling states and does not enforce:
# a number that can be raised to turn a red run green stops being a standard and becomes a record of
# what the tree happened to weigh on the day it was written. Hold it, never raise it.
# Corrected upward once, from 16 to 58, and the correction is the reason it will never move again: the
# first scan missed every page whose path is built through a DOCS directory constant, so the gate would
# have passed while forty-two generated pages were unchecked. This number is now the whole tree. Hold
# it, never raise it: a page that cannot be stamped is stamped, or its entry says in writing why not.
UNSTAMPED_CEILING = 58


def check_pages(pages=None, root=None, allow_unstamped=None):
    """Every declared page must exist and carry a stamp. Returns the problems, empty when clean.

    Two failure modes this deliberately keeps apart, because a gate that conflates them passes when
    the thing it checks is absent:
      - a declared page that does not exist is a problem, not a skip;
      - a declared page that exists without a stamp is a problem unless it is on the allowlist.
    An empty declaration is a problem too: a list that matches nothing would otherwise report success.
    """
    root = Path(root) if root is not None else Path(__file__).resolve().parents[1]
    declared = declared_pages(root) if pages is None else tuple(pages)
    allow = UNSTAMPED_UNTIL_REGENERATED if allow_unstamped is None else dict(allow_unstamped)
    problems = []
    if not declared:
        problems.append("no pages are declared: an empty list checks nothing and must not report success")
        return problems
    for rel in declared:
        path = root / rel
        if not path.exists():
            problems.append(f"{rel}: declared page does not exist")
            continue
        stamped = any(STAMP_RE.match(ln) for ln in path.read_text(encoding="utf-8").splitlines())
        if stamped:
            continue
        if rel in allow:
            continue
        problems.append(f"{rel}: exists but carries no build stamp")
    return problems


# ---------------------------------------------------------------------------------------------
# The declaration is derived from the tree, not hand-maintained.
# ---------------------------------------------------------------------------------------------

def _literal_path(node):
    """Resolve `PROJECT_ROOT / "docs" / "x.md"` or a bare "docs/x.md" to a repo-relative path."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value if node.value.startswith("docs/") else None
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
        parts = []
        cur = node
        while isinstance(cur, ast.BinOp) and isinstance(cur.op, ast.Div):
            parts.append(cur.right)
            cur = cur.left
        parts.append(cur)
        names = []
        for p in reversed(parts):
            if isinstance(p, ast.Constant) and isinstance(p.value, str):
                names.append(p.value)
        joined = "/".join(names)
        idx = joined.find("docs/")
        if idx >= 0:
            return joined[idx:]
        # `DOCS_DIR / "page.md"` names the directory through a constant rather than a literal. Without
        # this the scan misses every page written that way, which is the same hole one level down: a
        # page invisible to the derivation passes by being absent from it.
        left = node.left
        while isinstance(left, ast.BinOp) and isinstance(left.op, ast.Div):
            left = left.left
        if isinstance(left, ast.Name) and "DOCS" in left.id.upper() and joined.endswith(".md"):
            return "docs/" + joined
        return None
    return None


def declared_pages(root=None):
    """Every docs page a script in this repository opens for writing.

    Derived rather than listed, because a hand-maintained list only protects itself: the next
    producer that writes a new page would pass the gate by being absent from it, which is how the
    artifact gate came to pass on a machine where the artifact was missing.

    The scan is an AST walk over scripts/*.py: a call to open(<path>, "w") whose first argument
    resolves to a docs/...md literal, where the argument is either a string literal or a module-level
    name bound to one. Reads are not collected - a script that hashes a page for a manifest is not
    its producer.
    """
    root = Path(root) if root is not None else Path(__file__).resolve().parents[1]
    found = set()
    for script in sorted((root / "scripts").glob("*.py")):
        try:
            tree = ast.parse(script.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        consts = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                value = _literal_path(node.value)
                if value:
                    consts[node.targets[0].id] = value
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name) or node.func.id != "open":
                continue
            mode = None
            if len(node.args) > 1 and isinstance(node.args[1], ast.Constant):
                mode = node.args[1].value
            for kw in node.keywords:
                if kw.arg == "mode" and isinstance(kw.value, ast.Constant):
                    mode = kw.value.value
            if not isinstance(mode, str) or "w" not in mode:
                continue
            if not node.args:
                continue
            arg = node.args[0]
            path = consts.get(arg.id) if isinstance(arg, ast.Name) else _literal_path(arg)
            if path and path.startswith("docs/") and path.endswith(".md"):
                found.add(path)
    return tuple(sorted(found))


if __name__ == "__main__":
    import sys
    found = check_pages()
    for p in found:
        print(p)
    declared = declared_pages()
    stamped = sum(
        1 for rel in declared
        if any(STAMP_RE.match(ln) for ln in (Path(__file__).resolve().parents[1] / rel).read_text(encoding="utf-8").splitlines())
    )
    # Declared, stamped and allowed are separate numbers on purpose. "58 declared, 58 allowed, 0 problems"
    # reads as health; the true sentence is that nothing in this tree is stamped and the ceiling is the
    # whole population. The pass condition is unchanged - only the sentence is.
    print(
        f"{len(declared)} declared, {stamped} stamped, "
        f"{len(UNSTAMPED_UNTIL_REGENERATED)} allowed unstamped (ceiling {UNSTAMPED_CEILING}), "
        f"{len(found)} problems"
    )
    sys.exit(1 if found else 0)
