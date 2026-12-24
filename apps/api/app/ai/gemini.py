"""The only file that talks to Gemini: timeout, one retry, and one error type for callers."""

import logging
import time

import httpx
from google import genai
from google.genai import errors, types

from app.config import get_settings

log = logging.getLogger("geopulse.ai")

TIMEOUT_MS = 20_000


class GeminiUnavailable(Exception):
    """No key, quota used up, timeout or an unusable reply. Callers switch to their fallback."""


def _generate(contents: str, config: types.GenerateContentConfig) -> types.GenerateContentResponse:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise GeminiUnavailable("GEMINI_API_KEY is not set")
    client = genai.Client(api_key=settings.gemini_api_key, http_options=types.HttpOptions(timeout=TIMEOUT_MS))

    for attempt in (1, 2):
        try:
            return client.models.generate_content(model=settings.gemini_model, contents=contents, config=config)
        except (errors.APIError, httpx.HTTPError) as exc:
            # A wrong key or bad request will not improve on retry; a timeout, 429 or 5xx might.
            code = getattr(exc, "code", None)
            log.warning("Gemini attempt %s failed: %s %s", attempt, type(exc).__name__, code)
            permanent = code is not None and code < 500 and code != 429
            if permanent or attempt == 2:
                raise GeminiUnavailable(type(exc).__name__) from exc
            time.sleep(1)
    raise GeminiUnavailable("unreachable")


def call_function(system: str, prompt: str, declaration: dict) -> dict:
    """Make the model answer with arguments for exactly one declared function."""
    config = types.GenerateContentConfig(
        system_instruction=system,
        temperature=0,
        tools=[types.Tool(function_declarations=[types.FunctionDeclaration(**declaration)])],
        tool_config=types.ToolConfig(
            function_calling_config=types.FunctionCallingConfig(
                mode="ANY", allowed_function_names=[declaration["name"]]
            )
        ),
    )
    calls = _generate(prompt, config).function_calls
    if not calls or calls[0].name != declaration["name"]:
        raise GeminiUnavailable("no function call in the reply")
    return dict(calls[0].args or {})


def generate_json(system: str, prompt: str, schema: type) -> str:
    """Return the model's JSON text. The caller validates it."""
    config = types.GenerateContentConfig(
        system_instruction=system,
        temperature=0.2,
        response_mime_type="application/json",
        response_schema=schema,
    )
    text = _generate(prompt, config).text
    if not text:
        raise GeminiUnavailable("empty reply")
    return text
