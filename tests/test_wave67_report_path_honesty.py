"""Wave 67 - the rendered decision report may not claim what the run does not support.

Pins, one commit each:
1. The validation badge is a pass badge only when the state is VALIDATED.
2. A run with no tyre reference prints no tyre model name, in the HTML and in the PDF.
3. A PROPOSED report carries no fabricated sign-off sentence, and a real approver comment still prints.
4. The PDF footer marks its truncated result hash instead of presenting 16 characters as the hash.
"""

import base64
import re
import uuid
import zlib
from datetime import datetime, timezone

import pytest
from httpx import ASGITransport, AsyncClient

from suspensionlab.backend.api.main import app
from suspensionlab.backend.database.core import SessionLocal
from suspensionlab.backend.database.models.organization import Organization
from suspensionlab.backend.database.models.simulation_run import SimulationRun
from suspensionlab.backend.database.models.team import Team
from suspensionlab.backend.database.models.user import User
from suspensionlab.backend.security.jwt_utils import create_access_token, hash_password
from suspensionlab.physics.model_validity import assess_quarter_car

HASH_A = "a" * 64
HASH_SHARED_PREFIX = "b" * 16
HASH_TAIL_ONE = HASH_SHARED_PREFIX + "c" * 48
QC_PARAMS = {"m_s": 250.0, "k_s": 30000.0, "c_s": 2050.0, "k_t": 200000.0, "m_u": 35.0}


def _pdf_text(content: bytes) -> str:
    """The strings actually drawn on the page.

    Content streams are compressed, so a raw byte search proves nothing. Decompress every stream,
    then collect the literal strings the page draws.
    """
    chunks = []
    for match in re.finditer(rb"stream\r?\n(.*?)endstream", content, re.S):
        raw = match.group(1).strip()
        body = raw[2:] if raw.startswith(b"<~") else raw
        body = body[:-2] if body.endswith(b"~>") else body
        try:  # reportlab writes ASCII85 + Flate
            chunks.append(zlib.decompress(base64.a85decode(re.sub(rb"\s", b"", body))))
            continue
        except Exception:
            pass
        try:
            chunks.append(zlib.decompress(raw))
        except zlib.error:
            chunks.append(raw)
    drawn = b" ".join(chunks)
    strings = re.findall(rb"\((?:\\.|[^()\\])*\)", drawn)
    body = b" ".join(s[1:-1] for s in strings)
    # PDF literal strings escape ( ) and the backslash itself.
    body = body.replace(b"\\(", b"(").replace(b"\\)", b")").replace(b"\\\\", b"\\")
    return body.decode("latin-1")


def _badge(html: str):
    """(class, text) of the validation badge the reader sees in the header."""
    match = re.search(r'<span class="(badge-[a-z]+)">([^<]*)</span>', html)
    assert match, "the report rendered no validation badge"
    return match.group(1), match.group(2)


