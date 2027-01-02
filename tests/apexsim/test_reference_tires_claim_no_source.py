"""A reference tire must not claim a source it does not have.

The two class-typical sets were once tagged PUBLISHED_REF while their own note said they are
not a fit to any tire. Pacejka supplies the coefficient STRUCTURE; those magnitudes are ours.
A published tag on numbers with no published source is the one kind of claim a buyer can check.

So the rule is not "no reference tire may say published". It is that PUBLISHED_REF is allowed
only where a published document actually carries the coefficients, and that the copy the user
reads says what that document is and what it does not tell us. ref-pac2006-235-60r16 is the
one set that meets that bar (docs/validation/published-tyre-235-60r16.md records the check
against three copies). The two class-typical sets still may not claim it.
"""

import pytest

from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.truth_registry import Provenance

CLASS_TYPICAL_IDS = ("ref-fsae-10in-slick", "ref-gt3-18in-slick")
PUBLISHED_ID = "ref-pac2006-235-60r16"


@pytest.mark.parametrize("tire_id", CLASS_TYPICAL_IDS)
def test_a_class_typical_tire_does_not_claim_to_be_published_data(tire_id):
    tire = reference_tires()[tire_id]
    assert tire.provenance is not Provenance.PUBLISHED_REF
    assert tire.provenance is Provenance.ASSUMED_DEFAULT


@pytest.mark.parametrize("tire_id", CLASS_TYPICAL_IDS)
def test_what_the_user_reads_does_not_call_it_published(tire_id):
    tire = reference_tires()[tire_id]
    text = f"{tire.label} {tire.source_ref}".lower()
    assert "published reference" not in text
    assert "published magnitude" not in text
    assert "not a fit" in text


def test_only_the_published_set_claims_published_data():
    """One published set, and it is the one whose coefficients a published file carries."""
    tires = reference_tires()
    claimed = {tire.tire_id for tire in tires.values() if tire.provenance is Provenance.PUBLISHED_REF}
    assert claimed == {PUBLISHED_ID}


def test_the_published_set_names_whose_coefficients_they_are():
    tire = reference_tires()[PUBLISHED_ID]
    text = f"{tire.label} {tire.source_ref}"
    assert "Pacejka" in text
    # The size and the pressure they belong to, so nobody can read them as a GT3 or FSAE tire.
    assert "235/60 R16" in text and "91V" in text
    assert "2.2 bar" in text
    # Published values, not a measurement of anything modelled here, and not a fit.
    assert "not a measurement of any tire this app models" in text
    assert "not a fit" in text
    # What we do not know: the envelope behind the coefficients.
    assert "not known to us" in text
    assert "load and camber ranges" in text


def test_the_published_set_does_not_read_as_a_gt3_or_fsae_tire():
    tire = reference_tires()[PUBLISHED_ID]
    text = f"{tire.label} {tire.source_ref}".lower()
    assert "gt3" not in text
    assert "fsae" not in text
    assert "formula sae" not in text


