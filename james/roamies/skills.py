"""Skills: reusable how-tos kept as ``SKILL.md`` files.

Each skill is ``<data>/Skills/<slug>/SKILL.md`` with ``name`` and
``description`` in a small front-matter block and the steps below (the
agentskills / GG layout). Only a one-line index rides in the prompt; the steps
are read with ``use_skill`` when one fits.

Skills can also be installed from a GitHub repo/folder link, a skills.sh page
or a raw ``SKILL.md`` link. Every fetched file is screened by
:func:`james.roamies.safety.check_skill` before it is written.
"""

from __future__ import annotations

import json
import re
import shutil
import unicodedata
from pathlib import Path

from .config import skills_dir
from .safety import BLOCK, check_skill

MAX_SKILLS = 60
MAX_STEPS = 6000
MAX_DESC = 200
MAX_INSTALL_FILES = 40
MAX_INSTALL_BYTES = 600_000
MAX_SKILL_MD = 60_000
MAX_PICK = 20

_TEXT_FILE = re.compile(
    r"(^|/)(LICENSE|README)$|\.(md|markdown|mdx|txt|json|jsonc|ya?ml|toml|csv|tsv|xml|html?|"
    r"css|scss|js|mjs|cjs|jsx|ts|tsx|py|sh|bash|zsh|ps1|rb|go|rs|java|kt|swift|sql|ini|cfg|"
    r"conf|svg|tex|r)$",
    re.IGNORECASE,
)
_SKILL_MD = re.compile(r"(^|/)SKILL\.md$", re.IGNORECASE)


def slug_of(name: str) -> str:
    text = unicodedata.normalize("NFKD", str(name or "").lower())
    text = text.encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text[:48].rstrip("-")


def _one_line(text, limit: int) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()[:limit]


def parse_skill_file(text: str, fallback: str = "") -> dict:
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n?(.*)$", str(text), re.DOTALL)
    head: dict[str, str] = {}
    lines = (m.group(1) if m else "").splitlines()
    i = 0
    while i < len(lines):
        kv = re.match(r"^([a-z_-]+):\s*(.*)$", lines[i], re.IGNORECASE)
        if not kv:
            i += 1
            continue
        value = kv.group(2).strip()
        if re.fullmatch(r"[>|][-+]?", value):
            more = []
            while i + 1 < len(lines) and (lines[i + 1].strip() == "" or lines[i + 1].startswith((" ", "\t"))):
                i += 1
                more.append(lines[i].strip())
            value = " ".join(more)
        if len(value) >= 2 and value[0] == value[-1] == '"':
            try:
                value = json.loads(value)
            except Exception:
                value = value[1:-1]
        elif len(value) >= 2 and value[0] == value[-1] == "'":
            value = value[1:-1].replace("''", "'")
        head[kv.group(1).lower()] = value
        i += 1
    return {
        "name": _one_line(head.get("name") or fallback, 60),
        "description": _one_line(head.get("description"), MAX_DESC),
        "steps": (m.group(2) if m else str(text)).strip(),
    }


def skill_text(skill: dict) -> str:
    return (
        "---\n"
        f"name: {json.dumps(_one_line(skill.get('name'), 60))}\n"
        f"description: {json.dumps(_one_line(skill.get('description'), MAX_DESC))}\n"
        "---\n\n"
        f"{str(skill.get('steps', '')).strip()}\n"
    )


def _file_of(slug: str) -> Path:
    return skills_dir() / slug / "SKILL.md"


def list_skills() -> list[dict]:
    root = skills_dir()
    out = []
    try:
        names = list(root.iterdir())
    except OSError:
        return []
    for entry in names:
        if entry.name.startswith(".") or not entry.is_dir():
            continue
        file = entry / "SKILL.md"
        try:
            st = file.stat()
            skill = parse_skill_file(file.read_text(encoding="utf-8"), entry.name)
            out.append(
                {
                    "slug": entry.name,
                    "name": skill["name"],
                    "description": skill["description"],
                    "path": str(file),
                    "updatedAt": st.st_mtime,
                }
            )
        except OSError:
            continue
    out.sort(key=lambda s: s["updatedAt"], reverse=True)
    return out


def read_skill(name: str) -> dict | None:
    slug = slug_of(name)
    if not slug:
        return None
    file = _file_of(slug)
    if not file.exists():
        return None
    try:
        skill = parse_skill_file(file.read_text(encoding="utf-8"), slug)
        skill.update({"slug": slug, "path": str(file)})
        return skill
    except OSError:
        return None


