"""Update checks, reusing JAMES's updater."""

from __future__ import annotations

from james.updater import apply_update, check_for_updates


def check(url: str | None = None) -> dict:
    try:
        return check_for_updates(url)
    except Exception as exc:
        return {"ok": False, "error": str(exc), "behind": False, "latest_version": None}


def update(url: str | None = None) -> dict:
    try:
        return apply_update(url)
    except Exception as exc:
        return {"ok": False, "message": f"Could not update: {exc}"}


__all__ = ["apply_update", "check", "update"]
