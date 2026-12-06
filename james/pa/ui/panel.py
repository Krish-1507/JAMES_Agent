"""The companion panel: chat, reminders, abilities and settings in one card."""

from __future__ import annotations

from datetime import datetime

from PyQt5.QtCore import Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt5.QtGui import QDesktopServices, QFont
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QTabWidget,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from ..agent import agent_store
from ..config import load_settings, pa_home, update
from ..connections import connection_store
from ..diagnostics import write_report
from ..jobs import AGENT_TYPES, job_store
from ..looks import get_look
from ..memory import memory_store
from ..models import (
    LOCAL_RUNTIMES,
    catalog,
    choose_main_model,
    discover_models,
    james_settings,
    save_api_key,
    save_env_values,
    save_voice_config,
)
from ..skills import list_skills, read_skill, save_skill
from ..store import fmt_when, now_ms
from ..updates import check as check_updates
from ..voice import STT_PROVIDERS, TTS_PROVIDERS
from .theme import ACCENT, BG_2, LINE, MUTED, TEAL, app_font

PAGES = ["Home", "Chats", "Reminders", "Abilities", "Settings"]


class ChatWorker(QThread):
    done = pyqtSignal(str)
    failed = pyqtSignal(str)

    def __init__(self, companion, text: str, parent=None):
        super().__init__(parent)
        self.companion = companion
        self.text = text

    def run(self) -> None:
        try:
            reply = self.companion.chat(self.text)
            self.done.emit(reply)
        except Exception as exc:
            self.failed.emit(str(exc))


