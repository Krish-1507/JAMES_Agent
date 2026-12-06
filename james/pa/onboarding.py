"""First-run setup.

Five short steps: meet the JAMES orb, connect a model, turn the voice on (or
skip), choose how much it may do, then you're ready. Progress is kept in
``Data/setup.json`` so it survives restarts; a step can also be inferred as
done from settings (a working provider, a completed step).
"""

from __future__ import annotations

from .config import data_dir, load_settings, update
from .looks import LOOKS, get_look
from .models import provider_ready
from .store import read_json, write_json

STEPS = [
    {
        "id": "meet",
        "title": "Meet your companion",
        "body": "Tell JAMES what to call you. You can change it later.",
    },
    {
        "id": "connect",
        "title": "Connect a model",
        "body": "Choose a provider and model, then paste an API key. Keys live in JAMES's .env, never in PA's settings.",
    },
    {
        "id": "voice",
        "title": "Give it a voice",
        "body": "Turn on speaking and listening, or skip and type instead.",
    },
    {
        "id": "safety",
        "title": "Choose what it may do",
        "body": "By default it can look, not touch. Turn on file edits and app control when you're ready.",
    },
    {
        "id": "ready",
        "title": "You're set",
        "body": "Summon the companion from the tray, or hold the talk key to speak.",
    },
]


class SetupGuide:
    def __init__(self):
        self.path = data_dir() / "setup.json"

    def _load(self) -> dict:
        data = read_json(self.path)
        if not data or data.get("version") != 1:
            data = {"version": 1, "done": []}
        return data

    def _save(self, data: dict) -> None:
        write_json(self.path, data)

    def done(self) -> list[str]:
        return list(self._load().get("done", []))

    def is_done(self, step_id: str) -> bool:
        if step_id in self.done():
            return True
        cfg = load_settings()
        if step_id == "meet":
            return bool(cfg.look and cfg.user_name)
        if step_id == "connect":
            return provider_ready()
        return False

    def complete(self, step_id: str) -> list[str]:
        data = self._load()
        done = set(data.get("done", []))
        done.add(step_id)
        data["done"] = sorted(done)
        self._save(data)
        if step_id == "ready":
            update(first_run_done=True)
        return data["done"]

    def status(self) -> dict:
        return {
            "steps": [
                {**step, "done": self.is_done(step["id"])} for step in STEPS
            ],
            "next": self.next_step(),
            "complete": all(self.is_done(step["id"]) for step in STEPS),
            "looks": [{"id": look.id, "name": look.name, "tagline": look.tagline} for look in LOOKS],
        }

    def next_step(self) -> str | None:
        for step in STEPS:
            if not self.is_done(step["id"]):
                return step["id"]
        return None

    def reset(self) -> None:
        self._save({"version": 1, "done": []})
        update(first_run_done=False)

    def apply(self, answers: dict) -> dict:
        """Apply the setup form in one go."""
        changes = {}
        if answers.get("look"):
            changes["look"] = get_look(answers["look"]).id
        if answers.get("user_name"):
            changes["user_name"] = " ".join(str(answers["user_name"]).split())[:40]
        if answers.get("companion_name"):
            changes["companion_name"] = " ".join(str(answers["companion_name"]).split())[:40]
        if "voice_enabled" in answers:
            changes["voice_enabled"] = bool(answers["voice_enabled"])
        if "speak_replies" in answers:
            changes["speak_replies"] = bool(answers["speak_replies"])
        if answers.get("stt_provider"):
            changes["stt_provider"] = str(answers["stt_provider"])
        if answers.get("tts_provider"):
            changes["tts_provider"] = str(answers["tts_provider"])
        if "voice_id" in answers:
            changes["voice_id"] = str(answers["voice_id"] or "").strip()
        if "allow_actions" in answers:
            changes["allow_actions"] = bool(answers["allow_actions"])
        if "allow_app_control" in answers:
            changes["allow_app_control"] = bool(answers["allow_app_control"])
        if changes:
            update(**changes)
        voice_values = {}
        for key in ("stt_provider", "tts_provider", "fish_tts_model", "fish_stt_model"):
            if answers.get(key):
                voice_values[key] = str(answers[key]).strip()
        voice = str(answers.get("voice_id") or "").strip()
        if voice:
            if answers.get("tts_provider") == "fish":
                voice_values["fish_voice"] = voice
            else:
                voice_values["edge_voice"] = voice
        if answers.get("openrouter_api_key"):
            voice_values["openrouter_api_key"] = str(answers["openrouter_api_key"]).strip()
        if voice_values:
            from .models import save_voice_config

            save_voice_config(**voice_values)
        if answers.get("provider") and answers.get("model"):
            from .models import choose_main_model

            choose_main_model(answers["provider"], answers["model"])
        return self.status()


setup_guide = SetupGuide()


__all__ = ["STEPS", "SetupGuide", "setup_guide"]
