"""OpenAI client wrapper with safe fallbacks."""

import logging

from expensetracker.config import settings

logger = logging.getLogger(__name__)


class LLMUnavailable(Exception):
    """Raised when the LLM cannot be reached or is not configured."""


def is_available() -> bool:
    return bool(settings.openai_api_key)


def _client():
    from openai import OpenAI

    return OpenAI(api_key=settings.openai_api_key)


def complete(system_prompt: str, user_message: str, max_tokens: int = 600) -> str:
    """Send a chat completion and return the assistant's text.

    Raises LLMUnavailable on any failure so callers can degrade gracefully.
    """
    if not is_available():
        raise LLMUnavailable("OpenAI is not configured (missing OPENAI_API_KEY)")

    try:
        client = _client()
        response = client.chat.completions.create(
            model=settings.openai_model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ],
            temperature=0.4,
            max_tokens=max_tokens,
        )
        content = response.choices[0].message.content
        if not content:
            raise LLMUnavailable("Empty LLM response")
        return content.strip()
    except LLMUnavailable:
        raise
    except Exception as exc:  # network, auth, rate limits, malformed response...
        logger.warning("LLM call failed: %s", exc)
        raise LLMUnavailable(str(exc)) from exc
