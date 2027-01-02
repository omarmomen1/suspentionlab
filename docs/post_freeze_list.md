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
