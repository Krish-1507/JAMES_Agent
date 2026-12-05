"""The Roamies desktop UI (PyQt5).

Importing this package does not require Qt; only :func:`run_companion` does.
"""

from __future__ import annotations


def run_companion(show_setup: bool | None = None) -> int:
    from .app import run

    return run(show_setup=show_setup)


__all__ = ["run_companion"]
