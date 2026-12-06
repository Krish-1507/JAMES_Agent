"""JAMES's single companion orb.

Older builds shipped eight selectable characters. They are gone: every saved
look id now resolves to the one JAMES orb, so old settings keep working without
showing a look picker.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Look:
    id: str
    name: str
    tagline: str
    description: str
    kind: str
    palette: tuple[str, ...]
    accent: str
    voice: str
    glyph: str = ""


JAMES = Look(
    id="james",
    name="JAMES",
    tagline="A living sphere of light that listens as you speak",
    description="A calm, glassy orb with a rotating core and orbital rings.",
    kind="james",
    palette=("#eaffff", "#51e8ff", "#052a3a", "#c9f7ff"),
    accent="#51e8ff",
    voice="en-GB-RyanNeural",
    glyph="◉",
)

LOOKS: list[Look] = [JAMES]
DEFAULT_LOOK = JAMES.id
SIZES = ("default", "small", "cursor")
_INDEX = {look.id: look for look in LOOKS}
_ALIASES = {
    old: DEFAULT_LOOK
    for old in ("jarvis", "orb", "sphere", "pixel", "glayos", "ultren", "anime", "sarah", "adrian", "rita")
}


def get_look(look_id: str | None) -> Look:
    key = (look_id or "").strip().lower()
    return _INDEX.get(_ALIASES.get(key, key), JAMES)


def look_names() -> list[str]:
    return [look.name for look in LOOKS]


def find_look_by_name(name: str | None) -> Look:
    needle = (name or "").strip().lower()
    for look in LOOKS:
        if look.id == needle or look.name.lower() == needle:
            return look
    return get_look(needle)


__all__ = [
    "DEFAULT_LOOK",
    "JAMES",
    "LOOKS",
    "SIZES",
    "Look",
    "find_look_by_name",
    "get_look",
    "look_names",
]
