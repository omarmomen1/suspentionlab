"""A recorder-wrapped aero map survives being deep-copied, which the producer relies on.

`AeroDomainRecorder` proxies the map it wraps: every attribute it does not own is looked up on the
map. `copy.deepcopy` probes `__deepcopy__`, `__getstate__` and `__setstate__` on the object before it
is reconstructed, and at that point the wrapped map does not exist yet. Delegating those private
lookups re-enters `__getattr__` with nothing to delegate to, and it recurses until the interpreter
stops it.

That is not hypothetical. The Phase 3H producer deep-copies its params, so a recorder installed on
the map made the whole run die with RecursionError before it wrote a single artifact. These tests pin
both halves of the fix: private names are refused, and the copy works and keeps recording.
"""
import copy

import pytest

from suspensionlab.physics.dynamic_lap_sim import DynamicVehicleParams
from suspensionlab.physics.suspension_aero_coupling import MultidimensionalAeroMap
from scripts.run_phase3h_forensic import AeroDomainRecorder

# One ride height inside the map's declared domain, one deliberately below it.
CALLS = ((30.0, 55.0), (15.0, 55.0))


def _recorded_params():
    params = DynamicVehicleParams()
    params.aero_map = AeroDomainRecorder(params.aero_map, "unit")
    return params


def test_a_recorder_refuses_private_attribute_lookups_instead_of_delegating_them():
    """The proxy answers for its own private state. `_map` exists; anything else private does not.

    Only names that do not exist on `object` are asserted here. `__getstate__` deliberately is not one
    of them: Python 3.11 gave every object a `__getstate__`, so on 3.11 that lookup resolves on the type
    and `__getattr__` is never consulted. Asserting it would pass on 3.10 and fail on 3.11 for a reason
    that has nothing to do with this guard. `__deepcopy__` is the probe that actually recursed, and
    `object` does not define it on any supported interpreter.
    """
    rec = AeroDomainRecorder(MultidimensionalAeroMap(), "unit")
    with pytest.raises(AttributeError):
        rec.__deepcopy__            # noqa: B018 - the lookup itself is what must raise
    with pytest.raises(AttributeError):
        rec._no_such_private_name   # noqa: B018


def test_a_recorder_still_answers_for_the_map_it_wraps():
    """The guard must not break the proxying the recorder exists for."""
    wrapped = MultidimensionalAeroMap()
    rec = AeroDomainRecorder(wrapped, "unit")
    assert rec.rh_min_mm == wrapped.rh_min_mm
    assert rec.rh_max_mm == wrapped.rh_max_mm


def test_params_with_a_recorder_installed_can_be_deep_copied():
    """The case that killed the producer: a deep copy of params whose map is a recorder."""
    params = _recorded_params()
    before = params.aero_map.evaluations

    copied = copy.deepcopy(params)

    assert copied is not params
    assert isinstance(copied.aero_map, AeroDomainRecorder)
    # The copy records on its own instance, not on the original's.
    copied.aero_map.evaluate(*CALLS[0])
    assert copied.aero_map.evaluations == before + 1
    assert params.aero_map.evaluations == before


def test_the_deep_copied_recorder_still_evaluates_and_records():
    """A copy that cannot evaluate would be as useless as one that cannot be copied."""
    copied = copy.deepcopy(_recorded_params())
    reference = MultidimensionalAeroMap()

    for front, rear in CALLS:
        assert copied.aero_map.evaluate(front, rear) == reference.evaluate(front, rear)

    report = copied.aero_map.report()
    assert report["evaluations"] == len(CALLS)
    assert report["evaluations_outside_domain"] == sum(
        front < copied.aero_map.rh_min_mm or front > copied.aero_map.rh_max_mm
        for front, _rear in CALLS
    )
