"""Storage primitives and natural-time parsing for Roamies.

A faithful Python port of the Roamies sidecar's ``store.mjs`` time rules:
relative times ("in 90s", "in 1h30m"), local dates and times, repeat rules
("daily", "weekdays", "every 2 hours", "mon,wed,fri") and the next-occurrence
math that keeps reminders on their wall-clock time across daylight saving.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import threading
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path

from .config import data_dir

_LOCK = threading.RLock()


# ---------------------------------------------------------------------------
# JSON helpers
# ---------------------------------------------------------------------------


def read_json(path: Path, default=None, *, backup: bool = False):
    try:
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            return data
        if backup:
            bak = path.with_suffix(path.suffix + ".bak")
            if bak.exists():
                return json.loads(bak.read_text(encoding="utf-8"))
    except Exception:
        if backup:
            bak = path.with_suffix(path.suffix + ".bak")
            try:
                if bak.exists():
                    return json.loads(bak.read_text(encoding="utf-8"))
            except Exception:
                pass
    return default


def write_json(path: Path, data, *, backup: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK:
        if backup and path.exists():
            try:
                bak = path.with_suffix(path.suffix + ".bak")
                bak.write_text(path.read_text(encoding="utf-8"), encoding="utf-8")
            except Exception:
                pass
        tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        os.replace(tmp, path)
        if os.name != "nt":
            with contextlib.suppress(OSError):
                os.chmod(path, 0o600)


# ---------------------------------------------------------------------------
# Time helpers
# ---------------------------------------------------------------------------


def now_ms() -> int:
    return int(time.time() * 1000)


def to_dt(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000.0)


def to_ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def start_of_day(ms: int) -> int:
    d = to_dt(ms)
    return to_ms(d.replace(hour=0, minute=0, second=0, microsecond=0))


def fmt_when(ms: int | None, now: int | None = None) -> str:
    if ms is None:
        return "no time"
    now = now if now is not None else now_ms()
    d = to_dt(ms)
    delta = ms - now
    if 0 <= delta < 60_000:
        return "now"
    if delta > 0:
        if delta < 3_600_000:
            return f"in {max(1, round(delta / 60_000))} min"
        if delta < 86_400_000:
            return f"in {max(1, round(delta / 3_600_000))} h"
    today = to_dt(now).date()
    if d.date() == today:
        return d.strftime("%H:%M")
    if d.date() == today + timedelta(days=1):
        return "tomorrow " + d.strftime("%H:%M")
    return d.strftime("%a %d %b, %H:%M")


_UNIT = {
    "s": 1000,
    "sec": 1000,
    "secs": 1000,
    "second": 1000,
    "seconds": 1000,
    "m": 60_000,
    "min": 60_000,
    "mins": 60_000,
    "minute": 60_000,
    "minutes": 60_000,
    "h": 3_600_000,
    "hr": 3_600_000,
    "hrs": 3_600_000,
    "hour": 3_600_000,
    "hours": 3_600_000,
    "d": 86_400_000,
    "day": 86_400_000,
    "days": 86_400_000,
}

_REL_RE = re.compile(r"^(?:in\s+)?((?:\d+(?:\.\d+)?\s*[a-z]+\s*)+)$")


def parse_due(value, now: int | None = None) -> int | None:
    """Parse a due value into epoch milliseconds.

    Returns ``None`` for "no time". Raises ``ValueError`` when it cannot be read.
    """
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        return int(value)
    now = now if now is not None else now_ms()
    s = str(value).strip().lower()
    rel = _REL_RE.match(s)
    if rel and s.startswith("in "):
        total = 0.0
        for n, u in re.findall(r"(\d+(?:\.\d+)?)\s*([a-z]+)", rel.group(1)):
            if u not in _UNIT:
                raise ValueError(f'Couldn\'t read the time "{value}".')
            total += float(n) * _UNIT[u]
        if total <= 0:
            raise ValueError(f'Couldn\'t read the time "{value}".')
        return now + int(total)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        try:
            d = datetime.strptime(s, "%Y-%m-%d").replace(hour=10)
            return to_ms(d)
        except ValueError as exc:
            raise ValueError(f'Couldn\'t read the time "{value}".') from exc
    try:
        d = datetime.fromisoformat(str(value).strip())
        return to_ms(d)
    except ValueError as exc:
        raise ValueError(
            f'Couldn\'t read the time "{value}". Use "in 10m", YYYY-MM-DDTHH:mm or YYYY-MM-DD.'
        ) from exc


# ---------------------------------------------------------------------------
# Repeating rules
# ---------------------------------------------------------------------------

DAYS = ["sun", "mon", "tue", "wed", "thu", "fri", "sat"]
DAY_WORDS = {
    "sun": 0, "sunday": 0, "sundays": 0,
    "mon": 1, "monday": 1, "mondays": 1,
    "tue": 2, "tues": 2, "tuesday": 2, "tuesdays": 2,
    "wed": 3, "wednesday": 3, "wednesdays": 3,
    "thu": 4, "thur": 4, "thurs": 4, "thursday": 4, "thursdays": 4,
    "fri": 5, "friday": 5, "fridays": 5,
    "sat": 6, "saturday": 6, "saturdays": 6,
}
MIN_REPEAT_MS = 5 * 60_000

_NAMED_REPEAT = {
    "daily": "daily",
    "every day": "daily",
    "each day": "daily",
    "weekdays": "weekdays",
    "every weekday": "weekdays",
    "on weekdays": "weekdays",
    "weekly": "weekly",
    "every week": "weekly",
    "monthly": "monthly",
    "every month": "monthly",
    "yearly": "yearly",
    "annually": "yearly",
    "every year": "yearly",
    "hourly": "every 1 hour",
    "every hour": "every 1 hour",
    "weekends": "sat,sun",
    "every weekend": "sat,sun",
    "on weekends": "sat,sun",
    "fortnightly": "every 2 weeks",
}


@dataclass(frozen=True)
class Repeat:
    spec: str
    rule: dict = field(default_factory=dict)


def parse_repeat(text) -> Repeat | None:
    """Parse repeat text into a :class:`Repeat`, ``None`` for none, or raise."""
    if text is None:
        return None
    s = str(text).strip().lower()
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"^(?:repeat(?:s|ing)?|recurring)\s+", "", s)
    if s in ("", "none", "never", "no", "off"):
        return None
    s = _NAMED_REPEAT.get(s, s)
    if s == "daily":
        return Repeat("daily", {"days": 1})
    if s == "weekdays":
        return Repeat("weekdays", {"days": 1, "on": [1, 2, 3, 4, 5]})
    if s == "weekly":
        return Repeat("weekly", {"days": 7})
    if s == "monthly":
        return Repeat("monthly", {"months": 1})
    if s == "yearly":
        return Repeat("yearly", {"months": 12})
    every = re.fullmatch(r"every (\d+) ?([a-z]+)", s)
    if every:
        n = int(every.group(1))
        u = re.sub(r"s$", "", every.group(2))
        if not (1 <= n <= 1000):
            raise ValueError(f'Couldn\'t read the repeat "{text}".')

        def plural(word: str) -> str:
            return f"every {n} {word}{'' if n == 1 else 's'}"

        if u in ("m", "min", "minute", "h", "hr", "hour"):
            unit = "hour" if u.startswith("h") else "minute"
            ms = n * (3_600_000 if unit == "hour" else 60_000)
            if ms < MIN_REPEAT_MS:
                raise ValueError("A repeat can't be more often than every 5 minutes.")
            return Repeat(plural(unit), {"ms": ms})
        if u in ("d", "day"):
            return Repeat("daily" if n == 1 else plural("day"), {"days": n})
        if u in ("w", "wk", "week"):
            return Repeat("weekly" if n == 1 else plural("week"), {"days": 7 * n})
        if u in ("mo", "month"):
            return Repeat("monthly" if n == 1 else plural("month"), {"months": n})
        if u in ("y", "yr", "year"):
            return Repeat("yearly" if n == 1 else plural("year"), {"months": 12 * n})
        raise ValueError(f'Couldn\'t read the repeat "{text}".')
    words = re.split(r"\s*(?:,|\band\b|&|/|\s)\s*", re.sub(r"^(?:every|on|each) ", "", s))
    words = [w for w in words if w]
    if words and all(w in DAY_WORDS for w in words):
        on = sorted(set(DAY_WORDS[w] for w in words))
        if len(on) == 7:
            return Repeat("daily", {"days": 1})
        if on == [1, 2, 3, 4, 5]:
            return Repeat("weekdays", {"days": 1, "on": on})
        return Repeat(",".join(DAYS[d] for d in on), {"days": 1, "on": on})
    raise ValueError(
        f'Couldn\'t read the repeat "{text}". Use daily, weekdays, weekly, monthly, '
        '"every 2 hours" (5 minutes or more) or days like "mon,wed,fri".'
    )


def _step_local(start_ms: int, *, days: int = 0, months: int = 0) -> int:
    s = to_dt(start_ms)
    if months:
        y = s.year
        m = s.month + months
        # normalise month
        y += (m - 1) // 12
        m = (m - 1) % 12 + 1
        last = 31 if m == 12 else (datetime(y, m + 1, 1) - timedelta(days=1)).day
        return to_ms(s.replace(year=y, month=m, day=min(s.day, last)))
    return to_ms(s + timedelta(days=days))


def next_occurrence(rule: dict, start_ms: int, after_ms: int) -> int | None:
    if rule.get("ms"):
        step = rule["ms"]
        if start_ms > after_ms:
            return start_ms
        return start_ms + ((after_ms - start_ms) // step + 1) * step
    if rule.get("months"):
        a = to_dt(after_ms)
        s = to_dt(start_ms)
        k = max(0, (a.year - s.year) * 12 + a.month - s.month - 1)
        step = rule["months"]
        k -= k % step
        for _ in range(5000):
            t = _step_local(start_ms, months=k)
            if t > after_ms:
                return t
            k += step
        return None
    days = max(1, int(rule.get("days", 1)))
    k = max(0, round((start_of_day(after_ms) - start_of_day(start_ms)) / 86_400_000) - 1)
    k -= k % days
    for _ in range(400):
        t = _step_local(start_ms, days=k)
        if t > after_ms:
            on = rule.get("on")
            # datetime.weekday(): Mon=0..Sun=6; rule uses Sun=0..Sat=6.
            if not on or ((to_dt(t).weekday() + 1) % 7) in on:
                return t
        k += days
    return None


def repeat_label(spec: str | None) -> str:
    if not spec:
        return ""
    if re.fullmatch(r"[a-z]{3}(,[a-z]{3})*", spec) and all(d in DAYS for d in spec.split(",")):
        return ", ".join(d[0].upper() + d[1:] for d in spec.split(","))
    return spec


def snooze_until(until, due_ms: int | None, now: int | None = None) -> int | None:
    now = now if now is not None else now_ms()
    s = str(until or "").strip().lower()
    if s in ("tomorrow", "tomorrow same time", "same time tomorrow"):
        d = to_dt(now)
        base = to_dt(due_ms) if due_ms is not None else d.replace(hour=9, minute=0)
        target = (d + timedelta(days=1)).replace(
            hour=base.hour if due_ms is not None else 9,
            minute=base.minute if due_ms is not None else 0,
            second=0,
            microsecond=0,
        )
        return to_ms(target)
    if s == "tonight":
        d = to_dt(now).replace(hour=20, minute=0, second=0, microsecond=0)
        if to_ms(d) <= now:
            d += timedelta(days=1)
        return to_ms(d)
    rel = f"in {s}" if re.match(r"^\d+(\.\d+)?\s*[a-z]+", s) else s
    try:
        t = parse_due(rel, now)
    except ValueError:
        return None
    return t if t is not None and t > now else None


def snooze_target(commitment_id: str | None, fired: list[dict], now: int | None = None) -> str | None:
    now = now if now is not None else now_ms()
    if commitment_id:
        return commitment_id
    window = 30 * 60_000
    recent = [f for f in (fired or []) if now - int(f.get("at", 0)) <= window]
    recent.sort(key=lambda f: f.get("at", 0), reverse=True)
    return recent[0].get("id") if recent else None


def new_id(prefix: str, taken: set[str] | None = None) -> str:
    taken = taken or set()
    import secrets

    for _ in range(1000):
        candidate = prefix + secrets.token_hex(3)
        if candidate not in taken:
            return candidate
    return prefix + secrets.token_hex(8)


__all__ = [
    "DAYS",
    "MIN_REPEAT_MS",
    "Repeat",
    "data_dir",
    "fmt_when",
    "new_id",
    "next_occurrence",
    "now_ms",
    "parse_due",
    "parse_repeat",
    "read_json",
    "repeat_label",
    "snooze_target",
    "snooze_until",
    "start_of_day",
    "to_dt",
    "to_ms",
    "write_json",
]
