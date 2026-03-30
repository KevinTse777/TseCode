import json
import os
import time

from config import settings
from llm.client import client

THRESHOLD = int(os.getenv("CONTEXT_COMPACT_THRESHOLD", "50000"))
KEEP_RECENT = int(os.getenv("CONTEXT_COMPACT_KEEP_RECENT", "3"))
TRANSCRIPT_DIR = settings.workdir / ".transcripts"


def estimate_tokens(messages: list) -> int:
    """Rough token count: ~4 chars per token."""
    return len(str(messages)) // 4


def micro_compact(messages: list) -> list:
    """Replace old tool results with short placeholders, keeping recent ones intact."""
    tool_results: list[dict] = []
    for msg in messages:
        if msg.get("role") == "user" and isinstance(msg.get("content"), list):
            for part in msg["content"]:
                if isinstance(part, dict) and part.get("type") == "tool_result":
                    tool_results.append(part)

    if len(tool_results) <= KEEP_RECENT:
        return messages

    tool_name_map: dict[str, str] = {}
    for msg in messages:
        if msg.get("role") != "assistant":
            continue
        content = msg.get("content", [])
        if not isinstance(content, list):
            continue
        for block in content:
            if hasattr(block, "type") and block.type == "tool_use":
                tool_name_map[block.id] = block.name

    for result in tool_results[:-KEEP_RECENT]:
        content = result.get("content")
        if isinstance(content, str) and len(content) > 100:
            tool_id = result.get("tool_use_id", "")
            tool_name = tool_name_map.get(tool_id, "unknown")
            result["content"] = f"[Previous: used {tool_name}]"

    return messages


def _response_text(response) -> str:
    texts = []
    for block in getattr(response, "content", []) or []:
        text = getattr(block, "text", None)
        if text:
            texts.append(text)
    if texts:
        return "\n".join(texts).strip()
    return "Conversation summarized for continuity."


def auto_compact(messages: list, focus: str | None = None) -> list:
    """Persist transcript, ask LLM for continuity summary, and reset live context."""
    TRANSCRIPT_DIR.mkdir(exist_ok=True)
    transcript_path = TRANSCRIPT_DIR / f"transcript_{int(time.time() * 1000)}.jsonl"
    with open(transcript_path, "w") as fp:
        for msg in messages:
            fp.write(json.dumps(msg, default=str) + "\n")

    conversation_text = json.dumps(messages, default=str)[:80000]
    focus_line = (
        f"Preserve extra focus area: {focus}.\n" if focus and isinstance(focus, str) else ""
    )
    prompt = (
        "Summarize this conversation for continuity. Include: "
        "1) What was accomplished, 2) Current state, 3) Key decisions made. "
        "Be concise but preserve critical details.\n"
        + focus_line
        + "\n"
        + conversation_text
    )

    response = client.messages.create(
        model=settings.model,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=2000,
    )
    summary = _response_text(response)

    return [
        {
            "role": "user",
            "content": f"[Conversation compressed. Transcript: {transcript_path}]\n\n{summary}",
        },
        {
            "role": "assistant",
            "content": "Understood. I have the context from the summary. Continuing.",
        },
    ]
