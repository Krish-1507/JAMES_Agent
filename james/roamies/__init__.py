"""Roamies — a desktop companion for JAMES.

Roamies is the desktop-first experience for JAMES: an animated character that
lives on your screen, talks back, remembers what you said you'd do, reminds you,
points at things and draws answers beside what you're reading.

This package is a native Python/PyQt port of the Roamies companion feature set
(desktop pet, looks, voice, memory & reminders, skills, scheduled jobs,
background agents, screen pointing and cards), while keeping JAMES's standout
agent, skill-forge, self-improvement and safety machinery underneath.
"""

from __future__ import annotations

from .config import roamies_settings
from .looks import DEFAULT_LOOK, LOOKS, Look, get_look

__all__ = [
    "DEFAULT_LOOK",
    "LOOKS",
    "Look",
    "get_look",
    "roamies_settings",
]
