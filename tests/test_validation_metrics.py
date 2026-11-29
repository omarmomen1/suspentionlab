import pathlib
import subprocess
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "scripts" / "validation"))
from metrics import bias, r_squared, rmse  # noqa: E402

FETCH = pathlib.Path(__file__).parent.parent / "scripts" / "validation" / "fetch_stanford_thunderhill.py"


def test_metrics_known_values():
    m = [1.0, 2.0, 3.0, 4.0]
    assert rmse(m, m) == 0.0
    assert rmse(m, [2.0, 3.0, 4.0, 5.0]) == pytest.approx(1.0)
    assert bias(m, [2.0, 3.0, 4.0, 5.0]) == pytest.approx(1.0)
    assert r_squared(m, m) == pytest.approx(1.0)
    assert r_squared(m, [2.5] * 4) == pytest.approx(0.0)


def test_metrics_refuse_bad_input():
    with pytest.raises(ValueError):
        rmse([1.0], [1.0])
    with pytest.raises(ValueError):
        rmse([1.0, 2.0], [1.0])
    with pytest.raises(ValueError):
        rmse([1.0, float("nan")], [1.0, 2.0])
    with pytest.raises(ValueError):
        r_squared([3.0, 3.0], [1.0, 2.0])


def test_fetch_prints_licence_and_refuses_without_acknowledgement():
    p = subprocess.run([sys.executable, str(FETCH), "--file-url", "https://example.invalid/x.csv"], capture_output=True, text=True)
    assert p.returncode == 2
    assert "NOT GT3 VALIDATION" in p.stdout
    assert "CC BY-SA 4.0" in p.stdout
    assert "accept-cc-by-sa" in p.stderr


def test_fetch_refuses_http_and_in_repo_destinations(tmp_path):
    p = subprocess.run([sys.executable, str(FETCH), "--accept-cc-by-sa", "--file-url", "http://example.invalid/x.csv", "--dest", str(tmp_path)], capture_output=True, text=True)
    assert p.returncode == 2 and "non-https" in p.stderr
    repo = FETCH.resolve().parents[2]
    p = subprocess.run([sys.executable, str(FETCH), "--accept-cc-by-sa", "--file-url", "https://example.invalid/x.csv", "--dest", str(repo / "docs")], capture_output=True, text=True)
    assert p.returncode == 2 and "inside the repository" in p.stderr


def test_bicycle_fit_recovers_known_parameters_from_synthetic_data(tmp_path):
    """Synthetic data only (generated here, not from the Stanford set): the fit must recover L and K."""
    import numpy as np
    import bicycle_holdout as bh

    L, K = 2.7, 0.004
    rng = np.random.default_rng(1)
    t = np.linspace(0, 60, 3000)
    vx = 20 + 8 * np.sin(t / 7.0)
    delta = 0.03 * np.sin(t / 3.0) + 0.01 * np.sin(t / 1.1)
    r = vx * delta / (L + K * vx ** 2)
    d = {"t_s": t, "Vx_mps": vx, "yawRate_radps": r, "roadWheelAngle_rad": delta, "ayCG_mps2": vx * r}
    m = bh.select(d)
    assert m.sum() > 200
    L_fit, K_fit = bh.fit(d, m)
    assert L_fit == pytest.approx(L, rel=1e-6)
    assert K_fit == pytest.approx(K, rel=1e-6)
    assert rmse(r[m], bh.predict(d, m, L_fit, K_fit)) < 1e-9