def save_skill(name: str, description: str, steps: str) -> dict:
    slug = slug_of(name)
    if not slug:
        raise ValueError('A skill needs a short name, like "export-figma-frames".')
    desc = _one_line(description, MAX_DESC)
    body = str(steps or "").strip()
    if not desc:
        raise ValueError("A skill needs a description: one line saying when to use it.")
    if not body:
        raise ValueError("A skill needs its steps.")
    if len(body) > MAX_STEPS:
        raise ValueError(f"Keep a skill's steps under {MAX_STEPS} characters.")
    verdict = check_skill(f"{name}\n{desc}\n{body}")
    if verdict.level == BLOCK:
        raise ValueError(verdict.reason)
    file = _file_of(slug)
    existed = file.exists()
    if not existed and len(list_skills()) >= MAX_SKILLS:
        raise ValueError(f"There are already {MAX_SKILLS} skills, the most there can be.")
    file.parent.mkdir(parents=True, exist_ok=True)
    tmp = file.with_suffix(".md.tmp")
    tmp.write_text(
        skill_text({"name": _one_line(name, 60), "description": desc, "steps": body}),
        encoding="utf-8",
    )
    tmp.replace(file)
    return {"slug": slug, "name": _one_line(name, 60), "description": desc, "path": str(file), "created": not existed}


def delete_skill(name: str) -> dict | None:
    skill = read_skill(name)
    if not skill:
        return None
    shutil.rmtree(Path(skill["path"]).parent, ignore_errors=True)
    return skill


def skill_index(skills: list[dict] | None = None) -> str:
    items = skills if skills is not None else list_skills()
    if not items:
        return "(none yet)"
    return "\n".join(f"- {s['slug']}: {s['description']}" for s in items)


def skill_files(slug: str) -> list[str]:
    root = skills_dir() / slug_of(slug)
    out = []
    if not root.exists():
        return out
    for path in root.rglob("*"):
        if path.is_file() and path.name != "SKILL.md":
            out.append(str(path.relative_to(root)).replace("\\", "/"))
    return sorted(out)


# ---------------------------------------------------------------------------
# Installing from a link
# ---------------------------------------------------------------------------


def skill_source(value: str) -> dict | None:
    """Turn a link/short form into a source descriptor, or ``None``."""
    from urllib.parse import unquote, urlparse

    s = str(value or "").strip()
    s = re.sub(r"^npx\s+(?:-y\s+)?skills(?:@\S+)?\s+add\s+", "", s, flags=re.IGNORECASE)
    s = s.split()[0] if s else ""
    short = re.match(r"^([\w.-]+)/([\w.-]+?)(?:\.git)?(?:@([\w.-]+))?$", s)
    if short and not re.match(r"^(www\.)?(github\.com|skills\.sh)$", short.group(1), re.IGNORECASE):
        return {"kind": "github", "owner": short.group(1), "repo": short.group(2), "ref": None, "dir": "", "pick": short.group(3)}
    if re.match(r"^(www\.)?(github\.com|skills\.sh)/", s, re.IGNORECASE):
        s = "https://" + s
    try:
        u = urlparse(s)
    except ValueError:
        return None
    if u.scheme not in ("http", "https"):
        return None
    parts = [unquote(p) for p in u.path.split("/") if p]
    host = (u.hostname or "").lower().removeprefix("www.")
    if host == "github.com" and len(parts) >= 2:
        owner, repo, *rest = parts
        repo = re.sub(r"\.git$", "", repo)
        if rest[:1] == ["tree"] and len(rest) >= 2:
            return {"kind": "github", "owner": owner, "repo": repo, "ref": rest[1], "dir": "/".join(rest[2:]), "pick": None}
        if rest[:1] == ["blob"] and len(rest) >= 2:
            file = "/".join(rest[2:])
            if _SKILL_MD.search(file):
                return {"kind": "github", "owner": owner, "repo": repo, "ref": rest[1], "dir": "/".join(rest[2:-1]), "pick": None}
            return {"kind": "file", "url": f"https://raw.githubusercontent.com/{owner}/{repo}/{rest[1]}/{file}"}
        return {"kind": "github", "owner": owner, "repo": repo, "ref": None, "dir": "", "pick": None}
    if host == "skills.sh" and len(parts) >= 2:
        return {"kind": "github", "owner": parts[0], "repo": parts[1], "ref": None, "dir": "", "pick": parts[2] if len(parts) > 2 else None}
    if host == "raw.githubusercontent.com" and len(parts) >= 4 and _SKILL_MD.search(parts[-1]):
        return {"kind": "github", "owner": parts[0], "repo": parts[1], "ref": parts[2], "dir": "/".join(parts[3:-1]), "pick": None}
    return {"kind": "file", "url": u.geturl()}


def _http_get(url: str, *, json_mode: bool = False, limit: int = MAX_SKILL_MD * 4, timeout: int = 15):
    import requests

    from .safety import check_fetch

    at = url
    for _ in range(4):
        verdict = check_fetch(at)
        if verdict.level == BLOCK:
            raise ValueError(verdict.reason)
        res = requests.get(
            at,
            timeout=timeout,
            headers={"user-agent": "JAMES-Roamies", "accept": "application/vnd.github+json" if json_mode else "text/plain, text/markdown, */*"},
            allow_redirects=False,
        )
        if 300 <= res.status_code < 400 and res.headers.get("location"):
            from urllib.parse import urljoin

            at = urljoin(at, res.headers["location"])
            continue
        if res.status_code == 404:
            raise ValueError(f"Nothing at {at} (404).")
        res.raise_for_status()
        text = res.text
        if len(text) > limit:
            raise ValueError(f"{at} is too big for a skill.")
        return res.json() if json_mode else text
    raise ValueError("Too many redirects.")


