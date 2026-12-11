"""Wave 8: what the test suite needs that a clean clone does not carry.

`data/` is gitignored (it also holds local SQLite files), so the phase 3/5
provenance, regime, energy and blind-case suites depend on JSON artifacts that
only exist after a real run. This module names them, classifies why each one is
missing, and gives the pytest hooks in conftest.py a strict, auditable rule for
turning "the fixture is not here" into a stated skip instead of a red build.

Nothing here invents data. An artifact is only satisfied by a real producer run.
"""
from __future__ import annotations

import os
import pathlib
import re
from dataclasses import dataclass
from typing import Iterable, List

ROOT = pathlib.Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
SRC = ROOT / "src"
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


LEDGER = TESTS / "unproven_artifacts.json"

# Why a declared artifact is unprovable. Computed from the repo, never typed in by hand.
LICENSED = "licensed_dataset"      # a producer exists but needs the Stanford CSV, or it is the CSV
NO_PRODUCER = "no_producer"        # nothing in the repo can generate it

_PATH = re.compile(r"((?:[A-Za-z0-9_.~/-]*?/)?(?:data/)?[A-Za-z0-9_.-]+\.(?:json|csv|db))")


def named_paths(reason: str, declared: dict | None = None) -> List[str]:
    """Repo-relative `data/...` paths a failure message names.

    A bare `phase*.json` mention resolves under `data/` only when the ledger declares that exact
    path. A name on its own is not evidence of a `data/` artifact: a traceback line such as
    `PROJECT_ROOT / "docs" / "phase3o_preregistration_manifest.json"` mentions the bare filename,
    and inventing `data/phase3o_preregistration_manifest.json` from it would fail the run for a
    file that never existed anywhere. The gate may not fabricate the evidence it then judges.
    """
    known = declared if declared is not None else {}
    out: List[str] = []
    for raw in _PATH.findall(reason or ""):
        raw = raw.replace("\\", "/")
        if "data/" in raw:
            rel = "data/" + raw.split("data/", 1)[1]
        elif "/" not in raw and raw.startswith("phase") and ("data/" + raw) in known:
            rel = "data/" + raw
        else:
            continue
        if rel not in out:
            out.append(rel)
    return out


def load_ledger(path: pathlib.Path = LEDGER) -> dict:
    import json
    return json.loads(path.read_text(encoding="utf-8"))


def judge(reason: str, root: pathlib.Path = ROOT, ledger: dict | None = None):
    """Decide whether a failure may become a named skip. Returns (kind, why) or None (a real failure).

    A failure is only ever turned into a skip when ALL of these hold:
      * its message is an artifact message (or a missing host binary),
      * it names at least one artifact path (a bare name counts only when declared),
      * every artifact it names is ABSENT on disk,
      * every artifact it names is on the declared unprovable list.
    If a named artifact exists, the guard ran against it and the failure stands. If the message
    names nothing, or names something undeclared, it stands. The default is red.
    """
    if not reason:
        return None
    if _BINARY_REASON.search(reason):
        return BINARY_RUNTIME, "host binary missing"
    if not (_ARTIFACT_REASON.search(reason) and _DATA_HINT.search(reason)):
        return None
    declared = (ledger if ledger is not None else load_ledger())["artifacts"]
    paths = named_paths(reason, declared)
    if not paths:
        return None
    whys = []
    for rel in paths:
        if (root / rel).exists() or rel not in declared:
            return None
        whys.append(declared[rel])
    return (EXTERNAL_DATASET if LICENSED in whys else FROZEN_JSON), (LICENSED if LICENSED in whys else NO_PRODUCER)


