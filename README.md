# JAMES — Just A Modular Executive System

<p align="center">
  <img src="James.png" alt="JAMES" width="480">
</p>

> Status: **alpha**. JAMES is a local, desktop-first LLM assistant for people who want to experiment with agentic workflows. Do not give it unrestricted access to important data or production systems yet.

JAMES can work with files, documents, browser sessions, desktop controls, reminders, memory, and selected system information. It supports cloud LLM providers and OpenAI-compatible local endpoints such as Ollama. The desktop companion is called **PA** (Personal Assistant).

The project’s goal is simple: make a desktop agent that is useful, inspectable, and safe by default—not an assistant that silently takes control of a machine.

## What works today

- A desktop companion: an always-on-top character that follows the cursor,
  speaks, listens, and opens a control panel for chat, reminders, abilities
  and settings.
- One JAMES orb: a glassy, animated sphere with small/default sizes, notch
  mode, game mode, and pinning. Old character ids from previous builds resolve
  to the JAMES orb automatically.
- Text and voice interaction, with configurable STT/TTS providers, push-to-talk,
  wake word, and live conversation.
- Model selection in the Settings panel — pick provider and model from the
  catalog or type any id. Choices persist to your `.env`.
- OpenAI, Anthropic, Gemini, OpenRouter, Groq, Mistral, xAI (Grok), DeepSeek,
  Together, Cerebras, Cohere, and any OpenAI-compatible custom endpoint (Ollama,
  LM Studio, vLLM...).
- File, document, browser, memory, scheduling, and desktop-control tools.
- MCP discovery for configured servers.
- Local encrypted conversation-history storage and JSON/Markdown export.
- Named conversation sessions — start, switch, resume, and clear per-session
  chat history (in-loop commands: `/new`, `/sessions`, `/resume <name>`,
  `/clear`, `/export`, or `james --session <name>`).
- Wake-word support: `WAKE_ENGINE=always` (continuous listen),
  `porcupine` (low-power Picovoice), or `none`.
- **Full-duplex voice** (`DUPLEX_MODE`): simultaneous speak-and-listen with
  interruption (barge-in), wake-gated always-on sessions, and native
  speech-to-speech with local Haru-4B, Gemini Live, or OpenAI Realtime — or a fully local
  pipeline (VAD + faster-whisper + edge-tts streaming). Typed text stays
  first-class: you can interrupt or steer the conversation with the keyboard
  from the companion panel.
- A closed learning loop: skills forged in one session are re-surfaced when
  the same kind of request comes up again, conversation summaries persist to
  long-term memory for cross-session recall, and the marketplace can publish
  and re-install skills (`publish_skill`, `install_plugin`).
