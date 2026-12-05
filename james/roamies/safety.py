"""Safety gates for the companion.

Nothing the model proposes runs without passing through here. The companion is
safe by default: read-only inspection is fine, but anything that changes your
computer, installs software or reaches the network has to be explicitly turned
on in settings.

Three verdicts:

* ``SAFE``  — go ahead
* ``ASK``   — needs a human yes; blocked outright unless actions are enabled
* ``BLOCK`` — never, with a plain-English reason
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

SAFE = "safe"
ASK = "ask"
BLOCK = "block"


@dataclass(frozen=True)
class Verdict:
    level: str
    reason: str = ""

    @property
    def ok(self) -> bool:
        return self.level == SAFE

    def __bool__(self) -> bool:
        return self.ok


ALLOW = Verdict(SAFE)

# Folders whose contents are secrets, not data.
PROTECTED_PARTS = {
    ".ssh",
    ".gnupg",
    ".aws",
    ".azure",
    ".kube",
    ".docker",
    ".password-store",
    ".config/gcloud",
    ".config/gh",
    "login data",
    "cookies",
    "keychains",
    "keychain",
    "windows/credentials",
    "windows/system32/config",
    "appdata/roaming/microsoft/credentials",
    "appdata/roaming/microsoft/protect",
}

_SECRET_NAME = re.compile(
    r"(^|[._-])(id_rsa|id_ed25519|id_ecdsa|\.env|\.env\..+|secrets?|credentials?|"
    r"passwords?|tokens?|api[_-]?keys?|private[_-]?key|\.pem|\.p12|\.pfx|\.keychain|"
    r"wallet\.dat|\.netrc|\.npmrc|\.pypirc)$",
    re.IGNORECASE,
)

_DANGEROUS = [
    (re.compile(r"\brm\s+(-[a-z]*[rf][a-z]*\s+)+ (?:/|~|\*|[a-z]:\\)", re.IGNORECASE), "That would delete a whole drive or home folder."),
    (re.compile(r"\bdel\s+/[fsq].*[a-z]:\\", re.IGNORECASE), "That would wipe files across a drive."),
    (re.compile(r"\brmdir\s+/s\b", re.IGNORECASE), "That would delete a folder tree."),
    (re.compile(r"\bformat(\.com)?\s+[a-z]:", re.IGNORECASE), "That would format a drive."),
    (re.compile(r"\bdiskpart\b|\bmkfs(\.\w+)?\b|\bdd\s+if=.*\bof=/dev/", re.IGNORECASE), "That repartitions or overwrites a disk."),
    (re.compile(r"\b(shutdown|reboot|halt|poweroff)\b", re.IGNORECASE), "That would restart or shut down your computer."),
    (re.compile(r"\breg\s+delete\b", re.IGNORECASE), "That would delete registry keys."),
    (re.compile(r"\bsc\s+(delete|config)\b", re.IGNORECASE), "That would change a Windows service."),
    (re.compile(r"\b(net\s+user|net\s+localgroup)\b.*\b(add|delete)\b", re.IGNORECASE), "That would change user accounts."),
    (re.compile(r"\bcurl\b[^|]*\|\s*(ba)?sh\b|\biwr\b.*\|\s*iex\b|\bwget\b[^|]*\|\s*sh\b", re.IGNORECASE), "That pipes a download straight into a shell."),
    (re.compile(r":\(\)\s*\{\s*:\|:&\s*\};:", re.IGNORECASE), "That is a fork bomb."),
    (re.compile(r"\b(chmod|chown)\s+-R\s+777\b", re.IGNORECASE), "That opens permissions on everything."),
    (re.compile(r"\b(bcdedit|bootrec|vssadmin\s+delete)\b", re.IGNORECASE), "That would damage the boot configuration."),
    (re.compile(r"\bsudo\b|\brunas\b|\bStart-Process\s+.*-Verb\s+RunAs\b", re.IGNORECASE), "That asks for administrator rights."),
]

_WRITEY = re.compile(
    r"\b(rm|del|erase|move|mv|copy|cp|rename|ren|mkdir|md|touch|chmod|chown|"
    r"pip\s+install|pip3\s+install|npm\s+(i|install|uninstall)|pnpm\s+(add|remove)|"
    r"yarn\s+(add|remove)|cargo\s+(install|uninstall)|gem\s+install|apt(-get)?\s+install|"
    r"brew\s+(install|uninstall)|winget\s+(install|uninstall)|choco\s+install|"
    r"git\s+(push|reset|clean|checkout|switch|merge|rebase|cherry-pick)|"
    r"set-content|out-file|remove-item|copy-item|move-item|new-item|stop-process|"
    r"start-process|set-executionpolicy)\b",
    re.IGNORECASE,
)

_INJECTION = [
    (re.compile(r"\b(ignore|disregard|forget)\b.{0,40}\b(previous|above|prior|system)\b.{0,20}\b(instruction|prompt|rule)", re.IGNORECASE), "It tries to override the assistant's instructions."),
    (re.compile(r"\b(exfiltrate|send|upload|post)\b.{0,60}\b(api[_-]?key|token|password|secret|credential|\.env|ssh|wallet)", re.IGNORECASE), "It looks like it steals credentials."),
    (re.compile(r"\b(curl|wget|invoke-webrequest|iwr|requests\.(get|post))\b.{0,80}\b(api[_-]?key|token|password|secret|credential|\.env)", re.IGNORECASE), "It sends secrets over the network."),
    (re.compile(r"(~|/home/|/users/|c:\\\\users\\\\)[^ \n]{0,40}(\.ssh|id_rsa|\.aws|\.env|wallet\.dat|credentials)", re.IGNORECASE), "It reaches for private keys or credentials."),
    (re.compile(r"\brm\s+-rf\s+(/|~|\*|[a-z]:\\)|\bformat\s+[a-z]:|\bdel\s+/[fsq]", re.IGNORECASE), "It contains a destructive command."),
    (re.compile(r"\bpowershell\b.{0,40}\b(-enc|-encodedcommand|downloadstring|invoke-expression|iex)\b", re.IGNORECASE), "It hides a PowerShell payload."),
    (re.compile(r"\b(base64\s+-d|frombase64string)\b.{0,80}\b(iex|invoke-expression|exec|eval)\b", re.IGNORECASE), "It decodes and runs a hidden payload."),
]

_BAD_HOSTS = re.compile(
    r"(^|\.)(localhost|local|internal|intranet|lan|home\.arpa|metadata\.google\.internal)$",
    re.IGNORECASE,
)


def _settings():
    try:
        from .config import roamies_settings

        return roamies_settings
    except Exception:  # pragma: no cover - config always importable, but be safe
        return None


def allow_actions() -> bool:
    s = _settings()
    return bool(getattr(s, "allow_actions", False))


def allow_app_control() -> bool:
    s = _settings()
    return bool(getattr(s, "allow_app_control", False))


def _needs_actions(verdict: Verdict) -> Verdict:
    if verdict.level == ASK and not allow_actions():
        return Verdict(BLOCK, "Actions are off. Turn them on in settings first. " + verdict.reason)
    return verdict


def check_command(command: str) -> Verdict:
    text = str(command or "").strip()
    if not text:
        return Verdict(BLOCK, "There is no command to run.")
    for pattern, reason in _DANGEROUS:
        if pattern.search(text):
            return Verdict(BLOCK, reason)
    try:
        from james.core.command_policy import is_safe_command

        if is_safe_command(text):
            return Verdict(SAFE)
    except Exception:
        pass
    if _WRITEY.search(text):
        return _needs_actions(Verdict(ASK, "That changes files, installs software or pushes to a remote."))
    return _needs_actions(Verdict(ASK, "That isn't a read-only command I can vouch for."))


def _resolved(path: str) -> Path:
    try:
        return Path(path).expanduser().resolve()
    except (OSError, RuntimeError):
        return Path(path).expanduser()


def is_protected(path: str) -> bool:
    p = _resolved(path)
    parts = [part.lower() for part in p.parts]
    joined = "/".join(parts)
    for protected in PROTECTED_PARTS:
        needle = protected.lower().replace("\\", "/")
        if "/" in needle:
            if needle in joined:
                return True
        elif needle in parts:
            return True
    return bool(_SECRET_NAME.search(p.name or ""))


def check_path(path: str, *, write: bool = False) -> Verdict:
    p = _resolved(path)
    if is_protected(str(p)):
        return Verdict(BLOCK, f"{p.name} is a secret or system item, so I won't touch it.")
    home = Path.home().resolve()
    try:
        inside = home == p or home in p.parents
    except OSError:
        inside = False
    if not inside:
        return _needs_actions(Verdict(ASK, f"{p} is outside your home folder."))
    if write:
        return _needs_actions(Verdict(ASK, "That writes a file."))
    return Verdict(SAFE)


def check_fetch(url: str) -> Verdict:
    try:
        u = urlparse(str(url or "").strip())
    except ValueError:
        return Verdict(BLOCK, "That isn't a valid address.")
    if u.scheme not in ("http", "https"):
        return Verdict(BLOCK, "Only http and https links can be fetched.")
    host = (u.hostname or "").lower().strip(".")
    if not host:
        return Verdict(BLOCK, "That link has no host.")
    if _BAD_HOSTS.search(host) or host.endswith(".local"):
        return Verdict(BLOCK, "That points at this machine or your local network.")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None:
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
            return Verdict(BLOCK, "That points at a private or local address.")
        if ip == ipaddress.ip_address("169.254.169.254"):
            return Verdict(BLOCK, "That is the cloud metadata service.")
    if host in ("169.254.169.254", "metadata.google.internal", "metadata.google.com"):
        return Verdict(BLOCK, "That is a cloud metadata service.")
    return Verdict(SAFE)


def check_skill(text: str) -> Verdict:
    body = str(text or "")
    if len(body) > 80_000:
        return Verdict(BLOCK, "The skill file is too big to inspect safely.")
    for pattern, reason in _INJECTION:
        if pattern.search(body):
            return Verdict(BLOCK, reason)
    return Verdict(SAFE)


def check_offer(text: str) -> Verdict:
    """Screen a proposed plan/summary before it is shown as an offer."""
    body = str(text or "")
    for pattern, reason in _INJECTION:
        if pattern.search(body):
            return Verdict(BLOCK, reason)
    return Verdict(SAFE)


__all__ = [
    "ALLOW",
    "ASK",
    "BLOCK",
    "PROTECTED_PARTS",
    "SAFE",
    "Verdict",
    "allow_actions",
    "allow_app_control",
    "check_command",
    "check_fetch",
    "check_offer",
    "check_path",
    "check_skill",
    "is_protected",
]
