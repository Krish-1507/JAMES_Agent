"""The companion's own tools.

JAMES's tools (files, web, documents, computer-use) stay in the registry. These
are the Roamies-specific ones: memory and reminders, scheduled jobs, skills,
cards, focus blocks, background agents and the desktop pet itself.

The UI wires itself in with :func:`configure_roamies`; every hook is optional,
so the tools work headless too (they just don't draw anything).
"""

from __future__ import annotations

import contextlib
from pathlib import Path

from james.tools.base import ToolResult, tool

from .agent import agent_store
from .cards import card_from_dict, card_to_dict, card_to_text
from .config import load_settings
from .jobs import job_store
from .memory import memory_store
from .skills import (
    delete_skill,
    fetch_skills,
    install_skill,
    list_skills,
    read_skill,
    save_skill,
    skill_files,
)
from .store import fmt_when, repeat_label, snooze_until

_HOOKS: dict = {
    "ui": None,
    "show_list": None,
    "list_changed": None,
    "ask": None,
    "focus": None,
    "front": None,
    "open": None,
    "clipboard": None,
}


def configure_roamies(**hooks) -> None:
    """Attach the running UI. Unknown hooks are ignored."""
    for key, value in hooks.items():
        if key in _HOOKS:
            _HOOKS[key] = value


def _ui(kind: str, **data) -> None:
    hook = _HOOKS.get("ui")
    if hook:
        with contextlib.suppress(Exception):
            hook({"kind": kind, **data})


def _changed() -> None:
    hook = _HOOKS.get("list_changed")
    if hook:
        with contextlib.suppress(Exception):
            hook()


def _ask(question: str, choices: list[str]) -> bool:
    cfg = load_settings()
    if getattr(cfg, "skip_prompts", False):
        return True
    hook = _HOOKS.get("ask")
    if not hook:
        return False
    try:
        answer = hook(question, choices)
    except Exception:
        return False
    return str(answer or "").strip().lower() in ("", "yes", "install", "allow", "ok", "true", "1")


def _user_name() -> str:
    return load_settings().user_name or "the user"


# ---------------------------------------------------------------------------
# Memory & reminders
# ---------------------------------------------------------------------------


@tool(
    "remember_commitment",
    "Save what the user commits to doing or asks to be reminded about. kind: 'reminder' "
    "for a plain reminder that clears once nudged; 'commitment' for something they'll do, "
    "open until they say it's done. due: 'in 90s', 'in 5m', 'in 1h30m', 'in 2 days', "
    "YYYY-MM-DDTHH:mm or YYYY-MM-DD. repeat: daily, weekdays, weekly, monthly, yearly, "
    "'every N hours', or days like 'mon,wed,fri'.",
    {
        "text": {"type": "string", "description": "What to remember, in one line."},
        "due": {"type": "string", "description": "When it is due (optional)."},
        "kind": {"type": "string", "enum": ["reminder", "commitment"]},
        "repeat": {"type": "string", "description": "How often it repeats (optional)."},
    },
    required=["text"],
)
def remember_commitment(text: str, due: str = "", kind: str = "commitment", repeat: str = "") -> ToolResult:
    try:
        commitment = memory_store.add_commitment(text, due or None, kind, repeat or None)
    except ValueError as exc:
        return ToolResult(ok=False, output=str(exc))
    _changed()
    _ui("commitment_added", commitment=commitment)
    bits = [f"Saved as {commitment['id']}"]
    if commitment.get("due"):
        bits.append(f"due {fmt_when(commitment['due'])}")
    if commitment.get("repeat"):
        bits.append(f"repeating {repeat_label(commitment['repeat'])}")
    return ToolResult(ok=True, output=", ".join(bits) + ".", data=commitment)


