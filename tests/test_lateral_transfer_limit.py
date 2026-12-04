import pytest

from suspensionlab.shared.lateral_transfer import limit_lateral_transfer


def test_below_lift_is_unchanged():
    assert limit_lateral_transfer(8000.0, 8000.0, 1.5, 1.5, 1000.0, 500.0) == (1000.0, 500.0)


def test_front_lift_moves_moment_to_rear_and_keeps_total_moment():
    f, r = limit_lateral_transfer(4000.0, 6000.0, 1.5, 1.4, 3000.0, 400.0)
    assert f == pytest.approx(2000.0)                      # front capped at N/2
    assert f * 1.5 + r * 1.4 == pytest.approx(3000.0 * 1.5 + 400.0 * 1.4)
    assert abs(r) <= 3000.0


def test_both_axles_lifted_drops_unreactable_moment_and_never_exceeds_caps():
    f, r = limit_lateral_transfer(4000.0, 4000.0, 1.5, 1.5, 9000.0, 9000.0)
    assert (f, r) == (2000.0, 2000.0)


def test_sign_symmetry():
    f, r = limit_lateral_transfer(4000.0, 6000.0, 1.5, 1.4, -3000.0, -400.0)
    f2, r2 = limit_lateral_transfer(4000.0, 6000.0, 1.5, 1.4, 3000.0, 400.0)
    assert (f, r) == (-f2, -r2)