@pytest.fixture
async def w67_env():
    org_id, team_id, user_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    tag = uuid.uuid4().hex[:6].upper()
    email = f"wave67_{tag.lower()}@f1team.com"

    async with SessionLocal() as db:
        db.add(Organization(id=org_id, name="Wave67 Racing", slug=f"wave67-{uuid.uuid4().hex[:6]}", plan="ENTERPRISE"))
        db.add(Team(id=team_id, name="Vehicle Dynamics", slug=f"wave67-vd-{uuid.uuid4().hex[:6]}",
                    organization_id=org_id, owner_id=user_id, plan="ENTERPRISE"))
        db.add(User(id=user_id, email=email, name="Pat Fry",
                    password_hash=hash_password("ChiefPass123!"), organization_id=org_id,
                    team_id=team_id, team_role="Admin", org_role="MEMBER", plan="ENTERPRISE",
                    onboarding_complete=True))
        common = dict(user_id=user_id, team_id=team_id, simulation_type="quarter_car",
                      params={"m_s": 250.0, "k_s": 30000.0}, result={"rms_body_accel_wk": 0.35},
                      software_version="2.0.0", physics_version="2.0.0", solver_version="scipy-1.11.0",
                      params_hash=HASH_A, created_at=datetime.now(timezone.utc))

        db.add(SimulationRun(id=uuid.uuid4(), seq=int(uuid.uuid4().int % 1000000) + 970000,
                             label=f"RUN-W67UNVAL-{tag}", vehicle_ref="FW46-01", setup_ref="SETUP-A",
                             track_ref="SILVERSTONE-GP", tire_ref="TIRE-SOFT-C3", telemetry_ref=None,
                             model_validity={"status": "UNVALIDATED", "score": None},
                             result_hash=HASH_TAIL_ONE, **common))
        db.add(SimulationRun(id=uuid.uuid4(), seq=int(uuid.uuid4().int % 1000000) + 960000,
                             label=f"RUN-W67VAL-{tag}", vehicle_ref="FW46-01", setup_ref="SETUP-A",
                             track_ref="SILVERSTONE-GP", tire_ref="TIRE-SOFT-C3",
                             telemetry_ref="TELEM-SILVERSTONE-Q3",
                             model_validity={"status": "VALIDATED", "score": 0.925},
                             result_hash=HASH_SHARED_PREFIX + "d" * 48, **common))
        # The shape a run snapshot really stores: assess_quarter_car(...).to_dict(), which carries the
        # assessor's own score, band, summary and per-check statuses.
        real = assess_quarter_car(QC_PARAMS).to_dict()
        correlated = dict(real)
        correlated["correlation_pct"] = 0.912
        db.add(SimulationRun(id=uuid.uuid4(), seq=int(uuid.uuid4().int % 1000000) + 940000,
                             label=f"RUN-W67QCA-{tag}", vehicle_ref="FW46-01", setup_ref="SETUP-A",
                             track_ref="SILVERSTONE-GP", tire_ref="TIRE-SOFT-C3", telemetry_ref=None,
                             model_validity=real, result_hash=HASH_SHARED_PREFIX + "f" * 48, **common))
        db.add(SimulationRun(id=uuid.uuid4(), seq=int(uuid.uuid4().int % 1000000) + 930000,
                             label=f"RUN-W67QCB-{tag}", vehicle_ref="FW46-01", setup_ref="SETUP-A",
                             track_ref="SILVERSTONE-GP", tire_ref="TIRE-SOFT-C3",
                             telemetry_ref="TELEM-SILVERSTONE-Q3", model_validity=correlated,
                             result_hash=HASH_SHARED_PREFIX + "a" * 48, **common))
        # No reference at all: every provenance value, including the tyre, must stay unset.
        db.add(SimulationRun(id=uuid.uuid4(), seq=int(uuid.uuid4().int % 1000000) + 950000,
                             label=f"RUN-W67BARE-{tag}",
                             model_validity={"status": "UNVALIDATED", "score": None},
                             result_hash=HASH_SHARED_PREFIX + "e" * 48, **common))
        await db.commit()

    token = create_access_token({"sub": str(user_id), "email": email, "organization_id": str(org_id),
                                 "team_id": str(team_id), "team_role": "Admin", "plan": "ENTERPRISE"})
    return {"token": token,
            "qc_a_label": f"RUN-W67QCA-{tag}",
            "qc_b_label": f"RUN-W67QCB-{tag}",
            "unvalidated_label": f"RUN-W67UNVAL-{tag}",
            "validated_label": f"RUN-W67VAL-{tag}",
            "bare_label": f"RUN-W67BARE-{tag}"}


async def _post(env, body):
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        return await client.post("/reports/decision_report", json=body,
                                 headers={"Authorization": f"Bearer {env['token']}"})


@pytest.mark.asyncio
async def test_unvalidated_state_is_not_rendered_in_a_pass_badge(w67_env):
    """A reader must not see the word UNVALIDATED inside a green pass badge."""
    resp = await _post(w67_env, {"run_label": w67_env["unvalidated_label"], "format": "html"})
    assert resp.status_code == 200, resp.text
    badge_class, badge_text = _badge(resp.text)
    assert badge_text == "UNVALIDATED"
    assert badge_class != "badge-pass", f"UNVALIDATED rendered as {badge_class}"


@pytest.mark.asyncio
async def test_validated_state_still_renders_in_a_pass_badge(w67_env):
    """The pass badge still means something: it is the VALIDATED state's badge."""
    resp = await _post(w67_env, {"run_label": w67_env["validated_label"], "format": "html"})
    assert resp.status_code == 200, resp.text
    badge_class, badge_text = _badge(resp.text)
    assert badge_text == "VALIDATED"
    assert badge_class == "badge-pass"


