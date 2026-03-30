import json

from llm.client import client
from config import settings
from tools.registry import TOOL_HANDLERS, TOOLS
from core.diagnostics import DIAG_SLOW_MS, diag_enabled, diag_log, elapsed_ms, now_perf
from features.context_compact import auto_compact, estimate_tokens, micro_compact, THRESHOLD
from features.background_tasks import BG
from features.team_bus import BUS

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
        inbox_messages = BUS.read_inbox("lead")
        if inbox_messages:
            messages.append(
                {
                    "role": "user",
                    "content": f"<inbox>{json.dumps(inbox_messages, indent=2)}</inbox>",
                }
            )
            messages.append({"role": "assistant", "content": "Noted inbox messages."})
            if diag_enabled():
                diag_log(
                    "inbox_messages_injected",
                    count=len(inbox_messages),
                )

        notifications = BG.drain_notifications()
        if notifications:
            notif_text = "\n".join(
                f"[bg:{n['task_id']}] {n['status']}: {n['result']}"
                for n in notifications
            )
            messages.append(
                {
                    "role": "user",
                    "content": f"<background-results>\n{notif_text}\n</background-results>",
                }
            )
            messages.append({"role": "assistant", "content": "Noted background results."})
            if diag_enabled():
                diag_log(
                    "background_notifications_injected",
                    count=len(notifications),
                )
        micro_compact(messages)
        if estimate_tokens(messages) > THRESHOLD:
            print("\033[33m[auto_compact triggered]\033[0m")
            messages[:] = auto_compact(messages)
            if diag_enabled():
                diag_log(
                    "context_auto_compact",
                    threshold=THRESHOLD,
                    message_count=len(messages),
                )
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
        manual_compact = False
        compact_focus = None
        for block in response.content:
            if block.type == "tool_use":
                tool_calls += 1
                handler = TOOL_HANDLERS.get(block.name)
                if block.name == "compact":
                    manual_compact = True
                    focus = block.input.get("focus")
                    if isinstance(focus, str) and focus.strip():
                        compact_focus = focus.strip()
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
        if manual_compact:
            print("\033[33m[manual compact]\033[0m")
            messages[:] = auto_compact(messages, focus=compact_focus)
            if diag_enabled():
                diag_log(
                    "context_manual_compact",
                    focus=compact_focus or "",
                    message_count=len(messages),
                )
