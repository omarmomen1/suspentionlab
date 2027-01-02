"""The compute budget the guard works from is readable from outside.

The one number that decides whether a page can run was only visible in a refusal
message: on 2 January /sensitivity refused a 1 MB request because the container was
at 420 MB of 512 with a 96 MB reserve, and answering "is that figure real" needed the
source code, because /health published only build, status and timestamp.

/health now carries ceiling, its source, resident, free and the reserve, and nothing
else: no paths, no environment, no build internals beyond what it already published.
"""
import inspect

from suspensionlab.backend.core import memory_budget


def test_the_snapshot_states_the_ceiling_resident_free_and_reserve(tmp_path, monkeypatch):
    memory_budget._baseline_rss_mb = None
    monkeypatch.setattr(memory_budget, "CGROUP_LIMIT_FILES", (str(tmp_path / "memory.max"),))
    (tmp_path / "memory.max").write_text(str(512 * 1024 * 1024))
    monkeypatch.delenv("SL_INSTANCE_MEMORY_MB", raising=False)
    monkeypatch.setattr(memory_budget, "current_rss_mb", lambda: 420.0)

    snap = memory_budget.memory_snapshot()

    assert snap["ceiling_mb"] == 512.0
    assert snap["resident_mb"] == 420.0
    assert snap["reserve_mb"] == 96.0
    # 512 - 420 - 96 is negative, and free is clamped at zero rather than published as a debt.
    assert snap["free_mb"] == 0.0
    assert snap["limit_source"] == memory_budget.LIMIT_FROM_CGROUP


def test_the_snapshot_publishes_only_the_budget():
    snap = memory_budget.memory_snapshot()
    assert set(snap) == {"ceiling_mb", "limit_source", "resident_mb", "free_mb", "reserve_mb"}


def test_the_health_route_carries_it():
    from suspensionlab.backend.api import main

    source = inspect.getsource(main.health_check)
    assert "memory_snapshot" in source
    assert '"memory"' in source