def classify(reason: str):
    """Artifact class for a failure reason, or None for a real failure."""
    verdict = judge(reason)
    return verdict[0] if verdict else None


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
    def why_unprovable(self) -> str:
        """LICENSED, NO_PRODUCER, or "" when it could be generated from a clean clone."""
        if self.exists or self.generatable:
            return ""
        return NO_PRODUCER if self.producer is None and self.kind != EXTERNAL_DATASET else LICENSED

    @property
    def why_unprovable_in_a_clean_clone(self) -> str:
        """The reason a clean clone gives: LICENSED, NO_PRODUCER, or "" when a producer can make it.

        `why_unprovable` asks whether the file is on disk right now, which is the right question for
        a failure message - a guard that ran against a present artifact must stay red - and the wrong
        one for the ledger, which is a statement about the repository. The measured-data job fetches
        data/external/stanford_vw_golf_thunderhill_2023_11.csv into the tree, so there the CSV is
        present and every artifact that needs it reads as "could be generated". A file a workflow
        step downloads is not part of the repository, so the pin is judged without it.
        """
        if self.kind == EXTERNAL_DATASET:
            return LICENSED
        if self.producer is None:
            return NO_PRODUCER
        text = (ROOT / self.producer).read_text(encoding="utf-8", errors="ignore")
        if "data/external" in text or "stanford_vw_golf" in text:
            return LICENSED
        return ""

    @property
    def generatable(self) -> bool:
        return not self.blocker


def _producer_for(path: str):
    """The script that produces an artifact: the one that names the file, and repeats most of its name.

    A phase prefix alone is not an identity. `phase3c_validation_results` and `phase3c1_*` share
    `phase3c`, so the first script in sorted order that merely mentions the prefix was chosen as the
    producer even when it only reads the file. That is what mapped the phase 3C results JSON to
    `run_phase3c1_integrity_audit.py`, which reads it and never writes it: `--run` executed a
    consumer, the producer never ran, and the chain stopped on a FileNotFoundError with the cause
    invisible. The same rule mis-mapped 32 of the 125 declared artifacts.

    A producer must therefore name the artifact's file in its own source. Among the scripts that do,
    the one whose name repeats the longest run of the artifact's name wins, and sorted order breaks
    ties. When no script names the file, nothing in the repository produces it and the honest answer
    is None, not a guess.
    """
    stem = pathlib.Path(path).stem
    name = pathlib.Path(path).name
    match = re.match(r"(phase[0-9a-z]+)", stem)
    if not match:
        return None
    prefix = match.group(1)
    best = None
    for script in sorted((ROOT / "scripts").glob("*.py")):
        script_stem = script.stem[4:] if script.stem.startswith("run_") else script.stem
        if prefix not in script_stem:
            continue
        if name not in script.read_text(encoding="utf-8", errors="ignore"):
            continue
        shared = os.path.commonprefix([stem, script_stem])
        if best is None or len(shared) > best[0]:
            best = (len(shared), script)
    return str(best[1].relative_to(ROOT)) if best else None


def discover() -> List[Artifact]:
    """Scan the test suite and the source for `data/...` paths they read, so the list cannot rot.

    The source is scanned as well as the tests: a service that reads `data/x.json` makes it an
    artifact whether or not a test names it, and two of them - the phase3n simulation audit and the
    historical blind-case manifest - were invisible to the ledger for exactly that reason.

    Only an explicit `data/...` literal counts in the source. A bare `phase*.json` filename there
    is usually a `docs/` file joined onto PROJECT_ROOT (the preregistration manifests are), so
    rewriting it under `data/` would declare artifacts nobody has.
    """
    seen: dict[str, Artifact] = {}
    # Two shapes in the tests: an explicit "data/..." path, or a bare phase artifact filename
    # that the module joins onto its own DATA directory.
    data_path = re.compile(r"""["']((?:/tmp/sl/)?data/[A-Za-z0-9_./-]+\.(?:json|csv|db))["']""")
    bare_name = re.compile(r"""["'](phase[0-9a-z_]+\.(?:json|csv))["']""")
    # A third shape, common in the services: PROJECT_ROOT / "data" / "<file>".
    data_segment = re.compile(r"""["']data["']\s*/\s*["']([A-Za-z0-9_./-]+\.(?:json|csv|db))["']""")
    scan = [(f, True) for f in TESTS.rglob("test_*.py")] + [(f, False) for f in SRC.rglob("*.py")]
    for src_file, allow_bare in scan:
        text = src_file.read_text(encoding="utf-8", errors="ignore")
        found = list(data_path.findall(text)) + [f"data/{n}" for n in data_segment.findall(text)]
        if allow_bare:
            # A bare filename that also exists under docs/ is a docs file, not a data artifact.
            found += [f"data/{n}" for n in bare_name.findall(text) if not (ROOT / "docs" / n).exists()]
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
