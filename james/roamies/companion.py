"""The companion: one chat turn, end to end.

Ties the model, the tools, memory, history, safety and self-improvement
together. The UI calls :meth:`Companion.chat` from a worker thread and
:meth:`Companion.tick` on a timer; nothing here touches Qt.
"""

from __future__ import annotations

import contextlib
import threading
from datetime import datetime

from james.config import configure_settings
from james.core.personality import build_system_prompt
from james.tools.base import ToolResult
from james.tools.registry import ALL_TOOLS, ToolRegistry

from . import selfimprove
from .agent import agent_store, run_agent  # noqa: F401  (agent_store.on_change wired by UI)
from .config import load_settings
from .history import chat_store
from .jobs import job_brief, job_store
from .memory import memory_store
from .models import get_provider, skill_model, summary_model
from .safety import (
    ASK,
    BLOCK,
    allow_actions,
    allow_app_control,
    check_command,
    check_fetch,
    check_path,
)
from .skills import list_skills, skill_index
from .tools import configure_roamies, roamies_tool_list
from .voice import voice

_APP_TOOLS = {
    "computer_use",
    "click_at",
    "type_text",
    "press_key",
    "open_application",
    "control_media",
    "clipboard",
    "browser_navigate",
    "browser_click",
    "browser_type",
    "manage_files",
    "stop_file_manager",
    "background_task",
    "stop_background_task",
    "outlook_send_email",
    "outlook_create_event",
    "send_message",
    "delegate",
}
_WRITE_TOOLS = {
    "write_file",
    "create_directory",
    "delete_file",
    "copy_file",
    "move_file",
    "rename_file",
    "unzip_archive",
    "create_word_document",
    "create_powerpoint",
    "create_pdf",
    "excel_write_cells",
    "powerpoint_create",
    "save_skill",
    "forget_skill",
    "learn_skill",
    "create_recipe",
    "compose_recipe",
    "delete_recipe",
    "run_recipe_now",
    "schedule_task",
    "cancel_task",
    "restore_last_deleted",
    "upload_image",
}
_READ_PATHS = {"read_file", "list_directory", "search_files", "directory_tree", "read_pdf", "read_document"}
_NETWORK = {"fetch_url", "web_search", "extract_links", "research", "extract_audio_text"}


class SafeRegistry:
    """A registry wrapper that enforces Roamies' safe-by-default settings."""

    def __init__(self, base: ToolRegistry):
        self.base = base

    def names(self):
        return self.base.names()

    def schemas(self):
        return self.base.schemas()

    def register(self, tool):
        self.base.register(tool)

    def execute(self, name: str, arguments: dict) -> ToolResult:
        cfg = load_settings()
        if cfg.dry_run:
            return ToolResult(ok=True, output=f"[DRY RUN] Would have run {name}.")
        if name in _APP_TOOLS and not allow_app_control():
            return ToolResult(ok=False, output="App control is off. Turn it on in settings first.")
        if name in _WRITE_TOOLS and not allow_actions():
            return ToolResult(ok=False, output="Actions are off. Turn on file edits and commands in settings first.")
        if name == "run_shell_command":
            verdict = check_command(str((arguments or {}).get("command", "")))
            if verdict.level == BLOCK:
                return ToolResult(ok=False, output=f"Blocked for safety: {verdict.reason}")
            if verdict.level == ASK and not allow_actions():
                return ToolResult(ok=False, output="Actions are off. Turn them on in settings first.")
        if name in _READ_PATHS:
            arg = str((arguments or {}).get("path") or (arguments or {}).get("directory") or "")
            if arg:
                verdict = check_path(arg)
                if verdict.level == BLOCK:
                    return ToolResult(ok=False, output=f"Blocked for safety: {verdict.reason}")
        if name in _NETWORK:
            target = str((arguments or {}).get("url") or (arguments or {}).get("query") or "")
            if target.startswith(("http://", "https://")):
                verdict = check_fetch(target)
                if verdict.level == BLOCK:
                    return ToolResult(ok=False, output=f"Blocked for safety: {verdict.reason}")
        return self.base.execute(name, arguments)


def build_registry() -> SafeRegistry:
    base = ToolRegistry()
    for tool in roamies_tool_list():
        base.register(tool)
    return SafeRegistry(base)