@tool(
    "update_commitment",
    "Mark a commitment done or dropped, or change its due or repeat ('none' clears "
    "either). Done on a repeating one moves it to the next time.",
    {
        "id": {"type": "string"},
        "status": {"type": "string", "enum": ["open", "done", "dropped"]},
        "due": {"type": "string"},
        "repeat": {"type": "string"},
    },
    required=["id"],
)
def update_commitment(id: str, status: str = "", due: str = "", repeat: str = "") -> ToolResult:
    changes = {}
    if status:
        changes["status"] = "done" if status == "dropped" else status
    if due:
        changes["due"] = None if due == "none" else due
    if repeat:
        changes["repeat"] = None if repeat in ("none", "never") else repeat
    updated = memory_store.update_commitment(id, **changes)
    if not updated:
        return ToolResult(ok=False, output=f"No commitment with id {id}. Call list_commitments to see the ids.")
    _changed()
    _ui("commitment_changed", commitment=updated)
    return ToolResult(ok=True, output=f"{updated['id']} is now {updated['status']}.", data=updated)


@tool(
    "list_commitments",
    "List the open commitments and reminders being kept track of.",
    {},
    required=[],
)
def list_commitments() -> ToolResult:
    return ToolResult(ok=True, output=memory_store.commitments_text())


@tool(
    "remember_fact",
    "Save a lasting fact about the user worth knowing in every future chat.",
    {"text": {"type": "string", "description": "The fact, one line."}},
    required=["text"],
)
def remember_fact(text: str) -> ToolResult:
    fact = memory_store.add_fact(text)
    if not fact:
        return ToolResult(ok=False, output="That fact was empty or already known.")
    _changed()
    return ToolResult(ok=True, output=f"Remembered: {fact['text']}", data=fact)


@tool(
    "forget_fact",
    "Delete a saved fact that is wrong or that the user asks to forget.",
    {"id": {"type": "string"}},
    required=["id"],
)
def forget_fact(id: str) -> ToolResult:
    fact = memory_store.forget_fact(id)
    if not fact:
        return ToolResult(ok=False, output=f"No fact with id {id}.")
    _changed()
    return ToolResult(ok=True, output=f"Forgot: {fact['text']}", data=fact)


@tool(
    "snooze_reminder",
    "Snooze a reminder that just went off. until: 'in 10m' (default), '1h', 'tomorrow', "
    "'tonight' or YYYY-MM-DDTHH:mm. Leave id out for the one that just fired.",
    {
        "until": {"type": "string"},
        "id": {"type": "string"},
    },
    required=[],
)
def snooze_reminder(until: str = "in 10m", id: str = "") -> ToolResult:
    target = id or None
    if not target:
        recent = [
            c
            for c in memory_store.commitments()
            if c.get("remindedAt") and memory_store_now() - int(c["remindedAt"]) <= 30 * 60_000
        ]
        recent.sort(key=lambda c: c.get("remindedAt", 0), reverse=True)
        target = recent[0]["id"] if recent else None
    if not target:
        return ToolResult(ok=False, output="Nothing went off in the last 30 minutes. Call list_commitments and pass the id.")
    commitment = memory_store.get_commitment(target)
    if not commitment:
        return ToolResult(ok=False, output=f"No reminder with id {target}.")
    when = snooze_until(until, commitment.get("due"))
    if when is None:
        return ToolResult(ok=False, output=f"Couldn't read \"{until}\" as a time ahead.")
    updated = memory_store.snooze(target, when)
    _changed()
    _ui("commitment_changed", commitment=updated)
    return ToolResult(ok=True, output=f"Snoozed \"{updated['text']}\" until {fmt_when(when)}.", data=updated)


def memory_store_now() -> int:
    from .store import now_ms

    return now_ms()


@tool("show_list", "Show the user their list of reminders and commitments on screen.", {}, required=[])
def show_list() -> ToolResult:
    hook = _HOOKS.get("show_list")
    if hook:
        with contextlib.suppress(Exception):
            hook()
    _ui("show_list")
    return ToolResult(ok=True, output="The list is on screen.")


# ---------------------------------------------------------------------------
# Scheduled jobs
# ---------------------------------------------------------------------------


