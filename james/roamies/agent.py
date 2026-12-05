"""Background agents.

A background agent takes a complete brief, works on its own, and reports back
with an answer or a set of files. Kinds:

* **maker**      — builds things: documents, files, data
* **researcher** — searches, reads, and returns a written answer with sources
* **organizer**  — tidies files or information into a clear structure

Agents run in a thread off the UI. They never block on a prompt: dangerous
tools are withheld unless actions are enabled, and even then shell/desktop
control stays out of unattended work.
"""

from __future__ import annotations

import contextlib
import threading

from .config import agents_dir, skills_dir
from .memory import memory_store
from .skills import list_skills, skill_index
from .store import new_id, now_ms, read_json, write_json

AGENT_TYPES = ["maker", "researcher", "organizer"]
RETURNS = ["files", "answer"]
MAX_AGENTS = 80
MAX_RESULT = 30_000

_READ_TOOLS = [
    "read_file",
    "list_directory",
    "search_files",
    "directory_tree",
    "read_pdf",
    "read_document",
    "describe_image",
    "web_search",
    "fetch_url",
    "extract_links",
    "calculate",
    "recall",
    "research",
    "list_skills",
    "take_screenshot",
]
_WRITE_TOOLS = [
    "write_file",
    "create_directory",
    "copy_file",
    "move_file",
    "rename_file",
    "unzip_archive",
    "save_skill",
    "create_word_document",
    "create_powerpoint",
    "create_pdf",
]
_FILE_ARG_TOOLS = {
    "write_file": "path",
    "create_directory": "path",
    "create_word_document": "path",
    "create_powerpoint": "path",
    "create_pdf": "path",
    "save_skill": "name",
}

_TYPE_BRIEF = {
    "maker": (
        "You build things. Produce the file or data asked for, in a sensible folder under the "
        "user's home, and make it complete rather than a sketch."
    ),
    "researcher": (
        "You research. Search broadly, read the useful pages, cross-check claims, and answer "
        "with the specifics and links to the sources. Say plainly when something is uncertain."
    ),
    "organizer": (
        "You organise. Tidy the given files or information into a clear, consistent structure "
        "and leave a short note of what you changed."
    ),
}


class AgentStore:
    def __init__(self):
        self.root = agents_dir()
        self.index = self.root / "index.json"
        self._lock = threading.RLock()
        self._cancel: dict[str, threading.Event] = {}
        self.on_change = None

    # ---- persistence -----------------------------------------------------
    def _load_index(self) -> dict:
        data = read_json(self.index)
        if not data or data.get("version") != 1 or not isinstance(data.get("agents"), list):
            data = {"version": 1, "agents": []}
        return data

    def _save_index(self, data: dict) -> None:
        data["agents"] = sorted(data.get("agents", []), key=lambda a: a.get("createdAt", 0), reverse=True)[:MAX_AGENTS]
        write_json(self.index, data)

    def _write_task(self, task: dict) -> None:
        write_json(self.root / f"{task['id']}.json", task)

    def create(self, task: str, type: str = "researcher", returns: str | None = None, name: str | None = None) -> dict:
        task = str(task or "").strip()
        if len(task) < 3:
            raise ValueError("An agent needs a task.")
        if type not in AGENT_TYPES:
            raise ValueError(f"type must be one of {', '.join(AGENT_TYPES)}.")
        if returns is not None and returns not in RETURNS:
            raise ValueError(f"returns must be one of {', '.join(RETURNS)}.")
        if returns is None:
            returns = "files" if type == "maker" else "answer"
        now = now_ms()
        with self._lock:
            record = {
                "id": new_id("a"),
                "name": " ".join(str(name or task).split())[:60],
                "task": task[:8000],
                "type": type,
                "returns": returns,
                "status": "queued",
                "createdAt": now,
                "updatedAt": now,
                "result": "",
                "files": [],
                "error": None,
                "steps": 0,
            }
            data = self._load_index()
            data["agents"].insert(0, self._summary(record))
            self._save_index(data)
            self._write_task(record)
            return dict(record)

    @staticmethod
    def _summary(task: dict) -> dict:
        return {
            k: task.get(k)
            for k in (
                "id",
                "name",
                "type",
                "returns",
                "status",
                "createdAt",
                "updatedAt",
                "error",
                "steps",
            )
        } | {"hasResult": bool(task.get("result")), "fileCount": len(task.get("files") or [])}

    def list(self) -> list[dict]:
        with self._lock:
            return list(self._load_index().get("agents", []))

    def get(self, agent_id: str) -> dict | None:
        path = self.root / f"{agent_id!s}.json"
        if not path.exists():
            return None
        data = read_json(path)
        return data if isinstance(data, dict) else None

    def update(self, agent_id: str, **changes) -> dict | None:
        with self._lock:
            task = self.get(agent_id)
            if task is None:
                return None
            task.update(changes)
            task["updatedAt"] = now_ms()
            self._write_task(task)
            data = self._load_index()
            for i, item in enumerate(data["agents"]):
                if item.get("id") == str(agent_id):
                    data["agents"][i] = self._summary(task)
                    break
            else:
                data["agents"].insert(0, self._summary(task))
            self._save_index(data)
            if self.on_change:
                with contextlib.suppress(Exception):
                    self.on_change(task)
            return dict(task)

    def cancel(self, agent_id: str) -> dict | None:
        event = self._cancel.get(str(agent_id))
        if event:
            event.set()
        return self.update(agent_id, status="stopped")

    def delete(self, agent_id: str) -> bool:
        with self._lock:
            path = self.root / f"{agent_id!s}.json"
            path.unlink(missing_ok=True)
            data = self._load_index()
            before = len(data["agents"])
            data["agents"] = [a for a in data["agents"] if a.get("id") != str(agent_id)]
            if len(data["agents"]) != before:
                self._save_index(data)
                return True
        return False

    # ---- running ---------------------------------------------------------
    def start(
        self,
        task: str,
        type: str = "researcher",
        returns: str | None = None,
        name: str | None = None,
    ) -> dict:
        record = self.create(task, type, returns, name)
        self._cancel[record["id"]] = threading.Event()
        thread = threading.Thread(target=self._run, args=(record["id"],), daemon=True, name=f"roamies-agent-{record['id']}")
        thread.start()
        return record

    def _run(self, agent_id: str) -> None:
        task = self.get(agent_id)
        if not task:
            return
        cancel = self._cancel.get(agent_id) or threading.Event()
        self.update(agent_id, status="running")
        try:
            result, files, steps = run_agent(task, cancel=cancel, on_step=lambda n: self.update(agent_id, steps=n))
            if cancel.is_set():
                self.update(agent_id, status="stopped", result=result[:MAX_RESULT], files=files)
            else:
                self.update(agent_id, status="done", result=result[:MAX_RESULT], files=files, steps=steps)
        except Exception as exc:
            self.update(agent_id, status="error", error=str(exc)[:500])
        finally:
            self._cancel.pop(agent_id, None)


