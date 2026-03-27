import subprocess
import os
from core.diagnostics import DIAG_SLOW_MS, diag_enabled, diag_log, elapsed_ms, now_perf

def run_bash(command: str) -> str:
    dangerous = ["rm -rf /", "sudo", "shutdown", "reboot", "> /dev/"]
    if any(d in command for d in dangerous):
        if diag_enabled():
            diag_log("bash_blocked", command=command[:200])
        return "Error: Dangerous command blocked"
    start = now_perf()
    try:
        r = subprocess.run(command, shell=True, cwd=os.getcwd(),
                           capture_output=True, text=True, timeout=120)
        out = (r.stdout + r.stderr).strip()
        exec_ms = round(elapsed_ms(start), 2)
        if diag_enabled():
            diag_log(
                "bash_done",
                command=command[:200],
                returncode=r.returncode,
                elapsed_ms=exec_ms,
                slow=exec_ms >= DIAG_SLOW_MS,
                output_chars=len(out),
            )
        return out[:50000] if out else "(no output)"
    except subprocess.TimeoutExpired:
        if diag_enabled():
            diag_log(
                "bash_timeout",
                command=command[:200],
                elapsed_ms=round(elapsed_ms(start), 2),
            )
        return "Error: Timeout (120s)"
