"""SL-22: an explicit compute-timeout contract per route family.

Vercel kills a function at the platform limit with no error the client can act
on. Each compute family now declares its own budget and the failure it returns,
so a solve either finishes inside the budget or fails with a stated 504 instead
of hanging until the platform drops the connection.
"""
from __future__ import annotations

import asyncio
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Dict

from fastapi import HTTPException

# Seconds. Keep below the platform limit for the plan that serves the route.
# Only families that are actually wrapped at their call site belong here: a
# budget nobody enforces is a lie in a runbook. tests/test_oem_wave4.py checks
# that every key below appears in a run_with_timeout("<family>" call.
COMPUTE_TIMEOUTS: Dict[str, float] = {
    "apexsim.simulate": 45.0,
    "apexsim.sweep": 60.0,
    "v1.lap_sim": 60.0,
}

DEFAULT_TIMEOUT_S = 60.0


@dataclass(frozen=True)
class TimeoutContract:
    family: str
    seconds: float
    on_timeout_status: int = 504

    def detail(self) -> str:
        return (
            f"{self.family} exceeded its {self.seconds:.0f}s compute budget. "
            "Reduce the sweep/optimizer size or retry; nothing was committed."
        )


def contract_for(family: str) -> TimeoutContract:
    return TimeoutContract(family=family, seconds=COMPUTE_TIMEOUTS.get(family, DEFAULT_TIMEOUT_S))


async def run_with_timeout(family: str, coro: Awaitable[Any]) -> Any:
    contract = contract_for(family)
    try:
        return await asyncio.wait_for(coro, timeout=contract.seconds)
    except asyncio.TimeoutError:
        raise HTTPException(status_code=contract.on_timeout_status, detail=contract.detail())
