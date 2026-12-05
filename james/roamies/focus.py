"""Focus mode.

A focus block watches the front window every 20 seconds and gives a gentle
nudge when the user drifts to a known distraction. The block ends on its own
when the time is up, or when the user says they're done.
"""

from __future__ import annotations

import contextlib
import threading
import time

_POLL_SECONDS = 20
_DISTRACTIONS = (
    "youtube",
    "tiktok",
    "instagram",
    "facebook",
    "twitter",
    "x.com",
    "reddit",
    "netflix",
    "twitch",
    "discord",
    "steam",
    "tumblr",
    "pinterest",
    "snapchat",
)


class FocusTimer:
    def __init__(self):
        self.front = None  # front() -> {"app":..., "title":..., "url":...} or None
        self.on_event = None  # on_event(kind, payload)
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._ends_at = 0.0
        self._task = ""
        self._minutes = 0
        self._last_nudge = 0.0

    def configure(self, *, front=None, on_event=None) -> None:
        self.front = front
        self.on_event = on_event

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def remaining(self) -> int:
        return max(0, round(self._ends_at - time.time())) if self.running else 0

    def start(self, minutes: int = 25, task: str = "") -> str:
        with self._lock:
            if self.running:
                self._stop.set()
            minutes = max(5, min(240, int(minutes or 25)))
            self._minutes = minutes
            self._task = str(task or "")[:120]
            self._ends_at = time.time() + minutes * 60
            self._last_nudge = 0.0
            self._stop = threading.Event()
            self._thread = threading.Thread(target=self._run, args=(self._stop,), daemon=True, name="roamies-focus")
            self._thread.start()
        self._emit("focus_start", minutes=minutes, task=self._task)
        label = f" for {self._task}" if self._task else ""
        return f"Focus started for {minutes} minutes{label}. I'll nudge you if you drift."

    def stop(self) -> str:
        with self._lock:
            was_running = self.running
            self._stop.set()
            self._thread = None
        self._emit("focus_stop", minutes=self._minutes)
        return "Focus ended." if was_running else "No focus block was running."

    def _emit(self, kind: str, **payload) -> None:
        if self.on_event:
            with contextlib.suppress(Exception):
                self.on_event(kind, payload)

    def _run(self, stop: threading.Event) -> None:
        while not stop.wait(_POLL_SECONDS):
            if time.time() >= self._ends_at:
                self._emit("focus_end", minutes=self._minutes, task=self._task)
                return
            if not self.front:
                continue
            try:
                win = self.front()
            except Exception:
                continue
            if not win:
                continue
            haystack = " ".join(str(win.get(k, "")) for k in ("app", "title", "url")).lower()
            if any(word in haystack for word in _DISTRACTIONS) and time.time() - self._last_nudge > 180:
                self._last_nudge = time.time()
                self._emit("focus_distracted", app=win.get("app"), title=win.get("title"), task=self._task)
        if time.time() >= self._ends_at:
            self._emit("focus_end", minutes=self._minutes, task=self._task)


focus_timer = FocusTimer()


__all__ = ["FocusTimer", "focus_timer"]
