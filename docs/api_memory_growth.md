# The API process grows after it boots, and the memory guard refuses once it does

Recorded 2 January 2027, from the live audit. This is a leak candidate, not a diagnosis: nothing
here was fixed, and the point of writing it down is that it does not get lost after the freeze.

## What was measured

| When | Figure | Source |
| --- | --- | --- |
| Immediately after the deploy of `b28f4793` | ceiling 512 MB, resident 330.8 MB, free 85.2 MB, reserve 96 MB | `GET /health` → `memory` |
| A few hours into that instance's life, on a refused sweep | ceiling 512 MB (read from the container's cgroup limit), resident 420 MB, free 0 MB | the 413 refusal body from `POST /api/v1/simulate/sweep` |

So the process boots at about 331 MB and had reached about 420 MB, roughly 90 MB of growth, by the
time a surface sweep was refused. The guard's arithmetic is right: `free = ceiling − resident −
reserve`, and 512 − 420 − 96 is negative, so free clamps to 0 and a 0.55 MB request is refused.

What that means in practice: `/sensitivity` is not a dead page and its button is not broken. It
works when the instance is young — the same page, same account, same inputs computed successfully
minutes after an identical request was refused — and it stops working once the process has grown
past the reserve. That is why nobody had noticed: it depends on how long the instance has been up.

## What is not known

- Whether the growth is a leak or ordinary caching and fragmentation. Nothing instruments it.
- Where it goes. The scientific stack is not the bulk: measured locally in the same environment,
  bare python is 13 MB, +numpy 29 MB, +scipy 31 MB, +pandas 68 MB cumulative. The rest of the
  331 MB boot footprint is the application's own imports.
- Whether it plateaus. One instance was seen at 331 MB after a deploy and 420 MB later; that is two
  points, not a curve.

## What exists now because of it

`GET /health` publishes the five numbers the guard decides on — `ceiling_mb`, `limit_source`,
`resident_mb`, `free_mb`, `reserve_mb` — so "can this instance do X" is a curl rather than an
argument. It publishes nothing else. The refusal message no longer prints a baseline when the
ceiling was read from the container, because the baseline is captured lazily and is only used when
the ceiling was assumed; printing it beside a resident figure read in the same breath implied a
growth comparison the code never made.

## What not to do about it in the freeze

Do not lower `RESERVE_MB` (96) to buy headroom. A guard that refuses a 0.55 MB request when 92 MB
is free looks over-conservative, and it may be, but changing a safety margin on a 512 MB container
during a freeze turns a refused request into an OOM kill of the whole service. That is a
post-freeze decision with its own evidence.
