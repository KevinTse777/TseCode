import json
import threading
import time
from pathlib import Path

from config import settings


class TaskManager:
    def __init__(self, tasks_dir: Path):
        self.dir = tasks_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self._next_id = self._max_id() + 1
        self._claim_lock = threading.Lock()

    def _max_id(self) -> int:
        ids = []
        for file_path in self.dir.glob("task_*.json"):
            try:
                ids.append(int(file_path.stem.split("_")[1]))
            except (IndexError, ValueError):
                continue
        return max(ids) if ids else 0

    def _load(self, task_id: int) -> dict:
        path = self.dir / f"task_{task_id}.json"
        if not path.exists():
            raise ValueError(f"Task {task_id} not found")
        return json.loads(path.read_text())

    def _save(self, task: dict) -> None:
        path = self.dir / f"task_{task['id']}.json"
        path.write_text(json.dumps(task, indent=2))

    def create(self, subject: str, description: str = "") -> str:
        task = {
            "id": self._next_id,
            "subject": str(subject).strip(),
            "description": str(description).strip(),
            "status": "pending",
            "blockedBy": [],
            "blocks": [],
            "owner": "",
            "worktree": "",
            "created_at": time.time(),
            "updated_at": time.time(),
        }
        if not task["subject"]:
            raise ValueError("subject required")
        self._save(task)
        self._next_id += 1
        return json.dumps(task, indent=2)

    def get(self, task_id: int) -> str:
        return json.dumps(self._load(task_id), indent=2)

    def exists(self, task_id: int) -> bool:
        path = self.dir / f"task_{task_id}.json"
        return path.exists()

    def update(
        self,
        task_id: int,
        status: str | None = None,
        add_blocked_by: list[int] | None = None,
        add_blocks: list[int] | None = None,
    ) -> str:
        task = self._load(task_id)
        if status:
            if status not in ("pending", "in_progress", "completed"):
                raise ValueError(f"Invalid status: {status}")
            task["status"] = status
            if status == "completed":
                self._clear_dependency(task_id)
        if add_blocked_by:
            task["blockedBy"] = sorted(set(task["blockedBy"] + add_blocked_by))
        if add_blocks:
            task["blocks"] = sorted(set(task["blocks"] + add_blocks))
            for blocked_id in add_blocks:
                try:
                    blocked = self._load(blocked_id)
                except ValueError:
                    continue
                if task_id not in blocked["blockedBy"]:
                    blocked["blockedBy"].append(task_id)
                    blocked["blockedBy"] = sorted(set(blocked["blockedBy"]))
                    self._save(blocked)
        task["updated_at"] = time.time()
        self._save(task)
        return json.dumps(task, indent=2)

    def _clear_dependency(self, completed_id: int) -> None:
        for file_path in self.dir.glob("task_*.json"):
            task = json.loads(file_path.read_text())
            blocked_by = task.get("blockedBy", [])
            if completed_id in blocked_by:
                task["blockedBy"] = [tid for tid in blocked_by if tid != completed_id]
                self._save(task)

    def list_all(self) -> str:
        tasks = []
        for file_path in sorted(self.dir.glob("task_*.json")):
            tasks.append(json.loads(file_path.read_text()))
        if not tasks:
            return "No tasks."
        lines = []
        for task in tasks:
            marker = {
                "pending": "[ ]",
                "in_progress": "[>]",
                "completed": "[x]",
            }.get(task.get("status"), "[?]")
            blocked = (
                f" (blocked by: {task['blockedBy']})"
                if task.get("blockedBy")
                else ""
            )
            owner = f" (owner: {task['owner']})" if task.get("owner") else ""
            worktree = f" (wt: {task['worktree']})" if task.get("worktree") else ""
            lines.append(
                f"{marker} #{task['id']}: {task['subject']}{blocked}{owner}{worktree}"
            )
        return "\n".join(lines)

    def scan_unclaimed(self) -> list[dict]:
        unclaimed = []
        for file_path in sorted(self.dir.glob("task_*.json")):
            task = json.loads(file_path.read_text())
            if (
                task.get("status") == "pending"
                and not task.get("owner")
                and not task.get("blockedBy")
            ):
                unclaimed.append(task)
        return unclaimed

    def claim(self, task_id: int, owner: str) -> str:
        owner_name = str(owner).strip()
        if not owner_name:
            return "Error: owner required"
        with self._claim_lock:
            try:
                task = self._load(task_id)
            except ValueError as exc:
                return f"Error: {exc}"
            if task.get("status") == "completed":
                return f"Error: Task {task_id} already completed"
            if task.get("blockedBy"):
                return f"Error: Task {task_id} is blocked by {task['blockedBy']}"
            current_owner = str(task.get("owner", "")).strip()
            if current_owner and current_owner != owner_name:
                return f"Error: Task {task_id} already claimed by {current_owner}"
            task["owner"] = owner_name
            task["status"] = "in_progress"
            task["updated_at"] = time.time()
            self._save(task)
        return f"Claimed task #{task_id} for {owner_name}"

    def bind_worktree(self, task_id: int, worktree: str, owner: str = "") -> str:
        task = self._load(task_id)
        wt_name = str(worktree).strip()
        if not wt_name:
            raise ValueError("worktree required")
        task["worktree"] = wt_name
        if owner:
            task["owner"] = str(owner).strip()
        if task.get("status") == "pending":
            task["status"] = "in_progress"
        task["updated_at"] = time.time()
        self._save(task)
        return json.dumps(task, indent=2)

    def unbind_worktree(self, task_id: int) -> str:
        task = self._load(task_id)
        task["worktree"] = ""
        task["updated_at"] = time.time()
        self._save(task)
        return json.dumps(task, indent=2)


TASKS = TaskManager(settings.workdir / "storage" / ".tasks")
