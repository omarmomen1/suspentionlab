"""The audit manifest must not describe the sample telemetry as measurements.

AUDIT_MANIFEST.md is the first file an auditor reads, and it used to say `sample_data/` held
"Real-world telemetry captures". The two files are one trace in two column layouts: their suspension
channels are identical row for row, which anyone who opens both sees in seconds. A manifest that says
otherwise costs credibility for every other line in it.

The first test is a documentation check, not proof that the wording is true: it stops the specific
false claim from coming back and requires the row to name the two files and say what they are. The
second is the data fact underneath it, pinned so the wording cannot drift away from the files again.
"""

import csv
import pathlib

MANIFEST = pathlib.Path(__file__).resolve().parents[1] / "AUDIT_MANIFEST.md"
SAMPLE_DIR = pathlib.Path(__file__).resolve().parents[1] / "sample_data"

SUSPENSION_COLUMNS = {
    "motec_spa_session.csv": ["SuspTravel_FL", "SuspTravel_FR", "SuspTravel_RL", "SuspTravel_RR"],
    "aim_silverstone_session.csv": ["Damper_FL", "Damper_FR", "Damper_RL", "Damper_RR"],
}


def _sample_row() -> str:
    text = MANIFEST.read_text(encoding="utf-8")
    rows = [line for line in text.splitlines() if line.lstrip().startswith("| `sample_data/`")]
    assert rows, "AUDIT_MANIFEST.md has no sample_data row"
    assert len(rows) == 1, f"expected one sample_data row, found {len(rows)}"
    return rows[0]


def test_the_manifest_does_not_call_the_sample_telemetry_real_world_captures():
    row = _sample_row()
    lowered = row.lower()

    assert "real-world" not in lowered
    assert "capture" not in lowered
    assert "aim_silverstone_session.csv" in row
    assert "motec_spa_session.csv" in row
    assert "not measurements" in lowered


def test_the_sample_files_share_one_trace():
    """Pinned fact, not a fail-before: the two files carry the same suspension channel values."""
    traces = {}
    for filename, columns in SUSPENSION_COLUMNS.items():
        with (SAMPLE_DIR / filename).open(newline="", encoding="utf-8") as handle:
            traces[filename] = [
                tuple(row[column] for column in columns)
                for row in list(csv.DictReader(handle))[:100]
            ]

    motec = traces["motec_spa_session.csv"]
    aim = traces["aim_silverstone_session.csv"]
    assert len(motec) == len(aim) == 100
    assert motec == aim, "the two sample files no longer share a trace; revisit the manifest wording"


def _row(prefix: str) -> str:
    text = MANIFEST.read_text(encoding="utf-8")
    rows = [line for line in text.splitlines() if line.lstrip().startswith(prefix)]
    assert len(rows) == 1, f"expected one {prefix!r} row, found {len(rows)}"
    return rows[0]


def test_the_manifest_does_not_list_a_private_signing_key_as_a_shipped_artifact():
    """The manifest listed a private signing key among the evidence artifacts.

    No such file is in the tree, and no committed blob in any ref contains private key material:
    the only matches for the PEM header in the whole object database are the secret-scanner regex
    in the backend service that looks for one. A manifest that offers a private key to an auditor
    invites exactly the question this repo cannot answer.
    """
    text = MANIFEST.read_text(encoding="utf-8").lower()
    assert "private signing key" not in text
    assert "authority_key.pem" not in text


def test_the_frontend_row_states_the_declared_framework_versions():
    """Pinned against frontend/package.json, so the row cannot drift from what is installed."""
    import json

    package = json.loads(
        (pathlib.Path(__file__).resolve().parents[1] / "frontend" / "package.json").read_text(
            encoding="utf-8"
        )
    )
    next_major = package["dependencies"]["next"].lstrip("^~").split(".")[0]
    react_major = package["dependencies"]["react"].lstrip("^~").split(".")[0]

    row = _row("| `frontend/`")
    assert f"Next.js {next_major}" in row, row
    assert f"React {react_major}" in row, row
