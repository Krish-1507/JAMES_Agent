"""Small helper for updating JAMES's ``.env`` without clobbering other keys."""

from __future__ import annotations

import os
from contextlib import suppress
from pathlib import Path

from .config import PROJECT_ROOT


def write_env(values: dict[str, str], path: Path | None = None) -> Path:
    """Set ``KEY=value`` pairs in ``.env`` atomically and chmod 600 on POSIX."""
    path = path or PROJECT_ROOT / ".env"
    keys = {str(key).strip() for key in values}
    existing = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines = [line for line in existing if line.strip().partition("=")[0].strip() not in keys]
    lines.extend(f"{key}={value}" for key, value in values.items())
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".env.tmp")
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, path)
    with suppress(OSError):
        os.chmod(path, 0o600)
    for key, value in values.items():
        os.environ[str(key)] = str(value)
    return path


__all__ = ["write_env"]
