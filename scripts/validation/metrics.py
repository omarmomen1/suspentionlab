"""Plain error metrics for method validation. Stdlib only. No physics here."""
import math
from typing import Sequence


def _check(a: Sequence[float], b: Sequence[float]) -> int:
    if len(a) != len(b):
        raise ValueError("measured and predicted must be the same length")
    if len(a) < 2:
        raise ValueError("need at least two points")
    if any(not math.isfinite(x) for x in list(a) + list(b)):
        raise ValueError("values must be finite")
    return len(a)


def rmse(measured: Sequence[float], predicted: Sequence[float]) -> float:
    n = _check(measured, predicted)
    return math.sqrt(sum((m - p) ** 2 for m, p in zip(measured, predicted)) / n)


def bias(measured: Sequence[float], predicted: Sequence[float]) -> float:
    """Mean of predicted minus measured. Positive means the model over-predicts."""
    n = _check(measured, predicted)
    return sum(p - m for m, p in zip(measured, predicted)) / n


def r_squared(measured: Sequence[float], predicted: Sequence[float]) -> float:
    """Coefficient of determination against the measured mean. Can be negative."""
    n = _check(measured, predicted)
    mean = sum(measured) / n
    ss_tot = sum((m - mean) ** 2 for m in measured)
    if ss_tot == 0:
        raise ValueError("measured values are constant, R squared is undefined")
    return 1.0 - sum((m - p) ** 2 for m, p in zip(measured, predicted)) / ss_tot
