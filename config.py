import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv
from features.loader import SkillLoader


load_dotenv(override=True)


@dataclass(frozen=True)
class Settings:
    workdir: Path
    model: str
    anthropic_api_key: str | None
    anthropic_base_url: str | None
    system: str


def load_settings() -> Settings:
    workdir = Path.cwd()
    model = os.environ["MODEL_ID"]
    anthropic_api_key = os.getenv("ANTHROPIC_API_KEY")
    anthropic_base_url = os.getenv("ANTHROPIC_BASE_URL")

    SKILL_LOADER = SkillLoader(workdir / "skills")
    system = (
        f"""You are a coding agent at {workdir}.
Use load_skill to access specialized knowledge before tackling unfamiliar topics.
Use task_create/task_update/task_list/task_get to manage persistent multi-step plans.
Use background_run/check_background for long-running shell tasks.
Use spawn_teammate/send_message/read_inbox/list_teammates/broadcast for team collaboration.
Use shutdown_request/shutdown_response and plan_approval for team protocols.
Use idle/claim_task to support autonomous teammate task pickup.
Use task_bind_worktree and worktree_* tools for isolated parallel execution lanes.

Skills available:
{SKILL_LOADER.get_descriptions()}"""
    )

    return Settings(
        workdir=workdir,
        model=model,
        anthropic_api_key=anthropic_api_key,
        anthropic_base_url=anthropic_base_url,
        system=system,
    )


settings = load_settings()
