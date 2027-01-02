"""Which axle drives, what that changes, and what it must not change.

The vehicle manifest carried 35 quantities and not one of them said which axle
the engine drives, so a cornering run on an all-wheel-drive car and the same car
with its drive force set to zero returned the same peak lateral g to fifteen
decimals. Half of that was correct: in a steady corner, lateral grip does not
depend on which axle is driven. The other half was not: the traction limit was
the rear axle's remaining grip for every car, so a front-wheel-drive car was
given a rear-drive car's acceleration and an all-wheel-drive car was given one
axle's worth.

These tests pin both halves.

* What must not move: peak lateral g on a constant-radius skidpad is identical
  for front, rear and all-wheel drive, and identical with the drive force set to
  zero. The control at the end of that test changes a lateral input and shows the
  same comparison does move, so the invariance is a property of the physics and
  not of a comparison that cannot fail.
* What must move: on a circuit, the drive force a car can put down is the grip
  its driven axle or axles have left after the lateral demand, and the three
  layouts therefore produce three different laps.
* A car that states no layout keeps the rear-drive limit this engine has always
  applied, bit for bit, and says that it did so.
"""

from __future__ import annotations

import pytest

from suspensionlab.apexsim.lap_engine import ApexLapEngine, LapConfig
from suspensionlab.apexsim.presets import vehicle_presets
from suspensionlab.apexsim.rack_kinematics import reference_front_kinematics
from suspensionlab.apexsim.tire_model import reference_tires
from suspensionlab.apexsim.track_3d import flat_skidpad, reference_tracks
from suspensionlab.apexsim.truth_registry import (
    DriveLayout,
    DriveSpec,
    Provenance,
    Quantity,
    VehicleTruthManifest,
)

GT3 = "preset-gt3-1300kg"
CIRCUIT = "ref-silverstone-gp"
SKIDPAD = "ref-flat-skidpad-40m"


def _run(manifest: VehicleTruthManifest, track_id: str):
    tires = reference_tires()
    track = reference_tracks()[track_id] if track_id != "skidpad" else flat_skidpad()
    engine = ApexLapEngine(
        track, tires[manifest.tire_front_id], tires[manifest.tire_rear_id],
        reference_front_kinematics(), LapConfig(),
    )
    return engine.solve(manifest)


def _drive(
    layout: DriveLayout,
    split: float | None = None,
    provenance: Provenance = Provenance.USER_INPUT,
    source: str = "test: stated for this run",
) -> DriveSpec:
    return DriveSpec(
        layout=layout,
        provenance=provenance,
        source_ref=source,
        torque_split_front=None
        if split is None
        else Quantity(value=float(split), unit="1", provenance=provenance, source_ref=source),
    )


def _with(manifest: VehicleTruthManifest, drive: DriveSpec | None) -> VehicleTruthManifest:
    return manifest.model_copy(update={"drive": drive})


@pytest.fixture(scope="module")
def gt3() -> VehicleTruthManifest:
    return vehicle_presets()[GT3]


# ── what must not move ───────────────────────────────────────────────────


def test_steady_state_lateral_grip_does_not_depend_on_the_driven_axle(gt3):
    """A skidpad's peak lateral g is the cornering limit, and that is drive-independent.

    This is the number the user saw return identical when the drive force went to zero.
    It is supposed to be identical: the cornering limit is evaluated with no drive force
    on the tyres, so the only way a drive layout could move it is by being wrong.
    """
    rear = _run(_with(gt3, _drive(DriveLayout.RWD)), SKIDPAD)
    front = _run(_with(gt3, _drive(DriveLayout.FWD)), SKIDPAD)
    awd = _run(_with(gt3, _drive(DriveLayout.AWD)), SKIDPAD)
    awd_split = _run(_with(gt3, _drive(DriveLayout.AWD, 0.4)), SKIDPAD)
    no_drive_force = _run(
        _with(gt3, _drive(DriveLayout.RWD)).with_overrides(
            {
                "drive_force_max_n": Quantity(
                    value=0.0,
                    unit="N",
                    provenance=Provenance.USER_INPUT,
                    source_ref="test: drive force set to zero",
                )
            }
        ),
        SKIDPAD,
    )

    peak = rear.peak_lat_g
    assert peak > 1.0, "the reference car should hold more than 1 g on the skidpad"
    for other in (front, awd, awd_split, no_drive_force):
        assert other.peak_lat_g == peak