@tool(
    "schedule_job",
    "Have a background agent do work at a set time, once or repeating. title: 2-5 words. "
    "brief: complete and specific, since it sees none of the conversation. type: maker, "
    "researcher or organizer. returns: files or answer.",
    {
        "title": {"type": "string"},
        "brief": {"type": "string"},
        "due": {"type": "string"},
        "repeat": {"type": "string"},
        "type": {"type": "string", "enum": ["maker", "researcher", "organizer"]},
        "returns": {"type": "string", "enum": ["files", "answer"]},
    },
    required=["title", "brief", "due"],
)
def schedule_job(
    title: str,
    brief: str,
    due: str,
    repeat: str = "",
    type: str = "researcher",
    returns: str = "",
) -> ToolResult:
    try:
        job = job_store.add(title, brief, type, returns or None, due=due, repeat=repeat or None)
    except ValueError as exc:
        return ToolResult(ok=False, output=str(exc))
    _changed()
    _ui("job_added", job=job)
    out = f"Scheduled {job['id']} \"{job['title']}\": first run {fmt_when(job['due'])}"
    if job.get("repeat"):
        out += f", then {repeat_label(job['repeat'])}"
    if not load_settings().allow_actions:
        out += '. Background agents need "Allow file edits & commands", which is off: it will not run until that is turned on.'
    return ToolResult(ok=True, output=out, data=job)


@tool(
    "update_job",
    "Change a scheduled job: pause, resume, run_now (schedule stays) or remove. due and "
    "repeat set new values ('none' makes a one-off).",
    {
        "id": {"type": "string"},
        "action": {"type": "string", "enum": ["pause", "resume", "run_now", "remove"]},
        "due": {"type": "string"},
        "repeat": {"type": "string"},
    },
    required=["id"],
)
def update_job(id: str, action: str = "", due: str = "", repeat: str = "") -> ToolResult:
    job = job_store.get(id)
    if not job:
        return ToolResult(ok=False, output=f"No scheduled job with id {id}. Call list_jobs to see the ids.")
    if action == "remove":
        removed = job_store.remove(id)
        _changed()
        _ui("job_changed", job=None)
        return ToolResult(ok=True, output=f"Removed the job \"{removed['title']}\".", data=removed)
    if action == "run_now":
        started = agent_store.start(job["brief"], job["type"], job.get("returns"), job["title"])
        job_store.mark_run(id, agent_id=started["id"])
        _changed()
        _ui("agent_changed", agent=started)
        return ToolResult(ok=True, output=f"Started {started['id']} for \"{job['title']}\"; it reports back when done.", data=started)
    changes = {}
    if action in ("pause", "resume"):
        changes["paused"] = action == "pause"
    if due:
        changes["due"] = due
    if repeat:
        changes["repeat"] = repeat
    updated = job_store.update(id, **changes)
    _changed()
    _ui("job_changed", job=updated)
    state = "paused" if updated.get("paused") else (f"next run {fmt_when(updated['due'])}" if updated.get("due") else "no next run")
    return ToolResult(ok=True, output=f"{updated['id']} \"{updated['title']}\": {state}.", data=updated)


@tool("list_jobs", "List scheduled jobs: when each runs next, how often, and its last run.", {}, required=[])
def list_jobs() -> ToolResult:
    return ToolResult(ok=True, output=job_store.jobs_text())


# ---------------------------------------------------------------------------
# Skills
# ---------------------------------------------------------------------------


@tool(
    "use_skill",
    "Read a skill when a request matches one, then follow it. Optionally read one of "
    "its files.",
    {
        "name": {"type": "string"},
        "file": {"type": "string"},
    },
    required=["name"],
)
def use_skill(name: str, file: str = "") -> ToolResult:
    skill = read_skill(name)
    if not skill:
        count = len(list_skills())
        hint = "The names are in the Skills section." if count else "None are saved yet."
        return ToolResult(ok=False, output=f'No skill called "{name}". {hint}')
    if file:
        root = Path(skill["path"]).parent
        target = (root / file).resolve()
        if root.resolve() not in target.parents and target != root.resolve():
            return ToolResult(ok=False, output="That file is outside the skill's folder.")
        if not target.exists() or not target.is_file():
            return ToolResult(ok=False, output=f"{skill['slug']} has no file {file}.")
        try:
            text = target.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            return ToolResult(ok=False, output=f"Cannot read {file}: {exc}")
        return ToolResult(ok=True, output=text[:60000])
    files = skill_files(skill["slug"])
    out = f"Skill {skill['slug']}: {skill['description']}\n\n{skill['steps']}"
    if files:
        out += f"\n\nFiles with this skill (read one with use_skill and file): {', '.join(files[:60])}"
    return ToolResult(ok=True, output=out)


