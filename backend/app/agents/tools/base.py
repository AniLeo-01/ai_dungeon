"""
agents/tools/base.py
────────────────────────────────────────────────────────────────────
Shared LLM client used by every smolagents Tool.

Uses the openai.OpenAI client configured with base_url + api_key so
that a single interface works across all three provider types:

  Provider     LLM_PROVIDER   base_url
  ─────────    ────────────   ────────────────────────────────────
  Anthropic    anthropic      https://api.anthropic.com/v1
  OpenAI       openai         https://api.openai.com/v1
  Custom       custom         http://localhost:11434/v1  (Ollama etc.)

Anthropic exposes an OpenAI-compatible chat-completions endpoint at
/v1/messages.  The only extra requirement is the header:
  anthropic-version: 2023-06-01
which is injected automatically from settings.resolved_extra_headers.

All env vars are read from settings (app/config.py):
  LLM_PROVIDER      anthropic | openai | custom   (default: anthropic)
  ANTHROPIC_API_KEY set when LLM_PROVIDER=anthropic
  OPENAI_API_KEY    set when LLM_PROVIDER=openai
  LLM_API_KEY       generic override (any provider)
  LLM_BASE_URL      override the preset base URL
  LLM_MODEL         override the preset model name
  LLM_EXTRA_HEADERS JSON string of extra headers override
────────────────────────────────────────────────────────────────────
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from functools import lru_cache

from openai import AsyncOpenAI, RateLimitError, APITimeoutError, APIConnectionError

from app.config import settings

logger = logging.getLogger(__name__)

# ── Retry configuration ────────────────────────────────
MAX_RETRIES = 3
RETRY_BASE_DELAY = 2.0   # seconds — doubles each retry (2s, 4s, 8s)
_RETRYABLE_ERRORS = (RateLimitError, APITimeoutError, APIConnectionError)


# ─────────────────────────────────────────────────────────
# Client factory (cached — one client per process)
# ─────────────────────────────────────────────────────────

@lru_cache(maxsize=1)
def _client() -> AsyncOpenAI:
    """
    Build and cache an openai.AsyncOpenAI instance pointed at the
    configured provider endpoint.

    The same AsyncOpenAI client API works for:
      • Anthropic  — https://api.anthropic.com/v1
      • OpenAI     — https://api.openai.com/v1
      • Ollama     — http://localhost:11434/v1
      • vLLM       — http://localhost:8080/v1
      • LM Studio  — http://localhost:1234/v1
      • Any OpenAI-compatible server
    """
    return AsyncOpenAI(
        base_url=settings.resolved_base_url,
        api_key=settings.resolved_api_key or "dummy-key",   # some local servers ignore the key
        default_headers=settings.resolved_extra_headers,
    )


def get_client_info() -> dict:
    """Return a snapshot of the active client configuration (safe to log)."""
    return {
        "provider":   settings.llm_provider,
        "base_url":   settings.resolved_base_url,
        "model":      settings.resolved_model,
        "key_prefix": (settings.resolved_api_key[:8] + "…") if settings.resolved_api_key else "(none)",
        "extra_headers": list(settings.resolved_extra_headers.keys()),
    }


# ─────────────────────────────────────────────────────────
# Core call helpers (async)
# ─────────────────────────────────────────────────────────

async def _call_with_retry(messages: list[dict], max_tokens: int = 1200) -> str:
    """
    Call the LLM with exponential backoff retry on transient errors.
    Retries up to MAX_RETRIES times on rate-limit, timeout, and connection errors.
    """
    last_error = None
    for attempt in range(MAX_RETRIES + 1):
        try:
            response = await _client().chat.completions.create(
                model=settings.resolved_model,
                messages=messages,
            )
            return response.choices[0].message.content or ""
        except _RETRYABLE_ERRORS as e:
            last_error = e
            if attempt < MAX_RETRIES:
                delay = RETRY_BASE_DELAY * (2 ** attempt)
                logger.warning(
                    "LLM call failed (attempt %d/%d): %s — retrying in %.1fs",
                    attempt + 1, MAX_RETRIES + 1, type(e).__name__, delay,
                )
                await asyncio.sleep(delay)
            else:
                logger.error(
                    "LLM call failed after %d attempts: %s",
                    MAX_RETRIES + 1, e,
                )
    raise last_error  # type: ignore[misc]


async def llm_text(system: str, user: str, max_tokens: int = 1200) -> str:
    """
    Call the configured LLM and return the assistant's plain-text reply.
    Retries on rate-limit / timeout / connection errors.
    """
    return await _call_with_retry(
        [
            {"role": "system", "content": system},
            {"role": "user",   "content": user},
        ],
        max_tokens,
    )


async def llm_json(system: str, user: str, max_tokens: int = 1500) -> dict | list:
    """
    Call the LLM expecting a JSON response.
    Strips any accidental markdown fences, then json.loads the result.
    Returns an empty dict on parse failure — callers must supply defaults.
    """
    json_system = (
        system
        + "\n\nRespond ONLY with valid JSON — no markdown, no backticks, no explanation."
    )
    raw     = await llm_text(json_system, user, max_tokens)
    cleaned = re.sub(r"```(?:json)?|```", "", raw).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        return {}


async def llm_code(system: str, user: str, max_tokens: int = 4000) -> str:
    """
    Call the LLM for code generation.
    Strips leading/trailing markdown code fences while preserving
    the code content exactly.
    """
    raw = await llm_text(system, user, max_tokens)
    # Strip ```python / ```tsx / ```js / ``` fences
    raw = re.sub(r"^```(?:python|tsx?|javascript|js)?\n?", "", raw.strip(), flags=re.MULTILINE)
    raw = re.sub(r"\n?```$", "", raw.strip())
    return raw.strip()