def test_the_same_comparison_does_move_when_a_lateral_input_changes(gt3):
    """Control for the invariance above: the comparison is capable of seeing a difference."""
    base = _run(_with(gt3, _drive(DriveLayout.RWD)), SKIDPAD)
    softer_front = _run(
        _with(gt3, _drive(DriveLayout.RWD)).with_overrides(
            {
                "tire_mu_scale_front": Quantity(
                    value=0.85,
                    unit="1",
                    provenance=Provenance.USER_INPUT,
                    source_ref="test: less front grip",
                )
            }
        ),
        SKIDPAD,
    )
    assert softer_front.peak_lat_g != base.peak_lat_g


# ── what must move ───────────────────────────────────────────────────────


def test_the_three_layouts_produce_three_laps(gt3):
    """On a circuit, traction binds, so the driven axle decides the lap."""
    rear = _run(_with(gt3, _drive(DriveLayout.RWD)), CIRCUIT)
    front = _run(_with(gt3, _drive(DriveLayout.FWD)), CIRCUIT)
    awd = _run(_with(gt3, _drive(DriveLayout.AWD)), CIRCUIT)

    assert rear.lap_time_s != front.lap_time_s
    assert rear.lap_time_s != awd.lap_time_s
    # The reference car is 52 % front, so the front axle carries less static load than
    # the rear: driving it is the slower of the two single-axle layouts.
    assert front.lap_time_s > rear.lap_time_s
    # Both axles' remaining grip is at least either axle's on its own.
    assert awd.lap_time_s < rear.lap_time_s


def test_free_apportionment_is_the_sum_of_the_two_axle_capacities(gt3):
    """All-wheel drive with no stated split offers exactly the two axles added up.

    The identity is what makes "no split stated" an upper bound rather than a guess:
    no centre differential can hand the whole drive force to whichever axle has room,
    so any real split is a constraint on this sum, and the run says so.
    """
    engine = ApexLapEngine(
        reference_tracks()[CIRCUIT],
        reference_tires()[gt3.tire_front_id],
        reference_tires()[gt3.tire_rear_id],
        reference_front_kinematics(),
        LapConfig(),
    )
    c_awd = engine._constants(_with(gt3, _drive(DriveLayout.AWD)))
    c_fwd = engine._constants(_with(gt3, _drive(DriveLayout.FWD)))
    c_rwd = engine._constants(_with(gt3, _drive(DriveLayout.RWD)))

    node = 12
    speed = 40.0
    a_y = 8.0
    camber = [0.0, 0.0, 0.0, 0.0]
    lltd = engine._base_lltd(c_awd)

    def capacity(c: dict) -> float:
        loads = engine._corner_loads(c, node, speed, a_y, 0.0, lltd)
        grip_axle = [0.0, 0.0]
        for k in range(4):
            fz = float(loads[k])
            axle_cap = engine._capacity(c, loads, camber)[0 if k < 2 else 1]
            tire = engine.tire_front if k < 2 else engine.tire_rear
            scale = c["mu_scale_f"] if k < 2 else c["mu_scale_r"]
            demand = c["mass"] * a_y * (c["wdf"] if k < 2 else (1.0 - c["wdf"]))
            ratio = min(abs(demand) / axle_cap, 1.0)
            grip_axle[0 if k < 2 else 1] += tire.mu_x(fz, float(camber[k])) * scale * fz * (
                max(0.0, 1.0 - ratio * ratio) ** 0.5
            )
        return engine._drive_capacity(c, grip_axle)

    front_only = capacity(c_fwd)
    rear_only = capacity(c_rwd)
    both = capacity(c_awd)
    assert front_only > 0.0 and rear_only > 0.0
    assert both == pytest.approx(front_only + rear_only, rel=1e-12)


