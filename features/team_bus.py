import json
import threading
import time
from pathlib import Path

from config import settings
from llm.client import client
from tools.bash_tool import run_bash
from tools.file_tools import run_edit, run_read, run_write
from features.autonomous_team import IDLE_TIMEOUT, POLL_INTERVAL, make_identity_block
from features.task_system import TASKS
from features.team_protocols import (
    handle_teammate_shutdown_response,
    submit_plan_for_approval,
)


VALID_MSG_TYPES = {
    "message",
    "broadcast",
    "shutdown_request",
    "shutdown_response",
    "plan_approval_response",
}


class MessageBus:
    def __init__(self, inbox_dir: Path):
        self.dir = inbox_dir
        self.dir.mkdir(parents=True, exist_ok=True)

    def send(
        self,
        sender: str,
        to: str,
        content: str,
        msg_type: str = "message",
        extra: dict | None = None,
    ) -> str:
        if msg_type not in VALID_MSG_TYPES:
            valid = ", ".join(sorted(VALID_MSG_TYPES))
            return f"Error: Invalid type '{msg_type}'. Valid: {valid}"
        msg = {
            "type": msg_type,
            "from": sender,
            "content": content,
            "timestamp": time.time(),
        }
        if extra:
            msg.update(extra)
        inbox_path = self.dir / f"{to}.jsonl"
        with open(inbox_path, "a") as file:
            file.write(json.dumps(msg) + "\n")
        return f"Sent {msg_type} to {to}"

    def read_inbox(self, name: str) -> list[dict]:
        inbox_path = self.dir / f"{name}.jsonl"
        if not inbox_path.exists():
            return []
        lines = [line for line in inbox_path.read_text().splitlines() if line.strip()]
        messages = [json.loads(line) for line in lines]
        inbox_path.write_text("")
        return messages

    def broadcast(self, sender: str, content: str, teammates: list[str]) -> str:
        count = 0
        for name in teammates:
            if name == sender:
                continue
            self.send(sender, name, content, "broadcast")
            count += 1
        return f"Broadcast to {count} teammates"