def _is_loaded(name: str) -> bool:
    return any(t.name == name for t in ALL_TOOLS)


def _now_line() -> str:
    return datetime.now().astimezone().strftime("%A %d %B %Y, %H:%M")


class Companion:
    def __init__(self, on_event=None):
        self.on_event = on_event
        self.registry = build_registry()
        self.chat_id: str | None = None
        self.confirm_fn = None  # confirm(question, tool, args) -> bool
        self._learning = threading.Lock()
        self._stop = threading.Event()
        self._scheduler: threading.Thread | None = None
        self._recent_fired: list[dict] = []
        self.apply_permissions()
        agent_store.on_change = lambda task: self.emit("agent_changed", agent=task)
        configure_roamies(ui=lambda payload: self.emit(payload.get("kind", "ui"), **{k: v for k, v in payload.items() if k != "kind"}))
        voice.on_wake = lambda: self.emit("wake")
        voice.on_transcript = lambda text: self.emit("transcript", text=text)

    def apply_permissions(self) -> None:
        """Mirror Roamies' action switches into JAMES's safety tiers."""
        cfg = load_settings()
        settings = configure_settings()
        settings.assistant.mode = "full" if cfg.allow_actions else "standard"
        settings.assistant.dry_run = bool(cfg.dry_run)

    # ---- events ----------------------------------------------------------
    def emit(self, kind: str, **data) -> None:
        if self.on_event:
            with contextlib.suppress(Exception):
                self.on_event(kind, data)

    # ---- history ---------------------------------------------------------
    def new_chat(self, title: str = "New chat") -> dict:
        chat = chat_store.new_chat(title)
        self.chat_id = chat["id"]
        self.emit("chat_changed", chat=chat)
        return chat

    def resume(self, chat_id: str) -> dict | None:
        chat = chat_store.get(chat_id)
        self.chat_id = chat_id if chat else None
        self.emit("chat_changed", chat=chat)
        return chat

    def history(self) -> list[dict]:
        if not self.chat_id:
            return []
        return chat_store.messages_for_model(self.chat_id, limit=30)

    # ---- prompting -------------------------------------------------------
    def system_prompt(self) -> str:
        cfg = load_settings()
        try:
            base = build_system_prompt()
        except Exception:
            base = "You are JAMES, a capable, careful personal assistant."
        commitments = memory_store.commitments_text()
        facts = memory_store.facts_text()
        jobs = job_store.jobs_text()
        skills = skill_index(list_skills())
        actions = "on" if cfg.allow_actions else "off"
        app = "on" if cfg.allow_app_control else "off"
        return (
            f"{base}\n\n"
            f"You are {cfg.companion_name}, {cfg.user_name}'s desktop companion. It is {_now_line()}.\n"
            "Keep replies short and spoken-friendly unless the user asks for detail. When a card "
            "would be clearer than prose (a checklist, table, bars, timeline or flow), use show_card.\n"
            "Never say you did something you did not do. If a tool is blocked by settings, say so plainly.\n\n"
            f"## What you remember about {cfg.user_name}\n{facts}\n\n"
            f"## Commitments and reminders\n{commitments}\n\n"
            f"## Scheduled jobs\n{jobs}\n\n"
            f"## Skills you can use\n{skills}\n\n"
            f"## Permissions\nFile edits and commands: {actions}. App control: {app}. "
            "When actions are off, read-only tools still work; ask the user to turn actions on for anything that changes their computer.\n"
        )

    # ---- one turn --------------------------------------------------------
    def chat(self, text: str, images: list[str] | None = None) -> str:
        text = str(text or "").strip()
        if not text:
            return ""
        if not self.chat_id:
            self.new_chat()
        cfg = load_settings()
        self.emit("thinking", on=True)
        try:
            from james.core.agent import Agent

            provider = get_provider()
            system = self.system_prompt()
            history = self.history()
            agent = Agent(
                llm=provider,
                registry=self.registry,
                max_iterations=24,
                confirm_dangerous=allow_actions(),
                confirm=self._confirm,
                nudge=False,
                system_prompt=system,
                require_plan=False,
            )
            agent.on_tool = lambda call_id, name, args, result: self.emit("tool", name=name, args=args, result=result)
            reply, _ = agent.run(text, history=history, images=images)
        except Exception as exc:
            reply = f"I couldn't reach the model: {exc}"
            self.emit("error", message=reply)
        finally:
            self.emit("thinking", on=False)
        chat_store.append(self.chat_id, "user", text)
        chat_store.append(self.chat_id, "assistant", reply)
        if cfg.speak_replies and cfg.voice_enabled:
            voice.speak(reply)
        self.emit("reply", text=reply)
        self._maybe_learn()
        return reply

    def _confirm(self, tool_name: str, arguments: dict) -> bool:
        if self.confirm_fn is None:
            return False
        question = f"Allow {tool_name}?"
        try:
            return bool(self.confirm_fn(question, tool_name, arguments))
        except Exception:
            return False

    def _maybe_learn(self) -> None:
        cfg = load_settings()
        if not self.chat_id or not (True):
            return
        chat = chat_store.get(self.chat_id)
        if not chat or len(chat.get("messages", [])) < 12:
            return
        if not self._learning.acquire(blocking=False):
            return

        def run():
            try:
                messages = chat_store.messages_for_model(self.chat_id, limit=40)
                summary = chat_store.get(self.chat_id).get("summary", "")
                summary = selfimprove.fold_messages(get_provider(), messages, summary, summary_model(), cfg.user_name)
                chat_store.set_summary(self.chat_id, summary)
                saved = selfimprove.learn(
                    get_provider(),
                    summary,
                    messages,
                    model=skill_model(),
                    name=cfg.user_name,
                    skills=list_skills(),
                    deleted_facts=[],
                    want_skills=cfg.learn_skills,
                    want_lessons=True,
                )
                if saved.get("facts") or saved.get("skill") or saved.get("lesson"):
                    self.emit("learned", saved=saved)
            except Exception:
                pass
            finally:
                self._learning.release()

        threading.Thread(target=run, daemon=True, name="roamies-learn").start()

    # ---- schedules -------------------------------------------------------
    def tick(self) -> list[dict]:
        """Fire any due reminders and jobs. Safe to call from a timer."""
        fired = []
        for commitment in memory_store.take_due():
            fired.append({"kind": "reminder", "commitment": commitment})
            self._recent_fired.append(commitment)
            self._recent_fired = self._recent_fired[-10:]
            self.emit("reminder", commitment=commitment)
            voice.speak(commitment.get("text", ""))
        for job in job_store.take_due():
            self.run_job(job)
            fired.append({"kind": "job", "job": job})
        return fired

    def run_job(self, job: dict) -> dict:
        cfg = load_settings()
        if not cfg.allow_actions and job.get("type") == "maker":
            job_store.mark_run(job["id"], error="Actions are off")
            self.emit("job_failed", job=job, error="Actions are off")
            return job
        agent = agent_store.start(job_brief(job, cfg.user_name), job.get("type", "researcher"), job.get("returns"), job.get("title"))
        job_store.mark_run(job["id"], agent_id=agent["id"])
        self.emit("agent_changed", agent=agent)
        return agent

    def start_scheduler(self, interval: float = 15.0) -> None:
        if self._scheduler and self._scheduler.is_alive():
            return
        self._stop.clear()

        def loop():
            while not self._stop.wait(interval):
                with contextlib.suppress(Exception):
                    self.tick()

        self._scheduler = threading.Thread(target=loop, daemon=True, name="roamies-scheduler")
        self._scheduler.start()

    def stop_scheduler(self) -> None:
        self._stop.set()
        self._scheduler = None

    def next_due(self) -> int | None:
        times = [t for t in (memory_store.next_due(), job_store.next_due()) if t]
        return min(times) if times else None

    def status(self) -> dict:
        cfg = load_settings()
        return {
            "companion_name": cfg.companion_name,
            "user_name": cfg.user_name,
            "look": cfg.look,
            "facts": len(memory_store.facts()),
            "open_commitments": len(memory_store.open_commitments()),
            "jobs": len(job_store.list()),
            "skills": len(list_skills()),
            "allow_actions": cfg.allow_actions,
            "allow_app_control": cfg.allow_app_control,
            "next_due": self.next_due(),
        }


__all__ = ["Companion", "SafeRegistry", "build_registry"]
