import os


POLL_INTERVAL = max(1, int(os.getenv("TEAM_IDLE_POLL_INTERVAL", "5")))
IDLE_TIMEOUT = max(POLL_INTERVAL, int(os.getenv("TEAM_IDLE_TIMEOUT", "60")))


def make_identity_block(name: str, role: str, team_name: str) -> dict:
    return {
        "role": "user",
        "content": (
            f"<identity>You are '{name}', role: {role}, team: {team_name}. "
            "Continue your work.</identity>"
        ),
    }
