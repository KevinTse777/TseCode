"""Regression checks for s07 persistent task system."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from features.task_system import TaskManager


def _load_task(tasks_dir: Path, task_id: int) -> dict:
    return json.loads((tasks_dir / f"task_{task_id}.json").read_text())


def test_task_dependency_link_and_unblock(tmp_path: Path) -> None:
    tasks_dir = tmp_path / ".tasks"
    manager = TaskManager(tasks_dir)

    manager.create("Setup project")
    manager.create("Write code")

    manager.update(task_id=1, add_blocks=[2])
    second = _load_task(tasks_dir, 2)
    assert second["blockedBy"] == [1]

    manager.update(task_id=1, status="completed")
    second_after = _load_task(tasks_dir, 2)
    assert second_after["blockedBy"] == []


def test_task_list_summary(tmp_path: Path) -> None:
    manager = TaskManager(tmp_path / ".tasks")
    manager.create("A")
    manager.create("B")
    manager.update(task_id=2, add_blocked_by=[1])
    manager.update(task_id=1, status="in_progress")
    result = manager.list_all()
    assert "#1: A" in result
    assert "#2: B (blocked by: [1])" in result
    assert "[>]" in result


def test_scan_unclaimed_and_claim(tmp_path: Path) -> None:
    manager = TaskManager(tmp_path / ".tasks")
    manager.create("Ready task")
    manager.create("Blocked task")
    manager.update(task_id=2, add_blocked_by=[1])

    unclaimed = manager.scan_unclaimed()
    assert [task["id"] for task in unclaimed] == [1]

    claimed = manager.claim(1, "alice")
    assert claimed == "Claimed task #1 for alice"
    t1 = _load_task(tmp_path / ".tasks", 1)
    assert t1["owner"] == "alice"
    assert t1["status"] == "in_progress"

    still_unclaimed = manager.scan_unclaimed()
    assert still_unclaimed == []
