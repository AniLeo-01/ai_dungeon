"""
app/config.py — Application settings loaded from .env

LLM provider is selected via LLM_PROVIDER (anthropic | openai | custom).
All three are accessed through the OpenAI-compatible client interface:
  - Anthropic : base_url=https://api.anthropic.com/v1
  - OpenAI    : base_url=https://api.openai.com/v1
  - Custom    : base_url=<your endpoint, e.g. http://localhost:11434/v1>
"""

from __future__ import annotations
from pydantic_settings import BaseSettings, SettingsConfigDict


# ── Provider presets ─────────────────────────────────────
_PROVIDER_DEFAULTS: dict[str, dict] = {
    "anthropic": {
        "base_url":      "https://api.anthropic.com/v1",
        "model":         "claude-opus-4-5",
        # Anthropic's OpenAI-compatible layer requires this header
        "extra_headers": {"anthropic-version": "2023-06-01"},
    },
    "openai": {
        "base_url":      "https://api.openai.com/v1",
        "model":         "gpt-4o",
        "extra_headers": {},
    },
    "custom": {
        "base_url":      "http://localhost:11434/v1",   # e.g. Ollama
        "model":         "llama3",
        "extra_headers": {},
    },
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # ── Database ─────────────────────────────────────────
    database_url: str = "postgresql+asyncpg://postgres:password@localhost:5432/dungeonforge"
    secret_key:   str = "dungeonforge-dev-secret"
    cors_origins: str = "http://localhost:5173"

    # ── LLM provider selection ────────────────────────────
    # One of: anthropic | openai | custom
    llm_provider: str = "anthropic"

    # ── Per-provider API keys ─────────────────────────────
    # Set whichever key matches your chosen provider.
    anthropic_api_key: str = ""
    openai_api_key:    str = ""
    # Generic fallback — also used for custom endpoints that need a key.
    # If set, takes precedence over the provider-specific key.
    llm_api_key:       str = ""

    # ── Optional overrides (override the provider preset) ─
    # Leave blank to use the preset for the chosen provider.
    llm_base_url:      str = ""
    llm_model:         str = ""
    # JSON string of extra headers, e.g. '{"anthropic-version":"2023-06-01"}'
    llm_extra_headers: str = ""

    # ── Derived helpers ───────────────────────────────────

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",")]

    @property
    def resolved_base_url(self) -> str:
        """Return the base_url to pass to the OpenAI client."""
        if self.llm_base_url:
            return self.llm_base_url
        return _PROVIDER_DEFAULTS.get(self.llm_provider, _PROVIDER_DEFAULTS["anthropic"])["base_url"]

    @property
    def resolved_api_key(self) -> str:
        """Return the API key for the active provider."""
        if self.llm_api_key:
            return self.llm_api_key
        if self.llm_provider == "openai":
            return self.openai_api_key
        # anthropic or custom
        return self.anthropic_api_key

    @property
    def resolved_model(self) -> str:
        """Return the model name for the active provider."""
        if self.llm_model:
            return self.llm_model
        return _PROVIDER_DEFAULTS.get(self.llm_provider, _PROVIDER_DEFAULTS["anthropic"])["model"]

    @property
    def resolved_extra_headers(self) -> dict[str, str]:
        """Return any extra HTTP headers the provider requires."""
        if self.llm_extra_headers:
            import json
            try:
                return json.loads(self.llm_extra_headers)
            except Exception:
                return {}
        return _PROVIDER_DEFAULTS.get(self.llm_provider, _PROVIDER_DEFAULTS["anthropic"]).get("extra_headers", {})

    @property
    def litellm_model_id(self) -> str:
        """
        Model ID string for smolagents LiteLLMModel.
        LiteLLM uses prefixed model strings to route correctly:
          anthropic/claude-opus-4-5, openai/gpt-4o, openai/llama3, etc.
        Custom providers are prefixed as openai/ because their server
        speaks the OpenAI API spec.
        """
        model = self.resolved_model
        if self.llm_provider == "anthropic" and not model.startswith("anthropic/"):
            return f"anthropic/{model}"
        if self.llm_provider == "openai" and not model.startswith("openai/"):
            return f"openai/{model}"
        # custom endpoint — wrap with openai/ prefix so LiteLLM uses the
        # OpenAI-compatible chat completions path
        if self.llm_provider == "custom" and "/" not in model:
            return f"openai/{model}"
        return model


settings = Settings()
