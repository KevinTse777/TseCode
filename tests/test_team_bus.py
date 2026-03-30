"""Regression checks for s09 team messaging integration."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import loop
from features.team_bus import MessageBus, TeammateManager
import features.team_bus as team_bus_module
from features.task_system import TaskManager


def test_message_bus_send_read_and_drain(tmp_path: Path) -> None:
    bus = MessageBus(tmp_path / "inbox")
    sent = bus.send("lead", "alice", "hello")
    assert sent == "Sent message to alice"

    inbox = bus.read_inbox("alice")
    assert len(inbox) == 1
    assert inbox[0]["from"] == "lead"
    assert inbox[0]["content"] == "hello"
    assert bus.read_inbox("alice") == []


def test_teammate_manager_spawn_and_list(tmp_path: Path) -> None:
    bus = MessageBus(tmp_path / "inbox")
    manager = TeammateManager(tmp_path / ".team", bus)

    def fake_loop(name: str, role: str, prompt: str) -> None:
        member = manager._find_member(name)
        if member:
            member["status"] = "idle"
            manager._save_config()

    manager._teammate_loop = fake_loop  # type: ignore[method-assign]
    output = manager.spawn("alice", "coder", "start now")
    assert output == "Spawned 'alice' (role: coder)"

    for _ in range(20):
        listed = manager.list_all()
        if "alice (coder): idle" in listed:
            break
        time.sleep(0.02)
    listed = manager.list_all()
    assert "Team: default" in listed
    assert "alice (coder): idle" in listed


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


class FakeBus:
    def __init__(self):
        self._used = False

    def read_inbox(self, name: str):
        if self._used:
            return []
        self._used = True
        return [{"type": "message", "from": "alice", "content": "done"}]


class FakeBG:
    def drain_notifications(self):
        return []


def test_loop_injects_inbox_messages() -> None:
    messages = [{"role": "user", "content": "continue"}]
    responses = [FakeResponse(stop_reason="end_turn", content=[])]

    original_client = loop.client
    original_bus = loop.BUS
    original_bg = loop.BG
    try:
        loop.client = FakeClient(responses)
        loop.BUS = FakeBus()
        loop.BG = FakeBG()
        loop.agent_loop(messages)
    finally:
        loop.client = original_client
        loop.BUS = original_bus
        loop.BG = original_bg

    injected = [m for m in messages if m["role"] == "user" and isinstance(m["content"], str)]
    assert any("<inbox>" in m["content"] for m in injected)
    assert any('"from": "alice"' in m["content"] for m in injected)


def test_teammate_exec_idle_and_claim_task(tmp_path: Path) -> None:
    bus = MessageBus(tmp_path / "inbox")
    manager = TeammateManager(tmp_path / ".team", bus)
    temp_tasks = TaskManager(tmp_path / ".tasks")
    temp_tasks.create("Implement API")

    original_tasks = team_bus_module.TASKS
    try:
        team_bus_module.TASKS = temp_tasks
        idle_text = manager._exec("alice", "idle", {})
        assert idle_text == "Entering idle phase."
        claim_text = manager._exec("alice", "claim_task", {"task_id": 1})
        assert claim_text == "Claimed task #1 for alice"
    finally:
        team_bus_module.TASKS = original_tasks
