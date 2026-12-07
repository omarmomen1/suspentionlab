"""Lateral load transfer limited by wheel lift, shared by the QSS lap sim and ApexSim.

Convention (rigid body, moments about the ground roll axis): an axle that is
asked to carry a share of the roll moment moves ``d = share * m * a_y * h / t``
from its inner wheel to its outer wheel. The outer wheel gains ``d`` and the
inner wheel loses ``d``.

Limit: an axle cannot move more than half of its own vertical load ``N / 2``
(inner wheel at zero). When an axle reaches wheel lift, the roll moment it cannot
carry (``(d_requested - d_carried) * t``) is moved to the other axle, which is
itself limited the same way. If both axles lift, the remaining roll moment is not
reacted by the tyres (the car rolls over); it is dropped, never invented.
"""
from __future__ import annotations


def _clip(x: float, cap: float) -> float:
    return max(-cap, min(cap, x))


def limit_lateral_transfer(
    n_front: float, n_rear: float, track_f: float, track_r: float, d_front: float, d_rear: float
) -> tuple[float, float]:
    """Return (d_front, d_rear), the signed per-wheel transfers after wheel-lift limiting.

    ``n_front`` and ``n_rear`` are the axle vertical loads before lateral transfer
    [N]; ``d_front`` and ``d_rear`` the requested per-wheel transfers [N]
    (positive moves load to the right-hand wheel).
    """
    cap_f = max(n_front, 0.0) / 2.0
    cap_r = max(n_rear, 0.0) / 2.0
    f = _clip(d_front, cap_f)
    r = _clip(d_rear, cap_r)
    unmet_f = (d_front - f) * track_f
    unmet_r = (d_rear - r) * track_r
    if unmet_f != 0.0:
        r = _clip(r + unmet_f / track_r, cap_r)
    if unmet_r != 0.0:
        f = _clip(f + unmet_r / track_f, cap_f)
    return f, r
