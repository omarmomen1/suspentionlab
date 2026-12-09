"""A share with no artifact hash is not reported as hash-sealed.

The share page tells the reader the report is "hash-sealed: the engine provenance and the
artifact are recorded, so the file is provably unchanged". A share whose artifact_hash is None
cannot back that sentence, but it was created with provenance "verified" and an HMAC over the
params and result hashes, so the page asserted a seal over an artifact nobody had a hash for.

Two paths produced that state: the SimulationRun path, when hydrate_engineering_report threw and
the handler passed, and the JobRecord path, which never hydrates at all. The rule that covers
both, and rows already stored, is that verified requires an artifact hash.
"""
from __future__ import annotations

import pathlib

SRC = (
    pathlib.Path(__file__).resolve().parents[1]
    / "src/suspensionlab/backend/api/routes/share_routes.py"
)


def test_the_create_path_downgrades_before_it_signs():
    text = SRC.read_text()

    assert "reported_share_provenance(provenance, artifact_hash)" in text, (
        "a share can still be created as verified without an artifact hash"
    )
    # The downgrade has to happen before the signature decision, or the unsealed share still
    # carries an attestation.
    assert text.index("reported_share_provenance(provenance, artifact_hash)") < text.index(
        "signature = _sign(token, params_hash, result_hash)"
    )


def test_the_read_path_reports_what_the_row_can_back():
    text = SRC.read_text()

    assert "status=report.provenance" not in text, (
        "the read path still echoes the stored provenance column"
    )
    assert "status=reported_provenance" in text
    assert "reported_share_provenance(report.provenance, report.artifact_hash)" in text


def test_a_hydration_failure_is_logged_rather_than_passed():
    text = SRC.read_text()

    assert "could not be hydrated; it will not be " in text
    # The old shape: a bare pass around the hydration call.
    assert "validation_status = hydrated.get(\"validation_status\", \"UNVALIDATED\")\n            except Exception:\n                pass" not in text


def test_the_rule_lives_in_one_helper():
    from suspensionlab.backend.core.share_provenance import reported_share_provenance

    assert reported_share_provenance("verified", None) == "unverified_no_artifact"
    assert reported_share_provenance("verified", "") == "unverified_no_artifact"
    assert reported_share_provenance("verified", "abc123") == "verified"
    # A client-asserted share was never sealed and must not be relabelled by this rule.
    assert reported_share_provenance("client-asserted", None) == "client-asserted"


def test_every_surface_derives_instead_of_echoing():
    root = pathlib.Path(__file__).resolve().parents[1]
    share = (root / "src/suspensionlab/backend/api/routes/share_routes.py").read_text()
    report = (root / "src/suspensionlab/backend/api/routes/report_routes.py").read_text()

    assert "reported_share_provenance(provenance, artifact_hash)" in share
    assert "reported_share_provenance(report.provenance, report.artifact_hash)" in share
    assert "from suspensionlab.backend.core.share_provenance import reported_share_provenance" in report
    assert '"provenance": rep.provenance' not in report, (
        "the create response still echoes the stored provenance column"
    )


def test_a_share_created_with_a_failing_hydrator_is_unsealed_and_unsigned(monkeypatch):
    """The behaviour, not the text: call the create path with a hydrator that throws."""
    import asyncio
    import uuid
    from types import SimpleNamespace

    from suspensionlab.backend.api.routes import share_routes
    from suspensionlab.backend.security import audit as audit_mod
    from suspensionlab.backend.services import report_service

    run = SimpleNamespace(
        id=uuid.uuid4(),
        label="RUN-000001",
        params={"k_s": 30000.0},
        result={"rms": 0.9},
        params_hash="ph",
        result_hash="rh",
        input_hash="ih",
        physics_version="p1",
        software_version="s1",
        seq=1,
        vehicle_ref=None,
        setup_ref=None,
        tire_ref=None,
        track_ref=None,
        telemetry_ref=None,
        solver_version="sv",
        git_build_id="gb",
    )

    async def fake_get_run(*args, **kwargs):
        return run

    async def failing_hydrate(*args, **kwargs):
        raise RuntimeError("hydration exploded")

    async def no_audit(*args, **kwargs):
        return None

    monkeypatch.setattr(report_service, "get_simulation_run", fake_get_run)
    monkeypatch.setattr(report_service, "hydrate_engineering_report", failing_hydrate)
    monkeypatch.setattr(audit_mod, "record_audit_event", no_audit)

    added = []

    class FakeDb:
        def add(self, obj):
            added.append(obj)

        async def commit(self):
            return None

        async def refresh(self, obj):
            return None

        async def execute(self, *args, **kwargs):
            raise AssertionError("the verified path should not query for a job record")

    user = SimpleNamespace(
        user_id=uuid.uuid4(), team_id=None, organization_id=None, email="e@example.com"
    )
    req = SimpleNamespace(
        simulation_id="RUN-000001",
        simulation_type="quarter_car",
        params=None,
        result=None,
        title="Brake balance sweep",
        notes="",
    )

    out = asyncio.run(share_routes.create_shared_report(req=req, db=FakeDb(), user=user))

    assert out.provenance == "unverified_no_artifact", (
        "a share whose artifact hash could not be recorded reported itself verified"
    )
    assert added, "the share row was never persisted"
    assert added[0].artifact_hash is None
    assert added[0].signature is None, "an unsealed share was still signed"
    # The message may say the contents are NOT client-supplied; what it must not do is claim
    # they were supplied by the client.
    assert "supplied by the client" not in out.message.lower(), (
        "a server-executed run was described to the caller as client-supplied"
    )
    assert "client-asserted" not in out.message.lower()
    assert "hash-sealed" not in out.message.lower()


def test_signature_validity_is_not_the_seal_question():
    """A share can carry a valid HMAC and still be unsealed; the two are reported separately.

    Regression guard: the first version of this patch gated the HMAC check on the derived
    provenance, so an unsealed share whose signature was perfectly valid reported
    signature_valid False, which reads as tamper.
    """
    text = SRC.read_text()

    assert "if report.signature and report.params_hash and report.result_hash:" in text
    assert 'reported_provenance == "verified" and report.signature' not in text
