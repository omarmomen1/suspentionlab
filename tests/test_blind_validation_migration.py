import importlib.util
import json
import pathlib

import sqlalchemy as sa

SPEC = pathlib.Path(__file__).resolve().parents[1] / "alembic" / "versions" / "a5b6c7d8e9f0_blind_validation_honesty.py"


def test_downstream_rows_quoting_the_fabricated_r2_are_cleared(monkeypatch):
    spec = importlib.util.spec_from_file_location("mig", SPEC)
    mig = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mig)

    eng = sa.create_engine("sqlite://")
    with eng.begin() as c:
        c.execute(sa.text("CREATE TABLE engineering_decisions (id TEXT, validation_evidence TEXT, simulation_evidence TEXT, telemetry_evidence TEXT, evidence_summary TEXT, status TEXT)"))
        c.execute(sa.text("CREATE TABLE timeline_events (id TEXT, validation_effects TEXT, engineering_effects TEXT, parameter_changes TEXT, before_state TEXT, after_state TEXT)"))
        c.execute(sa.text("CREATE TABLE engineering_approvals (id TEXT, notes TEXT)"))
        c.execute(sa.text("INSERT INTO engineering_approvals VALUES ('x', 'validated R²=0.938, go'), ('y', 'my own note')"))
        c.execute(sa.text("INSERT INTO engineering_decisions VALUES ('a', :v, '{}', '{}', 'R2=0.938', 'VALIDATED')"),
                  {"v": json.dumps({"validation_record": "VAL-31", "holdout_r2": 0.938})})
        c.execute(sa.text("INSERT INTO engineering_decisions VALUES ('b', :v, '{}', '{}', 'real', 'VALIDATED')"),
                  {"v": json.dumps({"validation_record": "VAL-9", "holdout_r2": 0.81})})
        c.execute(sa.text("INSERT INTO timeline_events VALUES ('t', :v, '[1]', '[1]', '{}', '{}')"),
                  {"v": json.dumps({"holdout_r2": 0.938, "status": "APPROVED"})})
        monkeypatch.setattr(mig.op, "get_bind", lambda: c)
        mig._clear_downstream()
        a = c.execute(sa.text("SELECT validation_evidence, evidence_summary, status FROM engineering_decisions WHERE id='a'")).one()
        b = c.execute(sa.text("SELECT validation_evidence, status FROM engineering_decisions WHERE id='b'")).one()
        t = c.execute(sa.text("SELECT validation_effects, engineering_effects FROM timeline_events")).one()
        notes = dict(c.execute(sa.text("SELECT id, notes FROM engineering_approvals")).fetchall())
    assert "0.938" not in a[0] and "0.938" not in a[1] and a[2] == "UNVALIDATED"
    assert "0.81" in b[0] and b[1] == "VALIDATED"
    assert "0.938" not in t[0] and t[1] == "[]"
    assert "0.938" not in notes["x"] and notes["y"] == "my own note"
