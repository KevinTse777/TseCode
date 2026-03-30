"""Regression checks for s10 team protocols."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from features.team_bus import MessageBus, TeammateManager
from features import team_protocols as protocols


def test_shutdown_request_response_flow(tmp_path: Path) -> None:
    bus = MessageBus(tmp_path / "inbox")
    protocols.reset_protocol_trackers()

    req_text = protocols.handle_shutdown_request("alice", bus)
    req_id = req_text.split()[2]
    status_pending = json.loads(protocols.check_shutdown_status(req_id))
    assert status_pending["target"] == "alice"
    assert status_pending["status"] == "pending"

    result = protocols.handle_teammate_shutdown_response(
        sender="alice",
        request_id=req_id,
        approve=True,
        reason="done",
        bus=bus,
    )
    assert result == "Shutdown approved"
    status_done = json.loads(protocols.check_shutdown_status(req_id))
    assert status_done["status"] == "approved"

    lead_inbox = bus.read_inbox("lead")
    assert len(lead_inbox) == 1
    assert lead_inbox[0]["type"] == "shutdown_response"
    assert lead_inbox[0]["request_id"] == req_id
    assert lead_inbox[0]["approve"] is True


def test_plan_submission_and_review_flow(tmp_path: Path) -> None:
    bus = MessageBus(tmp_path / "inbox")
    protocols.reset_protocol_trackers()

    submit_text = protocols.submit_plan_for_approval("bob", "Refactor auth module", bus)
    req_id = submit_text.split("request_id=")[1].split(")")[0]
    assert protocols.plan_requests[req_id]["status"] == "pending"
    assert protocols.plan_requests[req_id]["from"] == "bob"

    review_text = protocols.handle_plan_review(req_id, False, "Too risky", bus)
    assert review_text == "Plan rejected for 'bob'"
    assert protocols.plan_requests[req_id]["status"] == "rejected"

    bob_inbox = bus.read_inbox("bob")
    assert any(msg["type"] == "plan_approval_response" for msg in bob_inbox)
    assert any(msg.get("feedback") == "Too risky" for msg in bob_inbox)


def test_teammate_manager_accepts_protocol_tool_exec(tmp_path: Path) -> None:
    bus = MessageBus(tmp_path / "inbox")
    manager = TeammateManager(tmp_path / ".team", bus)
    protocols.reset_protocol_trackers()
    request_line = protocols.handle_shutdown_request("alice", bus)
    request_id = request_line.split()[2]

    output = manager._exec(
        "alice",
        "shutdown_response",
        {"request_id": request_id, "approve": False, "reason": "still working"},
    )
    assert output == "Shutdown rejected"
    status = json.loads(protocols.check_shutdown_status(request_id))
    assert status["status"] == "rejected"


def test_shutdown_auto_approves_idle_offline_teammate(tmp_path: Path) -> None:
    bus = MessageBus(tmp_path / "inbox")
    manager = TeammateManager(tmp_path / ".team", bus)
    protocols.reset_protocol_trackers()

    manager.config["members"].append({"name": "alice", "role": "coder", "status": "idle"})
    manager._save_config()

    req_text = protocols.handle_shutdown_request("alice", bus, manager)
    assert "auto-approved" in req_text

    request_id = req_text.split()[2]
    status = json.loads(protocols.check_shutdown_status(request_id))
    assert status["status"] == "approved"
    listed = manager.list_all()
    assert "alice (coder): shutdown" in listed


def test_shutdown_request_unknown_teammate_returns_error(tmp_path: Path) -> None:
    bus = MessageBus(tmp_path / "inbox")
    manager = TeammateManager(tmp_path / ".team", bus)
    protocols.reset_protocol_trackers()

    output = protocols.handle_shutdown_request("ghost", bus, manager)
    assert output == "Error: Unknown teammate 'ghost'"
