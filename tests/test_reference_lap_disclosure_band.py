"""The lap-sim page makes a numeric claim about itself, and this test holds it.

`frontend/components/sim/ReferenceLapDisclosure.tsx` tells the reader:

    "Across the three circuits with published GT3 qualifying times, this model
     laps about 3-4 seconds under a real qualifying lap at Spa and Silverstone,
     and about a second over at Monza."

Until this test existed, nothing checked that sentence against the model. The
frontend test asserts the words are on the page; it cannot tell whether they are
still true. This runs the three laps through the real endpoint with the default
car and compares each against the published reference it names.

The bands below are the claim, not a tolerance on the claim:

    Spa, Silverstone : the model is 2 to 5 seconds FASTER than the reference
    Monza            : the model is 0 to 2 seconds SLOWER than the reference

If a retune moves the model outside those bands this test fails, and the fix is
to rewrite the sentence on the page, not to widen the band. That coupling is the
whole point of the test: the number a customer reads and the number the model
produces move together or the suite goes red.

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
        f"reader it is {lo:g} to {hi:g} s {word}. Sim {sim_s:.3f} s vs reference {ref_s:.3f} s "
        f"({case['source']}). Either the model moved, in which case rewrite the disclosure "
        f"sentence in frontend/components/sim/ReferenceLapDisclosure.tsx, or the band here is "
        f"wrong, in which case fix it deliberately - do not widen it to make this pass."
    )
