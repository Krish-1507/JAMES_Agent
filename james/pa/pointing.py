"""Turning screenshots and window reads into real screen points.

Screenshots reach the model resized (Retina pixels, then capped), so its x/y
are image pixels, not screen points. Some models answer on a 0-1000 grid over
the image whatever its size; :func:`shot_map` / :func:`to_screen` handle both.

Rectangles are ``[x, y, w, h]`` in screen points. Controls are dicts with
``role``, ``label`` and ``bounds``.
"""

from __future__ import annotations

import re

OLD_LOOK = (
    "That's from before the user's latest message, and the screen may have changed since "
    "(another page, tab or app). Look again first."
)


def shot_map(bounds: list[float], img_w: int, img_h: int, scale: str = "pixels") -> dict:
    x, y, w, h = bounds
    gw, gh = (1000, 1000) if scale == "norm1000" else (img_w, img_h)
    return {
        "origin": [x, y],
        "sx": w / gw if gw else 0,
        "sy": h / gh if gh else 0,
        "size": [gw, gh],
        "scale": scale,
    }


def shot_units(img_w: int, img_h: int, scale: str = "pixels", use: str = "draw or click_at") -> str:
    if scale == "norm1000":
        return (
            f" ({img_w}x{img_h} px; for {use} give x, y on a 0-1000 grid over this image, "
            "not pixels: 0, 0 is its top left corner and 1000, 1000 its bottom right. "
            "Wherever a tool says screenshot pixels, use this grid, for w, h too)"
        )
    return f" ({img_w}x{img_h} px; for {use} give x, y in this image's pixels)"


def shot_fits(bounds: list[float], img_w: int, img_h: int) -> bool:
    w, h = bounds[2], bounds[3]
    if not (w > 0 and h > 0 and img_w > 0 and img_h > 0):
        return False
    return abs((w / h) / (img_w / img_h) - 1) <= 0.02


def snap_rect(rect: list[float], controls: list[dict] | None) -> list[float] | None:
    x, y, w, h = rect[:4]
    area = w * h
    if not area > 0:
        return None
    best = None
    best_fit = 0.35
    for control in controls or []:
        b = control.get("bounds") if isinstance(control, dict) else control
        if not (isinstance(b, (list, tuple)) and len(b) >= 4 and b[2] > 0 and b[3] > 0):
            continue
        ratio = (b[2] * b[3]) / area
        if ratio < 0.4 or ratio > 2.5:
            continue
        ix = max(0, min(x + w, b[0] + b[2]) - max(x, b[0]))
        iy = max(0, min(y + h, b[1] + b[3]) - max(y, b[1]))
        fit = (ix * iy) / (area + b[2] * b[3] - ix * iy)
        if fit > best_fit:
            best_fit = fit
            best = [b[0], b[1], b[2], b[3]]
    return best


def to_screen(mapping: dict, x: float, y: float) -> list[int]:
    return [round(mapping["origin"][0] + x * mapping["sx"]), round(mapping["origin"][1] + y * mapping["sy"])]


def parse_sips_size(out: str) -> list[int] | None:
    mw = re.search(r"pixelWidth:\s*(\d+)", out or "")
    mh = re.search(r"pixelHeight:\s*(\d+)", out or "")
    if not (mw and mh):
        return None
    w, h = int(mw.group(1)), int(mh.group(1))
    return [w, h] if w > 0 and h > 0 else None


def same_bounds(a, b) -> bool:
    return bool(a) and bool(b) and len(a) == len(b) and all(abs(v - b[i]) <= 1 for i, v in enumerate(a))


def _same(a: dict, b: dict) -> bool:
    return a.get("role") == b.get("role") and (a.get("label") or "").strip() == (b.get("label") or "").strip()


def rematch(expected: dict | None, fresh: list[dict], control_id: int) -> dict | None:
    """Re-find a control by list position, then by role/label, then by distance."""
    if not expected:
        return None
    index = int(control_id) - 1
    now = fresh[index] if 0 <= index < len(fresh) else None
    if now and _same(expected, now):
        return now
    if not (expected.get("label") or "").strip():
        return None
    ex, ey = (expected.get("bounds") or [0, 0])[:2]
    hits = [c for c in fresh if _same(expected, c)]
    hits.sort(key=lambda c: ((c.get("bounds") or [0, 0])[0] - ex) ** 2 + ((c.get("bounds") or [0, 0])[1] - ey) ** 2)
    return hits[0] if hits else None


def shot_problem(shot: dict | None, turn: int) -> str | None:
    if not shot:
        return "Take a screenshot first, then give x, y in its pixels."
    if shot.get("unmapped"):
        return (
            "That screenshot doesn't line up with the window on screen, so its pixels can't be "
            "used to point or click. Point with the thing's visible words (text) instead."
        )
    if shot.get("turn") != turn:
        return f"The screenshot: {OLD_LOOK}"
    if shot.get("used"):
        return "Something was clicked or opened since that screenshot, so it may be out of date. Take a new screenshot."
    return None


def read_problem(read: dict | None, window_id: str, turn: int) -> str | None:
    if not read or read.get("win") != window_id:
        return "Call read_window on this window first, then use its ids."
    if read.get("turn") != turn:
        return f"The read_window list: {OLD_LOOK}"
    return None


__all__ = [
    "OLD_LOOK",
    "parse_sips_size",
    "read_problem",
    "rematch",
    "same_bounds",
    "shot_fits",
    "shot_map",
    "shot_problem",
    "shot_units",
    "snap_rect",
    "to_screen",
]
