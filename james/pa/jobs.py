"""Scheduled jobs.

Work a background agent does on a schedule ("every weekday at 8, sum up the
tech news"), unlike a reminder, which is only a nudge. Jobs are kept on this
computer only, and a run missed while the machine slept comes back as one
catch-up run.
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
    write_json,
)

AGENT_TYPES = ["maker", "researcher", "organizer"]
RETURNS = ["files", "answer"]
MAX_JOBS = 30


class JobStore:
    def __init__(self, path: Path | None = None):
        self.path = path or (data_dir() / "jobs.json")
        self._lock = threading.RLock()

    def _load(self) -> dict:
        data = read_json(self.path, backup=True)
        if not data or data.get("version") != 1 or not isinstance(data.get("jobs"), list):
            data = {"version": 1, "jobs": []}
        return data

    def _save(self, data: dict) -> None:
        write_json(self.path, data, backup=True)

    def _new_id(self, data: dict) -> str:
        return new_id("j", {j.get("id") for j in data["jobs"]})

    def add(
        self,
        title: str,
        brief: str,
        type: str = "researcher",
        returns: str | None = None,
        subagent: str | None = None,
        due=None,
        repeat=None,
        now: int | None = None,
    ) -> dict:
        now = now if now is not None else now_ms()
        title = str(title or "").strip()[:60]
        brief = str(brief or "").strip()
        if not title:
            raise ValueError("A job needs a title: 2 to 5 words.")
        if not brief:
            raise ValueError("The brief is empty: say everything the agent needs each time it runs.")
        if len(brief) > 8000:
            raise ValueError("Keep the brief under 8,000 characters.")
        if type not in AGENT_TYPES:
            raise ValueError(f"type must be one of {', '.join(AGENT_TYPES)}.")
        if returns is not None and returns not in RETURNS:
            raise ValueError(f"returns must be one of {', '.join(RETURNS)}.")
        with self._lock:
            data = self._load()
            if len(data["jobs"]) >= MAX_JOBS:
                raise ValueError(f"There are already {MAX_JOBS} scheduled jobs, the most there can be.")
            due_ms = parse_due(due, now)
            if due_ms is None:
                raise ValueError("A job needs due: the first time it should run.")
            rep = parse_repeat(repeat)
            if rep and not self._due_on(rep.rule, due_ms):
                nxt = next_occurrence(rep.rule, due_ms, due_ms)
                if nxt is not None:
                    due_ms = nxt
            job = {
                "id": self._new_id(data),
                "title": title,
                "brief": brief,
                "type": type,
                "returns": returns,
                "subagent": str(subagent)[:40] if subagent else None,
                "due": due_ms,
                "repeat": rep.spec if rep else None,
                "repeatFrom": due_ms if rep else None,
                "paused": False,
                "createdAt": now,
                "lastRunAt": None,
                "lastAgentId": None,
                "lastError": None,
                "runs": 0,
            }
            data["jobs"].append(job)
            self._save(data)
            return dict(job)

    @staticmethod
    def _due_on(rule: dict, due_ms: int) -> bool:
        on = rule.get("on")
        if not on:
            return True
        from .store import to_dt

        return ((to_dt(due_ms).weekday() + 1) % 7) in on

    def get(self, job_id: str) -> dict | None:
        with self._lock:
            for j in self._load()["jobs"]:
                if j.get("id") == str(job_id):
                    return dict(j)
        return None

    def list(self) -> list[dict]:
        with self._lock:
            jobs = [dict(j) for j in self._load()["jobs"]]
        jobs.sort(
            key=lambda j: (
                bool(j.get("paused")) or j.get("due") is None,
                j.get("due") if j.get("due") is not None else float("inf"),
                j.get("createdAt", 0),
            )
        )
        return jobs

    def update(
        self,
        job_id: str,
        *,
        paused: bool | None = None,
        due=None,
        repeat=None,
        title: str | None = None,
        brief: str | None = None,
        now: int | None = None,
    ) -> dict | None:
        now = now if now is not None else now_ms()
        with self._lock:
            data = self._load()
            j = next((x for x in data["jobs"] if x.get("id") == str(job_id)), None)
            if j is None:
                return None
            if title and str(title).strip():
                j["title"] = str(title).strip()[:60]
            if brief and str(brief).strip():
                j["brief"] = str(brief).strip()[:8000]
            if due is not None:
                j["due"] = parse_due(due, now)
                if j.get("repeat"):
                    j["repeatFrom"] = j["due"]
            if repeat is not None:
                rep = None if repeat in ("none", "never", "") else parse_repeat(repeat)
                if rep:
                    if j.get("due") is None:
                        j["due"] = now
                    j["repeat"] = rep.spec
                    j["repeatFrom"] = j["due"]
                    nxt = next_occurrence(rep.rule, j["due"], j["due"] - 1)
                    j["due"] = nxt if nxt is not None else j["due"]
                else:
                    j["repeat"] = None
                    j["repeatFrom"] = None
            if paused is not None:
                j["paused"] = bool(paused)
                if not j["paused"] and j.get("repeat") and j.get("due") and j["due"] <= now:
                    rep = parse_repeat(j["repeat"])
                    nxt = next_occurrence(rep.rule, j.get("repeatFrom") or j["due"], now) if rep else None
                    if nxt is not None:
                        j["due"] = nxt
            self._save(data)
            return dict(j)

    def remove(self, job_id: str) -> dict | None:
        with self._lock:
            data = self._load()
            for i, j in enumerate(data["jobs"]):
                if j.get("id") == str(job_id):
                    removed = data["jobs"].pop(i)
                    self._save(data)
                    return dict(removed)
        return None

    def next_due(self) -> int | None:
        times = [j["due"] for j in self.list() if not j.get("paused") and j.get("due")]
        return min(times) if times else None

    def take_due(self, now: int | None = None) -> list[dict]:
        now = now if now is not None else now_ms()
        fired: list[dict] = []
        with self._lock:
            data = self._load()
            changed = False
            for j in data["jobs"]:
                if j.get("paused") or j.get("due") is None or j["due"] > now:
                    continue
                fired.append(dict(j))
                if j.get("repeat"):
                    rep = parse_repeat(j["repeat"])
                    nxt = next_occurrence(rep.rule, j.get("repeatFrom") or j["due"], now) if rep else None
                    j["due"] = nxt
                else:
                    j["due"] = None
                changed = True
            if changed:
                self._save(data)
        return fired

    def mark_run(
        self, job_id: str, *, agent_id: str | None = None, error: str | None = None, now: int | None = None
    ) -> dict | None:
        now = now if now is not None else now_ms()
        with self._lock:
            data = self._load()
            j = next((x for x in data["jobs"] if x.get("id") == str(job_id)), None)
            if j is None:
                return None
            j["lastRunAt"] = now
            j["runs"] = int(j.get("runs", 0)) + 1
            if agent_id:
                j["lastAgentId"] = agent_id
            j["lastError"] = str(error)[:200] if error else None
            self._save(data)
            return dict(j)

    def jobs_text(self, list_: list[dict] | None = None, now: int | None = None) -> str:
        now = now if now is not None else now_ms()
        items = list_ if list_ is not None else self.list()
        if not items:
            return "(no scheduled jobs)"
        lines = []
        for j in items:
            if j.get("paused"):
                state = " [paused]"
            elif j.get("due") is not None:
                state = f" next {fmt_when(j['due'], now)}"
            else:
                state = " [ran; no next time]"
            rep = f" [repeats {repeat_label(j.get('repeat'))}]" if j.get("repeat") else ""
            last = ""
            if j.get("lastRunAt"):
                last = f", last ran {fmt_when(j['lastRunAt'], now)}"
                if j.get("lastAgentId"):
                    last += f" as agent {j['lastAgentId']}"
                if j.get("lastError"):
                    last += f" but didn't start: {j['lastError']}"
            lines.append(f"- {j['id']}: {j['title']} ({j['type']}){state}{rep}{last}")
        return "\n".join(lines)


def job_brief(job: dict, user_name: str = "the user") -> str:
    rep = f", runs {repeat_label(job.get('repeat'))}" if job.get("repeat") else ""
    return (
        f'This is a scheduled job {user_name} set up ("{job.get("title")}"{rep}). '
        "Nobody is waiting at the screen: do the work, then report.\n\n"
        + str(job.get("brief", ""))
    )


job_store = JobStore()


__all__ = ["AGENT_TYPES", "MAX_JOBS", "RETURNS", "JobStore", "job_brief", "job_store"]
