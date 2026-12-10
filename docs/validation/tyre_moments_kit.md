# Moment model against the KIT inner-drum measured curves

Inputs fixed in advance: unloaded radius 0.3205 m (641 mm overall diameter, the dataset's own bench deck), vertical stiffness 250 N/mm, section height 104.6 mm (both stated class-typical assumptions for a 205/55R17 at 2.4 bar). Cornering stiffness and friction are taken from each file's own force curve and passed in, so no force is ever moved by this model.

Patch at 4000 N: length 200.0 mm, vertical deflection 16.0 mm, loaded radius 304.5 mm, zero-slip trail L/6 = 33.3 mm.

## Aligning moment, Mz

| file | Fz (N) | camber (deg) | peak \|Mz\| (Nm) | max err (Nm) | RMSE (Nm) | err as % of peak |
|---|---|---|---|---|---|---|
| KIT_SIDE_4FZ000_2P4_12A_-1G_0206_17.TDX | 4000 | -9.78 | 53.1 | 18.79 | 13.07 | 35.4% |
| KIT_SIDE_1FZ250_2P4_12A_0G_0206_19.TDX | 1250 | +0.29 | 8.5 | 8.95 | 6.32 | 105.5% |
| KIT_SIDE_1FZ250_2P4_12A_0G_0206_20.TDX | 1250 | +0.22 | 12.1 | 10.08 | 6.99 | 83.5% |
| KIT_SIDE_4FZ000_2P4_12A_0G_0206_15.TDX | 4000 | +0.73 | 44.1 | 12.67 | 8.83 | 28.7% |
| KIT_SIDE_4FZ000_2P4_12A_0G_0206_16.TDX | 4000 | +0.74 | 46.4 | 11.07 | 8.08 | 23.8% |
| KIT_SIDE_6FZ000_2P4_12A_0G_0206_13.TDX | 6000 | +0.71 | 108.7 | 28.60 | 14.75 | 26.3% |
| KIT_SIDE_6FZ000_2P4_12A_0G_0206_14.TDX | 6000 | +0.76 | 94.2 | 14.52 | 7.24 | 15.4% |
| KIT_SIDE_4FZ000_2P4_12A_1G_0206_18.TDX | 4000 | +10.35 | 43.7 | 16.55 | 7.54 | 37.8% |

## Overturning moment, Mx

Measured in the H system, so it carries the lateral force one loaded radius below the wheel centre. The model column is that term only; the last column is what the geometric inclination offset would have added if it were switched on, which the data does not support.

| file | Fz (N) | camber (deg) | mean meas Mx (Nm) | mean model Mx (Nm) | geometric camber term if on (Nm) |
|---|---|---|---|---|---|
| KIT_SIDE_4FZ000_2P4_12A_-1G_0206_17.TDX | 4000 | -9.78 | -22.24 | -14.44 | +71.07 |
| KIT_SIDE_1FZ250_2P4_12A_0G_0206_19.TDX | 1250 | +0.29 | -12.25 | -5.43 | -0.66 |
| KIT_SIDE_1FZ250_2P4_12A_0G_0206_20.TDX | 1250 | +0.22 | -11.57 | -8.19 | -0.50 |
| KIT_SIDE_4FZ000_2P4_12A_0G_0206_15.TDX | 4000 | +0.73 | -27.47 | -17.25 | -5.33 |
| KIT_SIDE_4FZ000_2P4_12A_0G_0206_16.TDX | 4000 | +0.74 | -23.96 | -18.81 | -5.40 |
| KIT_SIDE_6FZ000_2P4_12A_0G_0206_13.TDX | 6000 | +0.71 | -24.83 | -24.29 | -7.78 |
| KIT_SIDE_6FZ000_2P4_12A_0G_0206_14.TDX | 6000 | +0.76 | -30.59 | -28.19 | -8.32 |
| KIT_SIDE_4FZ000_2P4_12A_1G_0206_18.TDX | 4000 | +10.35 | -29.72 | -22.90 | -75.17 |

## Vertical stiffness sensitivity of the trail

| kz (N/mm) | patch L (mm) | trail at 1 deg (mm) | Mz err at 1 deg | Mz err at 4 deg |
|---|---|---|---|---|
| 200 | 222.9 | 29.77 | +5.84 Nm | +16.84 Nm |
| 250 | 200.0 | 26.71 | +1.80 Nm | +12.67 Nm |
| 300 | 183.0 | 24.44 | -1.20 Nm | +9.56 Nm |
