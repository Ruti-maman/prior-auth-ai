"""The only file that talks to the LLM provider (here: Anthropic's Claude).

It knows HOW to send: the key, the model and the connection. To switch provider,
only this file changes. The key and the model name are read from the .env file.
"""

import os
from pathlib import Path
from typing import TypeVar

import anthropic
import truststore
from pydantic import BaseModel

# Check HTTPS certificates with the operating system's certificate store, as a browser does.
# Needed on networks that inspect HTTPS traffic (such as content filters); harmless elsewhere.
truststore.inject_into_ssl()

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"

T = TypeVar("T", bound=BaseModel)


def load_settings() -> tuple[str, str]:
    """Read ANTHROPIC_API_KEY and ANTHROPIC_MODEL from the environment, or else from .env."""
    settings = {}
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            name, _, value = line.partition("=")
            settings[name.strip()] = value.strip()
    key = os.environ.get("ANTHROPIC_API_KEY") or settings.get("ANTHROPIC_API_KEY")
    model = os.environ.get("ANTHROPIC_MODEL") or settings.get("ANTHROPIC_MODEL")
    if not key or not model:
        raise RuntimeError("Set ANTHROPIC_API_KEY and ANTHROPIC_MODEL in the .env file (see .env.example).")
    return key, model


def ask_structured(instructions: str, content: str, output_type: type[T]) -> tuple[T, anthropic.types.Usage]:
    """Send instructions and content, and get back an answer that must match output_type exactly."""
    key, model = load_settings()
    client = anthropic.Anthropic(api_key=key)
    response = client.beta.messages.parse(
        model=model,
        max_tokens=32000,  # room for long cases: the answer, every quote, and the model's thinking
        timeout=900,  # seconds; a long case can take several minutes
        system=instructions,
        messages=[{"role": "user", "content": content}],
        output_format=output_type,
        output_config={"effort": "high"},  # think carefully: accuracy matters more than speed here
        # If the model declines on a safety policy, the server retries the same request on a fallback model.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
    )
    if response.stop_reason == "refusal":
        raise RuntimeError("The model declined to answer this request.")
    if response.stop_reason == "max_tokens":
        raise RuntimeError("The answer was cut off before it was complete (max_tokens reached).")
    return response.parsed_output, response.usage
