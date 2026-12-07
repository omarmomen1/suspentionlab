"""
physics/ride_frequency_targets.py
=================================
The one place the app records what is actually published about ride frequency,
and for which vehicle class.

Rules this module follows
-------------------------
1. A band is recorded only when a named source publishes it and attaches it to
   a named vehicle class. Both are stored together, with the source URL.
2. A class a source does not name gets no band. It is not given the nearest
   band from another class. ``band_for_class`` returns ``None`` and callers are
   expected to apply no target and report no pass or fail.
3. Nothing here is fitted to our own models. The one derived figure (a GT3
   reference) is stored as derived, with its basis and its assumption visible.

Why this module exists
----------------------
BENCH-01 compared every geometry against a single 1.85 Hz target attributed to
"Milliken & Milliken RCVD (1995), Sec 16.2". Nobody on this project has read
that section, so the sentence and the vehicle class it applies to are
unverified, and the same number was applied to a road car and to a GT3 - two
classes the published tables below put about 1.5 Hz apart. An unverified
citation on a benchmark is worse than no citation, so the attribution is gone
and the number is no longer applied. ``LEGACY_TARGET_HZ`` keeps the value for
continuity and for the pending target decision; it is not a target.

The seven other ride-frequency thresholds elsewhere in the repo
(``phase3l_setup_engineering_service``, ``ride_domain``, ``capability_contract``,
``parameter_trust_robustness_service``, ``constraint_optimizer``,
``digital_twin``) are not changed here. They are recorded as a separate finding:
one quantity, seven thresholds, no sources.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import List, Optional, Tuple

# ── Sources ──────────────────────────────────────────────────────────────────

YOUR_DATA_DRIVEN = (
    "Your Data Driven, 'Race Engineering: Racing Car Ride Frequency Ranges' "
    "(published 2020-10-14, updated 2024-05-31)"
)
YOUR_DATA_DRIVEN_URL = (
    "https://www.yourdatadriven.com/race-engineering-racing-car-ride-frequency-ranges/"
)

PENSKE = "Penske Shocks, 'Natural Frequency / Ride Frequency'"
PENSKE_URL = (
    "https://www.penskeshocks.com/blog/natural-frequency-ride-frequency-cpm-in-race-suspension"
)

PORSCHE_GT3_CUP = (
    "Porsche 911 GT3 Cup 2012 Technical Manual (Porsche / Carrera Cup), "
    "Sec. 6.1.1 front springs, Sec. 2.2 weight"
)
PORSCHE_GT3_CUP_URL = (
    "https://www.carreracup.com.au/wp-content/uploads/2018/04/"
    "PA10_0056_20111206_Technical_Manual_GT3_Cup_2012_V2_en.pdf"
)


@dataclass(frozen=True)
class PublishedBand:
    """A ride-frequency range a named source attaches to a named class."""

    vehicle_class: str
    label: str
    low_hz: float
    high_hz: Optional[float]
    source: str
    source_url: str
    note: str = ""

    def as_dict(self) -> dict:
        return asdict(self)


# ── Published bands, class by class ──────────────────────────────────────────

PUBLISHED_BANDS: Tuple[PublishedBand, ...] = (
    PublishedBand(
        vehicle_class="road_car",
        label="Passenger / road car",
        low_hz=0.5,
        high_hz=1.5,
        source=YOUR_DATA_DRIVEN,
        source_url=YOUR_DATA_DRIVEN_URL,
        note="Listed as 'Passenger car'.",
    ),
    PublishedBand(
        vehicle_class="road_car",
        label="Street car",
        low_hz=1.0,
        high_hz=1.5,
        source=PENSKE,
        source_url=PENSKE_URL,
        note="Second source for the same class; agrees on the 1.5 Hz ceiling.",
    ),
    PublishedBand(
        vehicle_class="low_moderate_downforce_race_car",
        label="Low and moderate downforce race car",
        low_hz=1.5,
        high_hz=2.0,
        source=YOUR_DATA_DRIVEN,
        source_url=YOUR_DATA_DRIVEN_URL,
    ),
    PublishedBand(
        vehicle_class="non_aero_road_race_sports_car",
        label="Non-aero road race / sports car",
        low_hz=1.5,
        high_hz=2.5,
        source=PENSKE,
        source_url=PENSKE_URL,
        note="Same neighbourhood as the low/moderate downforce band, wider edges.",
    ),
    PublishedBand(
        vehicle_class="stock_car_asphalt",
        label="Stock car on asphalt",
        low_hz=2.0,
        high_hz=3.0,
        source=PENSKE,
        source_url=PENSKE_URL,
    ),
    PublishedBand(
        vehicle_class="high_downforce_race_car",
        label="High downforce race car",
        low_hz=3.0,
        high_hz=5.0,
        source=YOUR_DATA_DRIVEN,
        source_url=YOUR_DATA_DRIVEN_URL,
        note="Published as '3.0 - 5.0+ Hz'; the upper edge is open.",
    ),
    PublishedBand(
        vehicle_class="high_downforce_prototype_formula",
        label="High-downforce prototype and formula car",
        low_hz=3.0,
        high_hz=None,
        source=PENSKE,
        source_url=PENSKE_URL,
        note="Published as '3.0 Hz and above'.",
    ),
)

# Classes the app names for which no source publishes a ride-frequency band.
# These get no target. Listing them explicitly is the point: silence here would
# be filled with the nearest band from another class, which is how 1.85 Hz
# ended up grading a GT3.
CLASSES_WITH_NO_PUBLISHED_BAND: Tuple[str, ...] = (
    "gt3",
    "gt4",
    "touring_car",
    "rally",
    "hillclimb",
    "kart",
    "unspecified",
)


# ── The legacy target, kept but not applied ──────────────────────────────────

LEGACY_TARGET_HZ = 1.85
"""The value BENCH-01 used to grade every geometry against.