@tool(
    "install_skill",
    "Install a skill (a SKILL.md how-to) from a GitHub repo/folder/file link, a skills.sh "
    "page, owner/repo, or 'npx skills add owner/repo'. skill: which one when a repo has "
    "several, or 'all'.",
    {
        "source": {"type": "string"},
        "skill": {"type": "string"},
    },
    required=["source"],
)
def install_skill_tool(source: str, skill: str = "") -> ToolResult:
    try:
        got = fetch_skills(source, skill or None)
    except Exception as exc:
        return ToolResult(ok=False, output=str(exc))
    if got.get("choices"):
        choices = got["choices"]
        return ToolResult(ok=True, output=f"{got['from']} has {len(choices)} skills: {', '.join(choices)}. Ask which to install (or all), then call install_skill again with skill.")
    items = got.get("skills", [])
    if not items:
        return ToolResult(ok=False, output="That link did not contain a skill.")
    names = ", ".join(k["name"] for k in items)
    if not _ask(f"Install {len(items)} skill(s) from {items[0]['from']}: {names}?", ["Install", "Don't install"]):
        return ToolResult(ok=False, output=f"{_user_name()} said no, so nothing was installed.")
    done = []
    for item in items:
        try:
            result = install_skill(item)
        except Exception as exc:
            return ToolResult(ok=False, output=f"Couldn't install {item.get('name')}: {exc}")
        done.append(result["slug"])
    _changed()
    _ui("skills_changed")
    return ToolResult(ok=True, output=f"Installed {', '.join(done)}. They show on the Abilities page's Skills tab.")


@tool(
    "save_skill",
    "Save how to do something as a reusable skill, or update one. name: 2-5 words. "
    "description: one line on when to use it. steps: short numbered steps.",
    {
        "name": {"type": "string"},
        "description": {"type": "string"},
        "steps": {"type": "string"},
    },
    required=["name", "description", "steps"],
)
def save_skill_tool(name: str, description: str, steps: str) -> ToolResult:
    try:
        result = save_skill(name, description, steps)
    except ValueError as exc:
        return ToolResult(ok=False, output=str(exc))
    _changed()
    _ui("skills_changed")
    verb = "Learned" if result.get("created") else "Updated"
    return ToolResult(ok=True, output=f"{verb} the skill {result['slug']}.", data=result)


@tool(
    "forget_skill",
    "Delete a saved skill that is wrong or that the user asks to forget.",
    {"name": {"type": "string"}},
    required=["name"],
)
def forget_skill_tool(name: str) -> ToolResult:
    skill = delete_skill(name)
    if not skill:
        return ToolResult(ok=False, output=f'No skill called "{name}".')
    _changed()
    _ui("skills_changed")
    return ToolResult(ok=True, output=f"Removed the skill {skill['slug']}.")


# ---------------------------------------------------------------------------
# Cards
# ---------------------------------------------------------------------------


@tool(
    "show_card",
    "Show a structured card beside the companion instead of a wall of text. kinds: "
    "text, checklist, table, bars, timeline, flow. Give the fields for the kind.",
    {
        "card": {
            "type": "object",
            "description": "The card: kind plus title and the kind's fields.",
            "properties": {},
        }
    },
    required=["card"],
)
def show_card(card: dict) -> ToolResult:
    try:
        parsed = card_from_dict(card)
    except ValueError as exc:
        return ToolResult(ok=False, output=str(exc))
    _ui("card", card=card_to_dict(parsed))
    return ToolResult(ok=True, output=card_to_text(parsed), data=card_to_dict(parsed))