class TeammateManager:
    def __init__(self, team_dir: Path, bus: MessageBus):
        self.dir = team_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self.config_path = self.dir / "config.json"
        self.bus = bus
        self.config = self._load_config()
        self.threads: dict[str, threading.Thread] = {}

    def _load_config(self) -> dict:
        if self.config_path.exists():
            return json.loads(self.config_path.read_text())
        return {"team_name": "default", "members": []}

    def _save_config(self) -> None:
        self.config_path.write_text(json.dumps(self.config, indent=2))

    def _find_member(self, name: str) -> dict | None:
        for member in self.config["members"]:
            if member["name"] == name:
                return member
        return None

    def spawn(self, name: str, role: str, prompt: str) -> str:
        member = self._find_member(name)
        if member:
            if member["status"] not in ("idle", "shutdown"):
                return f"Error: '{name}' is currently {member['status']}"
            member["status"] = "working"
            member["role"] = role
        else:
            member = {"name": name, "role": role, "status": "working"}
            self.config["members"].append(member)
        self._save_config()

        thread = threading.Thread(
            target=self._teammate_loop,
            args=(name, role, prompt),
            daemon=True,
        )
        self.threads[name] = thread
        thread.start()
        return f"Spawned '{name}' (role: {role})"

    def _teammate_tools(self) -> list[dict]:
        return [
            {
                "name": "bash",
                "description": "Run a shell command.",
                "input_schema": {
                    "type": "object",
                    "properties": {"command": {"type": "string"}},
                    "required": ["command"],
                },
            },
            {
                "name": "read_file",
                "description": "Read file contents.",
                "input_schema": {
                    "type": "object",
                    "properties": {"path": {"type": "string"}},
                    "required": ["path"],
                },
            },
            {
                "name": "write_file",
                "description": "Write content to file.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "content": {"type": "string"},
                    },
                    "required": ["path", "content"],
                },
            },
            {
                "name": "edit_file",
                "description": "Replace exact text in file.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"},
                        "old_text": {"type": "string"},
                        "new_text": {"type": "string"},
                    },
                    "required": ["path", "old_text", "new_text"],
                },
            },
            {
                "name": "send_message",
                "description": "Send message to teammate.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "to": {"type": "string"},
                        "content": {"type": "string"},
                        "msg_type": {
                            "type": "string",
                            "enum": sorted(list(VALID_MSG_TYPES)),
                        },
                    },
                    "required": ["to", "content"],
                },
            },
            {
                "name": "read_inbox",
                "description": "Read and drain your inbox.",
                "input_schema": {
                    "type": "object",
                    "properties": {},
                },
            },
            {
                "name": "shutdown_response",
                "description": "Respond to shutdown request with approve/reject.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "request_id": {"type": "string"},
                        "approve": {"type": "boolean"},
                        "reason": {"type": "string"},
                    },
                    "required": ["request_id", "approve"],
                },
            },
            {
                "name": "plan_approval",
                "description": "Submit a plan for lead approval.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "plan": {"type": "string"},
                    },
                    "required": ["plan"],
                },
            },
            {
                "name": "idle",
                "description": "Signal no more immediate work and enter idle polling phase.",
                "input_schema": {
                    "type": "object",
                    "properties": {},
                },
            },
            {
                "name": "claim_task",
                "description": "Claim task from board by task_id.",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "task_id": {"type": "integer"},
                    },
                    "required": ["task_id"],
                },
            },
        ]

    def _exec(self, sender: str, tool_name: str, args: dict) -> str:
        if tool_name == "bash":
            return run_bash(args["command"])
        if tool_name == "read_file":
            return run_read(args["path"])
        if tool_name == "write_file":
            return run_write(args["path"], args["content"])
        if tool_name == "edit_file":
            return run_edit(args["path"], args["old_text"], args["new_text"])
        if tool_name == "send_message":
            return self.bus.send(
                sender,
                args["to"],
                args["content"],
                args.get("msg_type", "message"),
            )
        if tool_name == "read_inbox":
            return json.dumps(self.bus.read_inbox(sender), indent=2)
        if tool_name == "shutdown_response":
            return handle_teammate_shutdown_response(
                sender=sender,
                request_id=args["request_id"],
                approve=bool(args["approve"]),
                reason=args.get("reason", ""),
                bus=self.bus,
            )
        if tool_name == "plan_approval":
            return submit_plan_for_approval(
                sender=sender,
                plan=args.get("plan", ""),
                bus=self.bus,
            )
        if tool_name == "idle":
            return "Entering idle phase."
        if tool_name == "claim_task":
            return TASKS.claim(args["task_id"], sender)
        return f"Unknown tool: {tool_name}"

    def _teammate_loop(self, name: str, role: str, prompt: str) -> None:
        team_name = self.config.get("team_name", "default")
        system_prompt = (
            f"You are '{name}', role: {role}, team: {team_name}, at {settings.workdir}. "
            "Use send_message to communicate. Submit plans with plan_approval before major work. "
            "Respond to shutdown_request with shutdown_response. "
            "Use idle tool when no immediate work remains. You can auto-claim tasks."
        )
        messages = [{"role": "user", "content": prompt}]
        tools = self._teammate_tools()
        while True:
            idle_requested = False
            should_exit = False

            # -- WORK PHASE --
            for _ in range(50):
                inbox_messages = self.bus.read_inbox(name)
                for msg in inbox_messages:
                    messages.append({"role": "user", "content": json.dumps(msg)})
                    if msg.get("type") == "shutdown_request":
                        output = self._exec(
                            name,
                            "shutdown_response",
                            {
                                "request_id": msg.get("request_id", ""),
                                "approve": True,
                                "reason": "Auto-approved while working.",
                            },
                        )
                        print(f"  [{name}] shutdown_response: {str(output)[:120]}")
                        should_exit = True
                        break
                if should_exit:
                    break

                try:
                    response = client.messages.create(
                        model=settings.model,
                        system=system_prompt,
                        messages=messages,
                        tools=tools,
                        max_tokens=8000,
                    )
                except Exception:
                    member = self._find_member(name)
                    if member:
                        member["status"] = "idle"
                        self._save_config()
                    return

                messages.append({"role": "assistant", "content": response.content})
                if response.stop_reason != "tool_use":
                    idle_requested = True
                    break

                results = []
                for block in response.content:
                    if block.type != "tool_use":
                        continue
                    if block.name == "idle":
                        idle_requested = True
                    output = self._exec(name, block.name, block.input)
                    print(f"  [{name}] {block.name}: {str(output)[:120]}")
                    if block.name == "shutdown_response" and block.input.get("approve"):
                        should_exit = True
                    results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": str(output),
                        }
                    )
                messages.append({"role": "user", "content": results})
                if should_exit or idle_requested:
                    break

            if should_exit:
                member = self._find_member(name)
                if member:
                    member["status"] = "shutdown"
                    self._save_config()
                return

            # -- IDLE PHASE --
            member = self._find_member(name)
            if member and member["status"] != "idle":
                member["status"] = "idle"
                self._save_config()

            resume = False
            polls = IDLE_TIMEOUT // max(POLL_INTERVAL, 1)
            for _ in range(polls):
                time.sleep(POLL_INTERVAL)
                inbox_messages = self.bus.read_inbox(name)
                if inbox_messages:
                    for msg in inbox_messages:
                        messages.append({"role": "user", "content": json.dumps(msg)})
                        if msg.get("type") == "shutdown_request":
                            output = self._exec(
                                name,
                                "shutdown_response",
                                {
                                    "request_id": msg.get("request_id", ""),
                                    "approve": True,
                                    "reason": "Auto-approved while idle.",
                                },
                            )
                            print(f"  [{name}] shutdown_response: {str(output)[:120]}")
                            member = self._find_member(name)
                            if member:
                                member["status"] = "shutdown"
                                self._save_config()
                            return
                    resume = True
                    break

                unclaimed = TASKS.scan_unclaimed()
                if unclaimed:
                    task = unclaimed[0]
                    claim_result = TASKS.claim(task["id"], name)
                    if claim_result.startswith("Error:"):
                        continue
                    if len(messages) <= 3:
                        messages.insert(0, make_identity_block(name, role, team_name))
                        messages.insert(
                            1,
                            {
                                "role": "assistant",
                                "content": f"I am {name}. Continuing.",
                            },
                        )
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                f"<auto-claimed>Task #{task['id']}: {task['subject']}\n"
                                f"{task.get('description', '')}</auto-claimed>"
                            ),
                        }
                    )
                    messages.append(
                        {
                            "role": "assistant",
                            "content": f"Claimed task #{task['id']}. Working on it.",
                        }
                    )
                    resume = True
                    break

            if not resume:
                member = self._find_member(name)
                if member:
                    member["status"] = "shutdown"
                    self._save_config()
                return

            member = self._find_member(name)
            if member and member["status"] != "working":
                member["status"] = "working"
                self._save_config()

    def list_all(self) -> str:
        if not self.config["members"]:
            return "No teammates."
        lines = [f"Team: {self.config['team_name']}"]
        for member in self.config["members"]:
            lines.append(f"  {member['name']} ({member['role']}): {member['status']}")
        return "\n".join(lines)

    def member_names(self) -> list[str]:
        return [member["name"] for member in self.config["members"]]


TEAM_DIR = settings.workdir / "storage" / ".team"
INBOX_DIR = TEAM_DIR / "inbox"
BUS = MessageBus(INBOX_DIR)
TEAM = TeammateManager(TEAM_DIR, BUS)
