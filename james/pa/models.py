"""Model choice and per-job routing.

The main chat model is JAMES's model. PA additionally lets the cheap jobs
(folding a chat, learning facts and skills) use a smaller model, and lets each
of those pick its own. Empty means "use the main model".
"""

from __future__ import annotations

import threading

from james.config import PROJECT_ROOT, configure_settings
from james.env_file import write_env
from james.llm.catalog import (
    DEFAULT_MODELS,
    LOCAL_RUNTIMES,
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
    write_env({env_key: key}, PROJECT_ROOT / ".env")
    llm = james_settings().llm
    attr = env_key.lower()
    if hasattr(llm, attr):
        setattr(llm, attr, key)
    if provider == "openrouter":
        james_settings().voice.openrouter_api_key = key
    reset_providers()


def save_env_values(values: dict[str, str]) -> None:
    write_env({str(key): str(value) for key, value in values.items()}, PROJECT_ROOT / ".env")


VOICE_ENV_KEYS = {
    "stt_provider": "STT_PROVIDER",
    "tts_provider": "TTS_PROVIDER",
    "duplex_mode": "DUPLEX_MODE",
    "duplex_idle_timeout": "DUPLEX_IDLE_TIMEOUT",
    "fish_tts_model": "FISH_TTS_MODEL",
    "fish_stt_model": "FISH_STT_MODEL",
    "fish_voice": "FISH_VOICE",
    "edge_voice": "EDGE_VOICE",
    "haru_model": "HARU_MODEL",
    "haru_device": "HARU_DEVICE",
    "haru_codec_backend": "HARU_CODEC_BACKEND",
    "haru_reference": "HARU_REFERENCE",
    "mic_device_index": "MIC_DEVICE_INDEX",
    "speaker_device_index": "SPEAKER_DEVICE_INDEX",
    "openrouter_api_key": "OPENROUTER_API_KEY",
}


def save_voice_config(**values) -> None:
    """Write voice/duplex settings to .env and update the live settings object."""
    env = {VOICE_ENV_KEYS[key]: value for key, value in values.items() if key in VOICE_ENV_KEYS}
    if env:
        write_env(
            {key: "" if value is None else str(value) for key, value in env.items()},
            PROJECT_ROOT / ".env",
        )
    voice = james_settings().voice
    for key, value in values.items():
        if hasattr(voice, key):
            setattr(voice, key, value)
    if "openrouter_api_key" in values:
        james_settings().llm.openrouter_api_key = values["openrouter_api_key"]


def save_custom_endpoint(base_url: str) -> None:
    base_url = str(base_url or "").strip() or "http://localhost:11434/v1"
    write_env(
        {"LLM_PROVIDER": "custom", "CUSTOM_BASE_URL": base_url},
        PROJECT_ROOT / ".env",
    )
    llm = james_settings().llm
    llm.provider = "custom"
    llm.custom_base_url = base_url
    reset_providers()


def discover_models(base_url: str, api_key: str = "") -> list[str]:
    """Fetch model ids from an OpenAI-compatible local server."""
    import requests

    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
    response = requests.get(
        f"{str(base_url or '').rstrip('/')}/models", headers=headers, timeout=6
    )
    response.raise_for_status()
    return [str(item["id"]) for item in response.json().get("data", []) if item.get("id")]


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
    "LOCAL_RUNTIMES",
    "PROVIDERS",
    "PROVIDER_MODELS",
    "catalog",
    "chat_model",
    "choose_main_model",
    "default_model",
    "discover_models",
    "get_provider",
    "james_settings",
    "main_model",
    "main_provider_name",
    "model_choices",
    "provider_ready",
    "reset_providers",
    "resolve",
    "save_api_key",
    "save_custom_endpoint",
    "save_env_values",
    "save_voice_config",
    "skill_model",
    "summary_model",
]