Unchanged on purpose: the decision on what the target should be belongs to the
owner, not to this module. It carries no citation, because the one it carried
("Milliken & Milliken RCVD (1995), Sec 16.2") could not be verified, and it is
not applied to any benchmark.
"""

NO_PUBLISHED_TARGET_SOURCE = (
    "No published source for a class-agnostic ride-frequency target. The value "
    "shown is the previous target; it is not applied and no pass or fail is reported."
)


# ── Derived GT3 reference (not a published frequency) ────────────────────────

GT3_DERIVED_REFERENCE = {
    "vehicle_class": "gt3",
    "kind": "derived",
    "value_hz": 2.8,
    "wheel_rate_n_per_m": 81000,
    "basis": (
        "100 N/mm front main spring x 0.9 axle ratio = 81,000 N/m at the wheel, "
        "both published in the manual; 2.8 Hz on an assumed 260 kg front corner."
    ),
    "assumption": (
        "Corner mass is not published. The manual gives dry weight approx. 1200 kg; "
        "240-280 kg on a front corner gives 2.7-2.9 Hz."
    ),
    "source": PORSCHE_GT3_CUP,
    "source_url": PORSCHE_GT3_CUP_URL,
}


# ── Lookups ──────────────────────────────────────────────────────────────────


def bands_for_class(vehicle_class: Optional[str]) -> Tuple[PublishedBand, ...]:
    """Every published band for one class. Empty when the class has none."""
    if not vehicle_class:
        return ()
    key = vehicle_class.strip().lower().replace(" ", "_").replace("-", "_")
    return tuple(b for b in PUBLISHED_BANDS if b.vehicle_class == key)


def band_for_class(vehicle_class: Optional[str]) -> Optional[PublishedBand]:
    """The single published band for a class, or None when it has none.

    None is the honest answer for a class no source names, and callers must
    treat it as "no target", never as "use the nearest band".
    """
    bands = bands_for_class(vehicle_class)
    return bands[0] if bands else None


def nearest_bands_context() -> List[dict]:
    """The published bands to print as context when no target is applied."""
    return [b.as_dict() for b in PUBLISHED_BANDS]


# ── The target, per class ────────────────────────────────────────────────────
# One band per class, chosen from the published bands above, with every source
# that speaks to that class printed next to it. A class absent from this table
# gets no target: the caller reports no verdict and prints the nearest bands as
# context instead.

CLASS_TARGETS: dict = {
    "road_car": {
        "low_hz": 1.0,
        "high_hz": 1.5,
        "sources": [YOUR_DATA_DRIVEN, PENSKE],
        "source_urls": [YOUR_DATA_DRIVEN_URL, PENSKE_URL],
        "note": (
            "Narrowed to where both sources agree: Your Data Driven gives 0.5-1.5 Hz "
            "for a passenger car, Penske gives 1.0-1.5 Hz for a street car."
        ),
    },
    "low_moderate_downforce_race_car": {
        "low_hz": 1.5,
        "high_hz": 2.0,
        "sources": [YOUR_DATA_DRIVEN],
        "source_urls": [YOUR_DATA_DRIVEN_URL],
        "note": "Penske's nearest class is a non-aero road race / sports car at 1.5-2.5 Hz.",
    },
    "non_aero_road_race_sports_car": {
        "low_hz": 1.5,
        "high_hz": 2.5,
        "sources": [PENSKE],
        "source_urls": [PENSKE_URL],
        "note": "",
    },
    "stock_car_asphalt": {
        "low_hz": 2.0,
        "high_hz": 3.0,
        "sources": [PENSKE],
        "source_urls": [PENSKE_URL],
        "note": "",
    },
    "high_downforce_race_car": {
        "low_hz": 3.0,
        "high_hz": 5.0,
        "sources": [YOUR_DATA_DRIVEN, PENSKE],
        "source_urls": [YOUR_DATA_DRIVEN_URL, PENSKE_URL],
        "note": (
            "Both sources agree on the 3.0 Hz floor. Your Data Driven gives 3.0-5.0+ Hz; "
            "Penske gives 3.0 Hz and above for high-downforce prototypes and formula cars."
        ),
    },
    "high_downforce_prototype_formula": {
        "low_hz": 3.0,
        "high_hz": 5.0,
        "sources": [PENSKE, YOUR_DATA_DRIVEN],
        "source_urls": [PENSKE_URL, YOUR_DATA_DRIVEN_URL],
        "note": (
            "Penske gives 3.0 Hz and above; Your Data Driven gives 3.0-5.0+ Hz for high "
            "downforce race cars. The 5.0 Hz upper edge is the published table's, not a ceiling."
        ),
    },
}


def class_target(vehicle_class: Optional[str]) -> Optional[dict]:
    """The target band for one class, or None when no source publishes one."""
    if not vehicle_class:
        return None
    key = vehicle_class.strip().lower().replace(" ", "_").replace("-", "_")
    return CLASS_TARGETS.get(key)


# ── Every other place in the repo that puts a number on ride frequency ───────
# One quantity, seven consumers, and before this table none of them named a
# source. Each entry says what that consumer is actually asking, and therefore
# whether it should read CLASS_TARGETS or keep its own range with a reason.
#
# Consumers that ask "is this car's ride frequency right for its class" read
# CLASS_TARGETS. Consumers that ask something else keep their own numbers and
# carry this reason in the code at the point of use, so nobody has to guess
# which of the seven is the target.
CONSUMER_REGISTRY = {
    "src/suspensionlab/physics/kinematics.py::BENCH-01": (
        "Is this corner's ride frequency in the published band for its class? "
        "Reads CLASS_TARGETS. No class, no verdict."
    ),
    "src/suspensionlab/backend/services/phase3l_setup_engineering_service.py::exp_constraints": (
        "Same question as BENCH-01, but the service is not told a vehicle class, so it "
        "still carries a bare 1.8-2.4 Hz default. It is not a published band and the KPI "
        "label says so. It should read CLASS_TARGETS as soon as a class reaches it."
    ),
    "src/suspensionlab/backend/services/ride_domain.py::FREQ_RANGE_HZ": (
        "Different question: the body-frequency window in which the linear quarter-car is "
        "informative at all. Not a target for any class, and not derived from one."
    ),
    "src/suspensionlab/backend/services/parameter_trust_robustness_service.py::ride_frequency_flags": (
        "Different question: qualitative comfort flags (chassis float below 1.0 Hz, "
        "harshness above 3.5 Hz). They bound what a road car occupant would notice, not "
        "what a class should run."
    ),
    "src/suspensionlab/physics/constraint_optimizer.py::ride_freq_bounds": (
        "Different question: the search box the optimiser may explore, deliberately wider "
        "than any single class so one run can span road car to high downforce."
    ),
    "src/suspensionlab/physics/digital_twin.py::ride_frequency_band_hz": (
        "Different question: the band inside which an identified frequency is treated as a "
        "physical suspension mode rather than a fit artefact."
    ),
    "src/suspensionlab/physics/capability_contract.py::recommended_use_cases": (
        "Different question: the model's useful domain as advertised to a user. It should "
        "follow the published bands rather than restate one number as if it were the target."
    ),
}
