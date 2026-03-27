"""Minimal regression checks for todo integration in core.loop."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import loop
from features.todo import TODO


@dataclass
class FakeToolUseBlock:
    type: str
    id: str
    name: str
    input: dict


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


def _run_with_fake_client(messages: list, responses: list[FakeResponse]) -> None:
    original_client = loop.client
    try:
        loop.client = FakeClient(responses)
        loop.agent_loop(messages)
    finally:
        loop.client = original_client


def test_todo_tool_is_executed() -> None:
    TODO.items = []
    messages = [{"role": "user", "content": "plan this task"}]
    responses = [
        FakeResponse(
            stop_reason="tool_use",
            content=[
                FakeToolUseBlock(
                    type="tool_use",
                    id="todo-1",
                    name="todo",
                    input={
                        "items": [
                            {"id": "1", "text": "Read project files", "status": "completed"},
                            {"id": "2", "text": "Wire todo into loop", "status": "in_progress"},
                        ]
                    },
                )
            ],
        ),
        FakeResponse(stop_reason="end_turn", content=[]),
    ]

    _run_with_fake_client(messages, responses)

    user_result_messages = [
        msg for msg in messages if msg["role"] == "user" and isinstance(msg["content"], list)
    ]
    assert len(user_result_messages) == 1
    tool_result = user_result_messages[0]["content"][0]
    assert tool_result["type"] == "tool_result"
    assert "Read project files" in tool_result["content"]
    assert "[>]" in tool_result["content"]
    assert TODO.items[1]["status"] == "in_progress"


def test_reminder_is_injected_after_three_non_todo_rounds() -> None:
    TODO.items = []
    messages = [{"role": "user", "content": "do something"}]
    responses = [
        FakeResponse(
            stop_reason="tool_use",
            content=[FakeToolUseBlock(type="tool_use", id="n1", name="noop", input={})],
        ),
        FakeResponse(
            stop_reason="tool_use",
            content=[FakeToolUseBlock(type="tool_use", id="n2", name="noop", input={})],
        ),
        FakeResponse(
            stop_reason="tool_use",
            content=[FakeToolUseBlock(type="tool_use", id="n3", name="noop", input={})],
        ),
        FakeResponse(stop_reason="end_turn", content=[]),
    ]

    _run_with_fake_client(messages, responses)

    user_result_messages = [
        msg for msg in messages if msg["role"] == "user" and isinstance(msg["content"], list)
    ]
    assert len(user_result_messages) == 3
    third_round_content = user_result_messages[2]["content"]
    assert third_round_content[0]["type"] == "text"
    assert third_round_content[0]["text"] == "<reminder>Update your todos.</reminder>"
    assert third_round_content[1]["type"] == "tool_result"


if __name__ == "__main__":
    test_todo_tool_is_executed()
    test_reminder_is_injected_after_three_non_todo_rounds()
    print("OK: todo loop integration checks passed")
