"""Wave 8: what the test suite needs that a clean clone does not carry.

`data/` is gitignored (it also holds local SQLite files), so the phase 3/5
provenance, regime, energy and blind-case suites depend on JSON artifacts that
only exist after a real run. This module names them, classifies why each one is
missing, and gives the pytest hooks in conftest.py a strict, auditable rule for
turning "the fixture is not here" into a stated skip instead of a red build.

Nothing here invents data. An artifact is only satisfied by a real producer run.
"""
from __future__ import annotations

import pathlib
import re
from dataclasses import dataclass
from typing import Iterable, List

ROOT = pathlib.Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
DATA = ROOT / "data"

FROZEN_JSON = "frozen_json"              # small provenance/ledger JSON, committable
RELEASE_GENERATED = "release_generated"  # regenerated per release by a script
EXTERNAL_DATASET = "external_dataset"    # licensed/measured data, never committed
BINARY_RUNTIME = "binary_runtime"        # needs a host binary (FMPy, terraform)

STANFORD_CSV = "data/external/stanford_vw_golf_thunderhill_2023_11.csv"

ARTIFACT_CLASSES = (FROZEN_JSON, RELEASE_GENERATED, EXTERNAL_DATASET, BINARY_RUNTIME)

_ARTIFACT_REASON = re.compile(
    r"(must exist"
    r"|Missing (?:required )?(?:deliverable|file|audit file|manifest|ledger|counterfactuals)"
    r"|Missing (?:historical case file: |blind validation \w+: )?\S*data/"
    r"|Artifact missing"
    r"|manifest missing"
    r"|FileNotFoundError"
    r"|No such file or directory"
    r"|dataset not found"
    r"|where False = (?:exists|is_file)\(\))",
    re.IGNORECASE,
)
_BINARY_REASON = re.compile(
    r"(FMPy|FMI_COSIMULATION|terraform|RuntimeUnavailableError"
    r"|kinematics_core extension is unavailable|Native C\+\+ [a-z ]*(?:solver|extension)[a-z ]* (?:required|not present|unavailable))",
    re.IGNORECASE,
)
_DATA_HINT = re.compile(r"(data/|\.json|\.csv|artifact|deliverable|ledger|manifest)", re.IGNORECASE)



# ─────────────────────────────────────────────────────────────────────────────
# Integrity guards are never silenceable.
#
# A guard whose purpose is to detect a frozen file moving must not be converted to a
# skip because the manifest it compares against is absent. That absence is the thing it
# exists to report, so the gate reports it as a failure naming the missing reference.
# ─────────────────────────────────────────────────────────────────────────────
_INTEGRITY_GUARD_RE = re.compile(
    r"(hash|hashes|pinned|integrity|immutab|untouched|unchanged|fingerprint)",
    re.IGNORECASE,
)


def is_integrity_guard(nodeid: str) -> bool:
    """True when the test exists to detect a frozen file moving."""
    if not nodeid:
        return False
    name = nodeid.rsplit("::", 1)[-1]
    return bool(_INTEGRITY_GUARD_RE.search(name))

def classify(reason: str):
    """Return the artifact class for a failure reason, or None for a real failure."""
    if not reason:
        return None
    if _BINARY_REASON.search(reason):
        return BINARY_RUNTIME
    if _ARTIFACT_REASON.search(reason) and _DATA_HINT.search(reason):
        return EXTERNAL_DATASET if "external" in reason.lower() else FROZEN_JSON
    return None


@dataclass(frozen=True)
class Artifact:
    path: str
    producer: str | None
    kind: str

    @property
    def exists(self) -> bool:
        return (ROOT / self.path).exists()

    @property
    def blocker(self) -> str:
        """Why this artifact cannot be produced from a clean clone, in one line."""
        if self.kind == EXTERNAL_DATASET:
            return "external dataset, never committed"
        if self.producer is None:
            return "no producer script in the repo"
        text = (ROOT / self.producer).read_text(encoding="utf-8", errors="ignore")
        if (ROOT / STANFORD_CSV).exists():
            return ""
        if "data/external" in text or "stanford_vw_golf" in text:
            return f"producer {self.producer} needs {STANFORD_CSV}, which is not in the repo (licence decision)"
        return ""

    @property
    def generatable(self) -> bool:
        return not self.blocker


def _producer_for(path: str):
    stem = pathlib.Path(path).stem
    match = re.match(r"(phase[0-9a-z]+)", stem)
    if not match:
        return None
    prefix = match.group(1)
    for script in sorted((ROOT / "scripts").glob("*.py")):
        if prefix in script.stem:
            return str(script.relative_to(ROOT))
    return None


def discover() -> List[Artifact]:
    """Scan the test suite for `data/...` paths it reads, so the list cannot rot."""
    seen: dict[str, Artifact] = {}
    # Two shapes: an explicit "data/..." path, or a bare phase artifact filename
    # that the module joins onto its own DATA directory.
    data_path = re.compile(r"""["']((?:/tmp/sl/)?data/[A-Za-z0-9_./-]+\.(?:json|csv|db))["']""")
    bare_name = re.compile(r"""["'](phase[0-9a-z_]+\.(?:json|csv))["']""")
    for test_file in TESTS.rglob("test_*.py"):
        text = test_file.read_text(encoding="utf-8", errors="ignore")
        found = list(data_path.findall(text)) + [f"data/{n}" for n in bare_name.findall(text)]
        for raw in found:
            rel = raw.replace("/tmp/sl/", "")
            if rel not in seen:
                kind = EXTERNAL_DATASET if rel.startswith("data/external/") else FROZEN_JSON
                seen[rel] = Artifact(path=rel, producer=_producer_for(rel), kind=kind)
    return sorted(seen.values(), key=lambda a: a.path)


def summary(artifacts: Iterable[Artifact]) -> dict:
    counts = {"present": 0, "missing": 0}
    for a in artifacts:
        counts["present" if a.exists else "missing"] += 1
    return counts
