"""A setup with no damping ratio gets no score, and is never told it has one.

`quarter_car.py:441-453` takes the real-pole branch when no sprung conjugate pair exists and sets
`zeta_s = None` with `mode_status_s = "OVERDAMPED_OR_UNIDENTIFIED"`. That branch covers two states -
past critical damping, and a mode the solver could not identify - so the ratio is absent for both.

Two paths in `decision_engine.py` turned that absence into a number:

  * `_calculate_confidence` did `getattr(result, "zeta_s", 0.0)` and compared it to 0.25. The
    attribute exists and is None, so the comparison raised TypeError and the route answered HTTP
    500 "an unexpected failure occurred inside our service".
  * `generate_setup_verdict` fell back to `metrics["zeta_s"] or 0.0`, which sent the run down the
    underdamped branch and printed "ζ = 0.00" for a damping ratio that was never computed.

Both are deleted. The verdict now names the state the engine names and produces no score, and
`VerdictResponse.score` is None rather than 0, because 0 reads as a measured failure.

What an unknown-ratio setup should be scored on instead is a modelling question and is not answered
here. These tests pin the refusal to invent a number, and that a run with a real ratio is untouched.
"""
from __future__ import annotations

from suspensionlab.backend.api.routes import analytics
from suspensionlab.shared.models import OptimizationResponse, QuarterCarKPIs


def _kpis(zeta_s):
    return QuarterCarKPIs(
        f_n_s=1.2001,
        f_n_u=12.38,
        zeta_s=zeta_s,
        rms_body_accel=1.2727,
        peak_susp_travel=0.0774,
        peak_transmissibility=2.1431,
        freq_at_peak_tx=1.1333,
    )


def _request(zeta_s):
    return analytics.VerdictRequest(
        kpis=_kpis(zeta_s),
        optimizer_output=OptimizationResponse(optimal_ks=30000.0, optimal_c=2000.0, success=True),
    )


class TestNoRatioMeansNoScore:
    async def test_it_answers_instead_of_failing(self):
        """On master this body answers HTTP 500 from a TypeError inside _calculate_confidence."""
        out = await analytics.analyze_verdict(payload=_request(None))

        assert out.status == "NOT_SCORED", f"status was {out.status!r}: {out.headline}"
        assert out.headline == "NO DAMPING RATIO TO SCORE", out.headline

    async def test_the_score_is_absent_and_not_zero(self):
        out = await analytics.analyze_verdict(payload=_request(None))

        assert out.score is None, (
            f"score was {out.score!r}: a missing ratio must not come back as a number, "
            "and 0 would read as a measured failure"
        )
        assert out.score_label == "NOT SCORED", out.score_label

    async def test_it_names_the_state_the_engine_names(self):
        out = await analytics.analyze_verdict(payload=_request(None))

        assert "OVERDAMPED_OR_UNIDENTIFIED" in out.message, out.message
        assert "no sprung conjugate pair" in out.message, out.message
        # The bare word is a claim the engine does not make: the same branch also covers a mode
        # that was never identified.
        bare = out.message.lower().replace("overdamped_or_unidentified", "")
        assert "overdamped" not in bare, out.message

    async def test_no_fabricated_ratio_appears_in_the_sentence(self):
        out = await analytics.analyze_verdict(payload=_request(None))

        for text in (out.message, out.action):
            assert "ζ = 0.00" not in text, text
            assert "0.00" not in text, text
        assert out.score_label != "Solver/Reality Disagreement", out.score_label

    async def test_it_says_the_findings_that_do_hold_still_hold(self):
        out = await analytics.analyze_verdict(payload=_request(None))

        assert "Soften sprung damping" in out.action, out.action
        assert "still hold" in out.action, out.action
        assert out.not_evaluated, "a verdict with no score must say why it has none"
        assert any("no sprung modal damping ratio" in line for line in out.not_evaluated), (
            out.not_evaluated
        )
        assert out.complete is False, out.complete


class TestARealRatioIsUntouched:
    async def test_the_scored_path_returns_the_same_number_as_master(self):
        """The control body is untouched: the scored path still produces the same verdict.

        The expected score is the engine's documented penalty arithmetic over this body's own
        KPIs, written out rather than copied from a run: 100, less 20 for a CONFLICT, less 0.5 per
        mm of peak travel above 50 mm (77.4 mm here), less 10 per unit of peak transmissibility
        above 2.0 (2.1431). The damping ratio 0.2824 is inside the 0.25-0.65 band, so it costs
        nothing, and f_n_u/f_n_s = 10.3 clears the hardware rule.
        """
        out = await analytics.analyze_verdict(payload=_request(0.2824))

        expected = 100.0 - 20.0 - (0.0774 * 1000.0 - 50.0) * 0.5 - (2.1431 - 2.0) * 10.0
        assert out.status == "CONFLICT", out.status
        assert out.score == int(round(expected)), f"{out.score} vs {expected}"
        assert out.score_label == "Solver/Reality Disagreement", out.score_label
        # The route still says the hardware rule was only half-evaluated, because this body
        # supplies no params. What must not appear is the no-ratio reason: this run had a ratio.
        assert not any("no sprung modal damping ratio" in line for line in out.not_evaluated), (
            out.not_evaluated
        )
        assert any("params was not supplied" in line for line in out.not_evaluated), out.not_evaluated
