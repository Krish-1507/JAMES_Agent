"""Learn from conversations.

After a chat has been folded into a short summary, these passes quietly turn
the leftovers into something reusable:

* **facts**   — lasting things about the user, kept for every future chat
* **skills**  — a reusable how-to written as ``SKILL.md`` when the work was
  likely to come up again
* **lessons** — one small correction to follow next time the same work happens

Each pass is a single tool-less model turn on the cheaper summary model, and
everything is redacted before it is stored. Failures are silent: learning must
never get in the way of the next message.
"""

from __future__ import annotations

import json
import re

from .memory import memory_store
from .skills import save_skill

MAX_INPUT = 14_000
MAX_PASS_OUT = 6_000

_SECRET_PATTERNS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.DOTALL), "[redacted private key]"),
    (re.compile(r"\b(sk|pk|rk)-[A-Za-z0-9]{12,}\b"), "[redacted key]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}\b"), "[redacted token]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[redacted key]"),
    (re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b"), "[redacted key]"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b"), "[redacted token]"),
    (re.compile(r"(?i)\b(bearer|authorization|api[_-]?key|token|password|secret)\b\s*[:=]\s*[\"']?[^\s\"',]{6,}"), r"\1 [redacted]"),
    (re.compile(r"(?i)\b(pass(word|phrase)?)\s+(is|was)\s+\S{4,}"), r"\1 [redacted]"),
]


def redact(text) -> str:
    out = str(text or "")
    for pattern, repl in _SECRET_PATTERNS:
        out = pattern.sub(repl, out)
    return out


def _parse_json(text: str, expect: type):
    raw = str(text or "").strip()
    if not raw:
        raise ValueError("empty")
    raw = re.sub(r"^```(?:json)?\s*", "", raw)
    raw = re.sub(r"\s*```$", "", raw)
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        start = min([i for i in (raw.find("{"), raw.find("[")) if i >= 0] or [-1])
        end = max(raw.rfind("}"), raw.rfind("]"))
        if start < 0 or end <= start:
            raise ValueError("no json") from None
        value = json.loads(raw[start : end + 1])
    if not isinstance(value, expect):
        raise ValueError("wrong shape")
    return value


def _chat(provider, messages, model, max_tokens=900) -> str:
    response = provider.chat(messages, tools=None, model=model)
    return redact(getattr(response, "content", "") or "")[: max_tokens * 8]


def _conversation(messages: list[dict], limit: int = MAX_INPUT) -> str:
    lines = []
    for m in messages:
        role = str(m.get("role", "user"))
        if role == "system":
            continue
        content = m.get("content")
        if not isinstance(content, str) or not content.strip():
            continue
        lines.append(f"{role.upper()}: {content.strip()}")
    text = redact("\n\n".join(lines))
    return text[-limit:]


def fold_messages(provider, messages: list[dict], summary: str = "", model: str | None = None, name: str = "the user") -> str:
    if not messages:
        return summary
    prompt = (
        f"Fold the conversation into a compact memory for {name}. Keep decisions made and the "
        "state of the work. Drop chit-chat and anything secret. Plain prose, under 250 words.\n\n"
        + (f"Existing summary:\n{summary}\n\n" if summary else "")
        + f"Conversation:\n{_conversation(messages)}"
    )
    try:
        return _chat(provider, [{"role": "user", "content": prompt}], model, max_tokens=600).strip()[: MAX_PASS_OUT]
    except Exception:
        return summary


def facts_pass(provider, deleted_facts: list[str], summary: str, messages: list[dict], model: str | None = None, name: str = "the user") -> list[dict]:
    prompt = (
        f"From this conversation about {name}, list lasting facts worth remembering in every "
        "future chat: preferences, the way they like things done, tools they use, ongoing "
        f"projects. No secrets. No task state. At most 3.\n\n"
        f"Already remembered:\n" + ("\n".join(f"- {f}" for f in deleted_facts[-40:]) or "(nothing)")
        + f"\n\nSummary:\n{summary}\n\nConversation:\n{_conversation(messages, 10_000)}"
        + '\n\nReply with JSON only: {"facts":[{"text":"..."}]}'
    )
    try:
        data = _parse_json(_chat(provider, [{"role": "user", "content": prompt}], model, max_tokens=500), dict)
    except Exception:
        return []
    out = []
    for item in data.get("facts", [])[:3]:
        text = item if isinstance(item, str) else (item or {}).get("text", "")
        text = " ".join(redact(text).split())[:240]
        if len(text) >= 3:
            out.append({"text": text})
    return out