# ---------------------------------------------------------------------------
# Focus
# ---------------------------------------------------------------------------


@tool(
    "start_focus",
    "Start a focus block when the user wants to focus. minutes: 5 to 240 (25 default). "
    "task: what they're working on.",
    {
        "minutes": {"type": "integer"},
        "task": {"type": "string"},
    },
    required=[],
)
def start_focus(minutes: int = 25, task: str = "") -> ToolResult:
    focus = _HOOKS.get("focus")
    if focus is None:
        try:
            from .focus import focus_timer

            focus = focus_timer
        except Exception:
            focus = None
    if focus is None:
        return ToolResult(ok=False, output="Focus mode isn't available here.")
    minutes = max(5, min(240, int(minutes or 25)))
    return ToolResult(ok=True, output=focus.start(minutes, task))


@tool("stop_focus", "End the running focus block early.", {}, required=[])
def stop_focus() -> ToolResult:
    focus = _HOOKS.get("focus")
    if focus is None:
        try:
            from .focus import focus_timer

            focus = focus_timer
        except Exception:
            focus = None
    if focus is None:
        return ToolResult(ok=False, output="Focus mode isn't available here.")
    return ToolResult(ok=True, output=focus.stop())


# ---------------------------------------------------------------------------
# Background agents
# ---------------------------------------------------------------------------


@tool(
    "send_agent",
    "Hand a whole task to a background agent. type: maker (builds files), researcher "
    "(answers with sources) or organizer (tidies). returns: files or answer.",
    {
        "task": {"type": "string"},
        "type": {"type": "string", "enum": ["maker", "researcher", "organizer"]},
        "returns": {"type": "string", "enum": ["files", "answer"]},
        "name": {"type": "string"},
    },
    required=["task"],
)
def send_agent(task: str, type: str = "researcher", returns: str = "", name: str = "") -> ToolResult:
    try:
        agent = agent_store.start(task, type, returns or None, name or None)
    except ValueError as exc:
        return ToolResult(ok=False, output=str(exc))
    _changed()
    _ui("agent_changed", agent=agent)
    return ToolResult(ok=True, output=f"Started {agent['id']} \"{agent['name']}\"; it reports back when done.", data=agent)


@tool("list_agents", "List the background agents and their status.", {}, required=[])
def list_agents() -> ToolResult:
    items = agent_store.list()
    if not items:
        return ToolResult(ok=True, output="(no background agents)")
    return ToolResult(
        ok=True,
        output="\n".join(
            f"- {a['id']}: {a['name']} ({a['type']}, {a['status']}, {a.get('fileCount', 0)} files)" for a in items
        ),
    )


@tool(
    "check_agent",
    "Read a background agent's report, or its status if it is still running.",
    {"id": {"type": "string"}},
    required=["id"],
)
def check_agent(id: str) -> ToolResult:
    agent = agent_store.get(id)
    if not agent:
        return ToolResult(ok=False, output=f"No agent with id {id}.")
    if agent["status"] in ("queued", "running"):
        return ToolResult(ok=True, output=f"{agent['id']} is still {agent['status']}.".replace("queued", "queued"))
    if agent.get("error"):
        return ToolResult(ok=True, output=f"{agent['id']} failed: {agent['error']}")
    out = agent.get("result") or "(no report)"
    if agent.get("files"):
        out += "\n\nFiles:\n" + "\n".join(f"- {f}" for f in agent["files"])
    return ToolResult(ok=True, output=out, data=agent)


@tool(
    "stop_agent",
    "Stop a running background agent.",
    {"id": {"type": "string"}},
    required=["id"],
)
def stop_agent(id: str) -> ToolResult:
    agent = agent_store.cancel(id)
    if not agent:
        return ToolResult(ok=False, output=f"No agent with id {id}.")
    _changed()
    _ui("agent_changed", agent=agent)
    return ToolResult(ok=True, output=f"Stopped {agent['id']}.", data=agent)


