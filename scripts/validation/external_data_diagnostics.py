#!/usr/bin/env python3
"""Optional external-data diagnostics. No acceptance threshold or validation badge.

Raw datasets and result files must remain outside the repository. This script does
not fit parameters, shift time, or edit production physics. Excel support requires
openpyxl in the research environment, not in the production dependency set.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[2]


def outside_repo(path: str | Path) -> Path:
    resolved = Path(path).resolve()
    if resolved == REPO or REPO in resolved.parents:
        raise ValueError("Raw data and generated results must stay outside the repository")
    return resolved


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def paired_metrics(time, measured, predicted) -> dict:
    t, y, p = (np.asarray(v, dtype=float) for v in (time, measured, predicted))
    if not (t.ndim == y.ndim == p.ndim == 1 and len(t) == len(y) == len(p)):
        raise ValueError("Expected equal-length 1D time/measured/predicted arrays")
    if len(t) < 3 or not all(np.isfinite(v).all() for v in (t, y, p)):
        raise ValueError("Expected at least three finite samples")
    if not (np.diff(t) > 0).all():
        raise ValueError("Time must be strictly increasing")
    err = float(np.sqrt(np.mean((y - p) ** 2)))
    std = float(np.std(y))
    return {'samples': len(t), 'rmse': err, 'bias': float(np.mean(p-y)),
            'nrmse_std': err / std if std > 0 else None}


def read_workbook(path: Path):
    import pandas as pd

    return pd.read_excel(path, header=None)


def numeric_columns(frame, start, count):
    import pandas as pd

    # Workbooks have a full time column after some channels end. Trim only a
    # trailing incomplete suffix, never an interior gap or an alignment offset.
    raw = frame.iloc[2:, start:start+count].apply(pd.to_numeric, errors='coerce')
    complete = raw.notna().all(axis=1).to_numpy()
    if not complete.any():
        raise ValueError('No complete numeric workbook samples')
    first_bad = int(np.where(~complete)[0][0]) if (~complete).any() else len(raw)
    if complete[first_bad:].any():
        raise ValueError('Missing/non-numeric interior workbook sample')
    return raw.iloc[:first_bad].to_numpy(float)


def quanser(root: Path) -> dict:
    from suspensionlab.physics.quarter_car import (
        CanonicalRoadProfile, QuarterCarParams, simulate_time_response,
    )

    names = ['Body position.xlsx', 'acceleration.xlsx', 'body velocity.xlsx']
    body, accel, vel = [read_workbook(root / n) for n in names]
    # Published nominal rig, NOT parameters confirmed for this acquisition.
    # Uniform 10x M/C/K scaling preserves displacement and acceleration transfer
    # functions and avoids production road-car stiffness guards. MR=1, no tuning.
    p = QuarterCarParams(m_s=24.5, m_u=10, k_s=9000, c=75, k_t=12500,
                         c_t=50, MR=1, enable_contact_loss=False)
    rows = []
    for j, label in enumerate(['step', 'stairs', 'variable_frequency', 'sine', 'bump']):
        z = numeric_columns(body, 7*j, 3)
        a = numeric_columns(accel, 6*j, 2)
        v = numeric_columns(vel, 6*j, 2)
        # Different workbook lengths are reported; compare common timestamps only.
        t, iz, ia = np.intersect1d(z[:, 0], a[:, 0], return_indices=True)
        t, it, iv = np.intersect1d(t, v[:, 0], return_indices=True)
        iz, ia = iz[it], ia[it]
        if len(t) < 3 or t[0] != 0 or not np.allclose(np.diff(t), .001, atol=1e-8):
            raise ValueError('Expected aligned 1 kHz samples starting at zero')
        road, y, measured_a, measured_v = z[iz, 1], z[iz, 2], a[ia, 1], v[iv, 1]
        sim = simulate_time_response(p, CanonicalRoadProfile(x=t*20, z=road),
                                     t_eval_dt=.001)
        # CanonicalRoadProfile is spatial. x=t*20 exactly cancels the API's
        # documented 20 m/s conversion, preserving the measured temporal road.
        st = np.asarray(sim['time'])
        if st[-1] + .0011 < t[-1]:
            raise ValueError('Simulation did not cover the measured time span')
        in_span = t <= st[-1]
        metrics = {}
        for name, obs, key in [('body_m', y, 'z_s'), ('accel_mps2', measured_a, 'ddz_s')]:
            metrics[name] = paired_metrics(t[in_span], obs[in_span], np.interp(t[in_span], st, sim[key]))
        corr = lambda x, yy: float(np.corrcoef(x, yy)[0, 1])
        rows.append({'profile': label, 'workbook_lengths': [len(z), len(a), len(v)],
                     'aligned_samples': len(t), 'metrics': metrics,
                     'body_initial_m': float(y[0]),
                     'velocity_vs_body_derivative_correlation': corr(measured_v, np.gradient(y, t)),
                     'accel_vs_velocity_derivative_correlation': corr(measured_a, np.gradient(measured_v, t))})
    return {'scope': 'LAB RIG METHOD DIAGNOSTIC, NOT GT3 VALIDATION',
            'source': 'https://data.mendeley.com/datasets/v886n2rwp4/1',
            'licence_evidence': 'https://api.datacite.org/dois/10.17632/v886n2rwp4.1',
            'licence': 'CC BY 4.0', 'creator': 'Mohammad Salah (2025)',
            'nominal_parameter_source': 'https://wrap.warwick.ac.uk/id/eprint/191542/',
            'files': {n: sha256(root/n) for n in names},
            'settings': {'uniform_M_C_K_scale': 10, 'zero_initial_state': True,
                         'contact_loss': False, 'time_shift': 0, 'fitted_parameters': 0},
            'limitations': ['Nominal parameters are not confirmed for this acquisition.',
                            'Sine initial body displacement is not the model zero initial state.',
                            'Workbook derivative checks are diagnostics, not independent sensor certification.',
                            'No pass/fail tolerance was set; a completed run is not model validation.'],
            'profiles': rows}


def aero(geometry: Path, forces: Path) -> dict:
    import pandas as pd

    g, f = pd.read_csv(geometry, skipinitialspace=True), pd.read_csv(forces)
    if g['Run'].duplicated().any() or f['run'].duplicated().any():
        raise ValueError('Duplicate run identifiers')
    d = g.merge(f, left_on='Run', right_on='run', validate='one_to_one')
    other = [k for k in g if k not in ['Run', 'Vehicle_Ride_Height', 'Vehicle_Pitch']]
    groups = d.groupby(other).size()
    return {'scope': 'CFD DATA SUITABILITY, NOT MEASURED AERO VALIDATION',
            'source': 'https://huggingface.co/datasets/neashton/drivaerml',
            'licence': 'CC BY-SA 4.0', 'geometry_sha256': sha256(geometry),
            'forces_sha256': sha256(forces), 'geometry_rows': len(g),
            'force_rows': len(f), 'matched_rows': len(d),
            'groups_with_repeated_non_height_pitch_geometry': int((groups > 1).sum()),
            'limitation': 'No causal fixed-car height sensitivity can be identified directly when every non-height geometry is different.'}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--quanser-dir')
    ap.add_argument('--aero-geometry')
    ap.add_argument('--aero-forces')
    ap.add_argument('--out', required=True)
    args = ap.parse_args(argv)
    target = outside_repo(args.out)
    result = {'acceptance_claim': False, 'method': 'No fitting; report disagreement without changing physics.'}
    if args.quanser_dir:
        result['quanser'] = quanser(outside_repo(args.quanser_dir))
    if bool(args.aero_geometry) != bool(args.aero_forces):
        ap.error('Both aero CSV paths are required together')
    if args.aero_geometry:
        result['aero'] = aero(outside_repo(args.aero_geometry), outside_repo(args.aero_forces))
    target.write_text(json.dumps(result, indent=2, allow_nan=False)+'\n')
    print(f'Diagnostic complete; acceptance_claim=false. Results: {target}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