def fetch_skills(value: str, pick: str | None = None, get=_http_get) -> dict:
    src = skill_source(value)
    if not src:
        raise ValueError("That doesn't look like a link to a skill.")
    if src["kind"] == "file":
        text = get(src["url"])
        if re.match(r"^\s*<(!doctype|html)", text, re.IGNORECASE):
            raise ValueError("That link is a web page, not a skill.")
        folder = Path(src["url"]).stem
        parsed = parse_skill_file(text, folder)
        if not parsed["description"]:
            parsed["description"] = _one_line(parsed["steps"].splitlines()[0] if parsed["steps"] else "", MAX_DESC)
        slug = slug_of(parsed["name"]) or slug_of(folder)
        return {"skills": [{"slug": slug, "name": parsed["name"] or folder, "description": parsed["description"], "text": text, "files": [], "from": src["url"]}]}
    owner, repo = src["owner"], src["repo"]
    from urllib.parse import quote

    api = f"https://api.github.com/repos/{quote(owner)}/{quote(repo)}"
    if not src["ref"]:
        src["ref"] = (get(api, json_mode=True) or {}).get("default_branch") or "main"
    tree = (get(f"{api}/git/trees/{quote(str(src['ref']))}?recursive=1", json_mode=True, limit=20_000_000) or {}).get("tree", [])
    blobs = [e for e in tree if e.get("type") == "blob" and isinstance(e.get("path"), str)]
    under = lambda p: not src["dir"] or p.startswith(src["dir"].rstrip("/") + "/")  # noqa: E731
    dirs = []
    for e in blobs:
        if _SKILL_MD.search(e["path"]) and under(e["path"]):
            d = e["path"].rsplit("/", 1)[0] if "/" in e["path"] else ""
            if not re.search(r"(^|/)(node_modules|\.git|tests?|fixtures)/", d + "/"):
                dirs.append(d)
    if not dirs:
        raise ValueError(f"There's no SKILL.md in github.com/{owner}/{repo}, so it isn't a skill.")
    name_of = lambda d: d.rsplit("/", 1)[-1] if d else repo  # noqa: E731
    want = pick or src.get("pick")
    if want and str(want).lower() == "all":
        chosen = dirs[:MAX_PICK]
    elif want:
        chosen = [d for d in dirs if slug_of(name_of(d)) == slug_of(want)][:1]
        if not chosen:
            raise ValueError(f"github.com/{owner}/{repo} has no skill called \"{want}\".")
    elif len(dirs) == 1:
        chosen = dirs
    else:
        return {"choices": [name_of(d) for d in dirs], "from": f"github.com/{owner}/{repo}"}
    skills = []
    for d in chosen:
        pre = d + "/" if d else ""
        raw_base = f"https://raw.githubusercontent.com/{owner}/{repo}/{quote(str(src['ref']))}/"
        text = get(raw_base + "/".join(quote(p) for p in (pre + "SKILL.md").split("/")))
        parsed = parse_skill_file(text, name_of(d))
        slug = slug_of(parsed["name"]) or slug_of(name_of(d))
        skills.append({"slug": slug, "name": parsed["name"] or name_of(d), "description": parsed["description"], "text": text, "files": [], "from": f"github.com/{owner}/{repo}{'/' + d if d else ''}"})
    return {"skills": skills}


def screen_skill(skill: dict) -> str | None:
    for item in [{"path": "SKILL.md", "text": skill.get("text", "")}, *list(skill.get("files", []))]:
        verdict = check_skill(item.get("text", ""))
        if verdict.level == BLOCK:
            return f"{skill.get('name')} can't be installed: {verdict.reason}"
    return None


def install_skill(skill: dict) -> dict:
    why = screen_skill(skill)
    if why:
        raise ValueError(why)
    slug = slug_of(skill.get("slug") or skill.get("name"))
    if not slug:
        raise ValueError("That skill has no name.")
    dest = skills_dir() / slug
    existed = dest.exists()
    if not existed and len(list_skills()) >= MAX_SKILLS:
        raise ValueError(f"There are already {MAX_SKILLS} skills, the most there can be.")
    tmp = skills_dir() / f".{slug}.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        (tmp / "SKILL.md").write_text(skill.get("text", ""), encoding="utf-8")
        for item in skill.get("files", []):
            rel = Path(item["path"])
            target = (tmp / rel).resolve()
            if tmp.resolve() not in target.parents and target != tmp.resolve():
                raise ValueError(f"{item['path']} points outside the skill's folder.")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(item.get("text", ""), encoding="utf-8")
        if existed:
            shutil.rmtree(dest)
        tmp.rename(dest)
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return {"slug": slug, "path": str(dest / "SKILL.md"), "created": not existed}


__all__ = [
    "MAX_SKILLS",
    "delete_skill",
    "fetch_skills",
    "install_skill",
    "list_skills",
    "parse_skill_file",
    "read_skill",
    "save_skill",
    "screen_skill",
    "skill_files",
    "skill_index",
    "skill_source",
    "skill_text",
    "slug_of",
]