def test_a_stated_split_limits_each_axle_to_its_share(gt3):
    """With k on the front, the total is the smaller of front/k and rear/(1-k).

    At k = 0.5 that is exactly twice the weaker axle's capacity, which is what makes a
    fixed split a constraint rather than an average.
    """
    engine = ApexLapEngine(
        reference_tracks()[CIRCUIT],
        reference_tires()[gt3.tire_front_id],
        reference_tires()[gt3.tire_rear_id],
        reference_front_kinematics(),
        LapConfig(),
    )

    def axle_capacities(drive: DriveSpec) -> tuple[float, float]:
        c = engine._constants(_with(gt3, drive))
        loads = engine._corner_loads(c, 12, 40.0, 8.0, 0.0, engine._base_lltd(c))
        caps = engine._capacity(c, loads, [0.0, 0.0, 0.0, 0.0])
        grip = [0.0, 0.0]
        for k in range(4):
            fz = float(loads[k])
            tire = engine.tire_front if k < 2 else engine.tire_rear
            scale = c["mu_scale_f"] if k < 2 else c["mu_scale_r"]
            demand = c["mass"] * 8.0 * (c["wdf"] if k < 2 else (1.0 - c["wdf"]))
            ratio = min(abs(demand) / caps[0 if k < 2 else 1], 1.0)
            grip[0 if k < 2 else 1] += tire.mu_x(fz, 0.0) * scale * fz * (
                max(0.0, 1.0 - ratio * ratio) ** 0.5
            )
        return grip[0], grip[1]

    front, rear = axle_capacities(_drive(DriveLayout.AWD, 0.5))
    c = engine._constants(_with(gt3, _drive(DriveLayout.AWD, 0.5)))
    split_capacity = engine._drive_capacity(c, [front, rear])
    assert split_capacity == pytest.approx(2.0 * min(front, rear), rel=1e-12)
    # And a split that puts more than half on the axle with less room is the stricter of
    # the two, never a blend of them.
    c30 = engine._constants(_with(gt3, _drive(DriveLayout.AWD, 0.3)))
    assert engine._drive_capacity(c30, [front, rear]) == pytest.approx(
        min(front / 0.3, rear / 0.7), rel=1e-12
    )


def test_a_split_at_one_end_is_the_single_axle_layout(gt3):
    """A front-drive car is the front axle and a rear-drive car is the rear axle.

    An all-wheel-drive spec is required to sit strictly inside (0, 1), so the end points are
    tested where they can be stated and approached where they cannot: at 0.999 the all-wheel-drive
    capacity is the front axle's to within a thousandth, and at 0.001 it is the rear axle's.
    """
    engine = ApexLapEngine(
        reference_tracks()[CIRCUIT],
        reference_tires()[gt3.tire_front_id],
        reference_tires()[gt3.tire_rear_id],
        reference_front_kinematics(),
        LapConfig(),
    )
    grip = [12345.0, 6789.0]
    assert engine._drive_capacity(engine._constants(_with(gt3, _drive(DriveLayout.FWD))), grip) == grip[0]
    assert engine._drive_capacity(engine._constants(_with(gt3, _drive(DriveLayout.RWD))), grip) == grip[1]
    nearly_front = engine._drive_capacity(
        engine._constants(_with(gt3, _drive(DriveLayout.AWD, 0.999))), grip
    )
    nearly_rear = engine._drive_capacity(
        engine._constants(_with(gt3, _drive(DriveLayout.AWD, 0.001))), grip
    )
    assert nearly_front == pytest.approx(grip[0] / 0.999, rel=1e-12)
    assert nearly_rear == pytest.approx(grip[1] / 0.999, rel=1e-12)


# ── what a car that says nothing keeps ───────────────────────────────────


def test_a_car_that_states_no_layout_keeps_the_rear_drive_limit(gt3):
    """Every manifest written before this field existed must be bit-identical."""
    unstated = _run(_with(gt3, None), CIRCUIT)
    rear = _run(_with(gt3, _drive(DriveLayout.RWD)), CIRCUIT)
    assert unstated.lap_time_s == rear.lap_time_s
    assert unstated.peak_lat_g == rear.peak_lat_g


