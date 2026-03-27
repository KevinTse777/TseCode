import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def _is_true(value: str | None) -> bool:
    if value is None:
        return False
    return value.strip().lower() in {"1", "true", "yes", "on"}


DIAG_ENABLED = _is_true(os.getenv("TSECODE_DIAG"))
DIAG_SLOW_MS = int(os.getenv("TSECODE_DIAG_SLOW_MS", "500"))
DIAG_FILE = os.getenv("TSECODE_DIAG_FILE")


def diag_enabled() -> bool:
    return DIAG_ENABLED


def now_perf() -> float:
    return time.perf_counter()


def elapsed_ms(start: float) -> float:
    return (time.perf_counter() - start) * 1000.0


def _serialize(value: Any) -> str:
    if isinstance(value, (int, float, bool)) or value is None:
        return str(value)
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=True)


def diag_log(event: str, **fields: Any) -> None:
    if not DIAG_ENABLED:
        return

    ts = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
    parts = [f"event={event}"]
    for key in sorted(fields):
        parts.append(f"{key}={_serialize(fields[key])}")
    line = f"[tsecode-diag] ts={ts} " + " ".join(parts)

    print(line)
    if DIAG_FILE:
        try:
            path = Path(DIAG_FILE)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fp:
                fp.write(line + "\n")
        except Exception:
            # Diagnostics must never interrupt the main flow.
            pass