def skill_pass(
    provider,
    summary: str,
    messages: list[dict],
    skills: list[dict],
    model: str | None = None,
    name: str = "the user",
) -> dict | None:
    prompt = (
        f"Decide if the work in this conversation is likely to come up again for {name}, and "
        "would be worth writing down as a reusable skill. If so, write it: a short name, a "
        "one-line description saying when to use it, and numbered steps a fresh assistant "
        "could follow. Keep it general and free of secrets.\n\n"
        f"Existing skills:\n" + ("\n".join(f"- {s['slug']}: {s['description']}" for s in skills[-60:]) or "(none)")
        + f"\n\nSummary:\n{summary}\n\nConversation:\n{_conversation(messages, 10_000)}"
        + '\n\nReply with JSON only: {"skill":{"name":"...","description":"...","steps":"..."}} or {"skill":null}'
    )
    try:
        data = _parse_json(_chat(provider, [{"role": "user", "content": prompt}], model, max_tokens=1400), dict)
    except Exception:
        return None
    skill = data.get("skill")
    if not isinstance(skill, dict):
        return None
    nm = " ".join(str(skill.get("name", "")).split())[:60]
    desc = " ".join(redact(skill.get("description", "")).split())[:200]
    steps = redact(skill.get("steps", "")).strip()[:6000]
    if not nm or not desc or not steps:
        return None
    return {"name": nm, "description": desc, "steps": steps}


def lesson_pass(
    provider,
    summary: str,
    messages: list[dict],
    model: str | None = None,
    name: str = "the user",
) -> dict | None:
    prompt = (
        f"Read this conversation about {name}. Did {name} correct the assistant, or say a "
        "different way was wanted? If so, turn it into one short lesson for next time the "
        "same work comes up: a name, a one-line description, and steps. If there was no "
        "correction, reply with null.\n\n"
        f"Summary:\n{summary}\n\nConversation:\n{_conversation(messages, 10_000)}"
        + '\n\nReply with JSON only: {"lesson":{"name":"...","description":"...","steps":"..."}} or {"lesson":null}'
    )
    try:
        data = _parse_json(_chat(provider, [{"role": "user", "content": prompt}], model, max_tokens=900), dict)
    except Exception:
        return None
    lesson = data.get("lesson")
    if not isinstance(lesson, dict):
        return None
    nm = " ".join(str(lesson.get("name", "")).split())[:60]
    desc = " ".join(redact(lesson.get("description", "")).split())[:200]
    steps = redact(lesson.get("steps", "")).strip()[:4000]
    if not nm or not desc or not steps:
        return None
    return {"name": f"lesson: {nm}", "description": desc, "steps": steps}


def learn(
    provider,
    summary: str,
    messages: list[dict],
    *,
    model: str | None = None,
    name: str = "the user",
    skills: list[dict] | None = None,
    deleted_facts: list[str] | None = None,
    want_skills: bool = True,
    want_lessons: bool = True,
) -> dict:
    """Run the learning passes. Returns what was saved."""
    saved: dict = {"facts": [], "skill": None, "lesson": None}
    if not messages:
        return saved
    for fact in facts_pass(provider, deleted_facts or [], summary, messages, model, name):
        try:
            made = memory_store.add_fact(fact["text"])
        except Exception:
            made = None
        if made:
            saved["facts"].append(made)
    if want_skills:
        skill = skill_pass(provider, summary, messages, skills or [], model, name)
        if skill:
            try:
                saved["skill"] = save_skill(skill["name"], skill["description"], skill["steps"])
            except Exception:
                saved["skill"] = None
    if want_lessons:
        lesson = lesson_pass(provider, summary, messages, model, name)
        if lesson:
            try:
                saved["lesson"] = save_skill(lesson["name"], lesson["description"], lesson["steps"])
            except Exception:
                saved["lesson"] = None
    return saved


def learn_hint(summary: str, snapshots: list[dict], name: str = "the user") -> str:
    """A short, optional 'want me to remember this?' nudge."""
    kept = [s for s in snapshots if s.get("summary") and s.get("summary") != summary]
    if not kept:
        return ""
    return ""


__all__ = [
    "facts_pass",
    "fold_messages",
    "learn",
    "learn_hint",
    "lesson_pass",
    "redact",
    "skill_pass",
]