def test_a_car_that_states_no_layout_says_so(gt3):
    """Silence is the defect this whole change is about, so silence is reported."""
    unstated = _with(gt3, None)
    basis = unstated.drive_basis()
    assert basis["layout"] == "NOT_STATED"
    assert "rear" in str(basis["traction_allocation"]).lower()
    warnings = unstated.validate_manifest().epistemic_warnings
    assert any(w.startswith("DRIVE_LAYOUT_NOT_STATED") for w in warnings)


def test_the_run_says_what_the_layout_changes_and_what_it_does_not(gt3):
    basis = _with(gt3, _drive(DriveLayout.AWD, 0.4)).drive_basis()
    assert basis["layout"] == "AWD"
    assert basis["torque_split_front"] == pytest.approx(0.4)
    assert "both axles" in str(basis["traction_allocation"]) or "split" in str(
        basis["traction_allocation"]
    )
    # The two halves of the honest answer, both present.
    assert "traction-limited exit" in str(basis["changes"])
    assert "does not depend" in str(basis["does_not_change"])
    assert "power-on" in str(basis["not_modelled"])


def test_an_awd_car_with_no_split_is_reported_as_an_upper_bound(gt3):
    basis = _with(gt3, _drive(DriveLayout.AWD)).drive_basis()
    assert basis["torque_split_front"] is None
    assert "upper bound" in str(basis["traction_allocation"])


# ── the registry ─────────────────────────────────────────────────────────


def test_a_split_that_contradicts_the_layout_is_refused():
    """A split that disagrees with the layout is a contradiction, not a number to average."""
    with pytest.raises(ValueError, match="front-wheel-drive"):
        _drive(DriveLayout.FWD, 0.3)
    with pytest.raises(ValueError, match="rear-wheel-drive"):
        _drive(DriveLayout.RWD, 0.5)
    with pytest.raises(ValueError, match="all-wheel-drive"):
        _drive(DriveLayout.AWD, 0.0)
    with pytest.raises(ValueError, match="all-wheel-drive"):
        _drive(DriveLayout.AWD, 1.0)
    # The consistent ones are accepted.
    _drive(DriveLayout.FWD, 1.0)
    _drive(DriveLayout.RWD, 0.0)
    _drive(DriveLayout.AWD, 0.4)


def test_the_split_is_audited_like_every_other_input():
    """An assumed split is an assumption, and an unsourced published one is a finding."""
    assumed = DriveSpec(
        layout=DriveLayout.AWD,
        provenance=Provenance.ASSUMED_DEFAULT,
        source_ref="no published split for this car; 40/60 is class-typical",
        torque_split_front=Quantity(
            value=0.4,
            unit="1",
            provenance=Provenance.ASSUMED_DEFAULT,
            source_ref="no published split",
        ),
    )
    manifest = vehicle_presets()[GT3].model_copy(update={"drive": assumed})
    validation = manifest.validate_manifest()
    assert "drive_layout" in validation.assumed_defaults
    assert validation.confidence_tier.value == "MIXED_ASSUMED"

    unsourced = DriveSpec(layout=DriveLayout.AWD, provenance=Provenance.PUBLISHED_REF)
    manifest = vehicle_presets()[GT3].model_copy(update={"drive": unsourced})
    validation = manifest.validate_manifest()
    assert "drive_layout" in validation.unsourced_quantities


def test_the_layout_is_in_the_run_hash_and_the_manifest_document(gt3):
    rear = _with(gt3, _drive(DriveLayout.RWD))
    awd = _with(gt3, _drive(DriveLayout.AWD))
    assert rear.run_hash() != awd.run_hash()
    assert awd.to_dict()["drive"]["layout"] == "AWD"
    # A manifest with no drive spec hashes as it did before the field existed.
    assert _with(gt3, None).run_hash() == gt3.model_copy(update={"drive": None}).run_hash()


def test_the_shipped_presets_state_their_layout():
    for manifest in vehicle_presets().values():
        assert manifest.drive is not None
        assert manifest.drive.layout is DriveLayout.RWD
