# JAMES documentation

<p align="center">
  <img src="https://raw.githubusercontent.com/Krish-1507/JAMES_Agent/main/James.png" alt="JAMES" width="480">
</p>

JAMES is an alpha-stage, desktop-first LLM assistant. It is designed for experimentation with local workflows—not unattended access to important systems.

## Start safely

1. Run the one-command installer from the
   [README](https://github.com/Krish-1507/JAMES_Agent#install). It creates the
   virtualenv, installs dependencies, and opens PA's setup window.
2. In setup, pick a look (the orb is default), choose provider and model, and
   paste your API key.
3. Keep `JAMES_MODE=standard` and `CONFIRM_DANGEROUS_ACTIONS=true`.
4. Run `james --check` and `james doctor`, then start `james` and only enable
   the tools you need.

The repository [README](https://github.com/Krish-1507/JAMES_Agent#readme) contains installation, provider, configuration, and roadmap guidance.

## Documentation

- [Architecture](architecture.md)
- [Writing plugins with the SDK](plugins.md)
- [Security model and threat boundaries](security.md)
- [Benchmarks and evaluation harness](BENCHMARKS.md)
- [Contributing](https://github.com/Krish-1507/JAMES_Agent/blob/main/CONTRIBUTING.md)

## Project status

JAMES currently supports LLM tool calling, local files and documents, configured MCP servers, browser and desktop automation, turn-based and full-duplex voice (Gemini Live / OpenAI Realtime / fully local streaming), memory, encrypted history, optional offline operation, a constrained Skill Forge, and a documented plugin SDK (`james.sdk`). The agent loop plans before acting, retries transient tool errors, runs independent tool calls in parallel, and compacts long contexts; web tools offer multi-engine search, main-content extraction, and JS-page rendering.

Phase-4 automation and scale work adds:

- **One-click MCP integrations** — a curated catalog of default MCP servers
  (filesystem, fetch, browser automation, GitHub, Slack, Notion, Gmail,
  sequential thinking) toggled from the companion's Connections page, writing
  `mcp.json` and hot-reloading tools into the running registry.
- **Windows app automation** — drive the real Microsoft Office applications
  via COM (Outlook email/calendar, Excel cells, Word text, PowerPoint decks)
  with openpyxl/python-docx fallbacks on other platforms, plus desktop
  notifications.
- **Recipes** — persisted multi-step automations (`daily 09:00`, `hourly`,
  `every N minutes`) run through the gated tool registry, composed by the LLM
  from plain language ("every morning summarize my emails and notify me").
- **Messaging gateway** — Telegram, WhatsApp (Twilio), Discord and Slack
  bridged to the same agent core (`james --gateway`); inbound messages become
  turns and replies return to the originating chat, with a `send_message`
  tool for proactive pushes.
- **Cloud plugin registry** — the marketplace syncs a GitHub-hosted catalog
  (`MARKETPLACE_URL`); remote plugins still require Ed25519 signatures.

### Promotion readiness

JAMES is **alpha**. The current hardening baseline includes explicit desktop approvals, workspace-scoped paths, spawned-process workers for high-risk tools and plugins, signed plugin metadata, recoverable deletion, SCA/SAST, and OIDC-signed release artifacts. Remaining promotion work is tracked in the [README roadmap](https://github.com/Krish-1507/JAMES_Agent#roadmap-to-v1).

## Interfaces and model selection

- **Desktop companion** (`james`): a PyQt5 pet + control panel with looks,
  chat, reminders, scheduled jobs, background agents, skills, connections,
  memory, focus mode, morning brief, draw overlay and cards, settings, and a
  first-run setup wizard.
- **Messaging gateway** (`james --gateway`): run the agent headless and
  bridge Telegram, WhatsApp (Twilio webhook on `/api/gateway/whatsapp`),
  Discord and Slack. Messages become turns; replies go back to the same chat.
- **Voice**: turn-based speech-to-speech by default, or full-duplex
  (`DUPLEX_MODE=gemini_live|openai_realtime|local|auto`) with wake-gated
  sessions, interruption, and barge-in. See the README
  [full-duplex voice section](https://github.com/Krish-1507/JAMES_Agent#full-duplex-voice-speak-and-listen-at-once).
- **Model selection** lives in **Settings → Provider/Model**; the choice
  applies immediately and persists to `.env` via the shared catalog in
  `james/llm/catalog.py`.
