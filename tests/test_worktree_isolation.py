"""Regression checks for s12 worktree/task isolation."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from features.task_system import TaskManager
import features.worktree_isolation as wt_module
from features.worktree_isolation import EventBus, WorktreeManager


def _make_fake_manager(tmp_path: Path) -> tuple[TaskManager, WorktreeManager, Path]:
    tasks = TaskManager(tmp_path / ".tasks")
    tasks.create("Implement auth refactor")
    events_path = tmp_path / ".worktrees" / "events.jsonl"
    events = EventBus(events_path)
    manager = WorktreeManager(tmp_path, tmp_path / ".worktrees", events)
    manager.git_available = True
    manager._run_git = lambda args: "(fake git ok)"  # type: ignore[method-assign]
    return tasks, manager, events_path


def test_worktree_create_bind_and_keep(tmp_path: Path) -> None:
    tasks, manager, events_path = _make_fake_manager(tmp_path)
    original_tasks = wt_module.TASKS
    try:
        wt_module.TASKS = tasks
        created = json.loads(manager.create("auth-refactor", task_id=1))
        assert created["name"] == "auth-refactor"
        assert created["status"] == "active"
        assert created["task_id"] == 1

        task = json.loads(tasks.get(1))
        assert task["worktree"] == "auth-refactor"
        assert task["status"] == "in_progress"

        kept = json.loads(manager.keep("auth-refactor"))
        assert kept["status"] == "kept"
    finally:
        wt_module.TASKS = original_tasks

    events_text = events_path.read_text()
    assert "worktree.create.before" in events_text
    assert "worktree.create.after" in events_text
    assert "worktree.keep" in events_text


def test_worktree_remove_with_complete_task(tmp_path: Path) -> None:
    tasks, manager, events_path = _make_fake_manager(tmp_path)
    original_tasks = wt_module.TASKS
    try:
        wt_module.TASKS = tasks
        manager.create("lane-1", task_id=1)
        result = manager.remove("lane-1", complete_task=True)
        assert result == "Removed worktree 'lane-1'"
    finally:
        wt_module.TASKS = original_tasks

    task = json.loads(tasks.get(1))
    assert task["status"] == "completed"
    assert task["worktree"] == ""

    listing = manager.list_all()
    assert "[removed] lane-1" in listing

    events_text = events_path.read_text()
    assert "worktree.remove.before" in events_text
    assert "worktree.remove.after" in events_text
    assert "task.completed" in events_text
