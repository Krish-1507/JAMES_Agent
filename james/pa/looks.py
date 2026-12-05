"""The PA character looks.

Each look has its own name, palette, voice and animations. The Python port
draws them with QPainter rather than shipping the original pixel sprites, but
keeps the same lineup, sizes (Default, Small, Cursor) and personality.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Look:
    id: str
    name: str
    tagline: str
    description: str
    kind: str  # globe | blob | hologram | robot | person
    palette: tuple[str, ...]
    accent: str
    voice: str
    glyph: str = ""


LOOKS: list[Look] = [
    Look(
        id="jarvis",
        name="JARVIS",
        tagline="A glowing sphere of light that ripples as it speaks",
        description=(
            "A rotating globe of LED dots that brightens and ripples with the voice. "
            "The narrator: calm, exact, and always pointing at the right control."
        ),
        kind="globe",
        palette=("#7ff3ff", "#2ec5ff", "#0a3550", "#f2feff"),
        accent="#7ff3ff",
        voice="en-GB-RyanNeural",
        glyph="◉",
    ),
    Look(
        id="pixel",
        name="Pixel",
        tagline="A tiny glowing pixel creature with big eyes",
        description="A small pixel blob with big eyes and a spring in its step. Curious and friendly.",
        kind="blob",
        palette=("#9dffb0", "#38e07b", "#0d3b26", "#f5fff7"),
        accent="#9dffb0",
        voice="en-US-AriaNeural",
        glyph="•",
    ),
    Look(
        id="glayos",
        name="GlayOS",
        tagline="A pixel robot head with one glowing eye",
        description="A tall white pill of a head with a dark visor and one blue eye. Dry, efficient humour.",
        kind="robot",
        palette=("#e8f4ff", "#4aa8ff", "#0b1522", "#f2feff"),
        accent="#4aa8ff",
        voice="en-US-GuyNeural",
        glyph="▮",
    ),
    Look(
        id="ultren",
        name="Ultren",
        tagline="A pixel chrome robot with glowing eyes",
        description="A chrome war machine with a crest and burning eyes. Blunt, but devoted to getting it done.",
        kind="robot",
        palette=("#c9d6e3", "#ff5a5a", "#10141a", "#ffe9e9"),
        accent="#ff5a5a",
        voice="en-US-DavisNeural",
        glyph="◆",
    ),
    Look(
        id="anime",
        name="Anime Girl",
        tagline="A pixel anime girl with swinging twin tails",
        description="Bright, expressive and easily thrilled. Twin tails swing as she moves.",
        kind="person",
        palette=("#ffd6e8", "#ff7fb4", "#3a1830", "#fff4fa"),
        accent="#ff7fb4",
        voice="en-US-JennyNeural",
        glyph="✦",
    ),
    Look(
        id="sarah",
        name="Sarah",
        tagline="A pixel woman with long swaying hair",
        description="Warm and grounded. Long hair sways with the body; a small stud earring catches the light.",
        kind="person",
        palette=("#ffe3c2", "#e08a4a", "#2a1a12", "#fff8f0"),
        accent="#e08a4a",
        voice="en-GB-SoniaNeural",
        glyph="✿",
    ),
    Look(
        id="adrian",
        name="Adrian",
        tagline="A pixel man with a bouncing quiff",
        description="Easy-going and wry. A quiff bounces when he talks and a neat beard frames the smile.",
        kind="person",
        palette=("#d8e6f2", "#6aa9d9", "#16202a", "#f4faff"),
        accent="#6aa9d9",
        voice="en-US-ChristopherNeural",
        glyph="▲",
    ),
    Look(
        id="rita",
        name="Rita X",
        tagline="A pixel secretary in cat-eye glasses",
        description="Swept waves, bright cat-eye glasses and a drop earring. Organised, unflappable, quietly funny.",
        kind="person",
        palette=("#f3d9ff", "#b07cd9", "#24122e", "#fdf4ff"),
        accent="#b07cd9",
        voice="en-US-MichelleNeural",
        glyph="◈",
    ),
]

_INDEX = {look.id: look for look in LOOKS}
_ALIASES = {"orb": "jarvis", "sphere": "jarvis"}
DEFAULT_LOOK = "jarvis"
SIZES = ("default", "small", "cursor")


def get_look(look_id: str | None) -> Look:
    key = (look_id or "").strip().lower()
    key = _ALIASES.get(key, key)
    return _INDEX.get(key, _INDEX[DEFAULT_LOOK])


def look_names() -> list[str]:
    return [look.name for look in LOOKS]


def find_look_by_name(name: str | None) -> Look:
    needle = (name or "").strip().lower()
    if needle in _ALIASES:
        return _INDEX[_ALIASES[needle]]
    for look in LOOKS:
        if look.id == needle or look.name.lower() == needle:
            return look
    return get_look(DEFAULT_LOOK)


__all__ = [
    "DEFAULT_LOOK",
    "LOOKS",
    "SIZES",
    "Look",
    "find_look_by_name",
    "get_look",
    "look_names",
]
