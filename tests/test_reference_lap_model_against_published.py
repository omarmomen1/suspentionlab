"""The lap model against published GT3 qualifying laps, held where it was measured.

This is a model-against-reference check and it is no longer a copy guard. It used
to hold a sentence on the lap-sim page - "about 3-4 seconds under a real
qualifying lap at Spa and Silverstone, and about a second over at Monza" - and the
bands below were that sentence's claim, checked against the model because a
frontend test could only assert the words were on the page.

That sentence is gone. The band was two errors cancelling rather than a physics
statement: the friction-ellipse basis divides a per-corner demand by a per-axle
capacity, worth 13.2 s at Spa on its own, and the comparison against a real
qualifying lap carries its own error pulling the other way, so the net looked
tidy without either term being measured. The page now states the flat-track
assumption and its direction and quotes no figure at all.

What is left here is worth keeping on its own merits. The three references are
external facts, each named with where it comes from, and this runs the model
against them:

    Spa, Silverstone : the model is 2 to 5 seconds FASTER than the reference
    Monza            : the model is 0 to 2 seconds SLOWER than the reference

If a retune moves the model outside those bands this test fails, and the question
it asks is now about the model rather than about a sentence: is the model still
where it was measured. The answer is either to move the band deliberately, with
the reason the model's place changed, or to find out why the retune moved it. Do
not widen a band to make it pass.

Marked `slow` because it runs three closed-loop lap simulations. The repo has a
lane for that: `pytest -m "not slow"` deselects it (see pytest.ini).
"""
from __future__ import annotations

import asyncio

import pytest

# Published references, each named with where it comes from. These are external
# facts, not numbers this repo produced, which is what makes the comparison a
# check rather than a mirror.
REFERENCES = {
    "spa": {
        "reference_s": 133.718,  # 2:13.718
        "source": (
            "Official Superpole result list, 28 June 2024 (FASTEST LAP: #163 PEF - 2:13.718, "
            "Perera, GRT Huracan). Still the GT-era qualifying benchmark at Spa."
        ),
        "direction": "under",
        "band_s": (2.0, 5.0),
    },
    "silverstone": {
        "reference_s": 116.569,  # 1:56.569
        "source": (
            "British GT 2025 Silverstone qualifying, Kirchhofer, Optimum McLaren 720S, "
            "reported as the fastest-ever British GT lap there."
        ),
        "direction": "under",
        "band_s": (2.0, 5.0),
    },
    "monza": {
        "reference_s": 105.000,  # 1:45.000
        "source": (
            "GT World Challenge Europe 2025 Monza, fastest individual qualifying lap "
            "(Gounon, Q2). Official pole there is a three-driver average of 1:45.235."
        ),
        "direction": "over",
        "band_s": (0.0, 2.0),
    },
}


@pytest.mark.slow
@pytest.mark.parametrize("track", sorted(REFERENCES))
def test_disclosed_gap_matches_the_model(track: str) -> None:
    """The page's stated gap has to hold for the model as it stands."""
    from suspensionlab.backend.api.routes import lap_sim_routes as lr

    case = REFERENCES[track]
    # Default car: no vehicle override, so this is the class-typical baseline the
    # page is describing, not a user's car.
    out = asyncio.run(
        lr.simulate_lap_endpoint({"track": track}, user=None, _limiter=None, gate=None)
    )

    assert out.get("lap_completed") is True, f"{track}: the lap did not complete, so the gap is not comparable"
    sim_s = float(out["lap_time_s"])
    ref_s = case["reference_s"]

    if case["direction"] == "under":
        gap = ref_s - sim_s  # positive means the model is faster than the real lap
        word = "under"
    else:
        gap = sim_s - ref_s  # positive means the model is slower than the real lap
        word = "over"

    lo, hi = case["band_s"]
    assert lo <= gap <= hi, (
        f"{track}: the model is {abs(gap):.3f} s {word} the reference lap, and the page tells the "
        f"measured {lo:g} to {hi:g} s {word} the reference. Sim {sim_s:.3f} s vs reference "
        f"{ref_s:.3f} s ({case['source']}). Either the model moved, in which case move the band "
        f"deliberately and say why, or the band here is wrong, in which case fix it with a "
        f"reason - do not widen it to make this pass. This no longer guards a sentence on the "
        f"page: the disclosure states the assumption and quotes no figure."
    )
