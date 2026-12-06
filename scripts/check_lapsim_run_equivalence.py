"""Equivalence: the synchronous 14-DOF solve and the polled job must agree.

Runs the same request twice through the same process:

1. the synchronous path the route uses (`_solve_dynamic_lap_payload`), and
2. the job path (`lapsim_runs._execute`, which calls that same function in a
   thread and stores the payload in the jobs table),

then compares the two payloads key by key. This is the check that the transport
change did not move a single number.
"""

import asyncio
import json
import uuid

from suspensionlab.backend.database.core import Base, SessionLocal, engine
from suspensionlab.backend.database.models.job import JobRecord
from suspensionlab.backend.api.routes.lap_sim_routes import _solve_dynamic_lap_payload
from suspensionlab.backend.services import lapsim_runs

# The 14-DOF page's default track: 300 m straight with one 80 m-radius corner
# from 100 m to 220 m, sampled every 5 m (frontend/lib/v2/lap14Track.ts).
_DIST = [float(d) for d in range(0, 301, 5)]
REQUEST = {
    "solver_mode": "DYNAMIC_TRANSIENT_14DOF",
    "tire_model": "DYNAMIC",
    "distances": _DIST,
    "curvatures": [1.0 / 80.0 if 100.0 <= d <= 220.0 else 0.0 for d in _DIST],
    "elevations": [0.0 for _ in _DIST],
    "bank_angles": [0.0 for _ in _DIST],
}


def compare(a: dict, b: dict) -> list[str]:
    """Every leaf that differs, by path. Empty list means identical."""
    diffs: list[str] = []

    def walk(x, y, path):
        if isinstance(x, dict) and isinstance(y, dict):
            for k in sorted(set(x) | set(y)):
                walk(x.get(k), y.get(k), f"{path}.{k}")
        elif isinstance(x, list) and isinstance(y, list):
            if len(x) != len(y):
                diffs.append(f"{path}: length {len(x)} vs {len(y)}")
                return
            for i, (xi, yi) in enumerate(zip(x, y)):
                walk(xi, yi, f"{path}[{i}]")
        elif isinstance(x, float) and isinstance(y, float):
            if not (x == y or abs(x - y) <= 1e-12 * max(1.0, abs(x))):
                diffs.append(f"{path}: {x!r} vs {y!r}")
        elif x != y:
            diffs.append(f"{path}: {x!r} vs {y!r}")

    walk(a, b, "$")
    return diffs


async def main() -> int:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    print("solving synchronously ...", flush=True)
    sync_payload = _solve_dynamic_lap_payload(json.loads(json.dumps(REQUEST)))
    print("sync payload keys:", sorted(sync_payload)[:6], flush=True)

    job_id = uuid.uuid4()
    async with SessionLocal() as db:
        db.add(
            JobRecord(
                id=job_id,
                user_id=None,
                team_id=None,
                job_type=lapsim_runs.LAP_RUN_JOB_TYPE,
                status="QUEUED",
                params=REQUEST,
                profile={"solver_mode": REQUEST["solver_mode"]},
            )
        )
        await db.commit()

    print("solving through the job path ...", flush=True)
    await lapsim_runs._execute(job_id, json.loads(json.dumps(REQUEST)), _solve_dynamic_lap_payload)

    async with SessionLocal() as db:
        job = await db.get(JobRecord, job_id)
        print("job status:", job.status, flush=True)
        if job.status != "COMPLETED":
            print("job error:", job.error, flush=True)
            return 1
        job_payload = job.result

    diffs = compare(sync_payload, job_payload)
    if diffs:
        print(f"DIFFERENT: {len(diffs)} differences")
        for d in diffs[:20]:
            print(" ", d)
        return 1
    print("IDENTICAL: every key and every number matches between the two paths")
    print("serialized payload bytes compared:", len(json.dumps(sync_payload)))
    return 0


raise SystemExit(asyncio.run(main()))
