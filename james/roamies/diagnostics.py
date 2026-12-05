"""Diagnostics: a plain-English snapshot to paste into a bug report.

Nothing secret is included: no keys, no message contents. Just versions,
paths, which providers are configured (not their keys), and counts.
"""

from __future__ import annotations

import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

from .config import data_dir, load_settings, roamies_home, skills_dir
from .jobs import job_store
from .memory import memory_store
from .models import main_model, main_provider_name, provider_ready
from .skills import list_skills


def snapshot() -> dict:
    try:
        from james import __version__ as james_version
    except Exception:
        james_version = "unknown"
    cfg = load_settings()
    data = {
        "james": james_version,
        "python": sys.version.split()[0],
        "platform": platform.platform(),
        "machine": platform.machine(),
        "home": str(roamies_home()),
        "data": str(data_dir()),
        "skills_dir": str(skills_dir()),
        "look": cfg.look,
        "size": cfg.size,
        "companion_name": cfg.companion_name,
        "voice_enabled": cfg.voice_enabled,
        "tts_provider": cfg.tts_provider,
        "stt_provider": cfg.stt_provider,
        "allow_actions": cfg.allow_actions,
        "allow_app_control": cfg.allow_app_control,
        "provider": main_provider_name(),
        "model": main_model(),
        "provider_ready": _safe(provider_ready),
        "skills": len(_safe(list_skills, [])),
        "facts": len(_safe(memory_store.facts, [])),
        "open_commitments": len(_safe(memory_store.open_commitments, [])),
        "jobs": len(_safe(job_store.list, [])),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    return data


def _safe(fn, default=None):
    try:
        return fn()
    except Exception:
        return default


def report_text() -> str:
    data = snapshot()
    lines = ["# JAMES companion diagnostics", ""]
    for key, value in data.items():
        lines.append(f"- **{key}**: {value}")
    return "\n".join(lines)


def write_report(path: str | Path | None = None) -> Path:
    target = Path(path) if path else data_dir() / "diagnostics.txt"
    target.write_text(report_text() + "\n", encoding="utf-8")
    return target


__all__ = ["report_text", "snapshot", "write_report"]
