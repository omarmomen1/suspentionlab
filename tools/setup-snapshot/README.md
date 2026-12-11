# Setup Snapshot: how to produce one

The 40 euro product sold at https://suspendlab.gumroad.com/l/setup-snapshot
Gumroad product id `bmfpx`, seller `suspendlab`. Price is set in EUR (40); Gumroad
charges in USD, so the buyer page shows a converted figure that moves with the rate.

The deliverable is one A4 page, delivered as a PDF within 24 hours of the buyer's
last number arriving. Actual production time is 30 to 45 minutes.

## Files here

- `render.py` computes the numbers and renders the page to PDF.
- `inputs.example.json` is the worked example on the listing (stock Mazda MX-5 NA,
  every assumed value labelled ASSUMED). Run it to check the toolchain still works.
- `setup-snapshot-example.pdf` is that example, rendered.
- `cover.html` (1280x720) and `thumb.html` (600x600) are the listing artwork.
  Render with:
  `google-chrome --headless --disable-gpu --no-sandbox --hide-scrollbars --window-size=1280,720 --screenshot=cover.png file://$PWD/cover.html`

## The six inputs and what each one maps to

Ask for these in one message. They come in on the Gumroad receipt reply, on the
post-purchase page, or by email.

1. Car, year, anything changed -> page title, and the context line.
2. Weight, or corner weights, plus driver weight -> `test_weight_kg`. If they send
   corner weights, add the four and use the total; the front pair over the total is
   `front_split`. If they send only kerb weight and a distribution, use those.
3. Spring rates front and rear, and bar settings -> `spring_f_nmm`, `spring_r_nmm`,
   and a row in `inputs`. Bars do not enter the two computations below; say so on the
   page rather than implying they are included.
4. Tyre make, model, cold pressures -> an `inputs` row. Never a computation.
5. What the car does wrong, and when -> decides which three changes go in section 3.
6. Setup sheet or telemetry screenshot, if they have one -> replaces ASSUMED tags with
   YOUR SHEET where it supplies the value, and can add a row.

Motion ratios, track widths and static split, when the buyer does not give them: take
the published figure for that car and tag it PUBLISHED. If you cannot find one, tag it
ASSUMED and say so on the page. Never quietly guess.

## The two computations

Both are in `render.py`, function `compute`. Do not do them by hand.

1. Ride frequency, per axle.
   `k_wheel = k_spring_N_per_mm * 1000 * motion_ratio^2`  (N/m)
   `m_corner = test_weight_kg * axle_split / 2`           (kg)
   `f = sqrt(k_wheel / m_corner) / (2*pi)`                (Hz)
   Worked example, front: 30 N/mm, MR 0.65 -> k_wheel 12675 N/m; 1030 kg at 51% ->
   262.6 kg per corner -> 1.11 Hz. Rear: 22 N/mm, MR 0.72 -> 11405 N/m; 252.3 kg ->
   1.07 Hz.

2. Roll stiffness share, springs only.
   `K_axle = k_wheel * track^2 / 2 * pi/180`   (N.m per degree)
   `front_share = 100 * K_front / (K_front + K_rear)`
   Worked example: front 221.5, rear 196.5 N.m/deg -> 53.0% front.
   Bars are deliberately excluded. If the buyer gives bar rates, add them as a second
   figure and label it, do not silently fold them in.

A spring change is the same two formulas with the new rate. Example: rear 22 -> 24
N/mm gives 1.12 Hz and moves the front share to 50.8%.

## Producing an order

1. Collect the six inputs. If one is missing, ask once, then proceed with what you
   have and tag the gap ASSUMED on the page. Do not stall the order.
2. Copy `inputs.example.json` to `orders/<order-ref>.json` and fill it in. Every row in
   `inputs` needs a tag: YOUR SHEET, YOURS, PUBLISHED or ASSUMED.
3. Run `python3 render.py orders/<order-ref>.json out.pdf` and read the printed
   `computed` line. Check the two frequencies and the share against the inputs.
4. Write section 3: three changes, ranked, each with the number it moves. Where a lever
   has no number from the data given (camber, tyre pressures, damper settings), say so
   in that row instead of inventing one.
5. Fill section 4 honestly: no lap time, no damper advice without damper data, no aero
   without ride heights and wing angles. Name what the 300 euro report adds.
6. Render, then check the page before sending:
   - one A4 page, nothing spilling to a second
   - every input row carries a tag
   - the computed numbers match the printed `computed` line
   - no lap time, grip figure or downforce number anywhere
   - the car and the complaint in the buyer's own words
7. Send the PDF to the buyer with a two-line note saying what the three changes are
   and what to send if they want the full report.

## What the page must never do

- Predict a lap time, a grip figure or a balance number it did not compute.
- Present an assumed input as measured.
- Give damper or aero advice without damper or aero data.
- Promise the 300 euro report's contents.
