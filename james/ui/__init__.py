"""Desktop companion entry point.

PyQt5 is an optional dependency; importing this package must not require it.
``run_ui`` launches the Roamies-style companion window.
"""

from __future__ import annotations


def run_ui(show_setup: bool | None = None) -> int:
    from ..roamies.ui import run_companion

    return run_companion(show_setup=show_setup)


__all__ = ["run_ui"]
