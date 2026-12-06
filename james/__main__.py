"""Entry point: `james` launches the desktop companion."""

from __future__ import annotations

import argparse
import json
import sys

from . import __version__
from .config import settings
from .core.assistant import Assistant

PROVIDER_HELP = (
    "openai|anthropic|gemini|openrouter|groq|mistral|xai|deepseek|together|cerebras|cohere|custom"
)


def _banner() -> str:
    return r"""
     _   _    __  __ _____ ____
    | | / \  |  \/  | ____/ ___|
 _  | |/ _ \ | |\/| |  _| \___ \
| |_| / ___ \| |  | | |___ ___) |
 \___/_/   \_\_|  |_|_____|____/
"""


def print_banner() -> None:
    print(_banner(), flush=True)


def _ui_available() -> bool:
    try:
        import PyQt5  # noqa: F401

        return True
    except Exception:
        return False


def _launch_desktop(show_setup: bool | None = None) -> int:
    from james.ui import run_ui

    return run_ui(show_setup=show_setup)


def _scaffold_tool(name: str) -> int:
    from james.sdk import create_plugin

    try:
        path = create_plugin(name)
    except FileExistsError as exc:
        print(f"[!] {exc}")
        return 1
    print(f"[+] Created plugin scaffold at {path}")
    print("    Edit it, then run: james --check")
    return 0


def _run_diagnostics() -> int:
    from james.core.doctor import run_diagnostics

    text = run_diagnostics()
    try:
        print(text)
    except UnicodeEncodeError:
        sys.stdout.buffer.write(text.encode("utf-8", "replace"))
    return 0


