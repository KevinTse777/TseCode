import subprocess
import threading
import uuid
from queue import Empty, Queue

from config import settings


class BackgroundManager:
    def __init__(self):
        self.tasks: dict[str, dict] = {}
        self._notifications: Queue = Queue()
        self._lock = threading.Lock()

    def run(self, command: str, timeout: int = 300) -> str:
        safe_timeout = int(timeout) if isinstance(timeout, int) or str(timeout).isdigit() else 300
        safe_timeout = max(1, min(safe_timeout, 3600))

        task_id = str(uuid.uuid4())[:8]
        with self._lock:
            self.tasks[task_id] = {
                "status": "running",
                "result": None,
                "command": command,
            }
        thread = threading.Thread(
            target=self._execute,
            args=(task_id, command, safe_timeout),
            daemon=True,
        )
        thread.start()
        return f"Background task {task_id} started: {command[:80]}"

    def _execute(self, task_id: str, command: str, timeout: int) -> None:
        try:
            result = subprocess.run(
                command,
                shell=True,
                cwd=settings.workdir,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            output = (result.stdout + result.stderr).strip()
            status = "completed"
        except subprocess.TimeoutExpired:
            output = f"Error: Timeout ({timeout}s)"
            status = "timeout"
        except Exception as exc:
            output = f"Error: {exc}"
            status = "error"

        final_result = (output or "(no output)")[:50000]
        with self._lock:
            task = self.tasks.get(task_id, {})
            task["status"] = status
            task["result"] = final_result
            task["command"] = command
            self.tasks[task_id] = task

        self._notifications.put(
            {
                "task_id": task_id,
                "status": status,
                "command": command[:80],
                "result": final_result[:500],
            }
        )

    def check(self, task_id: str | None = None) -> str:
        with self._lock:
            if task_id:
                task = self.tasks.get(task_id)
                if not task:
                    return f"Error: Unknown task {task_id}"
                return f"[{task['status']}] {task['command'][:60]}\n{task.get('result') or '(running)'}"

            lines = [
                f"{tid}: [{task['status']}] {task['command'][:60]}"
                for tid, task in self.tasks.items()
            ]
        return "\n".join(lines) if lines else "No background tasks."

    def drain_notifications(self) -> list[dict]:
        notifications = []
        while True:
            try:
                notifications.append(self._notifications.get_nowait())
            except Empty:
                break
        return notifications


BG = BackgroundManager()


def run_background(command: str, timeout: int = 300) -> str:
    dangerous = ["rm -rf /", "sudo", "shutdown", "reboot", "> /dev/"]
    if any(d in command for d in dangerous):
        return "Error: Dangerous command blocked"
    return BG.run(command, timeout=timeout)

