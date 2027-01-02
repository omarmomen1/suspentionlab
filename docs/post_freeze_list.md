# Deferred until after the freeze

Two defects found in the live audit on 2 January 2027. Neither stops the app being usable, both
were left alone on purpose, and both are recorded here so they are not rediscovered from scratch.

## 1. The API process grows after it boots

Recorded in [api_memory_growth.md](api_memory_growth.md): 330.8 MB resident immediately after a
deploy, 420 MB later when a sweep was refused, against a 512 MB ceiling and a 96 MB reserve.
Unfixed, undiagnosed, and not to be worked around by lowering the reserve.

## 2. An intermittent 500 on /investigate, and the traceback it shows

**What happens.** Press Run experiment on /investigate, and occasionally the run fails with a 500.
The page shows the raw server exception in its alert. Seen once, at 06:57 on 2 January, and not
again: the same question, same account, a minute later, ran clean. Roughly one solver run in a
dozen across the night.

**What it said.** The alert read `Verification run failed:` followed by a pending Task inside
`SimulationService.execute_or_enqueue()` at `simulation_service.py:313`, ending
`got Future <Future pending cb=[BaseProtocol._on_waiter_completed()]> attached to a different loop`.
The path in the message was the container's `/app/src/suspensionlab/...`.

**What that means.** A task awaiting the job inline (this deployment takes the synchronous
serverless branch of `execute_or_enqueue`, so there is no queue in the middle) reached an object
bound to a different event loop: a protocol waiter, so an asyncio connection, not a plain lock.
The request path is `execute_or_enqueue` → `_run_job_async` → `_solve_in_thread`, and the solver
call itself goes through `asyncio.to_thread` behind `solver_lock.run_locked`. One of those
connections is being created on one loop and awaited on another. Not pinned further: it does not
reproduce on demand, and the process is a single uvicorn worker on a single loop, so the second
loop must come from a thread.

**What to do after the freeze.** In this order:

1. Log properly. We cannot read the platform's logs, so today the traceback in the browser alert
   is the only evidence of this failure anywhere. Before hiding it, make sure the server writes the
   same detail somewhere we can read, with the job id and the loop identity of the failing object.
2. Then show the user a reference, not a traceback: a plain sentence and a correlation id they can
   quote, with the detail left in the log.
3. Then find the loop-bound object. Reproducing needs two requests that overlap, or a thread that
   outlives its request.

Hiding the message first would delete the only copy of the evidence, which is why it is still
showing.

## 3. An availability gate on /sensitivity

**What it would do.** Read the API's memory budget before firing the sweep, and when the instance
has no headroom, say so on the page instead of sending 400 solves that cannot be afforded.

**Why it is not in the freeze.** The number it needs is not reachable from the page as the app is
deployed. A browser fetch from the page to `suspensionlab-api-docker.onrender.com/health` fails: the
app reaches its API through its own host, not directly, and the frontend is a static export, so
there is no frontend server route that could read the budget on the page's behalf. A gate that
cannot read its input is worse than no gate — it either never blocks, or blocks on a guess.

**What it needs.** One proxied health path on the worker in front of the app, or the budget
returned by an endpoint the page already calls. Then the gate is a small frontend change.

**Why it can wait.** The page works when the instance is healthy. When it is not, the refusal is
honest and precisely worded: it names the ceiling, the resident figure, the free figure and the
reserve, so a user who hits it can see it is the instance and not their inputs.
