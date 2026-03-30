"""Regression checks for s08 background task integration."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import loop
from features.background_tasks import BackgroundManager


def test_background_manager_run_check_and_drain() -> None:
    manager = BackgroundManager()
    started = manager.run("echo bg-ok", timeout=5)
    assert started.startswith("Background task ")

    task_id = started.split()[2]
    for _ in range(30):
        status_text = manager.check(task_id)
        if "[completed]" in status_text:
            break
        time.sleep(0.05)

    status_text = manager.check(task_id)
    assert "[completed]" in status_text
    assert "bg-ok" in status_text

    notifications = manager.drain_notifications()
    assert len(notifications) == 1
    assert notifications[0]["task_id"] == task_id
    assert notifications[0]["status"] == "completed"
    assert "bg-ok" in notifications[0]["result"]
    assert manager.drain_notifications() == []


@dataclass
class FakeResponse:
    stop_reason: str
    content: list


class FakeMessagesAPI:
    def __init__(self, responses: list[FakeResponse]):
        self._responses = responses
        self._idx = 0

    def create(self, **kwargs):
        if self._idx >= len(self._responses):
            raise AssertionError("No fake responses left")
        response = self._responses[self._idx]
        self._idx += 1
        return response


class FakeClient:
    def __init__(self, responses: list[FakeResponse]):
        self.messages = FakeMessagesAPI(responses)


class FakeBG:
    def __init__(self):
        self._drained = False

    def drain_notifications(self):
        if self._drained:
            return []
        self._drained = True
        return [
            {
                "task_id": "abc12345",
                "status": "completed",
                "result": "done",
            }
        ]


def test_loop_injects_background_notifications() -> None:
    messages = [{"role": "user", "content": "continue"}]
    responses = [FakeResponse(stop_reason="end_turn", content=[])]

    original_client = loop.client
    original_bg = loop.BG
    try:
        loop.client = FakeClient(responses)
        loop.BG = FakeBG()
        loop.agent_loop(messages)
    finally:
        loop.client = original_client
        loop.BG = original_bg

    injected = [m for m in messages if m["role"] == "user" and isinstance(m["content"], str)]
    assert any("<background-results>" in m["content"] for m in injected)
    assert any("[bg:abc12345] completed: done" in m["content"] for m in injected)
