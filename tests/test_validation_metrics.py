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
