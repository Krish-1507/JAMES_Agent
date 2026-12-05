"""Memory & reminders.

Two kinds of memory live here, matching Roamies:

* **commitments** — things the user said they'd do (with an optional due time),
  and plain **reminders** that are done once they fire. Both can repeat
  ("daily", "weekdays", "every 2 hours", "mon,wed,fri").
* **facts** — lasting things about the user worth knowing in every future
  conversation.

The store is a single JSON file under the Roamies data folder, written
atomically. JAMES's long-term semantic memory (``memory.jsonl``) is kept too;
this adds the commitment/reminder/fact model Roamies needs.
"""

from __future__ import annotations

import threading
from pathlib import Path

from .config import data_dir
from .store import (
    fmt_when,
    new_id,
    next_occurrence,
    now_ms,
    parse_due,
    parse_repeat,
    read_json,
    repeat_label,
    snooze_until,
    start_of_day,
    to_dt,
    write_json,
)

MAX_COMMITMENTS = 200
MAX_FACTS = 400
_UNSET = object()


class MemoryStore:
    def __init__(self, path: Path | None = None):
        self.path = path or (data_dir() / "memory.json")
        self._lock = threading.RLock()

    # ---- persistence -----------------------------------------------------
    def _load(self) -> dict:
        data = read_json(self.path, backup=False)
        if not data or data.get("version") != 1 or not isinstance(data.get("commitments"), list):
            data = {"version": 1, "commitments": [], "facts": []}
        data.setdefault("facts", [])
        return data

    def _save(self, data: dict) -> None:
        # Keep the file bounded; drop the oldest finished entries first.
        commitments = data.get("commitments", [])
        if len(commitments) > MAX_COMMITMENTS:
            done = [c for c in commitments if c.get("status") != "open"]
            done.sort(key=lambda c: c.get("doneAt") or c.get("createdAt", 0))
            drop = {c["id"] for c in done[: len(commitments) - MAX_COMMITMENTS]}
            data["commitments"] = [c for c in commitments if c.get("id") not in drop]
        facts = data.get("facts", [])
        if len(facts) > MAX_FACTS:
            data["facts"] = facts[-MAX_FACTS:]
        write_json(self.path, data)

    # ---- ids -------------------------------------------------------------
    def _new_id(self, prefix: str, data: dict) -> str:
        taken = {x.get("id") for x in data.get("commitments", []) + data.get("facts", [])}
        return new_id(prefix, taken)

    # ---- commitments -----------------------------------------------------
    def add_commitment(
        self,
        text: str,
        due=None,
        kind: str = "commitment",
        repeat=None,
        now: int | None = None,
    ) -> dict:
        now = now if now is not None else now_ms()
        text = str(text).strip()[:200]
        if not text:
            raise ValueError("A reminder needs something to say.")
        due_ms = parse_due(due, now)
        rep = parse_repeat(repeat)
        if rep and due_ms is None:
            due_ms = now
        if rep and due_ms is not None:
            first = next_occurrence(rep.rule, due_ms, due_ms - 1) or due_ms
            due_ms = first
        with self._lock:
            data = self._load()
            c = {
                "id": self._new_id("c", data),
                "text": text,
                "due": due_ms,
                "createdAt": now,
                "status": "open",
                "remindedAt": None,
                "kind": "reminder" if kind == "reminder" else "commitment",
            }
            if rep:
                c["repeat"] = rep.spec
                c["repeatFrom"] = due_ms
            data["commitments"].append(c)
            self._save(data)
            return dict(c)

    def get_commitment(self, commitment_id: str) -> dict | None:
        with self._lock:
            for c in self._load()["commitments"]:
                if c.get("id") == str(commitment_id):
                    return dict(c)
        return None

    def commitments(self, include_done: bool = True) -> list[dict]:
        with self._lock:
            items = [dict(c) for c in self._load()["commitments"]]
        if not include_done:
            items = [c for c in items if c.get("status") == "open"]
        return items

    def open_commitments(self) -> list[dict]:
        return self.commitments(include_done=False)

    def update_commitment(
        self,
        commitment_id: str,
        *,
        status: str | None = None,
        due=None,
        repeat=_UNSET,
        remind: bool | None = None,
        now: int | None = None,
    ) -> dict | None:
        now = now if now is not None else now_ms()
        with self._lock:
            data = self._load()
            c = next((x for x in data["commitments"] if x.get("id") == str(commitment_id)), None)
            if c is None:
                return None
            if due is not None:
                c["due"] = parse_due(due, now)
                if c.get("repeat"):
                    c["repeatFrom"] = c["due"]
            if repeat is not _UNSET:
                rep = None if repeat in (None, "none", "never", "") else parse_repeat(repeat)
                if rep:
                    c["repeat"] = rep.spec
                    c["repeatFrom"] = c.get("due") or now
                    if c.get("due") is None:
                        c["due"] = now
                    c["due"] = next_occurrence(rep.rule, c["repeatFrom"], c["repeatFrom"] - 1) or c["due"]
                else:
                    c.pop("repeat", None)
                    c.pop("repeatFrom", None)
            if remind is not None:
                c["remindedAt"] = None if remind else c.get("remindedAt")
                if remind:
                    c["status"] = "open"
            if status is not None:
                status = str(status).lower()
                if status == "done" and c.get("repeat") and c.get("status") == "open":
                    rep = parse_repeat(c.get("repeat"))
                    start = c.get("repeatFrom") or c.get("due") or now
                    nxt = next_occurrence(rep.rule, start, max(now, c.get("due") or now)) if rep else None
                    if nxt is not None:
                        c["due"] = nxt
                        c["remindedAt"] = None
                        c["status"] = "open"
                    else:
                        c["status"] = "done"
                        c["doneAt"] = now
                else:
                    c["status"] = "done" if status == "done" else "open"
                    if c["status"] == "done":
                        c["doneAt"] = now
            self._save(data)
            return dict(c)

    def remove_commitment(self, commitment_id: str) -> dict | None:
        with self._lock:
            data = self._load()
            for i, c in enumerate(data["commitments"]):
                if c.get("id") == str(commitment_id):
                    removed = data["commitments"].pop(i)
                    self._save(data)
                    return dict(removed)
        return None

    # ---- due / snooze ----------------------------------------------------
    def take_due(self, now: int | None = None) -> list[dict]:
        """Return commitments whose time has come and move them on."""
        now = now if now is not None else now_ms()
        fired: list[dict] = []
        with self._lock:
            data = self._load()
            changed = False
            for c in data["commitments"]:
                if c.get("status") != "open" or not c.get("due"):
                    continue
                if c["due"] > now or c.get("remindedAt"):
                    continue
                fired.append(dict(c))
                if c.get("repeat"):
                    try:
                        rep = parse_repeat(c["repeat"])
                        start = c.get("repeatFrom") or c["due"]
                        nxt = next_occurrence(rep.rule, start, now) if rep else None
                    except Exception:
                        nxt = None
                    if nxt is not None:
                        c["due"] = nxt
                        c["remindedAt"] = None
                        c["status"] = "open"
                    else:
                        c["remindedAt"] = now
                        if c.get("kind") == "reminder":
                            c["status"] = "done"
                            c["doneAt"] = now
                elif c.get("kind") == "reminder":
                    c["status"] = "done"
                    c["doneAt"] = now
                    c["remindedAt"] = now
                else:
                    c["remindedAt"] = now
                changed = True
            if changed:
                self._save(data)
        return fired

    def snooze(self, commitment_id: str | None, until, now: int | None = None) -> dict | None:
        now = now if now is not None else now_ms()
        with self._lock:
            data = self._load()
            if commitment_id is None:
                recent = [
                    c
                    for c in data["commitments"]
                    if c.get("remindedAt") and now - int(c["remindedAt"]) <= 30 * 60_000
                ]
                recent.sort(key=lambda c: c.get("remindedAt", 0), reverse=True)
                commitment_id = recent[0]["id"] if recent else None
            if not commitment_id:
                return None
            c = next((x for x in data["commitments"] if x.get("id") == str(commitment_id)), None)
            if c is None:
                return None
            target = snooze_until(until, c.get("due"), now)
            if target is None:
                return None
            c["due"] = target
            c["remindedAt"] = None
            c["status"] = "open"
            self._save(data)
            return dict(c)

    def next_due(self, now: int | None = None) -> int | None:
        times = [c["due"] for c in self.open_commitments() if c.get("due")]
        return min(times) if times else None

    # ---- facts -----------------------------------------------------------
    def facts(self) -> list[dict]:
        with self._lock:
            return [dict(f) for f in self._load()["facts"]]

    def add_fact(self, text: str, replaces: str | None = None, now: int | None = None) -> dict | None:
        text = " ".join(str(text or "").split())[:240]
        if len(text) < 3:
            return None
        now = now if now is not None else now_ms()
        with self._lock:
            data = self._load()
            if replaces:
                data["facts"] = [f for f in data["facts"] if f.get("id") != replaces]
            # Skip an exact duplicate.
            if any(f.get("text", "").lower() == text.lower() for f in data["facts"]):
                return None
            fact = {"id": self._new_id("f", data), "text": text, "createdAt": now}
            data["facts"].append(fact)
            self._save(data)
            return dict(fact)

    def forget_fact(self, fact_id: str) -> dict | None:
        with self._lock:
            data = self._load()
            for i, f in enumerate(data["facts"]):
                if f.get("id") == str(fact_id):
                    removed = data["facts"].pop(i)
                    self._save(data)
                    return dict(removed)
        return None

    def prune(self, now: int | None = None) -> int:
        """Drop finished commitments older than the start of today."""
        now = now if now is not None else now_ms()
        cutoff = start_of_day(now)
        with self._lock:
            data = self._load()
            before = len(data["commitments"])
            data["commitments"] = [
                c
                for c in data["commitments"]
                if c.get("status") == "open" or (c.get("doneAt") or c.get("createdAt", 0)) >= cutoff
            ]
            if len(data["commitments"]) != before:
                self._save(data)
            return before - len(data["commitments"])

    # ---- rendering -------------------------------------------------------
    def commitments_text(self, now: int | None = None, *, include_done: bool = False) -> str:
        now = now if now is not None else now_ms()
        items = self.commitments() if include_done else self.open_commitments()
        if not items:
            return "(nothing on the list)"
        lines = []
        for c in sorted(items, key=lambda x: x.get("due") or 9_999_999_999_999):
            state = "done" if c.get("status") == "done" else "open"
            when = f" — {fmt_when(c.get('due'), now)}" if c.get("due") else ""
            rep = f" ({repeat_label(c.get('repeat'))})" if c.get("repeat") else ""
            lines.append(f"- {c['id']}: {c['text']}{when}{rep} [{state}]")
        return "\n".join(lines)

    def facts_text(self) -> str:
        facts = self.facts()
        if not facts:
            return "(none yet)"
        return "\n".join(f"- {f['id']}: {f['text']}" for f in facts)

    def today_later(self, now: int | None = None) -> dict:
        now = now if now is not None else now_ms()
        today = to_dt(now).date()
        buckets = {"today": [], "later": [], "done": []}
        for c in self.commitments():
            item = {
                "id": c["id"],
                "text": c["text"],
                "due": c.get("due"),
                "done": c.get("status") == "done",
                "overdue": c.get("status") == "open" and bool(c.get("due")) and c["due"] < now,
                "repeat": c.get("repeat"),
                "kind": c.get("kind", "commitment"),
            }
            if item["done"]:
                buckets["done"].append(item)
            elif c.get("due") and to_dt(c["due"]).date() <= today:
                buckets["today"].append(item)
            else:
                buckets["later"].append(item)
        return buckets


memory_store = MemoryStore()


__all__ = ["MAX_COMMITMENTS", "MAX_FACTS", "MemoryStore", "memory_store"]