def _registry(allow_actions: bool):
    from james.tools.registry import ALL_TOOLS, ToolRegistry

    from .models import get_provider  # noqa: F401  (ensures settings loaded)

    allowed = set(_READ_TOOLS) | (set(_WRITE_TOOLS) if allow_actions else set())
    tools = [t for t in ALL_TOOLS if t.name in allowed]
    registry = ToolRegistry(tools=tools, discover_plugins=False)
    return registry


def agent_prompt(task: dict, name: str = "the user") -> str:
    skills = skill_index(list_skills())
    facts = memory_store.facts_text()
    try:
        from james.core.personality import build_system_prompt

        base = build_system_prompt()
    except Exception:
        base = "You are JAMES, a capable personal assistant."
    return (
        f"{base}\n\nYou are a background agent, working alone while {name} does something else. "
        f"Nobody is at the screen, so do the work and then report.\n\n"
        f"Kind: {task.get('type')}. {_TYPE_BRIEF.get(task.get('type'), '')}\n"
        f"Return: {task.get('returns')}. "
        + (
            "Make the file and give its path."
            if task.get("returns") == "files"
            else "Answer in clear prose, with links to sources."
        )
        + f"\n\nWhat you know about {name}:\n{facts}\n\nSkills you can follow:\n{skills}\n\n"
        f"The task:\n{task.get('task')}\n\n"
        "When you are done, reply with the final report only. Do not ask questions: make the "
        "most reasonable choice and say what you assumed."
    )


def run_agent(task: dict, *, cancel: threading.Event | None = None, on_step=None) -> tuple[str, list[str], int]:
    from james.core.agent import Agent

    from .safety import allow_actions

    cancel = cancel or threading.Event()
    registry = _registry(allow_actions())
    written: list[str] = []
    steps = 0

    def on_tool(call_id, tool_name, args, result):
        nonlocal steps
        steps += 1
        key = _FILE_ARG_TOOLS.get(tool_name)
        if key and args.get(key):
            value = str(args[key])
            if tool_name == "save_skill":
                written.append(str(skills_dir() / value / "SKILL.md"))
            elif value not in written:
                written.append(value)
        if on_step:
            with contextlib.suppress(Exception):
                on_step(steps)

    agent = Agent(
        llm=_provider(),
        registry=registry,
        max_iterations=30,
        confirm_dangerous=False,
        nudge=False,
        system_prompt=agent_prompt(task),
        require_plan=True,
        compact_threshold_chars=100_000,
    )
    agent.on_tool = on_tool

    def runner():
        return agent.run(task.get("task", ""))

    import threading as _t

    holder: dict = {}

    def target():
        try:
            holder["out"] = runner()
        except BaseException as exc:
            holder["error"] = exc

    thread = _t.Thread(target=target, daemon=True)
    thread.start()
    while thread.is_alive():
        if cancel.wait(0.25):
            return ("Stopped at your request.", written, steps)
    if "error" in holder:
        raise holder["error"]
    reply, _history = holder.get("out", ("(the agent returned nothing)", []))
    return str(reply)[:MAX_RESULT], written, steps


def _provider():
    from .models import get_provider

    return get_provider()


agent_store = AgentStore()


__all__ = [
    "AGENT_TYPES",
    "MAX_AGENTS",
    "RETURNS",
    "AgentStore",
    "agent_prompt",
    "agent_store",
    "run_agent",
]
