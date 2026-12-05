"""Conversation history.

Every chat is kept on this computer so it can be reopened, folded into a
summary when it gets long, and mined for facts and skills. History is capped
per chat and by number of chats.
"""

from __future__ import annotations

import threading
from pathlib import Path

from .config import data_dir
from .store import new_id, now_ms, read_json, write_json

MAX_CHATS = 60
MAX_MESSAGES = 400


class ChatStore:
    def __init__(self, path: Path | None = None):
        self.path = path or (data_dir() / "chats.json")
        self._lock = threading.RLock()

    def _load(self) -> dict:
        data = read_json(self.path)
        if not data or data.get("version") != 1 or not isinstance(data.get("chats"), list):
            data = {"version": 1, "chats": []}
        return data

    def _save(self, data: dict) -> None:
        chats = data.get("chats", [])
        data["chats"] = sorted(chats, key=lambda c: c.get("updatedAt", 0), reverse=True)[:MAX_CHATS]
        write_json(self.path, data)

    def new_chat(self, title: str = "New chat") -> dict:
        with self._lock:
            data = self._load()
            chat = {
                "id": new_id("chat"),
                "title": title,
                "createdAt": now_ms(),
                "updatedAt": now_ms(),
                "messages": [],
                "summary": "",
                "folder": "",
            }
            data["chats"].insert(0, chat)
            self._save(data)
            return dict(chat)

    def list(self) -> list[dict]:
        with self._lock:
            return [
                {k: c.get(k) for k in ("id", "title", "createdAt", "updatedAt", "folder")}
                for c in self._load()["chats"]
            ]

    def get(self, chat_id: str) -> dict | None:
        with self._lock:
            for c in self._load()["chats"]:
                if c.get("id") == str(chat_id):
                    return dict(c)
        return None

    def latest(self) -> dict | None:
        chats = self.list()
        return self.get(chats[0]["id"]) if chats else None

    def append(self, chat_id: str, role: str, content: str, *, extra: dict | None = None) -> dict | None:
        with self._lock:
            data = self._load()
            chat = next((c for c in data["chats"] if c.get("id") == str(chat_id)), None)
            if chat is None:
                return None
            message = {"role": role, "content": str(content), "ts": now_ms()}
            if extra:
                message.update(extra)
            chat["messages"].append(message)
            if len(chat["messages"]) > MAX_MESSAGES:
                chat["messages"] = chat["messages"][-MAX_MESSAGES:]
            chat["updatedAt"] = now_ms()
            if role == "user" and chat.get("title") in ("", "New chat"):
                chat["title"] = " ".join(str(content).split())[:60] or "New chat"
            self._save(data)
            return dict(chat)

    def set_summary(self, chat_id: str, summary: str) -> None:
        with self._lock:
            data = self._load()
            chat = next((c for c in data["chats"] if c.get("id") == str(chat_id)), None)
            if chat is not None:
                chat["summary"] = str(summary)[:8000]
                chat["summaryAt"] = now_ms()
                self._save(data)

    def rename(self, chat_id: str, title: str) -> dict | None:
        with self._lock:
            data = self._load()
            chat = next((c for c in data["chats"] if c.get("id") == str(chat_id)), None)
            if chat is None:
                return None
            chat["title"] = " ".join(str(title).split())[:60] or chat.get("title", "New chat")
            self._save(data)
            return dict(chat)

    def delete(self, chat_id: str) -> bool:
        with self._lock:
            data = self._load()
            before = len(data["chats"])
            data["chats"] = [c for c in data["chats"] if c.get("id") != str(chat_id)]
            if len(data["chats"]) != before:
                self._save(data)
                return True
        return False

    def folder(self, chat_id: str, folder: str) -> dict | None:
        with self._lock:
            data = self._load()
            chat = next((c for c in data["chats"] if c.get("id") == str(chat_id)), None)
            if chat is None:
                return None
            chat["folder"] = str(folder or "")[:40]
            self._save(data)
            return dict(chat)

    def messages_for_model(self, chat_id: str, limit: int = 24) -> list[dict]:
        chat = self.get(chat_id)
        if not chat:
            return []
        msgs = [{"role": m["role"], "content": m["content"]} for m in chat.get("messages", []) if m.get("content")]
        return msgs[-limit:]


chat_store = ChatStore()


__all__ = ["MAX_CHATS", "MAX_MESSAGES", "ChatStore", "chat_store"]
