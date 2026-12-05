"""Model choice and per-job routing.

The main chat model is JAMES's model. Roamies additionally lets the cheap jobs
(folding a chat, learning facts and skills) use a smaller model, and lets each
of those pick its own. Empty means "use the main model".
"""

from __future__ import annotations

import os
import threading
from contextlib import suppress

from james.config import PROJECT_ROOT, configure_settings
from james.llm.catalog import (
    DEFAULT_MODELS,
    PROVIDER_KEY,
    PROVIDER_MODELS,
    PROVIDERS,
    default_model,
    model_choices,
    save_llm_config,
)
from james.llm.factory import build_provider

from .config import load_settings

_lock = threading.RLock()
_cache: dict[tuple, object] = {}


def james_settings():
    return configure_settings()


def main_model() -> str:
    return james_settings().llm.model


def main_provider_name() -> str:
    return james_settings().llm.provider


def get_provider():
    """Build (and cache) the main LLM provider."""
    settings = james_settings()
    key = (
        settings.llm.provider,
        settings.llm.model,
        tuple(settings.llm.failover),
        settings.llm.temperature,
        settings.llm.max_tokens,
    )
    with _lock:
        provider = _cache.get(key)
        if provider is None:
            provider = build_provider(settings.llm)
            _cache.clear()
            _cache[key] = provider
        return provider


def reset_providers() -> None:
    with _lock:
        _cache.clear()


def resolve(job: str = "chat") -> str | None:
    """The model to use for ``chat``, ``summary`` or ``skill`` (None = main)."""
    cfg = load_settings()
    raw = {
        "chat": cfg.model_chat,
        "summary": cfg.model_summary,
        "skill": cfg.model_skill,
    }.get(job, "")
    return str(raw).strip() or None


def chat_model() -> str | None:
    return resolve("chat")


def summary_model() -> str | None:
    return resolve("summary")


def skill_model() -> str | None:
    return resolve("skill")


def provider_ready() -> bool:
    try:
        provider = get_provider()
        provider.validate()
        return True
    except Exception:
        return False


def save_api_key(provider: str, key: str) -> None:
    """Store a provider API key in ``.env`` and update the live settings.

    Blank keys are ignored so a user can leave the field empty to keep the
    existing key. The file is chmod 600 on POSIX, matching JAMES setup.
    """
    key = str(key or "").strip()
    if not key:
        return
    provider = str(provider or "").strip().lower()
    env_key = PROVIDER_KEY.get(provider)
    if not env_key:
        raise ValueError(f"Unknown provider {provider!r}.")
    env_path = PROJECT_ROOT / ".env"
    lines = env_path.read_text(encoding="utf-8").splitlines() if env_path.exists() else []
    rendered = [line for line in lines if line.strip().partition("=")[0].strip() != env_key]
    rendered.append(f"{env_key}={key}")
    env_path.parent.mkdir(parents=True, exist_ok=True)
    env_path.write_text("\n".join(rendered) + "\n", encoding="utf-8")
    with suppress(OSError):
        os.chmod(env_path, 0o600)
    os.environ[env_key] = key
    llm = james_settings().llm
    attr = env_key.lower()
    if hasattr(llm, attr):
        setattr(llm, attr, key)
    reset_providers()


def choose_main_model(provider: str, model: str) -> None:
    provider = str(provider or "").strip().lower()
    if provider not in PROVIDERS:
        raise ValueError(f"Unknown provider {provider!r}.")
    model = str(model or "").strip() or default_model(provider)
    save_llm_config(provider, model)
    reset_providers()


def catalog() -> dict:
    current = main_provider_name()
    return {
        "provider": current,
        "model": main_model(),
        "providers": [
            {
                "id": p,
                "default": default_model(p),
                "models": model_choices(p),
            }
            for p in PROVIDERS
        ],
        "overrides": {
            "chat": resolve("chat"),
            "summary": resolve("summary"),
            "skill": resolve("skill"),
        },
    }


__all__ = [
    "DEFAULT_MODELS",
    "PROVIDERS",
    "PROVIDER_MODELS",
    "catalog",
    "chat_model",
    "choose_main_model",
    "default_model",
    "get_provider",
    "james_settings",
    "main_model",
    "main_provider_name",
    "model_choices",
    "provider_ready",
    "reset_providers",
    "resolve",
    "save_api_key",
    "skill_model",
    "summary_model",
]