@pytest.mark.asyncio
async def test_run_without_a_tyre_reference_prints_no_tyre_model(w67_env):
    """No tyre referenced means no tyre model named, in the HTML and in the PDF."""
    html = await _post(w67_env, {"run_label": w67_env["bare_label"], "format": "html"})
    assert html.status_code == 200, html.text
    assert "Pacejka" not in html.text, "a run with no tyre printed a tyre model name"
    pdf = await _post(w67_env, {"run_label": w67_env["bare_label"], "format": "pdf"})
    assert pdf.status_code == 200
    assert "Pacejka" not in _pdf_text(pdf.content), "the PDF named a tyre model for a run with no tyre"


@pytest.mark.asyncio
async def test_run_with_a_tyre_reference_still_names_the_tyre_model(w67_env):
    """The fix must not delete the model name from a run that does reference a tyre."""
    html = await _post(w67_env, {"run_label": w67_env["unvalidated_label"], "format": "html"})
    assert html.status_code == 200, html.text
    assert "TIRE-SOFT-C3 (Pacejka MF 5.2 / Similarity)" in html.text
    pdf = await _post(w67_env, {"run_label": w67_env["unvalidated_label"], "format": "pdf"})
    assert "Pacejka MF 5.2 / Similarity" in _pdf_text(pdf.content)


@pytest.mark.asyncio
async def test_proposed_report_prints_no_signoff_sentence(w67_env):
    """No approval exists, so nothing may be quoted as if it were one."""
    resp = await _post(w67_env, {"run_label": w67_env["unvalidated_label"],
                                 "approval": {"decision": "PROPOSED"}, "format": "html"})
    assert resp.status_code == 200, resp.text
    assert "Signed off with server-authenticated cryptographic identity." not in resp.text
    assert "Nothing here is signed." in resp.text


@pytest.mark.asyncio
async def test_a_real_approver_comment_still_prints(w67_env):
    """Deleting the fabricated sentence must not delete the ability to show a real comment."""
    resp = await _post(w67_env, {"run_label": w67_env["unvalidated_label"],
                                 "approval": {"decision": "PROPOSED", "comment": "Draft for review."},
                                 "format": "html"})
    assert resp.status_code == 200, resp.text
    assert "Draft for review." in resp.text


@pytest.mark.asyncio
async def test_pdf_footer_marks_the_truncated_result_hash(w67_env):
    """Two runs differing only after character 16 must not look identical in the footer."""
    pdf = await _post(w67_env, {"run_label": w67_env["validated_label"], "format": "pdf"})
    assert pdf.status_code == 200
    text = _pdf_text(pdf.content)
    assert "(first 16 of 64)" in text, "the footer presented 16 characters as the result hash"
    assert HASH_SHARED_PREFIX + " (first 16 of 64)" in text
    # the whole hash is still on the page
    html = await _post(w67_env, {"run_label": w67_env["validated_label"], "format": "html"})
    assert HASH_SHARED_PREFIX + "d" * 48 in html.text


@pytest.mark.asyncio
async def test_the_assessors_stored_verdict_is_printed_beside_the_state(w67_env):
    """A Medium verdict with three warnings must be readable next to whatever state the run shows.

    The badge word is a product decision and this test does not touch it: run A still renders
    UNVALIDATED and run B still renders VALIDATED. What changes is that both now carry the
    assessor's own words, so a Medium run cannot read as clean.
    """
    for label in (w67_env["qc_a_label"], w67_env["qc_b_label"]):
        html = await _post(w67_env, {"run_label": label, "format": "html"})
        assert html.status_code == 200, html.text
        for expected in ("Model validity", "56.2", "Medium", "1 validated, 3 warnings, 1 unsupported"):
            assert expected in html.text, f"{expected} missing from the HTML evidence section for {label}"
        pdf = await _post(w67_env, {"run_label": label, "format": "pdf"})
        assert pdf.status_code == 200
        pdf_text = _pdf_text(pdf.content)
        for expected in ("Model validity", "56.2", "Medium", "1 validated, 3 warnings, 1 unsupported"):
            assert expected in pdf_text, f"{expected} missing from the PDF evidence section for {label}"


@pytest.mark.asyncio
async def test_printing_the_verdict_does_not_change_the_state(w67_env):
    """The information half of the fix only. Which state a run gets is unchanged."""
    a = await _post(w67_env, {"run_label": w67_env["qc_a_label"], "format": "html"})
    b = await _post(w67_env, {"run_label": w67_env["qc_b_label"], "format": "html"})
    assert _badge(a.text) == ("badge-warn", "UNVALIDATED")
    assert _badge(b.text) == ("badge-pass", "VALIDATED")