def _run_gaia_eval(args) -> int:
    """Run the GAIA validation harness. Returns the process exit code."""
    from pathlib import Path

    from james.evaluation.gaia import (
        download_gaia,
        load_gaia_metadata,
        run_gaia_suite,
    )

    eval_dir: Path | None = Path(args.eval_dir) if args.eval_dir else None
    if eval_dir is not None and not (eval_dir / "metadata.jsonl").exists():
        alt = eval_dir / "2023" / "validation" / "metadata.jsonl"
        if not alt.exists():
            print(f"[!] No metadata.jsonl found under {eval_dir}")
            return 2

    if eval_dir is None:
        if not args.download_gaia:
            print(
                "[!] No GAIA dataset found. Either pass --eval-dir <folder> pointing at a\n"
                "    GAIA validation folder (containing metadata.jsonl), or add\n"
                "    --download-gaia to fetch the public validation set first."
            )
            return 2
        eval_dir = download_gaia(
            settings.assistant.workspace_dir / "eval_data",
            limit=args.eval_limit or 0,
        )
        print(f"[+] GAIA validation set downloaded to {eval_dir}")

    tasks = load_gaia_metadata(eval_dir)
    if args.eval_level:
        tasks = [t for t in tasks if t.level == args.eval_level]
    if args.eval_limit:
        tasks = tasks[: args.eval_limit]
    if not tasks:
        print("[!] No GAIA tasks loaded from the dataset folder.")
        return 2

    print(f"[+] Running {len(tasks)} GAIA validation tasks…")
    report = run_gaia_suite(tasks, max_iterations=args.eval_iterations)
    print(
        f"[+] PASS {report['passed']}/{report['total']} "
        f"({report['pass_rate']:.1%}) — avg {report['avg_iterations']} "
        f"iterations, {report['avg_tool_calls']} tool calls per task"
    )
    for level, stats in sorted(report["by_level"].items()):
        print(f"    Level {level}: {stats['passed']}/{stats['total']} ({stats['pass_rate']:.1%})")
    print(json.dumps(report, indent=2))
    if report["total"] > 0 and report["passed"] == 0:
        print("[!] Eval failed: zero tasks passed.")
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="james",
        description="JAMES — your open-source, voice-first desktop companion.\n\n"
        "No arguments launches the companion.",
    )
    parser.add_argument("--version", action="version", version=f"james {__version__}")
    parser.add_argument(
        "--ui", action="store_true", help="Launch the desktop companion (the default)."
    )
    parser.add_argument("--provider", help=f"Override LLM_PROVIDER ({PROVIDER_HELP}).")
    parser.add_argument("--model", help="Override the model id.")
    parser.add_argument("--check", action="store_true", help="Validate configuration and exit.")
    parser.add_argument(
        "--new-tool", metavar="NAME", help="Scaffold a new plugin tool file in ./plugins/."
    )
    parser.add_argument("--eval", metavar="SUITE", help="Run a benchmark suite: gaia or smoke.")
    parser.add_argument(
        "--eval-dir",
        metavar="DIR",
        help="Path to a local GAIA validation folder containing metadata.jsonl.",
    )
    parser.add_argument(
        "--eval-limit",
        metavar="N",
        type=int,
        help="Run only the first N tasks (cheap smoke runs / CI).",
    )
    parser.add_argument(
        "--eval-iterations",
        metavar="N",
        type=int,
        default=20,
        help="Max agent iterations per task (default 20; lower saves tokens).",
    )
    parser.add_argument(
        "--eval-level",
        metavar="N",
        type=int,
        choices=[1, 2, 3],
        help="Only run tasks of this difficulty level (1-3).",
    )
    parser.add_argument(
        "--download-gaia",
        action="store_true",
        help="Download the public GAIA validation set before evaluating.",
    )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="Privacy mode: block ALL non-local network egress (audited).",
    )
    parser.add_argument(
        "--update-check",
        action="store_true",
        help="Check GitHub for a newer release and exit (0 up-to-date, 1 update available, 2 error).",
    )
    parser.add_argument(
        "--update",
        action="store_true",
        help="Apply the latest release (pip upgrade, or print the installer download URL).",
    )
    parser.add_argument(
        "--gateway",
        action="store_true",
        help="Headless messaging-gateway mode: bridge Telegram/WhatsApp/Discord/Slack to the agent.",
    )
    parser.add_argument(
        "--doctor", action="store_true", help="Run self-diagnostic checks and exit."
    )
    parser.add_argument(
        "--setup", action="store_true", help="Run the interactive first-run setup wizard."
    )
    parser.add_argument(
        "--session", metavar="NAME", help="Start or resume a named conversation session."
    )
    parser.add_argument("command", nargs="?", help="Optional command: 'doctor'.")
    args = parser.parse_args(argv)

    if args.new_tool:
        return _scaffold_tool(args.new_tool)

    if args.setup:
        if _ui_available():
            return _launch_desktop(show_setup=True)
        from .onboarding import setup_cmd

        return setup_cmd()

    if args.doctor or args.command == "doctor":
        return _run_diagnostics()

    if args.provider:
        settings.llm.provider = args.provider.lower()
    if args.model:
        settings.llm.model = args.model
    if args.gateway:
        settings.voice.enabled = False
        settings.voice.stt_provider = "none"
        settings.gateway.enabled = True

    if args.eval:
        from james.evaluation import Evaluator

        suite_name = args.eval.lower()
        if suite_name == "gaia":
            return _run_gaia_eval(args)
        if suite_name == "smoke":
            # Offline pipeline smoke test: no API key, deterministic fake agent.
            from dataclasses import asdict

            evaluator = Evaluator()
            tasks = [
                {"description": "What is 2 + 2?", "metadata": {"answer": "4"}},
                {"description": "Capital of France?", "metadata": {"answer": "Paris"}},
            ]
            results = []

            def _fake_agent(description: str, **kw):
                answer = next(
                    (t["metadata"]["answer"] for t in tasks if t["description"] == description),
                    "",
                )
                return (answer, {"tool_calls": 2, "iterations": 1})

            for task in tasks:
                results.append(
                    evaluator.run_task(task["description"], _fake_agent, metadata=task["metadata"])
                )
            summary = evaluator.summary()
            summary["results"] = [asdict(r) for r in results]
            print(json.dumps(summary, indent=2))
            if summary["failed"]:
                print(f"[!] Smoke suite failed: {summary['failed']}/{summary['total']} tasks.")
                return 1
            return 0
        print(f"[!] Unknown suite: {args.eval}. Available suites: gaia, smoke")
        return 2

    if args.update_check or args.update:
        from .updater import apply_update, check_for_updates

        result = apply_update() if args.update else check_for_updates()
        if not result.get("ok"):
            print(f"[!] {result.get('error', 'update check failed')}")
            return 2
        if result.get("up_to_date"):
            print(f"[+] JAMES is up to date (v{__version__}).")
            return 0
        print(f"[+] JAMES {result.get('latest_version')} is available (you have v{__version__}).")
        print(f"    {result.get('message', '')}")
        print(f"    Release notes: {result.get('release_url', '')}")
        return 1

    if args.check:
        print_banner()
        keys = {
            "provider": settings.llm.provider,
            "model": settings.llm.model,
            "voice_enabled": settings.voice.enabled,
            "stt": settings.voice.stt_provider,
            "tts": settings.voice.tts_provider,
            "workspace": str(settings.assistant.workspace_dir),
            "api_key_set": bool(settings.llm.api_key),
        }
        for k, v in keys.items():
            print(f"  {k:>14}: {v}")
        if not keys["api_key_set"]:
            print(
                "\n[!] No API key set for the selected provider. Copy .env.example to .env and fill it in."
            )
        return 0

    if args.offline:
        settings.assistant.offline_mode = True
    if settings.assistant.offline_mode:
        from .core.guard import install_offline_guard

        install_offline_guard()

    if args.gateway:
        import time

        from .core.recipes import recipe_engine
        from .core.scheduler import scheduler

        assistant = Assistant(session=args.session)
        channels = (
            ", ".join(c.name for c in assistant.gateway.channels) if assistant.gateway else ""
        )
        if not channels:
            print("[!] Gateway mode enabled but no channel is configured.")
            print("    Add TELEGRAM_BOT_TOKEN, DISCORD_BOT_TOKEN, SLACK_APP_TOKEN/SLACK_BOT_TOKEN,")
            print("    or TWILIO_* keys to your .env and try again.")
            return 1
        print(f"[+] Messaging gateway live: {channels}")
        print("    Send a message from any connected app — replies come back to that chat.")
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            print("\nGateway stopped.")
            return 0
        finally:
            assistant.gateway.stop()
            recipe_engine.stop()
            scheduler.stop()

    if not _ui_available():
        print(
            "\n[!] The desktop companion needs PyQt5, which is not installed.\n"
            "    Install it with:  pip install 'james-assistant[ui]'\n"
            "    Then run `james` again.\n"
        )
        return 1

    if not settings.llm.api_key:
        print(
            "[!] No API key configured yet — the companion will open, finish setup there."
        )

    return _launch_desktop()


if __name__ == "__main__":
    sys.exit(main())