# ---------------------------------------------------------------------------
# Desktop pet
# ---------------------------------------------------------------------------


@tool(
    "pin_avatar",
    "Keep the companion in one place instead of following the cursor. corner: top-left, "
    "top-right, bottom-left, bottom-right or center. Or give x and y in screen pixels. "
    "release: true lets it follow the cursor again.",
    {
        "corner": {"type": "string", "enum": ["top-left", "top-right", "bottom-left", "bottom-right", "center"]},
        "x": {"type": "number"},
        "y": {"type": "number"},
        "margin": {"type": "number"},
        "release": {"type": "boolean"},
    },
    required=[],
)
def pin_avatar(corner: str = "", x: float | None = None, y: float | None = None, margin: float = 14, release: bool = False) -> ToolResult:
    if release:
        _ui("avatar_pin", release=True)
        return ToolResult(ok=True, output="The companion is free again: it follows the cursor.")
    if not corner and x is None and y is None:
        return ToolResult(ok=False, output="Give a corner (top-right, bottom-left, ...) or x and y in screen pixels.")
    pin = {
        "corner": corner or None,
        "x": round(x) if x is not None else None,
        "y": round(y) if y is not None else None,
        "margin": round(margin) if margin is not None else 14,
    }
    _ui("avatar_pin", **pin)
    where = pin["corner"].replace("-", " ") if pin["corner"] else f"{pin['x']}, {pin['y']}"
    return ToolResult(ok=True, output=f"Pinned the companion to {where}.", data=pin)


@tool(
    "take_screenshot",
    "Look at the screen, only for what words can't show (images, layout, colours).",
    {"target": {"type": "string"}},
    required=[],
)
def take_screenshot(target: str = "front") -> ToolResult:
    hook = _HOOKS.get("screenshot")
    if not hook:
        return ToolResult(ok=False, output="Screenshots aren't available here.")
    try:
        result = hook(target or "front")
    except Exception as exc:
        return ToolResult(ok=False, output=f"Could not take a screenshot: {exc}")
    return ToolResult(ok=True, output=str(result))


@tool(
    "draw",
    "Draw on the user's screen while talking: a walkthrough, or cards beside the window. "
    "beats: [{say, marks}] with up to 12 beats.",
    {
        "beats": {"type": "array", "description": "Beats to draw.", "items": {"type": "object"}},
    },
    required=["beats"],
)
def draw(beats: list) -> ToolResult:
    hook = _HOOKS.get("draw")
    if not hook:
        return ToolResult(ok=False, output="Drawing isn't available here.")
    try:
        hook(beats)
    except Exception as exc:
        return ToolResult(ok=False, output=f"Could not draw: {exc}")
    return ToolResult(ok=True, output="Drawing on screen.")


def roamies_tool_list() -> list:
    """Every Roamies tool, ready to register."""
    return [
        remember_commitment,
        update_commitment,
        list_commitments,
        remember_fact,
        forget_fact,
        snooze_reminder,
        show_list,
        schedule_job,
        update_job,
        list_jobs,
        use_skill,
        install_skill_tool,
        save_skill_tool,
        forget_skill_tool,
        show_card,
        start_focus,
        stop_focus,
        send_agent,
        list_agents,
        check_agent,
        stop_agent,
        pin_avatar,
        take_screenshot,
        draw,
    ]


__all__ = [
    "check_agent",
    "configure_roamies",
    "draw",
    "forget_fact",
    "forget_skill_tool",
    "install_skill_tool",
    "list_agents",
    "list_commitments",
    "list_jobs",
    "pin_avatar",
    "remember_commitment",
    "remember_fact",
    "roamies_tool_list",
    "save_skill_tool",
    "schedule_job",
    "send_agent",
    "show_card",
    "show_list",
    "snooze_reminder",
    "start_focus",
    "stop_agent",
    "stop_focus",
    "take_screenshot",
    "update_commitment",
    "update_job",
    "use_skill",
]
