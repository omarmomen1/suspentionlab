# KIT inner-drum tyre measurements (vendored)

The first measured tyre dataset this repository is allowed to keep. CC BY-NC-SA 4.0:
read `LICENCE` and `ATTRIBUTION` before using it, and do not let anything derived from
it reach the shipped product.

Vendored 2026-12-10 from the RADAR record `10.35097/p0rr2jc5wmf0drf8`. `archive/` holds
the dataset's own bytes; `checksums.sha256` proves it, and `.gitattributes` keeps git
from rewriting the files' CRLF line endings on checkout.

## What is in it

| Item | Count | Notes |
|---|---|---|
| TYDEX 1.3 ASCII files | 60 | 28 in the H axis system, 32 in W |
| Bench and programme deck | 1 | `archive/250331 - KIT FAST Tire Tests.pdf`, 18 slides |

H and W are not duplicates: H is wheel-centred and horizontal to the track, W is
horizontal in the contact point, and the same measurement id reads differently in the
two. LONG files are longitudinal slip sweeps, SIDE are slip-angle sweeps, COMB are
combined.

The published archive also contains a `Slalom course` folder. It is vehicle-simulation
output, not measurement, and it is deliberately not vendored.

## What the data is

- Anonymised 205/55 R17 91H summer tyre, radial, 641 mm overall diameter, rolling
  radius 0.3117 m, on KIT's inner drum with the drum-curvature correction already
  applied.
- Dry asphalt A0-11, 2.4 bar only, ambient 18.7-22.8 C, about 80 km/h, loads 1250,
  4000 and 6000 N, camber settings nominal 0 and about +/-10 deg.
- Processed characteristic curves: force and moment against slip angle or slip ratio.
  There is no raw time series and no tyre temperature channel, so nothing here checks
  a transient, a thermal effect or a relaxation length.

## Reading it

`scripts/validation/tydex.py` is the reader. It takes about fifty lines of real work
and it refuses anything it cannot reconcile rather than guessing:

```python
import sys; sys.path.insert(0, "scripts/validation")
import tydex

files = tydex.read_directory("datasets/kit_inner_drum_2025/archive/KIT_PLOT_DATA")
side = [f for f in files if f.manoeuvre == "SIDE" and f.system == "H"]
f = side[0]
alpha_deg = f.column("SLIPANGL")
fy_n = f.column("FYH")
camber_deg = tydex.inclination_deg(f)      # never the -1G / 1G in the filename
speed_m_s, units = tydex.reconcile_trajvelw(f)   # SIDE: m/s, LONG and COMB: km/h
```

Two things in these files are traps, and the reader handles both explicitly:

1. **`TRAJVELW` is labelled m/s everywhere and is only m/s in the SIDE files.** In LONG
   and COMB it carries km/h. The reader decides by comparing it with wheel speed and
   slip from the same row, not by trusting the label, and raises if neither unit fits.
2. **The camber code in a filename is a bench setting, not an angle.** The `-1G` file
   measures -9.84 deg of `INCLANGL` and the `1G` file +10.33 deg. Read `INCLANGL`.

A third inconsistency is real but harmless if it is known: `RIMWIDTH` reads 7.5 in in
the twelve H LONG headers and 6.5 in everywhere else, including the W LONG files. The
reader exposes `require_consistent_constant`, which raises rather than picking one.

## The tolerance this data can support

Derived from the dataset's own repeat runs, not chosen. The SIDE files at nominal 0
camber come in pairs, and those pairs are the only true repeats in the archive:

| Load | Peak \|Fy\| | Max ΔFy | Mean ΔFy | Max ΔMz |
|---|---|---|---|---|
| 1250 N | 1379 N | 59 N (4.3 %) | 20.5 N (1.5 %) | 3.9 Nm |
| 4000 N | 3986 N | 96 N (2.4 %) | 27.8 N (0.7 %) | 17.4 Nm |
| 6000 N | 5693 N | 193 N (3.4 %) | 117.8 N (2.1 %) | 15.1 Nm |

So a check tighter than about 4.3 % of peak lateral force, or 18 Nm of aligning moment,
is measuring the dataset's own repeatability rather than a tyre model. The LONG and
COMB sweeps have no repeat pair with a matching slip grid, so no repeatability figure
is claimed for them.

## Licence boundary

Non-commercial and share-alike. This directory is not product data: it is not packaged
with the application (setuptools ships `suspensionlab*` only), it is not read by any
runtime code path, and it must not be added to either. Anything derived from it and
published must carry CC BY-NC-SA 4.0 and the credit line in `ATTRIBUTION`.
