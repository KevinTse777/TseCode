from config import settings
from llm.client import client
from tools.bash_tool import run_bash
from tools.file_tools import run_edit, run_read, run_write
from features.todo import TODO
from core.diagnostics import DIAG_SLOW_MS, diag_enabled, diag_log, elapsed_ms, now_perf


CHILD_TOOL_HANDLERS = {
    "bash": lambda **kw: run_bash(kw["command"]),
    "read_file": lambda **kw: run_read(kw["path"], kw.get("limit")),
    "write_file": lambda **kw: run_write(kw["path"], kw["content"]),
    "edit_file": lambda **kw: run_edit(kw["path"], kw["old_text"], kw["new_text"]),
    "todo": lambda **kw: TODO.update(kw["items"]),
}


CHILD_TOOLS = [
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
            "properties": {
                "path": {"type": "string"},
                "limit": {"type": "integer"},
            },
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
        "name": "todo",
        "description": "Update task list. Track progress on multi-step tasks.",
        "input_schema": {
            "type": "object",
            "properties": {
                "items": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "text": {"type": "string"},
                            "status": {
                                "type": "string",
                                "enum": ["pending", "in_progress", "completed"],
                            },
                        },
                        "required": ["id", "text", "status"],
                    },
                },
            },
            "required": ["items"],
        },
    },
]


def run_subagent(prompt: str, max_rounds: int = 30) -> str:
    run_start = now_perf()
    sub_messages = [{"role": "user", "content": prompt}]
    sub_system = (
        f"You are a coding subagent at {settings.workdir}. "
        "Complete the delegated task and return a concise summary."
    )

    final_response = None
    llm_calls = 0
    tool_calls = 0
    if diag_enabled():
        diag_log(
            "subagent_start",
            model=settings.model,
            max_rounds=max_rounds,
            prompt_chars=len(prompt),
        )
    for round_idx in range(1, max_rounds + 1):
        llm_start = now_perf()
        response = client.messages.create(
            model=settings.model,
            system=sub_system,
            messages=sub_messages,
            tools=CHILD_TOOLS,
            max_tokens=8000,
        )
        llm_ms = round(elapsed_ms(llm_start), 2)
        llm_calls += 1
        if diag_enabled():
            block_count = len(response.content) if isinstance(response.content, list) else 0
            diag_log(
                "subagent_llm_call",
                round=round_idx,
                elapsed_ms=llm_ms,
                slow=llm_ms >= DIAG_SLOW_MS,
                stop_reason=response.stop_reason,
                block_count=block_count,
                message_count=len(sub_messages),
            )
        final_response = response
        sub_messages.append({"role": "assistant", "content": response.content})

        if response.stop_reason != "tool_use":
            break

        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            tool_calls += 1
            handler = CHILD_TOOL_HANDLERS.get(block.name)
            tool_start = now_perf()
            try:
                output = handler(**block.input) if handler else f"Unknown tool: {block.name}"
            except Exception as exc:
                output = f"Error: {exc}"
            tool_ms = round(elapsed_ms(tool_start), 2)
            if diag_enabled():
                diag_log(
                    "subagent_tool_call",
                    round=round_idx,
                    tool=block.name,
                    elapsed_ms=tool_ms,
                    slow=tool_ms >= DIAG_SLOW_MS,
                    output_chars=len(str(output)),
                )
            results.append(
                {
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": str(output)[:50000],
                }
            )
        sub_messages.append({"role": "user", "content": results})

    if final_response is None:
        if diag_enabled():
            diag_log(
                "subagent_end",
                status="no_response",
                llm_calls=llm_calls,
                tool_calls=tool_calls,
                elapsed_ms=round(elapsed_ms(run_start), 2),
            )
        return "(subagent had no response)"

    summary = "".join(block.text for block in final_response.content if hasattr(block, "text"))
    if diag_enabled():
        diag_log(
            "subagent_end",
            status="done",
            llm_calls=llm_calls,
            tool_calls=tool_calls,
            summary_chars=len(summary),
            elapsed_ms=round(elapsed_ms(run_start), 2),
        )
    return summary or "(no summary)"
