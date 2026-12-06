"""PA settings and data locations.

PA keeps its own small settings file (``<data>/settings.json``) separate
from JAMES's ``.env``: appearance, shortcuts, safety toggles and the like live
here, while provider keys continue to live in JAMES's ``.env``. Nothing secret
is ever written to the PA settings file.
"""

from __future__ import annotations

import contextlib
import json
import os
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path


def pa_home() -> Path:
    """The PA data root (``PA_HOME`` or ``~/PA``)."""
    raw = os.environ.get("PA_HOME", "").strip()
    root = Path(raw).expanduser() if raw else Path.home() / "PA"
    root.mkdir(parents=True, exist_ok=True)
    return root


def data_dir() -> Path:
    path = pa_home() / "Data"
    path.mkdir(parents=True, exist_ok=True)
    return path


def skills_dir() -> Path:
    path = pa_home() / "Skills"
    path.mkdir(parents=True, exist_ok=True)
    return path


def agents_dir() -> Path:
    path = pa_home() / "Agents"
    path.mkdir(parents=True, exist_ok=True)
    return path


def settings_file() -> Path:
    return data_dir() / "settings.json"


@dataclass
class PASettings:
    # identity / look (kept for old settings; there is only one orb now)
    look: str = "james"
    size: str = "default"  # default | small | cursor
    user_name: str = "User"
    companion_name: str = "JAMES"

    # window behaviour
    notch_mode: bool = False
    follow_cursor: bool = True
    game_mode: bool = True
    always_on_top: bool = True
    open_at_login: bool = False

    # voice
    voice_enabled: bool = True
    voice_id: str = ""
    tts_provider: str = "fish"
    stt_provider: str = "fish"
    wake_word: str = "hey pa"
    live_conversation: bool = True
    speak_replies: bool = True

    # shortcuts
    talk_keys: list[str] = field(default_factory=lambda: ["ctrl", "alt"])
    write_keys: list[str] = field(default_factory=lambda: ["ctrl", "shift"])
    summon_keys: list[str] = field(default_factory=lambda: ["ctrl", "shift", "s"])

    # safety (safe by default)
    allow_actions: bool = False  # file edits + commands
    allow_app_control: bool = False  # clicking / typing in other apps
    skip_prompts: bool = False
    dry_run: bool = False

    # behaviour
    morning_brief: bool = True
    learn_skills: bool = True
    memory_sync_folder: str = ""
    focus_minutes: int = 25

    # models: per-job routing (empty = use the main JAMES model)
    model_chat: str = ""
    model_summary: str = ""
    model_skill: str = ""

    # panel
    first_run_done: bool = False
    panel_page: str = "home"

    # internal
    schema: int = 1


_LOCK = threading.RLock()
_cached: PASettings | None = None


def _apply_env(cfg: PASettings) -> None:
    """Small set of environment overrides so automation can drive PA."""
    mappings = {
        "PA_LOOK": ("look", str),
        "PA_SIZE": ("size", str),
        "PA_USER_NAME": ("user_name", str),
        "PA_COMPANION_NAME": ("companion_name", str),
        "PA_VOICE": ("voice_id", str),
        "PA_WAKE_WORD": ("wake_word", str),
        "PA_ALLOW_ACTIONS": ("allow_actions", bool),
        "PA_ALLOW_APP_CONTROL": ("allow_app_control", bool),
    }
    for env_key, (attr, kind) in mappings.items():
        raw = os.environ.get(env_key)
        if raw is None or raw == "":
            continue
        if kind is bool:
            setattr(cfg, attr, raw.strip().lower() in ("1", "true", "yes", "on"))
        else:
            setattr(cfg, attr, raw.strip())


def load_settings() -> PASettings:
    global _cached
    with _LOCK:
        if _cached is not None:
            return _cached
        path = settings_file()
        cfg = PASettings()
        try:
            if path.exists():
                data = json.loads(path.read_text(encoding="utf-8"))
                known = {f for f in cfg.__dataclass_fields__}  # type: ignore[attr-defined]
                for key, value in data.items():
                    if key in known:
                        setattr(cfg, key, value)
        except Exception:
            cfg = PASettings()
        _apply_env(cfg)
        _cached = cfg
        return cfg


def save_settings(cfg: PASettings | None = None) -> None:
    global _cached
    with _LOCK:
        cfg = cfg or load_settings()
        path = settings_file()
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(asdict(cfg), indent=2), encoding="utf-8")
        os.replace(tmp, path)
        if os.name != "nt":
            with contextlib.suppress(OSError):
                os.chmod(path, 0o600)
        _cached = cfg


def reset_settings() -> PASettings:
    """Forget the in-memory copy (tests call this after changing PA_HOME)."""
    global _cached
    with _LOCK:
        _cached = None
    return load_settings()


class _SettingsProxy:
    """Attribute access always reads the freshest settings object."""

    def __getattr__(self, item):
        return getattr(load_settings(), item)

    def __setattr__(self, key, value):
        setattr(load_settings(), key, value)
        save_settings()


pa_settings = _SettingsProxy()


def update(**changes) -> PASettings:
    cfg = load_settings()
    for key, value in changes.items():
        if hasattr(cfg, key):
            setattr(cfg, key, value)
    save_settings(cfg)
    return cfg
