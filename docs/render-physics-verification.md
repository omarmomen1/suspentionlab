# Render API physics deploy check

Every API process runs a fixed-input native kinematics smoke test after startup
initialization. The result is logged with `PHYSICS_DEPLOY_CHECK` and cached at
`GET /health/physics`, returning 200 for pass or 503 for failure. It accepts no
user input, exposes no credentials, and does not solve again on every health poll.
The child process has a 20-second wall-clock timeout by default, including import time. Set `PHYSICS_DEPLOY_CHECK_TIMEOUT_SECONDS` (5 to 300) on slow instances. A Render Free instance (0.1 CPU) exceeded 20 seconds in a disposable test.
Native crashes and timeouts fail the check. Each worker records its own result.

The synthetic geometry is a parallelogram with equal 300 mm lateral arm spans,
a vertical upright, and a parallel tie rod. At wheel travels -30, -15, 0, 15,
and 30 mm, camber and toe remain zero, longitudinal displacement stays zero,
and lateral displacement is `sqrt(300^2 - travel^2) - 300` mm. These are analytic
expectations, not snapshots fitted to this solver. Angle tolerance is 0.00001
degrees, track tolerance 0.0001 mm. The check also requires convergence, loaded
C++ in backend info, C++ as the actual solve producer, no fallback reason, and
consistent nonempty native metadata. An Eigen-looking stamp alone cannot pass.
This is a narrow deployment regression check, not measured-car validation or a
replacement for the full physics suite.

## Run by hand after a deploy

```
python scripts/verify_render_physics.py https://suspensionlab-api-docker.onrender.com --timeout 30
```

No login or extra Python packages are needed. Prints each observed value,
expectation, tolerance and verdict. Returns nonzero on failure, non-200, timeout,
missing proof or a malformed report. A cold free service may need to finish
waking first; rerun manually after it is serving rather than raising the physics
tolerances. A 404 means this change is not deployed, not a passing check.

## Enforcement is deliberately off by default

`REQUIRE_PHYSICS_DEPLOY_CHECK=1` makes a failed check raise during application
startup. Uvicorn refuses to serve that worker and logs the reason. Otherwise the
API continues to serve and the health proof reports failure. `/health` remains a
liveness check; it is not physics evidence. No production variable or dashboard
health-check setting has been changed by this PR.

The check lives in the application's lifespan, so it runs in the existing
Docker service, even though that service was created in the dashboard rather
than from render.yaml. It needs no paid Render post-deploy command. This is
startup verification, not a claim that Render automatically rolls back a bad
release or that requests through every authenticated endpoint have been tested.

Before enabling enforcement on production: deploy this branch to a disposable
service, record a passing boot, deliberately remove the native extension in a
separate test image and record startup refusal, then restore the good image and
record recovery. Check free-instance import time against the 20-second bound.
Obtain the owner's go-ahead before switching production enforcement on. The
local process test is useful evidence but does not replace that Render test.