def test_the_published_set_carries_the_published_values():
    """Every shipped coefficient is the published one, transcribed.

    Transcribed from the PAC2002 property file for a 235/60R16 printed in the Adams Tire
    User's Guide (Hexagon 2023.2), and cross-checked against the 235_60_R16.tir transcription
    in jcmadsen/PacTire_Matlab and the PAC02_235_60R16 record in the Sysplorer VehLib
    documentation. All three agree on every value here. If one of these numbers changes,
    this tire is no longer the published set and the label has to change with it.
    """
    published = {
        "FNOMIN": 4850.0,
        "LONGVL": 16.6,
        "VERTICAL_STIFFNESS": 2.1e5,
        "UNLOADED_RADIUS": 0.344,
        "SECTION_HEIGHT": 0.154,
        "WIDTH": 0.235,
        "ASPECT_RATIO": 0.6,
        "RIM_RADIUS": 0.19,
        "NOMPRES": 220000.0,
        "LCX": 1.0,
        "LCY": 1.0,
        "LMUX": 1.0,
        "LMUY": 1.0,
        "LKX": 1.0,
        "LKY": 1.0,
        "LVX": 1.0,
        "LVY": 1.0,
        "LKYG": 1.0,
        "PCY1": 1.3507,
        "PDY1": 1.0489,
        "PDY2": -0.18033,
        "PDY3": -2.8821,
        "PEY1": -0.0074722,
        "PEY2": -0.0063208,
        "PEY3": -9.9935,
        "PEY4": -760.14,
        "PKY1": -21.92,
        "PKY2": 2.0012,
        "PKY3": -0.024778,
        "PHY1": 0.0026747,
        "PHY2": 8.9094e-5,
        "PHY3": 0.031415,
        "PVY1": 0.037318,
        "PVY2": -0.010049,
        "PVY3": -0.32931,
        "PVY4": -0.69553,
        "RBY1": 7.1433,
        "RBY2": 9.1916,
        "RBY3": -0.027856,
        "RCY1": 1.0719,
        "REY1": -0.27572,
        "REY2": 0.32802,
        "RHY1": 5.7448e-6,
        "RHY2": -3.1368e-5,
        "RVY1": -0.027825,
        "RVY2": 0.053604,
        "RVY3": -0.27568,
        "RVY4": 12.12,
        "RVY5": 1.9,
        "RVY6": -10.704,
        "PCX1": 1.6411,
        "PDX1": 1.1739,
        "PDX2": -0.16395,
        "PDX3": 0.0,
        "PEX1": 0.46403,
        "PEX2": 0.25022,
        "PEX3": 0.067842,
        "PEX4": -3.7604e-5,
        "PKX1": 22.303,
        "PKX2": 0.48896,
        "PKX3": 0.21253,
        "PHX1": 0.0012297,
        "PHX2": 0.0004318,
        "PVX1": -8.8098e-6,
        "PVX2": 1.862e-5,
        "RBX1": 13.276,
        "RBX2": -13.778,
        "RCX1": 1.2568,
        "REX1": 0.65225,
        "REX2": -0.24948,
        "RHX1": 0.0050722,
    }
    tire = reference_tires()[PUBLISHED_ID]
    for key, value in published.items():
        assert tire.coefficients[key] == pytest.approx(value, rel=1e-12), key

    # Nothing in the published set falls back to a neutral default. RBX3 is the only
    # exception and it is not a defaulted magnitude: none of the three published copies
    # carries RBX3 at all, the MF definition's value for it is 0.0, and this model does not
    # read it.
    assert set(tire.assumed_coefficients) <= {"RBX3"}

    # The published slip-speed friction decay (lambda_muV = 0.0) is a term this model does
    # not implement, so LMUV is not shipped at all rather than carried over: a 0.0 read as a
    # plain multiplier would multiply the peak friction away.
    assert "LMUV" not in tire.coefficients
    assert tire.mu_y(tire.fz0) == pytest.approx(1.0489, rel=1e-6)

def test_the_claims_ledger_row_states_the_split_rather_than_softening_it():
    """
    The landing page's claims ledger is the summary a buyer reads first, and it used to say every
    reference tire was "not published data (ASSUMED_DEFAULT)" while the benchmark wall about eighty
    lines above named the third as a published coefficient set. One page, two answers.

    Pinned here because it is the same claim this file exists for: what the user reads must match
    what the provenance actually is, and "published" must not read as "measured".
    """
    from pathlib import Path

    page = (Path(__file__).resolve().parents[2] / "frontend" / "app" / "page.tsx").read_text(encoding="utf-8")
    row = next(
        line for line in page.splitlines() if 'claim: "Tire model fit against measured tire data"' in line
    )

    # The stale clause that contradicted the benchmark wall.
    assert "not published data" not in row
    # The split: two assumed presets, one published set, and the published one named as such.
    assert "two of the three" in row.lower()
    assert "ASSUMED_DEFAULT" in row
    assert "PUBLISHED_REF" in row
    # Published, and still not a measurement of anything modelled here.
    assert "not a measurement of any tire modelled here" in row
    # And what the published copies do not tell us.
    assert "load and camber ranges" in row
    assert "not known" in row

    # The row also used to say there was no measured tire data in the repository. That
    # stopped being true on 10 December, when the KIT inner-drum TYDEX files were vendored
    # (#547): the row is the buyer's summary and it has to name them, or the next reader
    # repeats the sentence that the repository itself disproves.
    assert "no measured tire data" not in row.lower()
    assert "kit_inner_drum_2025" in row
