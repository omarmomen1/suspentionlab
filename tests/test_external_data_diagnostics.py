"""Harness contracts only. Fixtures below are synthetic, not measured validation."""
from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts/validation/external_data_diagnostics.py'
spec = importlib.util.spec_from_file_location('external_diagnostics', SCRIPT)
h = importlib.util.module_from_spec(spec)
spec.loader.exec_module(h)


def test_outside_repo_refuses_repository_paths(tmp_path):
    with pytest.raises(ValueError, match='outside'):
        h.outside_repo(SCRIPT)
    assert h.outside_repo(tmp_path) == tmp_path.resolve()


def test_metrics_zero_variance_is_not_fake_perfect_agreement():
    assert h.paired_metrics([0, 1, 2], [1, 1, 1], [2, 2, 2]) == {
        'samples': 3, 'rmse': 1.0, 'bias': 1.0, 'nrmse_std': None,
    }


def test_metrics_rejects_bad_alignment():
    with pytest.raises(ValueError, match='increasing'):
        h.paired_metrics([0, 1, 1], [0, 1, 2], [0, 1, 2])
    with pytest.raises(ValueError, match='finite'):
        h.paired_metrics([0, 1, 2], [0, np.nan, 2], [0, 1, 2])


def test_workbook_trims_trailing_incomplete_but_never_interior_gap():
    pd = pytest.importorskip('pandas')
    f = pd.DataFrame([['Time', 'Passive'], ['s', 'm'], [0, 1], [1, 2], [2, None]])
    np.testing.assert_equal(h.numeric_columns(f, 0, 2), [[0, 1], [1, 2]])
    f.loc[5] = [3, 4]
    with pytest.raises(ValueError, match='interior'):
        h.numeric_columns(f, 0, 2)


def test_aero_does_not_infer_controlled_sweep_from_joint_geometry_changes(tmp_path):
    pd = pytest.importorskip('pandas')
    g, f = tmp_path/'geo.csv', tmp_path/'forces.csv'
    pd.DataFrame({'Run': [1, 2, 3], 'Vehicle_Ride_Height': [0, 1, 2],
                  'Vehicle_Pitch': [0, 0, 0], 'Vehicle_Length': [1, 2, 3]}).to_csv(g, index=False)
    pd.DataFrame({'run': [1, 2, 3], 'cl': [.1, .2, .3]}).to_csv(f, index=False)
    r = h.aero(g, f)
    assert r['matched_rows'] == 3
    assert r['groups_with_repeated_non_height_pitch_geometry'] == 0