class PanelWindow(QWidget):
    talk_requested = pyqtSignal()
    quit_requested = pyqtSignal()
    open_list_requested = pyqtSignal()
    settings_saved = pyqtSignal()

    def __init__(self, companion):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool)
        self.companion = companion
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowTitle("PA")
        self._building = True
        self._worker: ChatWorker | None = None
        self._build()
        self.resize(468, 700)
        self.refresh_all()
        self._building = False

    # ---- shell -----------------------------------------------------------
    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame = QFrame()
        frame.setObjectName("panel")
        outer.addWidget(frame)
        root = QHBoxLayout(frame)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        self.nav = QListWidget()
        self.nav.setFixedWidth(104)
        self.nav.setFont(app_font(10))
        for name in PAGES:
            self.nav.addItem(name)
        self.nav.currentRowChanged.connect(self._show_page)
        root.addWidget(self.nav)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(8)

        top = QHBoxLayout()
        self.heading = QLabel("Home")
        self.heading.setObjectName("title")
        self.status_pill = QLabel("ready")
        self.status_pill.setObjectName("pill")
        close_btn = QPushButton("Hide")
        close_btn.setFixedHeight(28)
        close_btn.clicked.connect(self.hide)
        quit_btn = QPushButton("Quit")
        quit_btn.setObjectName("danger")
        quit_btn.setFixedHeight(28)
        quit_btn.clicked.connect(self.quit_requested.emit)
        top.addWidget(self.heading)
        top.addWidget(self.status_pill)
        top.addStretch(1)
        top.addWidget(close_btn)
        top.addWidget(quit_btn)
        right.addLayout(top)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_home())
        self.stack.addWidget(self._build_chats())
        self.stack.addWidget(self._build_reminders())
        self.stack.addWidget(self._build_abilities())
        self.stack.addWidget(self._build_settings())
        right.addWidget(self.stack, 1)
        root.addLayout(right, 1)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh_live)
        self.timer.start(4000)

    def _show_page(self, row: int) -> None:
        if row < 0:
            return
        self.stack.setCurrentIndex(row)
        self.heading.setText(PAGES[row])
        if PAGES[row] == "Chats":
            self._refresh_chats()
        elif PAGES[row] == "Reminders":
            self._refresh_reminders()
        elif PAGES[row] == "Abilities":
            self._refresh_abilities()
        elif PAGES[row] == "Settings":
            self._refresh_settings()
        elif PAGES[row] == "Home":
            self._refresh_home()

    # ---- home ------------------------------------------------------------
    def _build_home(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(10)

        self.greeting = QLabel("Hello")
        self.greeting.setFont(app_font(15, QFont.DemiBold))
        self.home_sub = QLabel("")
        self.home_sub.setObjectName("subtitle")
        lay.addWidget(self.greeting)
        lay.addWidget(self.home_sub)

        quick = QHBoxLayout()
        talk = QPushButton("Talk")
        talk.setObjectName("accent")
        talk.clicked.connect(self.talk_requested.emit)
        new_rem = QPushButton("New reminder")
        new_rem.clicked.connect(lambda: (self.nav.setCurrentRow(2), self._new_reminder()))
        new_job = QPushButton("New job")
        new_job.clicked.connect(lambda: (self.nav.setCurrentRow(3), self._new_job()))
        quick.addWidget(talk)
        quick.addWidget(new_rem)
        quick.addWidget(new_job)
        quick.addStretch(1)
        lay.addLayout(quick)

        self.home_stats = QFrame()
        self.home_stats.setObjectName("card")
        stats_lay = QVBoxLayout(self.home_stats)
        self.stat_label = QLabel("")
        self.stat_label.setWordWrap(True)
        stats_lay.addWidget(self.stat_label)
        lay.addWidget(self.home_stats)

        facts_title = QLabel("What I remember")
        facts_title.setFont(app_font(11, QFont.DemiBold))
        lay.addWidget(facts_title)
        self.facts_label = QLabel("")
        self.facts_label.setWordWrap(True)
        self.facts_label.setObjectName("subtitle")
        lay.addWidget(self.facts_label)

        lay.addStretch(1)
        note = QLabel("Click the companion to open this panel. Drag it to move, double-click to talk.")
        note.setWordWrap(True)
        note.setObjectName("subtitle")
        lay.addWidget(note)
        return page

    def _refresh_home(self) -> None:
        cfg = load_settings()
        hour = datetime.now().hour
        part = "morning" if hour < 12 else "afternoon" if hour < 18 else "evening"
        self.greeting.setText(f"Good {part}, {cfg.user_name}")
        look = get_look(cfg.look)
        self.home_sub.setText(f"{cfg.companion_name} · {look.name} · {look.tagline}")
        status = self.companion.status()
        self.stat_label.setText(
            f"Facts known: {status['facts']}    Open reminders: {status['open_commitments']}\n"
            f"Scheduled jobs: {status['jobs']}    Skills: {status['skills']}\n"
            f"Actions: {'on' if status['allow_actions'] else 'off'}    "
            f"App control: {'on' if status['allow_app_control'] else 'off'}"
        )
        facts = memory_store.facts()
        self.facts_label.setText("\n".join(f"- {f['text']}" for f in facts[-8:]) or "Nothing yet. Tell me something about you.")

    # ---- chat ------------------------------------------------------------
    def _build_chats(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(8)

        bar = QHBoxLayout()
        new_btn = QPushButton("New chat")
        new_btn.clicked.connect(self._new_chat)
        self.chat_list = QComboBox()
        self.chat_list.currentIndexChanged.connect(self._open_selected_chat)
        bar.addWidget(new_btn)
        bar.addWidget(self.chat_list, 1)
        lay.addLayout(bar)

        self.transcript = QTextBrowser()
        self.transcript.setOpenExternalLinks(True)
        self.transcript.setStyleSheet(f"background: {BG_2}; border: 1px solid {LINE}; border-radius: 11px; padding: 8px;")
        lay.addWidget(self.transcript, 1)

        row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("Ask anything, or say what you'll do...")
        self.input.returnPressed.connect(self._send)
        self.send_btn = QPushButton("Send")
        self.send_btn.setObjectName("accent")
        self.send_btn.clicked.connect(self._send)
        row.addWidget(self.input, 1)
        row.addWidget(self.send_btn)
        lay.addLayout(row)

        self.chat_hint = QLabel("")
        self.chat_hint.setObjectName("subtitle")
        lay.addWidget(self.chat_hint)
        return page

    def _refresh_chats(self) -> None:
        from ..history import chat_store

        chats = chat_store.list()
        self.chat_list.blockSignals(True)
        self.chat_list.clear()
        for chat in chats:
            label = chat.get("title") or "New chat"
            when = datetime.fromtimestamp((chat.get("updatedAt") or 0) / 1000).strftime("%d %b %H:%M")
            self.chat_list.addItem(f"{label}  ·  {when}", chat["id"])
        self.chat_list.blockSignals(False)
        if self.companion.chat_id:
            idx = self.chat_list.findData(self.companion.chat_id)
            if idx >= 0:
                self.chat_list.blockSignals(True)
                self.chat_list.setCurrentIndex(idx)
                self.chat_list.blockSignals(False)
            self._render_history(self.companion.chat_id)
        elif chats:
            self.chat_list.setCurrentIndex(0)
            self._open_selected_chat(0)

    def _render_history(self, chat_id: str) -> None:
        from ..history import chat_store

        chat = chat_store.get(chat_id)
        self.transcript.clear()
        if not chat:
            return
        for msg in chat.get("messages", []):
            self._append_bubble(msg.get("role", "user"), msg.get("content", ""))

    def _append_bubble(self, role: str, text: str) -> None:
        color = ACCENT if role == "assistant" else TEAL
        name = load_settings().companion_name if role == "assistant" else "You"
        safe = (
            str(text or "")
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace("\n", "<br>")
        )
        self.transcript.append(
            f'<div style="margin:4px 0;"><span style="color:{color};font-weight:600;">{name}</span>'
            f'<div style="color:#dfe8f3;">{safe}</div></div>'
        )
        self.transcript.verticalScrollBar().setValue(self.transcript.verticalScrollBar().maximum())

    def _new_chat(self) -> None:
        self.companion.new_chat()
        self._refresh_chats()
        self.input.setFocus()

    def _open_selected_chat(self, index: int) -> None:
        chat_id = self.chat_list.itemData(index)
        if chat_id:
            self.companion.resume(chat_id)
            self._render_history(chat_id)

    def _send(self) -> None:
        text = self.input.text().strip()
        if not text or self._worker is not None:
            return
        self.input.clear()
        self._append_bubble("user", text)
        self.input.setEnabled(False)
        self.send_btn.setEnabled(False)
        self.status_pill.setText("thinking")
        self.chat_hint.setText("Working...")
        self._worker = ChatWorker(self.companion, text, self)
        self._worker.done.connect(self._chat_done)
        self._worker.failed.connect(self._chat_failed)
        self._worker.start()

    def _chat_done(self, reply: str) -> None:
        self._append_bubble("assistant", reply)
        self._finish_send()

    def _chat_failed(self, error: str) -> None:
        self._append_bubble("assistant", f"Something went wrong: {error}")
        self._finish_send()

    def _finish_send(self) -> None:
        self._worker = None
        self.input.setEnabled(True)
        self.send_btn.setEnabled(True)
        self.input.setFocus()
        self.status_pill.setText("ready")
        self.chat_hint.setText("")
        self._refresh_chats_silent()

    def _refresh_chats_silent(self) -> None:
        from ..history import chat_store

        chats = chat_store.list()
        self.chat_list.blockSignals(True)
        current = self.chat_list.currentData()
        self.chat_list.clear()
        for chat in chats:
            label = chat.get("title") or "New chat"
            when = datetime.fromtimestamp((chat.get("updatedAt") or 0) / 1000).strftime("%d %b %H:%M")
            self.chat_list.addItem(f"{label}  ·  {when}", chat["id"])
        if current:
            idx = self.chat_list.findData(current)
            if idx >= 0:
                self.chat_list.setCurrentIndex(idx)
        self.chat_list.blockSignals(False)

    # ---- reminders -------------------------------------------------------
    def _build_reminders(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        lay.setSpacing(8)

        form = QHBoxLayout()
        self.rem_text = QLineEdit()
        self.rem_text.setPlaceholderText("Remind me to...")
        self.rem_due = QLineEdit()
        self.rem_due.setPlaceholderText("in 1h / tomorrow / 2026-12-06")
        self.rem_due.setFixedWidth(150)
        add = QPushButton("Add")
        add.setObjectName("accent")
        add.clicked.connect(self._add_reminder)
        form.addWidget(self.rem_text, 1)
        form.addWidget(self.rem_due)
        form.addWidget(add)
        lay.addLayout(form)

        heads = QHBoxLayout()
        self.rem_header = QLabel("Today")
        self.rem_header.setFont(app_font(10, QFont.DemiBold))
        show_all = QPushButton("Show list")
        show_all.clicked.connect(self.open_list_requested.emit)
        heads.addWidget(self.rem_header)
        heads.addStretch(1)
        heads.addWidget(show_all)
        lay.addLayout(heads)

        self.rem_list = QListWidget()
        self.rem_list.setWordWrap(True)
        lay.addWidget(self.rem_list, 1)

        self.rem_done = QLabel("")
        self.rem_done.setObjectName("subtitle")
        lay.addWidget(self.rem_done)
        return page

    def _refresh_reminders(self) -> None:
        self.rem_list.clear()
        buckets = memory_store.today_later()
        for label, items in (("Today", buckets["today"]), ("Later", buckets["later"])):
            if not items:
                continue
            head = QListWidgetItem(label.upper())
            head.setFlags(Qt.NoItemFlags)
            head.setForeground(_qcolor(MUTED))
            self.rem_list.addItem(head)
            for item in items:
                self._add_reminder_row(item)
        if not buckets["today"] and not buckets["later"]:
            item = QListWidgetItem("Nothing on the list. Add one above, or ask me in chat.")
            item.setFlags(Qt.NoItemFlags)
            item.setForeground(_qcolor(MUTED))
            self.rem_list.addItem(item)
        self.rem_done.setText(f"{len(buckets['done'])} finished today")

    def _add_reminder_row(self, item: dict) -> None:
        widget = QWidget()
        row = QHBoxLayout(widget)
        row.setContentsMargins(4, 2, 4, 2)
        check = QCheckBox()
        check.setChecked(bool(item.get("done")))
        check.stateChanged.connect(lambda state, cid=item["id"]: self._toggle_reminder(cid, state))
        text = QLabel(item.get("text", ""))
        text.setWordWrap(True)
        when = fmt_when(item.get("due"), now_ms()) if item.get("due") else "anytime"
        if item.get("overdue"):
            when = f"overdue - {when}"
        meta = QLabel(when)
        meta.setObjectName("subtitle")
        row.addWidget(check)
        row.addWidget(text, 1)
        row.addWidget(meta)
        list_item = QListWidgetItem()
        list_item.setSizeHint(widget.sizeHint())
        self.rem_list.addItem(list_item)
        self.rem_list.setItemWidget(list_item, widget)

    def _add_reminder(self) -> None:
        text = self.rem_text.text().strip()
        if not text:
            return
        try:
            memory_store.add_commitment(text, self.rem_due.text().strip() or None, "reminder" if self.rem_due.text().strip() else "commitment")
        except ValueError as exc:
            self.rem_done.setText(str(exc))
            return
        self.rem_text.clear()
        self.rem_due.clear()
        self._refresh_reminders()

    def _new_reminder(self) -> None:
        self.rem_text.setFocus()

    def _toggle_reminder(self, commitment_id: str, state: int) -> None:
        memory_store.update_commitment(commitment_id, status="done" if state else "open")
        QTimer.singleShot(120, self._refresh_reminders)

    # ---- abilities -------------------------------------------------------
    def _build_abilities(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 4, 0, 0)
        tabs = QTabWidget()
        tabs.addTab(self._build_jobs_tab(), "Jobs")
        tabs.addTab(self._build_skills_tab(), "Skills")
        tabs.addTab(self._build_agents_tab(), "Agents")
        tabs.addTab(self._build_connections_tab(), "Connections")
        lay.addWidget(tabs)
        return page

    def _build_jobs_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(2, 8, 2, 2)
        bar = QHBoxLayout()
        add = QPushButton("New job")
        add.setObjectName("accent")
        add.clicked.connect(self._new_job)
        bar.addWidget(add)
        bar.addStretch(1)
        lay.addLayout(bar)
        self.jobs_list = QListWidget()
        self.jobs_list.setWordWrap(True)
        lay.addWidget(self.jobs_list, 1)
        return page

    def _build_skills_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(2, 8, 2, 2)
        bar = QHBoxLayout()
        add = QPushButton("New skill")
        add.clicked.connect(self._new_skill)
        install = QPushButton("Install from link")
        install.clicked.connect(self._install_skill)
        bar.addWidget(add)
        bar.addWidget(install)
        bar.addStretch(1)
        lay.addLayout(bar)
        self.skills_list = QListWidget()
        self.skills_list.setWordWrap(True)
        self.skills_list.itemDoubleClicked.connect(self._view_skill)
        lay.addWidget(self.skills_list, 1)
        lay.addWidget(_hint("Double-click a skill to read it."))
        return page

    def _build_agents_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(2, 8, 2, 2)
        bar = QHBoxLayout()
        add = QPushButton("New agent")
        add.setObjectName("accent")
        add.clicked.connect(self._new_agent)
        bar.addWidget(add)
        bar.addStretch(1)
        lay.addLayout(bar)
        self.agents_list = QListWidget()
        self.agents_list.setWordWrap(True)
        self.agents_list.itemDoubleClicked.connect(self._view_agent)
        lay.addWidget(self.agents_list, 1)
        return page

    def _build_connections_tab(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(2, 8, 2, 2)
        bar = QHBoxLayout()
        add = QPushButton("Add connection")
        add.clicked.connect(self._add_connection)
        bar.addWidget(add)
        bar.addStretch(1)
        lay.addLayout(bar)
        self.connections_list = QListWidget()
        lay.addWidget(self.connections_list, 1)
        lay.addWidget(_hint("Connections point at MCP servers or web tools; secrets stay in .env."))
        return page

    def _refresh_abilities(self) -> None:
        self._refresh_jobs()
        self._refresh_skills()
        self._refresh_agents()
        self._refresh_connections()

    def _refresh_jobs(self) -> None:
        self.jobs_list.clear()
        jobs = job_store.list()
        if not jobs:
            self.jobs_list.addItem("No scheduled jobs yet.")
            return
        for job in jobs:
            row = QWidget()
            lay = QHBoxLayout(row)
            lay.setContentsMargins(4, 3, 4, 3)
            state = "paused" if job.get("paused") else (fmt_when(job["due"], now_ms()) if job.get("due") else "done")
            label = QLabel(f"{job['title']}\n{job['type']} · {state}")
            label.setWordWrap(True)
            run = QPushButton("Run")
            run.setFixedHeight(26)
            run.clicked.connect(lambda _=False, jid=job["id"]: self._run_job(jid))
            pause = QPushButton("Resume" if job.get("paused") else "Pause")
            pause.setFixedHeight(26)
            paused = bool(job.get("paused"))
            pause.clicked.connect(lambda _=False, jid=job["id"], p=paused: self._toggle_job(jid, p))
            remove = QPushButton("Remove")
            remove.setObjectName("danger")
            remove.setFixedHeight(26)
            remove.clicked.connect(lambda _=False, jid=job["id"]: self._remove_job(jid))
            lay.addWidget(label, 1)
            lay.addWidget(run)
            lay.addWidget(pause)
            lay.addWidget(remove)
            item = QListWidgetItem()
            item.setSizeHint(row.sizeHint())
            self.jobs_list.addItem(item)
            self.jobs_list.setItemWidget(item, row)

    def _refresh_skills(self) -> None:
        self.skills_list.clear()
        skills = list_skills()
        if not skills:
            self.skills_list.addItem("No skills yet. Ask me to save one, or install from a link.")
            return
        for skill in skills:
            item = QListWidgetItem(f"{skill['name']}\n{skill['description']}")
            item.setData(Qt.UserRole, skill["slug"])
            self.skills_list.addItem(item)

    def _refresh_agents(self) -> None:
        self.agents_list.clear()
        agents = agent_store.list()
        if not agents:
            self.agents_list.addItem("No background agents yet.")
            return
        for agent in agents:
            item = QListWidgetItem(f"{agent['name']}\n{agent['type']} · {agent['status']}")
            item.setData(Qt.UserRole, agent["id"])
            self.agents_list.addItem(item)

    def _refresh_connections(self) -> None:
        self.connections_list.clear()
        items = connection_store.list()
        if not items:
            self.connections_list.addItem("No connections yet.")
            return
        for conn in items:
            self.connections_list.addItem(f"{conn['name']}\n{conn['kind']} · {'on' if conn.get('enabled', True) else 'off'}")

    def _new_job(self) -> None:
        dialog = JobDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            try:
                job_store.add(
                    dialog.title_edit.text(),
                    dialog.brief_edit.toPlainText(),
                    dialog.type_combo.currentText(),
                    dialog.returns_combo.currentText() or None,
                    due=dialog.due_edit.text(),
                    repeat=dialog.repeat_edit.text() or None,
                )
            except ValueError as exc:
                self._toast(str(exc))
                return
            self._refresh_jobs()

    def _run_job(self, job_id: str) -> None:
        job = job_store.get(job_id)
        if job:
            self.companion.run_job(job)
            self._refresh_agents()

    def _toggle_job(self, job_id: str, paused: bool) -> None:
        job_store.update(job_id, paused=not paused)
        self._refresh_jobs()

    def _remove_job(self, job_id: str) -> None:
        job_store.remove(job_id)
        self._refresh_jobs()

    def _new_skill(self) -> None:
        dialog = SkillDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            try:
                save_skill(dialog.name_edit.text(), dialog.desc_edit.text(), dialog.steps_edit.toPlainText())
            except ValueError as exc:
                self._toast(str(exc))
                return
            self._refresh_skills()

    def _install_skill(self) -> None:
        dialog = _TextDialog("Install a skill", "Paste a GitHub repo/folder/file link, a skills.sh page, or owner/repo.", self)
        if dialog.exec_() == QDialog.Accepted:
            self._toast("Ask in chat: 'install the skill <link>' so it can be checked and confirmed safely.")

    def _view_skill(self, item: QListWidgetItem) -> None:
        slug = item.data(Qt.UserRole)
        skill = read_skill(slug) if slug else None
        if skill:
            _InfoDialog(skill.get("name", slug), skill.get("description", "") + "\n\n" + skill.get("steps", ""), self).exec_()

    def _new_agent(self) -> None:
        dialog = AgentDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            try:
                agent_store.start(
                    dialog.task_edit.toPlainText(),
                    dialog.type_combo.currentText(),
                    dialog.returns_combo.currentText() or None,
                    dialog.name_edit.text() or None,
                )
            except ValueError as exc:
                self._toast(str(exc))
                return
            self._refresh_agents()

    def _view_agent(self, item: QListWidgetItem) -> None:
        agent_id = item.data(Qt.UserRole)
        agent = agent_store.get(agent_id) if agent_id else None
        if agent:
            body = agent.get("result") or agent.get("error") or f"Status: {agent['status']}"
            if agent.get("files"):
                body += "\n\nFiles:\n" + "\n".join(agent["files"])
            _InfoDialog(agent["name"], body, self).exec_()

    def _add_connection(self) -> None:
        dialog = ConnectionDialog(self)
        if dialog.exec_() == QDialog.Accepted:
            try:
                connection_store.add(dialog.name_edit.text(), dialog.kind_combo.currentText(), dialog.url_edit.text())
            except ValueError as exc:
                self._toast(str(exc))
                return
            self._refresh_connections()

    # ---- settings --------------------------------------------------------
    def _build_settings(self) -> QWidget:
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setContentsMargins(0, 4, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        form = QFormLayout(inner)
        form.setContentsMargins(4, 4, 8, 4)
        form.setSpacing(8)

        self.size_combo = QComboBox()
        for size in ("default", "small", "cursor"):
            self.size_combo.addItem(size, size)
        self.user_edit = QLineEdit()
        self.name_edit = QLineEdit()

        self.voice_check = QCheckBox("Voice enabled")
        self.speak_check = QCheckBox("Speak replies")
        self.stt_combo = QComboBox()
        for value, label in STT_PROVIDERS:
            self.stt_combo.addItem(label, value)
        self.tts_combo = QComboBox()
        for value, label in TTS_PROVIDERS:
            self.tts_combo.addItem(label, value)
        self.voice_edit = QLineEdit()
        self.voice_edit.setPlaceholderText("Fish voice id or Edge voice; blank uses the default")
        self.fish_tts_model_edit = QLineEdit()
        self.fish_stt_model_edit = QLineEdit()
        self.openrouter_key_edit = QLineEdit()
        self.openrouter_key_edit.setEchoMode(QLineEdit.Password)
        self.openrouter_key_edit.setPlaceholderText("Leave blank to keep the current key")

        self.duplex_combo = QComboBox()
        for value, label in (
            ("off", "Turn-based only"),
            ("auto", "Auto"),
            ("haru", "Haru-4B (local, recommended)"),
            ("local", "Local pipeline"),
            ("gemini_live", "Gemini Live"),
            ("openai_realtime", "OpenAI Realtime"),
        ):
            self.duplex_combo.addItem(label, value)
        self.haru_model_edit = QLineEdit()
        self.haru_reference_edit = QLineEdit()
        self.haru_reference_edit.setPlaceholderText("Optional 3-180 s voice clip")
        self.haru_device_combo = QComboBox()
        self.haru_device_combo.setEditable(True)
        for value in ("auto", "cuda", "cpu", "mps"):
            self.haru_device_combo.addItem(value, value)
        self.haru_codec_combo = QComboBox()
        for value in ("auto", "torch", "triton"):
            self.haru_codec_combo.addItem(value, value)
        self.mic_spin = QSpinBox()
        self.mic_spin.setRange(-1, 64)
        self.mic_spin.setSpecialValueText("default")
        self.speaker_spin = QSpinBox()
        self.speaker_spin.setRange(-1, 64)
        self.speaker_spin.setSpecialValueText("default")
        self.idle_spin = QSpinBox()
        self.idle_spin.setRange(0, 600)
        self.idle_spin.setSuffix(" s")

        self.provider_combo = QComboBox()
        self.model_combo = QComboBox()
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.Password)
        self.key_edit.setPlaceholderText("Leave blank to keep the current key")
        self.base_url_edit = QLineEdit()
        self.base_url_edit.setPlaceholderText("http://localhost:11434/v1")
        self.custom_key_edit = QLineEdit()
        self.custom_key_edit.setEchoMode(QLineEdit.Password)
        self.custom_key_edit.setPlaceholderText("Usually blank for local servers")
        self.runtime_combo = QComboBox()
        self.runtime_combo.addItem("Choose local runtime...", "")
        for runtime_id, runtime in LOCAL_RUNTIMES.items():
            self.runtime_combo.addItem(runtime["label"], runtime_id)
        self.runtime_combo.currentIndexChanged.connect(self._runtime_changed)
        self.fetch_btn = QPushButton("Fetch models")
        self.fetch_btn.clicked.connect(self._fetch_models)
        self.provider_combo.currentIndexChanged.connect(self._provider_changed)
        model_row = QHBoxLayout()
        model_row.addWidget(self.model_combo, 1)
        model_row.addWidget(self.fetch_btn)
        model_holder = QWidget()
        model_holder.setLayout(model_row)

        self.actions_check = QCheckBox("Allow file edits and commands")
        self.app_check = QCheckBox("Allow app control (clicking and typing)")
        self.learn_check = QCheckBox("Learn skills from chats")
        self.morning_check = QCheckBox("Morning brief")
        self.focus_spin = QSpinBox()
        self.focus_spin.setRange(5, 240)
        self.focus_spin.setSuffix(" min")

        form.addRow(_section("Appearance"))
        form.addRow("Size", self.size_combo)
        form.addRow("Your name", self.user_edit)
        form.addRow("Companion name", self.name_edit)
        form.addRow(_section("Voice"))
        form.addRow("", self.voice_check)
        form.addRow("", self.speak_check)
        form.addRow("Listen with", self.stt_combo)
        form.addRow("Speak with", self.tts_combo)
        form.addRow("Voice", self.voice_edit)
        form.addRow("Fish TTS model", self.fish_tts_model_edit)
        form.addRow("Fish STT model", self.fish_stt_model_edit)
        form.addRow("OpenRouter key", self.openrouter_key_edit)
        form.addRow(_section("Full-duplex"))
        form.addRow("Engine", self.duplex_combo)
        form.addRow("Haru model", self.haru_model_edit)
        form.addRow("Haru voice clip", self.haru_reference_edit)
        form.addRow("Haru device", self.haru_device_combo)
        form.addRow("Haru codec", self.haru_codec_combo)
        form.addRow("Microphone", self.mic_spin)
        form.addRow("Speaker", self.speaker_spin)
        form.addRow("Idle timeout", self.idle_spin)
        form.addRow(_section("Model (.env)"))
        form.addRow("Provider", self.provider_combo)
        form.addRow("Model", model_holder)
        form.addRow("API key", self.key_edit)
        form.addRow("Local runtime", self.runtime_combo)
        form.addRow("Custom base URL", self.base_url_edit)
        form.addRow("Custom key", self.custom_key_edit)
        form.addRow(_section("Safety"))
        form.addRow("", self.actions_check)
        form.addRow("", self.app_check)
        form.addRow("", self.learn_check)
        form.addRow("", self.morning_check)
        form.addRow("Focus length", self.focus_spin)

        save_btn = QPushButton("Save settings")
        save_btn.setObjectName("accent")
        save_btn.clicked.connect(self._save_settings)
        form.addRow("", save_btn)

        form.addRow("", _divider())
        diag = QPushButton("Write diagnostics")
        diag.clicked.connect(lambda: self._toast(f"Saved to {write_report()}"))
        upd = QPushButton("Check for updates")
        upd.clicked.connect(self._check_updates)
        row = QHBoxLayout()
        row.addWidget(diag)
        row.addWidget(upd)
        holder = QWidget()
        holder.setLayout(row)
        form.addRow("Trouble", holder)

        data_btn = QPushButton("Open data folder")
        data_btn.clicked.connect(self._open_data_folder)
        form.addRow("", data_btn)

        scroll.setWidget(inner)
        outer.addWidget(scroll)
        return page

    def _refresh_settings(self) -> None:
        cfg = load_settings()
        voice = james_settings().voice
        self.size_combo.setCurrentIndex(max(0, self.size_combo.findData(cfg.size)))
        self.user_edit.setText(cfg.user_name)
        self.name_edit.setText(cfg.companion_name)
        self.voice_check.setChecked(cfg.voice_enabled)
        self.speak_check.setChecked(cfg.speak_replies)
        self.stt_combo.setCurrentIndex(max(0, self.stt_combo.findData(cfg.stt_provider)))
        self.tts_combo.setCurrentIndex(max(0, self.tts_combo.findData(cfg.tts_provider)))
        self.voice_edit.setText(cfg.voice_id)
        self.fish_tts_model_edit.setText(voice.fish_tts_model)
        self.fish_stt_model_edit.setText(voice.fish_stt_model)
        self.openrouter_key_edit.clear()
        self.duplex_combo.setCurrentIndex(max(0, self.duplex_combo.findData(voice.duplex_mode)))
        self.haru_model_edit.setText(voice.haru_model)
        self.haru_reference_edit.setText(voice.haru_reference)
        self.haru_device_combo.setCurrentText(voice.haru_device)
        self.haru_codec_combo.setCurrentText(voice.haru_codec_backend)
        self.mic_spin.setValue(voice.mic_device_index if voice.mic_device_index is not None else -1)
        self.speaker_spin.setValue(
            voice.speaker_device_index if voice.speaker_device_index is not None else -1
        )
        self.idle_spin.setValue(int(voice.duplex_idle_timeout or 0))
        self.actions_check.setChecked(cfg.allow_actions)
        self.app_check.setChecked(cfg.allow_app_control)
        self.learn_check.setChecked(cfg.learn_skills)
        self.morning_check.setChecked(cfg.morning_brief)
        self.focus_spin.setValue(int(cfg.focus_minutes or 25))
        self.base_url_edit.setText(james_settings().llm.custom_base_url)
        self.custom_key_edit.clear()
        cat = catalog()
        self.provider_combo.blockSignals(True)
        self.provider_combo.clear()
        for prov in cat["providers"]:
            self.provider_combo.addItem(prov["id"], prov["id"])
        idx = self.provider_combo.findData(cat["provider"])
        self.provider_combo.setCurrentIndex(max(0, idx))
        self.provider_combo.blockSignals(False)
        self._fill_models(cat)

    def _fill_models(self, cat: dict | None = None) -> None:
        cat = cat or catalog()
        provider = self.provider_combo.currentData()
        self.model_combo.clear()
        entry = next((p for p in cat["providers"] if p["id"] == provider), None)
        if not entry:
            return
        models = entry.get("models") or []
        if models:
            self.model_combo.addItems(models)
            current = cat["model"] if cat["provider"] == provider else (models[0] if models else "")
            idx = self.model_combo.findText(current)
            self.model_combo.setCurrentIndex(max(0, idx))
        else:
            self.model_combo.setEditable(True)
            self.model_combo.addItem(cat.get("model", ""))

    def _provider_changed(self) -> None:
        self._fill_models()

    def _runtime_changed(self) -> None:
        runtime = LOCAL_RUNTIMES.get(self.runtime_combo.currentData() or "")
        if not runtime:
            return
        self.base_url_edit.setText(runtime["base_url"])
        idx = self.provider_combo.findData("custom")
        if idx >= 0:
            self.provider_combo.setCurrentIndex(idx)
        self._toast(f"{runtime['label']} selected. Start it, then fetch models.")

    def _fetch_models(self) -> None:
        base_url = self.base_url_edit.text().strip()
        if not base_url:
            self._toast("Enter a base URL or choose a local runtime first.")
            return
        key = self.custom_key_edit.text().strip() or self.key_edit.text().strip()
        try:
            models = discover_models(base_url, key)
        except Exception as exc:
            self._toast(f"Model fetch failed: {exc}")
            return
        if not models:
            self._toast("No models found. Is the server running and a model loaded?")
            return
        idx = self.provider_combo.findData("custom")
        if idx >= 0:
            self.provider_combo.setCurrentIndex(idx)
        self.model_combo.setEditable(True)
        self.model_combo.clear()
        self.model_combo.addItems(models)
        self.model_combo.setCurrentIndex(0)
        self._toast(f"Found {len(models)} model(s).")

    def _open_data_folder(self) -> None:
        if not QDesktopServices.openUrl(QUrl.fromLocalFile(str(pa_home()))):
            self._toast("Could not open the data folder.")

    def _save_settings(self) -> None:
        current = load_settings()
        voice_name = self.voice_edit.text().strip()
        update(
            look=current.look,
            size=self.size_combo.currentData(),
            user_name=self.user_edit.text().strip() or "User",
            companion_name=self.name_edit.text().strip() or "JAMES",
            voice_enabled=self.voice_check.isChecked(),
            speak_replies=self.speak_check.isChecked(),
            stt_provider=self.stt_combo.currentData(),
            tts_provider=self.tts_combo.currentData(),
            voice_id=voice_name,
            allow_actions=self.actions_check.isChecked(),
            allow_app_control=self.app_check.isChecked(),
            learn_skills=self.learn_check.isChecked(),
            morning_brief=self.morning_check.isChecked(),
            focus_minutes=int(self.focus_spin.value()),
        )
        provider = self.provider_combo.currentData()
        api_key = self.key_edit.text().strip()
        openrouter_key = self.openrouter_key_edit.text().strip()
        base_url = self.base_url_edit.text().strip()
        mic = self.mic_spin.value()
        speaker = self.speaker_spin.value()
        tts_provider = self.tts_combo.currentData()
        live = james_settings().voice
        voice_values = {
            "stt_provider": self.stt_combo.currentData(),
            "tts_provider": tts_provider,
            "duplex_mode": self.duplex_combo.currentData(),
            "fish_tts_model": self.fish_tts_model_edit.text().strip() or live.fish_tts_model,
            "fish_stt_model": self.fish_stt_model_edit.text().strip() or live.fish_stt_model,
            "haru_model": self.haru_model_edit.text().strip() or live.haru_model,
            "haru_device": self.haru_device_combo.currentText().strip() or "auto",
            "haru_codec_backend": self.haru_codec_combo.currentText().strip() or "auto",
            "haru_reference": self.haru_reference_edit.text().strip(),
            "duplex_idle_timeout": float(self.idle_spin.value()),
            "mic_device_index": mic if mic >= 0 else None,
            "speaker_device_index": speaker if speaker >= 0 else None,
        }
        if tts_provider == "fish":
            voice_values["fish_voice"] = voice_name
        else:
            voice_values["edge_voice"] = voice_name
        if openrouter_key:
            voice_values["openrouter_api_key"] = openrouter_key
        error = ""
        try:
            save_voice_config(**voice_values)
            if base_url:
                save_env_values({"CUSTOM_BASE_URL": base_url})
                james_settings().llm.custom_base_url = base_url
            choose_main_model(provider, self.model_combo.currentText())
            if api_key:
                save_api_key(provider, api_key)
            custom_key = self.custom_key_edit.text().strip()
            if custom_key:
                save_api_key("custom", custom_key)
            self.key_edit.clear()
            self.openrouter_key_edit.clear()
            self.custom_key_edit.clear()
        except Exception as exc:
            error = str(exc)
        self.companion.apply_permissions()
        self.settings_saved.emit()
        if error:
            self._toast(f"Saved, but the model settings failed: {error}")
        else:
            self._toast("Saved.")
        self._refresh_settings()
        self._refresh_home()

    def _check_updates(self) -> None:
        result = check_updates()
        if result.get("ok") and result.get("behind"):
            self._toast(f"JAMES {result.get('latest_version')} is available.")
        elif result.get("ok"):
            self._toast("You're up to date.")
        else:
            self._toast(f"Could not check: {result.get('error', 'unknown error')}")

    # ---- live refresh ----------------------------------------------------
    def refresh_live(self) -> None:
        status = self.companion.status()
        actions = "actions on" if status["allow_actions"] else "safe mode"
        self.status_pill.setText(actions)
        if self.stack.currentIndex() == 2:
            self._refresh_reminders()
        elif self.stack.currentIndex() == 3:
            self._refresh_agents()

    def refresh_all(self) -> None:
        self._refresh_home()
        self._refresh_reminders()

    def show_page(self, name: str) -> None:
        if name in PAGES:
            self.nav.setCurrentRow(PAGES.index(name))

    def ask(self, text: str) -> None:
        self.nav.setCurrentRow(1)
        self.input.setText(str(text or ""))
        self.input.setFocus()
        self._send()

    def set_status(self, text: str) -> None:
        self.status_pill.setText(text)

    def _toast(self, message: str) -> None:
        self.chat_hint.setText(str(message)[:220])
        QTimer.singleShot(4500, lambda: self.chat_hint.setText(""))

    # ---- window drag -----------------------------------------------------
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and event.pos().y() < 52:
            self._drag = event.globalPos() - self.pos()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if hasattr(self, "_drag") and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos() - self._drag)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        self._drag = None


# ---------------------------------------------------------------------------
# Dialogs and helpers
# ---------------------------------------------------------------------------


class JobDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("New scheduled job")
        self.resize(430, 430)
        form = QFormLayout(self)
        self.title_edit = QLineEdit()
        self.title_edit.setPlaceholderText("Morning tech brief")
        self.brief_edit = QPlainTextEdit()
        self.brief_edit.setPlaceholderText("Exactly what the agent should do each time. It sees no chat history.")
        self.due_edit = QLineEdit("tomorrow at 8")
        self.repeat_edit = QLineEdit("daily")
        self.type_combo = QComboBox()
        self.type_combo.addItems(AGENT_TYPES)
        self.returns_combo = QComboBox()
        self.returns_combo.addItems(["answer", "files"])
        form.addRow("Title", self.title_edit)
        form.addRow("Brief", self.brief_edit)
        form.addRow("First run", self.due_edit)
        form.addRow("Repeat", self.repeat_edit)
        form.addRow("Type", self.type_combo)
        form.addRow("Returns", self.returns_combo)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)


class SkillDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("New skill")
        self.resize(430, 430)
        form = QFormLayout(self)
        self.name_edit = QLineEdit()
        self.desc_edit = QLineEdit()
        self.steps_edit = QPlainTextEdit()
        self.steps_edit.setPlaceholderText("1. ...\n2. ...")
        form.addRow("Name", self.name_edit)
        form.addRow("When to use it", self.desc_edit)
        form.addRow("Steps", self.steps_edit)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)


class AgentDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("New background agent")
        self.resize(430, 380)
        form = QFormLayout(self)
        self.name_edit = QLineEdit()
        self.task_edit = QPlainTextEdit()
        self.task_edit.setPlaceholderText("A complete brief: what to do, where, and what to hand back.")
        self.type_combo = QComboBox()
        self.type_combo.addItems(AGENT_TYPES)
        self.returns_combo = QComboBox()
        self.returns_combo.addItems(["answer", "files"])
        form.addRow("Name", self.name_edit)
        form.addRow("Task", self.task_edit)
        form.addRow("Type", self.type_combo)
        form.addRow("Returns", self.returns_combo)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)


class ConnectionDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add connection")
        self.resize(400, 200)
        form = QFormLayout(self)
        self.name_edit = QLineEdit()
        self.kind_combo = QComboBox()
        self.kind_combo.addItems(["mcp", "web", "app"])
        self.url_edit = QLineEdit()
        self.url_edit.setPlaceholderText("https://... (optional)")
        form.addRow("Name", self.name_edit)
        form.addRow("Kind", self.kind_combo)
        form.addRow("URL", self.url_edit)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)


class _InfoDialog(QDialog):
    def __init__(self, title: str, body: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(520, 460)
        lay = QVBoxLayout(self)
        head = QLabel(title)
        head.setObjectName("title")
        text = QTextBrowser()
        text.setPlainText(body)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        lay.addWidget(head)
        lay.addWidget(text, 1)
        lay.addWidget(close)


class _TextDialog(QDialog):
    def __init__(self, title: str, hint: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.resize(460, 160)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(hint))
        self.edit = QLineEdit()
        lay.addWidget(self.edit)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)


def _hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setObjectName("subtitle")
    label.setWordWrap(True)
    return label


def _section(text: str) -> QLabel:
    label = QLabel(text.upper())
    label.setStyleSheet(f"color: {ACCENT}; font-weight: 600; padding-top: 6px;")
    return label


def _divider() -> QFrame:
    line = QFrame()
    line.setFrameShape(QFrame.HLine)
    line.setStyleSheet(f"color: {LINE};")
    return line


def _qcolor(value: str):
    from PyQt5.QtGui import QBrush, QColor

    return QBrush(QColor(value))


__all__ = ["PanelWindow"]
