import os

from anthropic import Anthropic

from config import settings


def create_client() -> Anthropic:
    if settings.anthropic_base_url:
        os.environ.pop("ANTHROPIC_AUTH_TOKEN", None)

    return Anthropic(
        api_key=settings.anthropic_api_key,
        base_url=settings.anthropic_base_url,
    )


client = create_client()
