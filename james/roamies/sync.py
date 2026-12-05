"""Memory sync.

Point Roamies at a folder in a synced drive (Dropbox, iCloud, OneDrive) and it
keeps a single ``roamies-sync.json`` there holding facts, commitments and
skills. Merging is by id and newest-wins, so two computers can share one
memory without wiping each other.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from .memory import memory_store
from .skills import list_skills, read_skill, save_skill
from .store import now_ms, write_json

BUNDLE = "roamies-sync.json"


def _read_bundle(folder: Path) -> dict:
    path = folder / BUNDLE
    if not path.exists():
        return {"version": 1, "facts": [], "commitments": [], "skills": [], "exportedAt": 0}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {"version": 1, "facts": [], "commitments": [], "skills": [], "exportedAt": 0}
    if not isinstance(data, dict):
        return {"version": 1, "facts": [], "commitments": [], "skills": [], "exportedAt": 0}
    data.setdefault("facts", [])
    data.setdefault("commitments", [])
    data.setdefault("skills", [])
    return data


def _skills_payload() -> list[dict]:
    out = []
    for item in list_skills():
        skill = read_skill(item["slug"])
        if skill:
            out.append(
                {
                    "slug": skill["slug"],
                    "name": skill.get("name", item["name"]),
                    "description": skill.get("description", ""),
                    "steps": skill.get("steps", ""),
                    "updatedAt": int(item.get("updatedAt", 0) * 1000),
                }
            )
    return out


def export_to(folder: str | Path) -> dict:
    folder = Path(folder).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    bundle = {
        "version": 1,
        "exportedAt": now_ms(),
        "facts": memory_store.facts(),
        "commitments": memory_store.commitments(include_done=False),
        "skills": _skills_payload(),
    }
    write_json(folder / BUNDLE, bundle)
    return {"folder": str(folder), "facts": len(bundle["facts"]), "commitments": len(bundle["commitments"]), "skills": len(bundle["skills"])}


def _merge_memory(data: dict) -> tuple[int, int]:
    added_facts = 0
    added_commitments = 0
    local = memory_store._load()
    local_fact_text = {f.get("text", "").lower() for f in local["facts"]}
    for fact in data.get("facts", []):
        text = " ".join(str(fact.get("text", "")).split())
        if text and text.lower() not in local_fact_text:
            local["facts"].append({"id": fact.get("id") or f"f{now_ms()}", "text": text[:240], "createdAt": int(fact.get("createdAt") or now_ms())})
            local_fact_text.add(text.lower())
            added_facts += 1
    local_ids = {c.get("id") for c in local["commitments"]}
    for commitment in data.get("commitments", []):
        if commitment.get("id") in local_ids:
            continue
        if commitment.get("status") != "open":
            continue
        local["commitments"].append(commitment)
        added_commitments += 1
    if added_facts or added_commitments:
        memory_store._save(local)
    return added_facts, added_commitments


def _merge_skills(data: dict) -> int:
    added = 0
    for skill in data.get("skills", []):
        if not isinstance(skill, dict) or not skill.get("name"):
            continue
        local = read_skill(skill["name"])
        remote_time = int(skill.get("updatedAt") or 0)
        if local:
            try:
                local_time = int(Path(local["path"]).stat().st_mtime * 1000)
            except OSError:
                local_time = 0
            if local_time >= remote_time:
                continue
        try:
            save_skill(skill["name"], skill.get("description", ""), skill.get("steps", ""))
            added += 1
        except Exception:
            continue
    return added


def import_from(folder: str | Path) -> dict:
    folder = Path(folder).expanduser()
    data = _read_bundle(folder)
    facts, commitments = _merge_memory(data)
    skills = _merge_skills(data)
    return {"folder": str(folder), "facts": facts, "commitments": commitments, "skills": skills}


def sync(folder: str | Path) -> dict:
    """Merge in what the folder has, then write the merged result back."""
    incoming = import_from(folder)
    outgoing = export_to(folder)
    return {"imported": incoming, "exported": outgoing}


def copy_skills_to(folder: str | Path) -> int:
    folder = Path(folder).expanduser()
    dest = folder / "Skills"
    dest.mkdir(parents=True, exist_ok=True)
    count = 0
    for item in list_skills():
        src = Path(item["path"]).parent
        target = dest / src.name
        if target.exists():
            shutil.rmtree(target)
        try:
            shutil.copytree(src, target)
            count += 1
        except OSError:
            continue
    return count


__all__ = ["BUNDLE", "copy_skills_to", "export_to", "import_from", "sync"]
