"""Connections: outside tools the companion can use.

A connection is an MCP server or a web integration the user adds (a notes app,
a calendar, a code host). It is a pointer plus settings, never a password:
secrets stay in JAMES's ``.env`` or the provider's own sign-in.
"""

from __future__ import annotations

import threading
from pathlib import Path

from .config import data_dir
from .safety import BLOCK, check_fetch
from .store import new_id, now_ms, read_json, write_json

MAX_CONNECTIONS = 30
KINDS = ("mcp", "web", "app")


class ConnectionStore:
    def __init__(self, path: Path | None = None):
        self.path = path or (data_dir() / "connections.json")
        self._lock = threading.RLock()

    def _load(self) -> dict:
        data = read_json(self.path)
        if not data or data.get("version") != 1 or not isinstance(data.get("connections"), list):
            data = {"version": 1, "connections": []}
        return data

    def _save(self, data: dict) -> None:
        write_json(self.path, data)

    def list(self) -> list[dict]:
        with self._lock:
            return [dict(c) for c in self._load()["connections"]]

    def get(self, connection_id: str) -> dict | None:
        with self._lock:
            for c in self._load()["connections"]:
                if c.get("id") == str(connection_id):
                    return dict(c)
        return None

    def add(self, name: str, kind: str = "mcp", url: str = "", *, config: dict | None = None) -> dict:
        name = " ".join(str(name or "").split())[:60]
        if not name:
            raise ValueError("A connection needs a name.")
        kind = str(kind or "mcp").lower()
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {', '.join(KINDS)}.")
        url = str(url or "").strip()
        if url:
            verdict = check_fetch(url)
            if verdict.level == BLOCK:
                raise ValueError(verdict.reason)
        with self._lock:
            data = self._load()
            if len(data["connections"]) >= MAX_CONNECTIONS:
                raise ValueError(f"There are already {MAX_CONNECTIONS} connections.")
            conn = {
                "id": new_id("n"),
                "name": name,
                "kind": kind,
                "url": url,
                "config": dict(config or {}),
                "enabled": True,
                "createdAt": now_ms(),
                "lastCheckedAt": None,
                "lastError": None,
            }
            data["connections"].append(conn)
            self._save(data)
            return dict(conn)

    def update(self, connection_id: str, *, enabled: bool | None = None, url: str | None = None) -> dict | None:
        with self._lock:
            data = self._load()
            conn = next((c for c in data["connections"] if c.get("id") == str(connection_id)), None)
            if conn is None:
                return None
            if url is not None:
                verdict = check_fetch(url)
                if verdict.level == BLOCK:
                    raise ValueError(verdict.reason)
                conn["url"] = str(url).strip()
            if enabled is not None:
                conn["enabled"] = bool(enabled)
            self._save(data)
            return dict(conn)

    def remove(self, connection_id: str) -> dict | None:
        with self._lock:
            data = self._load()
            for i, c in enumerate(data["connections"]):
                if c.get("id") == str(connection_id):
                    removed = data["connections"].pop(i)
                    self._save(data)
                    return dict(removed)
        return None

    def check(self, connection_id: str, *, timeout: int = 8) -> dict | None:
        conn = self.get(connection_id)
        if not conn:
            return None
        error = None
        if conn.get("url"):
            try:
                import requests

                res = requests.get(conn["url"], timeout=timeout, allow_redirects=False)
                if res.status_code >= 500:
                    error = f"Server said {res.status_code}."
            except Exception as exc:
                error = str(exc)[:200]
        with self._lock:
            data = self._load()
            live = next((c for c in data["connections"] if c.get("id") == str(connection_id)), None)
            if live is not None:
                live["lastCheckedAt"] = now_ms()
                live["lastError"] = error
                self._save(data)
                return dict(live)
        return conn

    def text(self) -> str:
        items = self.list()
        if not items:
            return "(no connections)"
        lines = []
        for c in items:
            state = "on" if c.get("enabled", True) else "off"
            extra = f" — {c['url']}" if c.get("url") else ""
            err = f" (last check failed: {c['lastError']})" if c.get("lastError") else ""
            lines.append(f"- {c['id']}: {c['name']} ({c['kind']}, {state}){extra}{err}")
        return "\n".join(lines)


connection_store = ConnectionStore()


__all__ = ["KINDS", "MAX_CONNECTIONS", "ConnectionStore", "connection_store"]
