import json
import threading
import uuid


shutdown_requests: dict[str, dict] = {}
plan_requests: dict[str, dict] = {}
_tracker_lock = threading.Lock()


def reset_protocol_trackers() -> None:
    with _tracker_lock:
        shutdown_requests.clear()
        plan_requests.clear()


def handle_shutdown_request(teammate: str, bus, team_manager=None) -> str:
    request_id = str(uuid.uuid4())[:8]
    with _tracker_lock:
        shutdown_requests[request_id] = {"target": teammate, "status": "pending"}

    if team_manager is not None:
        member = team_manager._find_member(teammate)
        if not member:
            return f"Error: Unknown teammate '{teammate}'"
        thread = team_manager.threads.get(teammate)
        is_alive = bool(thread and thread.is_alive())
        if member.get("status") == "idle" and not is_alive:
            with _tracker_lock:
                shutdown_requests[request_id]["status"] = "approved"
            member["status"] = "shutdown"
            team_manager._save_config()
            bus.send(
                teammate,
                "lead",
                "Auto-approved: teammate was idle and offline.",
                "shutdown_response",
                {"request_id": request_id, "approve": True},
            )
            return (
                f"Shutdown request {request_id} auto-approved for "
                f"'{teammate}' (idle/offline)."
            )

    bus.send(
        "lead",
        teammate,
        "Please shut down gracefully.",
        "shutdown_request",
        {"request_id": request_id},
    )
    return f"Shutdown request {request_id} sent to '{teammate}' (status: pending)"


def check_shutdown_status(request_id: str) -> str:
    with _tracker_lock:
        payload = shutdown_requests.get(request_id, {"error": "not found"})
    return json.dumps(payload)


def handle_teammate_shutdown_response(
    sender: str,
    request_id: str,
    approve: bool,
    reason: str,
    bus,
) -> str:
    with _tracker_lock:
        if request_id in shutdown_requests:
            shutdown_requests[request_id]["status"] = (
                "approved" if approve else "rejected"
            )
    bus.send(
        sender,
        "lead",
        reason,
        "shutdown_response",
        {"request_id": request_id, "approve": approve},
    )
    return f"Shutdown {'approved' if approve else 'rejected'}"


def submit_plan_for_approval(sender: str, plan: str, bus) -> str:
    request_id = str(uuid.uuid4())[:8]
    with _tracker_lock:
        plan_requests[request_id] = {
            "from": sender,
            "plan": plan,
            "status": "pending",
        }
    bus.send(
        sender,
        "lead",
        plan,
        "plan_approval_response",
        {"request_id": request_id, "plan": plan},
    )
    return f"Plan submitted (request_id={request_id}). Waiting for lead approval."


def handle_plan_review(request_id: str, approve: bool, feedback: str, bus) -> str:
    with _tracker_lock:
        req = plan_requests.get(request_id)
    if not req:
        return f"Error: Unknown plan request_id '{request_id}'"
    with _tracker_lock:
        req["status"] = "approved" if approve else "rejected"
    bus.send(
        "lead",
        req["from"],
        feedback,
        "plan_approval_response",
        {"request_id": request_id, "approve": approve, "feedback": feedback},
    )
    return f"Plan {req['status']} for '{req['from']}'"
