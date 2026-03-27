from llm.client import client
from config import settings
from tools.registry import TOOL_HANDLERS, TOOLS
from core.diagnostics import DIAG_SLOW_MS, diag_enabled, diag_log, elapsed_ms, now_perf

def agent_loop(messages: list):
    loop_start = now_perf()
    llm_calls = 0
    tool_calls = 0
    task_calls = 0
    rounds_since_todo = 0
    round_idx = 0
    if diag_enabled():
        diag_log(
            "main_loop_start",
            model=settings.model,
            message_count=len(messages),
        )
    while True:
        round_idx += 1
        llm_start = now_perf()
        response = client.messages.create(
            model=settings.model, system=settings.system, messages=messages,
            tools=TOOLS, max_tokens=8000,
        )
        llm_ms = round(elapsed_ms(llm_start), 2)
        llm_calls += 1
        if diag_enabled():
            block_count = len(response.content) if isinstance(response.content, list) else 0
            diag_log(
                "main_llm_call",
                round=round_idx,
                elapsed_ms=llm_ms,
                slow=llm_ms >= DIAG_SLOW_MS,
                stop_reason=response.stop_reason,
                block_count=block_count,
                message_count=len(messages),
            )
        # Append assistant turn
        messages.append({"role": "assistant", "content": response.content})
        # If the model didn't call a tool, we're done
        if response.stop_reason != "tool_use":
            if diag_enabled():
                diag_log(
                    "main_loop_end",
                    rounds=round_idx,
                    llm_calls=llm_calls,
                    tool_calls=tool_calls,
                    task_calls=task_calls,
                    elapsed_ms=round(elapsed_ms(loop_start), 2),
                    final_stop_reason=response.stop_reason,
                    final_message_count=len(messages),
                )
            return
        # Execute each tool call, collect results
        results = []
        used_todo = False
        for block in response.content:
            if block.type == "tool_use":
                tool_calls += 1
                handler = TOOL_HANDLERS.get(block.name)
                if block.name == "task":
                    task_calls += 1
                    desc = block.input.get("description", "subtask")
                    prompt = str(block.input.get("prompt", ""))
                    snippet = (prompt[:80] + "...") if len(prompt) > 80 else prompt
                    print(f"\033[36m> task: spawn subagent ({desc})\033[0m")
                    if snippet:
                        print(f"\033[36m  prompt: {snippet}\033[0m")
                tool_start = now_perf()
                try:
                    output = handler(**block.input) if handler else f"Unknown tool: {block.name}"
                except Exception as exc:
                    output = f"Error: {exc}"
                tool_ms = round(elapsed_ms(tool_start), 2)
                if diag_enabled():
                    diag_log(
                        "main_tool_call",
                        round=round_idx,
                        tool=block.name,
                        elapsed_ms=tool_ms,
                        slow=tool_ms >= DIAG_SLOW_MS,
                        output_chars=len(str(output)),
                    )
                if block.name == "task":
                    print(f"\033[36m< task: subagent done ({len(str(output))} chars)\033[0m")
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": output})
                if block.name == "todo":
                    used_todo = True
        rounds_since_todo = 0 if used_todo else rounds_since_todo + 1
        if rounds_since_todo >= 3:
            results.insert(0, {"type": "text", "text": "<reminder>Update your todos.</reminder>"})
        messages.append({"role": "user", "content": results})