- Agentic quality features: plan-then-act (the model states a short plan
  before acting, with a corrective nudge when it forgets), self-correction
  (tool errors are classified as transient/permanent — rate limits and
  timeouts are retried once automatically, failures surface with recovery
  hints), parallel tool calls (independent calls run concurrently while
  stateful browser/desktop tools stay serial), and mid-task context
  compaction (long conversations are summarized to fit the model's window).
- Richer web tools: main-content extraction (navigation, ads and sidebars
  stripped), multi-engine search (Tavily/Brave when keys are set, DuckDuckGo
  fallback), link discovery, and automatic headless-browser rendering for
  JavaScript-only pages.
- Multimodal input across providers: attach images to any turn for OpenAI,
  Anthropic, and Gemini vision models.
- **One-click integrations** (Settings → Connections): a curated catalog of
  default MCP servers — filesystem, fetch, browser automation (Playwright),
  GitHub, Slack, Notion, Gmail, sequential thinking — toggled live without a
  restart; their tools appear in the registry instantly.
- **Windows app automation**: drive the user's real Office applications over
  COM — read/send Outlook email, create calendar events, read/write Excel
  cells (live Excel or openpyxl), extract Word text, build PowerPoint decks —
  plus desktop notifications (`notify`).
- **Recipes** — persisted multi-step automations with a schedule
  (`daily 09:00`, `hourly`, `every N minutes`). Ask JAMES in plain language
  ("every morning summarize my emails and notify me") and it composes the
  tool steps itself, saves the recipe, and runs it in the background.
- **Messaging gateway**: bridge Telegram, WhatsApp (Twilio), Discord and
  Slack to the same agent core (`james --gateway`). Messages from any chat
  become agent turns; replies return to the same chat, and the agent can
  push messages proactively with `send_message`.
- **Cloud plugin registry**: the marketplace syncs a GitHub-hosted catalog
  (`update_marketplace` or the Integrations page). Remote plugins still
  require an Ed25519 signature before they can run.
- Optional offline mode that blocks non-loopback network egress.
- A PyQt5 companion panel with Home, Chats, Reminders, Abilities and Settings
  pages: chat threads, scheduled background jobs, agents, skills, connections,
  memory, focus mode, morning brief, diagnostics, updates and a first-run
  setup wizard.
- Safe-by-default actions: file edits, commands and app control each have their
  own switch, dangerous calls still ask for approval, and a dry-run mode shows
  what would happen without changing anything.
- PA's data lives under `~/PA` (override with `PA_HOME`): `Data/` for memory,
  jobs, chats, agents and settings, `Skills/` for `SKILL.md` files. API keys
  stay in JAMES's `.env`.

## Install

You only need two things: **Python 3.10+** and **Git**. Install them once, then
run one command. The installer downloads everything else for you.

### Windows

1. Install Python from <https://www.python.org/downloads/> — tick **Add
   python.exe to PATH**.
2. Install Git from <https://git-scm.com/download/win>.
3. Open **PowerShell** (Start → type `PowerShell`) and paste:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://raw.githubusercontent.com/Krish-1507/JAMES_Agent/main/install.ps1 | iex"
```

### macOS / Linux

Open Terminal and paste:

```bash
curl -fsSL https://raw.githubusercontent.com/Krish-1507/JAMES_Agent/main/install.sh | bash
```

The installer puts JAMES in `~/james`, adds the `james` command, creates a
shortcut, and opens the setup window once. In setup, choose your provider and
model, add a Fish Audio/OpenRouter key if you want the default voice, then
finish. Keys are saved to `.env` (chmod 600); they are never written to PA's
settings.

Then launch it any time:

```bash
james
```

If the terminal says `james` is not found, close it and open a new one.

### Prefer a download? (no Git needed)

1. Download the ZIP: <https://github.com/Krish-1507/JAMES_Agent/archive/refs/heads/main.zip>
2. Extract it.
3. **Windows:** right-click `install.ps1` → **Run with PowerShell**. If Windows
   blocks it, open PowerShell in that folder and run
   `powershell -ExecutionPolicy Bypass -File install.ps1`.
4. **macOS / Linux:** open Terminal in that folder and run `bash install.sh`.

### Manual install (developers)

```bash
git clone https://github.com/Krish-1507/JAMES_Agent.git
cd JAMES_Agent
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -e ".[ui,mcp,voice]"
james
```

Setup runs on first launch and configures the model, voice providers and
safety switches. It does not reopen once finished; change anything later from
Settings. `james --setup` re-opens the setup window at any time. `james --check` prints
the active provider and whether a key is configured, and `james doctor` runs
environment checks.

### Using PA

PA is the desktop companion. The JAMES orb sits above other windows and follows
the cursor; click it to open the panel. Ask by voice
(push-to-talk or wake word) or type in the chat tab. The panel also manages
reminders, scheduled background jobs, agents, skills, connections, memory,
focus sessions and settings. Right-click the tray icon for quick actions; drag
the character to move it, or pin it from Settings.

### Choosing a model

- Open **Settings → Provider/Model** and pick any `provider:model` from the
  catalog; JAMES applies it immediately without a restart. `custom` lets you
  type any id (Ollama, LM Studio, vLLM...).
- Your choice is written back to `.env` (`LLM_PROVIDER`, `LLM_MODEL`) so it
  sticks across sessions. The `--provider` / `--model` flags override the
  current selection for a single run.

For a local Ollama-compatible endpoint:

```dotenv
LLM_PROVIDER=custom
LLM_MODEL=llama3.1
CUSTOM_BASE_URL=http://localhost:11434/v1
CUSTOM_API_KEY=ollama
VOICE_ENABLED=false
```

Before enabling extra capabilities, run:

```bash
james doctor
python -m pytest -q
```

## Voice (speech-to-speech)

The default pipeline is a full speech loop: microphone -> STT -> LLM -> TTS ->
speaker, with wake-word control. Out of the box it uses Fish Audio through
OpenRouter for both listening and speaking:

```dotenv
VOICE_ENABLED=true
OPENROUTER_API_KEY=sk-or-...
STT_PROVIDER=fish
TTS_PROVIDER=fish
FISH_STT_MODEL=fish-audio/transcribe-2-pro:free
FISH_TTS_MODEL=fish-audio/s3-pro:free
FISH_VOICE=
```

- **TTS**: `fish` (default, natural), `edge` (free, human-like, no key),
  `pyttsx3` (offline system voices), or premium `openai` / `elevenlabs`.
- **STT**: `fish` (default), `whisper_local` (offline), `whisper_api`, `google`.
- Fish needs an OpenRouter key; without one JAMES falls back to typed input /
  Edge / Pyttsx3 so it still starts and works.
- Toggle voice in **Settings -> Voice**; all voice/model/duplex settings are
  written to `.env` from the panel. Fish transcription can take several
  seconds, so local Whisper remains a good low-latency fallback.

```bash
pip install -e ".[voice]"   # installs whisper + edge-tts + pyttsx3 + pyaudio
```

## Full-duplex voice (speak and listen at once)

Instead of a strict "talk → wait → listen" loop, JAMES can keep a live session
open: you speak when you want, interrupt mid-answer, and JAMES responds while
you are still talking. Set `DUPLEX_MODE` to one of:

| Mode | Engine | Requires |
|---|---|---|
| `off` | Turn-based loop (default) | none |
| `auto` | Best available engine | Any configured engine |
| `haru` | Haru-4B local speech-to-speech, continuous and full-duplex | `pip install haru-speech`, ~12 GB NVIDIA GPU |
| `gemini_live` | Gemini Live API: speech-to-speech, server VAD, function calling | `GEMINI_API_KEY` |
| `openai_realtime` | OpenAI Realtime API: speech-to-speech over WebSocket, barge-in | `OPENAI_API_KEY` |
| `local` | VAD + faster-whisper + edge-tts streaming, mic-level barge-in | `ffmpeg` on PATH |

`auto` picks the first available of `gemini_live` -> `openai_realtime` -> `haru`
-> `local`. Haru is a research dialogue model, not a tool agent: it does not use
the JAMES tool registry, so use `local` or a cloud engine when you need tools.

```dotenv
DUPLEX_MODE=auto
WAKE_ENGINE=always            # always | none | porcupine
HARU_MODEL=higurashi-ai/Haru-4B
HARU_DEVICE=auto
HARU_CODEC_BACKEND=auto
HARU_REFERENCE=                # optional 3-180 s voice clip
DUPLEX_IDLE_TIMEOUT=30        # seconds of quiet before the session closes
VAD_THRESHOLD=0.02            # speech sensitivity (0..1 RMS)
BARGE_IN_THRESHOLD=0.03       # how loudly you must speak to interrupt
STREAMING_STT_MODEL=small     # faster-whisper model for the local engine
DUPLEX_EDGE_VOICE=en-US-AriaNeural
GEMINI_LIVE_VOICE=Puck
GEMINI_LIVE_MODEL=gemini-2.0-flash-live-001
OPENAI_REALTIME_VOICE=alloy
OPENAI_REALTIME_MODEL=gpt-4o-realtime-preview
```

Duplex sessions are **wake-gated** except Haru, which runs continuously:
the controller sits idle until the wake word, opens a session on wake, and
returns to idle after the idle timeout or a spoken exit — so the mic is not continuously transcribed. The companion shows
the live state (idle / listening / transcribing / thinking / speaking),
a mic level meter, and controls for mute, interrupt, and voice-only mode;
typed text routes into the live session at any moment.

Local streaming STT uses faster-whisper when installed (`[voice]` extra now
ships it) and falls back to openai-whisper. The local engine's function
calling goes through the normal gated, audited `ToolRegistry`; cloud sessions
use their native tool-calling protocol with the same registry as the executor.

> Duplex mode needs `VOICE_ENABLED=true`. Non-Haru sessions need a wake engine
> other than `none` to stay always-available; with `WAKE_ENGINE=none` they
> activate immediately. Haru always runs continuously and skips the wake gate.
> Local/cloud voice interactions run the full agent loop, so dangerous actions
> still require confirmation exactly as they do for typed messages.

## Safety model

JAMES starts in `standard` mode. In that mode, system-mutating tools are blocked. `full` mode enables them, but they remain subject to confirmation and configured permissions.

```dotenv
JAMES_MODE=standard
CONFIRM_DANGEROUS_ACTIONS=true
DRY_RUN=false
AUTO_SKILL=false
ENABLE_TRUSTED_EXTERNAL_PLUGINS=false
```

- Dangerous calls require confirmation; non-interactive contexts deny them by default.
- The companion shows a deny-by-default approval dialog with redacted arguments for every dangerous call.
- `run_shell_command` and scheduled commands use a small read-only command policy. Arbitrary interpreter flags and mutating utilities are rejected.
- Agent-controlled paths are bounded to `WORKSPACE_DIR`; deletion uses recoverable workspace trash.
- Shell, scheduled command, deletion, and plugin execution runs in spawned workers with timeouts.
- Audit entries are HMAC-signed with a random per-workspace key, created on first use. Set `JAMES_AUDIT_HMAC_KEY` to manage the key yourself.
- Conversation history uses authenticated Fernet encryption with a random per-workspace key. Set `JAMES_HISTORY_KEY` to manage that key yourself.
- TTS playback never invokes a shell, and audio files use secure temporary-file creation.
- `OFFLINE_MODE=true` blocks non-loopback network access. Pair it with a local model for a local-only workflow.

Read the complete security guidance in [docs/security.md](docs/security.md).

### Important limitations

JAMES is **not** a hardened OS sandbox. Spawned workers reduce blast radius but are not containers or virtual machines. Treat LLM output, MCP servers, and third-party software as untrusted; enterprise policy management remains future work.

## Tools and capabilities

| Area | Examples |
|---|---|
| Files | Read, write, search, copy, move, rename, and inspect directories |
| Reading | Extract text from PDFs, Word/PPT/Excel/CSV/ODS documents, transcribe audio (Whisper), describe images with a vision model, unpack zip/tar archives |
| Documents | Create Word, PowerPoint, and PDF files |
| Compute | Safe, AST-allowlisted arithmetic (`calculate` — no variables, imports, or attributes) |
| Browser | Navigate, click, type, extract text, screenshots, health checks |
| Desktop | Screenshots, keyboard and pointer automation, vision-assisted computer use |
| Memory | Local recall and persistent memory facts |
| Scheduling | Reminders and tightly restricted scheduled read-only commands |
| Integrations | Configured MCP servers and web tools: multi-engine search (Tavily/Brave/DuckDuckGo), main-content extraction, link discovery, JS-page rendering |
| Voice | Offline and hosted STT/TTS providers |

Use `help` in JAMES to inspect tools enabled in the current configuration.

## Plugins and Skill Forge

The [Plugin SDK](docs/plugins.md) (`james.sdk`) is the documented way to write
extensions. There are two intentionally different extension models:

1. **Generated skills** are constrained, pure `@tool` functions. They are parsed, reject imports/reflection/attribute access/loops, and are revalidated before loading. They carry a machine-readable manifest and are suitable for small deterministic transformations—not arbitrary automation.
2. **Trusted external plugins** are ordinary Python and can execute arbitrary code. They are disabled by default. Enable them only after reviewing their source:

   ```dotenv
   ENABLE_TRUSTED_EXTERNAL_PLUGINS=true
   ```

Scaffold a valid, manifest-carrying plugin with:

```bash
james --new-tool hello
```

Skills can be published to the local marketplace and reinstalled later.
Automatic skill generation is off by default. Enable `AUTO_SKILL=true` only if you understand the constraint model and have reviewed the generated skill workflow.

## Evaluation and benchmarks

JAMES ships a GAIA benchmark harness in `james/evaluation/` that scores the
agent with a faithful port of the official answer matcher (quasi-exact match,
number/percent closeness), isolates every task in a fresh subprocess worker
with a hard timeout, and records per-task `tool_calls`/`iterations` plus
level-stratified pass rates. Eval runs use the upgraded agent loop (plan-then-
act, transient-error retries, parallel tool calls, context compaction) pinned
to a single model per run, and persist results after every task so a crashed
or killed suite never loses completed work.

```bash
python -m james --eval smoke                                        # offline pipeline check (no API key)
python -m james --eval gaia --download-gaia --eval-limit 10         # cheap real run
python -m james --eval gaia                                         # full 166-task validation split
```

Requires `pip install -e ".[docs]"` (pypdf, openpyxl, python-docx, python-pptx,
odfpy, pyarrow) and a gated GAIA download: accept the terms at
[huggingface.co/datasets/gaia-benchmark/GAIA](https://huggingface.co/datasets/gaia-benchmark/GAIA)
and set `HF_TOKEN`. Results land in `workspace/evaluations/gaia_report_*.json`
and are tracked in [docs/BENCHMARKS.md](docs/BENCHMARKS.md), which the nightly
`Eval` workflow (`.github/workflows/eval.yml`) updates automatically.

## Configuration

Copy `.env.example` to `.env`; it documents every supported setting. The most useful controls are:

```dotenv
LLM_PROVIDER=openai
LLM_MODEL=gpt-4o-mini
OPENAI_API_KEY=...

JAMES_MODE=standard
CONFIRM_DANGEROUS_ACTIONS=true
DRY_RUN=true
ALLOWED_TOOLS=read_file,list_directory,web_search
DENIED_TOOLS=run_shell_command,delete_file

OFFLINE_MODE=false
VOICE_ENABLED=false
```

`ALLOWED_TOOLS` is an allowlist. If it is populated, tools outside it are denied.

Optional web-search keys improve `web_search` results (engine=`auto` picks
Tavily, then Brave, then DuckDuckGo):

```dotenv
TAVILY_API_KEY=...
BRAVE_API_KEY=...
```

## Architecture

```text
input (text / voice / UI)
  → Assistant
  → Agent loop
  → ToolRegistry
  → configured tools and providers
  → audited result / reply
```

Core modules:

- `james/core/agent.py` — LLM tool-call loop: plan-then-act, transient-error
  retries, parallel tool calls, context compaction, and confirmation handling.
- `james/tools/web_tools.py` — multi-engine search, main-content extraction,
  link discovery, and JS-page rendering.
- `james/tools/registry.py` — tool registration, permissions, rate limit, audit trail, plugin boundary.
- `james/core/command_policy.py` — shell-free read-only command policy.
- `james/tools/forge_tools.py` — constrained generated-skill runtime.
- `james/core/assistant.py` — orchestration, encrypted history, and `switch_model` (live provider/agent rebuild).
- `james/core/guard.py` — offline egress guard.
- `james/pa/` — the companion: settings, memory, jobs, skills, safety,
  background agents, cards, pointing, charts, focus and self-improvement.
- `james/pa/ui/` — the PyQt5 desktop UI: JAMES orb, control panel,
  draw overlay, cards, list window, ask bar, tray, setup wizard, and app wiring.
- `james/ui/__init__.py` — `run_ui` entry point that launches the companion.
- `james/ui/server.py` — the FastAPI sidecar (kept for tests and future
  integrations): JSON API, SSE events, and static assets.
- `james/voice/duplex.py` — full-duplex voice: VAD, wake gate, and the
  `DuplexController` state machine behind the Haru-4B / Gemini Live / OpenAI Realtime /
  local streaming engines (see the full-duplex voice section above).
- `james/llm/catalog.py` — the shared provider/model catalog used by the companion Settings panel and setup.
- `james/sdk/` — the plugin authoring SDK (manifest, validation, scaffolding).

## Roadmap to v1

JAMES is in **alpha** and should not be treated as production software yet.
The promotion-readiness checklist below is **complete**; the remaining gaps
before JAMES can be recommended to general users are listed in the next section.

### Promotion-readiness checklist (done)

### Safety (highest priority)
- [x] **Explicit GUI approval prompts for dangerous calls.** One-time approvals are deny-by-default and redact sensitive arguments.
- [x] **Process isolation for high-risk tool execution.** Shell, scheduled command, recoverable deletion, and plugin calls use spawned workers with hard timeouts. Container/VM isolation remains optional future defense in depth.
- [x] **Workspace-scoped filesystem permissions.** Canonical path checks reject traversal, absolute escapes, and symlink escapes.

### Release engineering
- [x] **Signed release artifacts.** Tag builds are signed through Sigstore using GitHub OIDC and attached to releases. CI currently covers Windows and Linux; macOS coverage remains planned.
- [x] **Dependency/security scanning.** `pip-audit`, Bandit, and CodeQL run in the security workflow. Bandit now runs clean with no suppressions or baseline.

### Plugin & marketplace trust
- [x] **Plugin signing + dependency metadata.** Manifests support Ed25519 signatures, content digests, key IDs, dependencies, and cycle/missing-dependency rejection.

### Usability & recovery
- [x] **Guided onboarding and clearer recovery/undo behavior.** Desktop empty states guide setup, and recoverable deletion includes a dedicated Recovery view.

### Remaining before general release
- [ ] **Published benchmark results.** The GAIA harness, isolated worker, and
      Level-1 reading/compute tools are in; CI runs the offline smoke suite
      nightly, executes a GAIA validation subset when an `OPENAI_API_KEY` is
      configured, and auto-publishes runs to `docs/BENCHMARKS.md`. Real model
      results will fill the table as runs land.
- [ ] **Broader automated test coverage.** The suite exercises every security boundary
      (egress guard, worker isolation, agent confirmation, skill runtime, plugin
      signing), the core agent/assistant paths, the full-duplex voice stack
      (VAD, controller, all three session engines, and streaming-TTS barge-in),
      and all Phase-4 surfaces (integrations, recipes, gateway, Office tools,
      cloud plugin registry). UI, browser, and document tools still have thin
      coverage. Target ≥80% on security-critical modules before recommending
      JAMES to non-technical users.
- [ ] **macOS signed artifacts.** The test matrix now covers macOS (Ubuntu +
      Windows + macOS across Python 3.10-3.12); OIDC-signed release artifacts
      still build on Linux only, which is fine because the wheel is a pure-Python
      `py3-none-any` build shared by all platforms.
- [ ] **Enterprise policy management.** Centralized allow/deny and audit policy is
      explicitly future work; single-user `.env` configuration remains the model.
- [ ] **Container/VM isolation.** Spawned workers are process isolation, not a
      sandbox boundary; container or VM execution remains optional defense in depth.

The near-term product focus is a trustworthy desktop workflow: organize a bounded workspace, summarize local documents, and produce a reviewable result—with the user in control throughout.

## Contributing

Contributions are welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md), run the full test suite, and include tests for behavior changes—especially anything involving permissions, files, processes, plugins, or network access.

## License

MIT. See [LICENSE](LICENSE).
