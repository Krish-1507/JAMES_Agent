"""First-run setup wizard."""

from __future__ import annotations

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ..config import load_settings
from ..models import catalog, james_settings, save_api_key
from ..onboarding import STEPS, setup_guide
from ..voice import STT_PROVIDERS, TTS_PROVIDERS
from .theme import MUTED, app_font


class SetupWizard(QDialog):
    finished_setup = pyqtSignal()

    def __init__(self, companion=None, parent=None):
        super().__init__(parent, Qt.Dialog | Qt.FramelessWindowHint)
        self.companion = companion
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(560, 580)
        self._answers: dict = {}
        self._build()
        self._load_current()

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        from PyQt5.QtWidgets import QFrame

        frame = QFrame()
        frame.setStyleSheet("QFrame#wiz { background: #141a22; border: 1px solid #2b3545; border-radius: 18px; }")
        frame.setObjectName("wiz")
        outer.addWidget(frame)
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(26, 22, 26, 18)
        lay.setSpacing(12)

        self.title = QLabel("")
        self.title.setFont(app_font(18, 600))
        self.body = QLabel("")
        self.body.setWordWrap(True)
        self.body.setStyleSheet(f"color: {MUTED};")
        lay.addWidget(self.title)
        lay.addWidget(self.body)

        self.stack = QStackedWidget()
        self.stack.addWidget(self._page_meet())
        self.stack.addWidget(self._page_connect())
        self.stack.addWidget(self._page_voice())
        self.stack.addWidget(self._page_safety())
        self.stack.addWidget(self._page_ready())
        lay.addWidget(self.stack, 1)

        row = QHBoxLayout()
        self.skip_btn = QPushButton("Skip")
        self.skip_btn.clicked.connect(self._skip)
        self.back_btn = QPushButton("Back")
        self.back_btn.clicked.connect(self._back)
        self.next_btn = QPushButton("Next")
        self.next_btn.setObjectName("accent")
        self.next_btn.clicked.connect(self._next)
        row.addWidget(self.skip_btn)
        row.addStretch(1)
        row.addWidget(self.back_btn)
        row.addWidget(self.next_btn)
        lay.addLayout(row)

    # ---- pages -----------------------------------------------------------
    def _page_meet(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        self.user_edit = QLineEdit(load_settings().user_name)
        self.name_edit = QLineEdit(load_settings().companion_name)
        lay.addWidget(_hint("JAMES is one companion orb. There is no character picker."))
        lay.addWidget(_field("Your name", self.user_edit))
        lay.addWidget(_field("What it calls itself", self.name_edit))
        lay.addStretch(1)
        return page

    def _page_connect(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        cat = catalog()
        self.provider_combo = QComboBox()
        self.model_combo = QComboBox()
        for prov in cat["providers"]:
            self.provider_combo.addItem(prov["id"], prov["id"])
        self.provider_combo.setCurrentIndex(max(0, self.provider_combo.findData(cat["provider"])))
        self.provider_combo.currentIndexChanged.connect(self._fill_models)
        self._catalog = cat
        self._fill_models()
        self.key_edit = QLineEdit()
        self.key_edit.setEchoMode(QLineEdit.Password)
        self.key_edit.setPlaceholderText("Leave empty to keep the key already in .env")
        lay.addWidget(_field("Provider", self.provider_combo))
        lay.addWidget(_field("Model", self.model_combo))
        lay.addWidget(_field("API key", self.key_edit))
        note = QLabel("Keys are written to JAMES's .env (chmod 600). Choose Custom to point at a local model.")
        note.setWordWrap(True)
        note.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
        lay.addWidget(note)
        lay.addStretch(1)
        return page

    def _fill_models(self) -> None:
        provider = self.provider_combo.currentData()
        self.model_combo.clear()
        entry = next((p for p in self._catalog["providers"] if p["id"] == provider), None)
        models = (entry or {}).get("models") or []
        if models:
            self.model_combo.addItems(models)
            idx = self.model_combo.findText(self._catalog["model"])
            if self._catalog["provider"] == provider and idx >= 0:
                self.model_combo.setCurrentIndex(idx)
        else:
            self.model_combo.setEditable(True)
            self.model_combo.addItem("")

    def _page_voice(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        cfg = load_settings()
        voice = james_settings().voice
        self.voice_check = QCheckBox("Voice enabled (it can listen and speak)")
        self.voice_check.setChecked(cfg.voice_enabled)
        self.speak_check = QCheckBox("Speak replies out loud")
        self.speak_check.setChecked(cfg.speak_replies)
        self.stt_combo = QComboBox()
        for value, label in STT_PROVIDERS:
            self.stt_combo.addItem(label, value)
        self.stt_combo.setCurrentIndex(max(0, self.stt_combo.findData(cfg.stt_provider)))
        self.tts_combo = QComboBox()
        for value, label in TTS_PROVIDERS:
            self.tts_combo.addItem(label, value)
        self.tts_combo.setCurrentIndex(max(0, self.tts_combo.findData(cfg.tts_provider)))
        self.voice_edit = QLineEdit(cfg.voice_id)
        self.voice_edit.setPlaceholderText("Fish voice id or Edge voice; blank uses the default")
        self.fish_tts_model_edit = QLineEdit(voice.fish_tts_model)
        self.fish_stt_model_edit = QLineEdit(voice.fish_stt_model)
        self.openrouter_key_edit = QLineEdit()
        self.openrouter_key_edit.setEchoMode(QLineEdit.Password)
        self.openrouter_key_edit.setPlaceholderText("OpenRouter key for Fish Audio (optional now)")
        lay.addWidget(self.voice_check)
        lay.addWidget(self.speak_check)
        lay.addWidget(_field("Listen with", self.stt_combo))
        lay.addWidget(_field("Speak with", self.tts_combo))
        lay.addWidget(_field("Voice", self.voice_edit))
        lay.addWidget(_field("Fish TTS model", self.fish_tts_model_edit))
        lay.addWidget(_field("Fish STT model", self.fish_stt_model_edit))
        lay.addWidget(_field("OpenRouter key", self.openrouter_key_edit))
        lay.addWidget(
            _hint(
                "Fish Audio is the default and uses an OpenRouter key. Whisper/local, Edge "
                "and system voices need no key and can be selected if you prefer."
            )
        )
        lay.addStretch(1)
        return page

    def _page_safety(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        cfg = load_settings()
        self.actions_check = QCheckBox("Allow file edits and commands")
        self.actions_check.setChecked(cfg.allow_actions)
        self.app_check = QCheckBox("Allow app control (click and type in other apps)")
        self.app_check.setChecked(cfg.allow_app_control)
        lay.addWidget(self.actions_check)
        lay.addWidget(self.app_check)
        lay.addWidget(
            _hint(
                "Safe by default: with both off it can look, read and point, but not change anything. "
                "You can turn these on later in Settings."
            )
        )
        lay.addStretch(1)
        return page

    def _page_ready(self) -> QWidget:
        page = QWidget()
        lay = QVBoxLayout(page)
        lay.setContentsMargins(0, 0, 0, 0)
        self.ready_label = QLabel("")
        self.ready_label.setWordWrap(True)
        lay.addWidget(self.ready_label)
        lay.addWidget(_hint("Click the companion to open the panel. Drag to move, double-click to talk."))
        lay.addStretch(1)
        return page

    # ---- navigation ------------------------------------------------------
    def _load_current(self) -> None:
        index = self.stack.currentIndex()
        step = STEPS[min(index, len(STEPS) - 1)]
        self.title.setText(step["title"])
        self.body.setText(step["body"])
        self.back_btn.setEnabled(index > 0)
        self.skip_btn.setVisible(index < len(STEPS) - 1)
        self.next_btn.setText("Finish" if index == len(STEPS) - 1 else "Next")
        if index == len(STEPS) - 1:
            self._render_ready()

    def _collect(self) -> None:
        self._answers.update(
            {
                "user_name": self.user_edit.text().strip(),
                "companion_name": self.name_edit.text().strip(),
                "provider": self.provider_combo.currentData(),
                "model": self.model_combo.currentText(),
                "voice_enabled": self.voice_check.isChecked(),
                "speak_replies": self.speak_check.isChecked(),
                "stt_provider": self.stt_combo.currentData(),
                "tts_provider": self.tts_combo.currentData(),
                "voice_id": self.voice_edit.text().strip(),
                "fish_tts_model": self.fish_tts_model_edit.text().strip(),
                "fish_stt_model": self.fish_stt_model_edit.text().strip(),
                "openrouter_api_key": self.openrouter_key_edit.text().strip(),
                "allow_actions": self.actions_check.isChecked(),
                "allow_app_control": self.app_check.isChecked(),
            }
        )

    def _render_ready(self) -> None:
        a = self._answers
        actions = "on" if a.get("allow_actions") else "off"
        self.ready_label.setText(
            "Companion: JAMES orb\n"
            f"Names: {a.get('companion_name')} for {a.get('user_name')}\n"
            f"Model: {a.get('provider')} / {a.get('model')}\n"
            f"Voice: {'on' if a.get('voice_enabled') else 'off'} "
            f"({a.get('stt_provider')} in, {a.get('tts_provider')} out)\n"
            f"File edits and commands: {actions}\n\n"
            "Everything here can be changed later in Settings."
        )

    def _next(self) -> None:
        self._collect()
        if self.stack.currentIndex() == len(STEPS) - 1:
            self._finish()
            return
        self.stack.setCurrentIndex(self.stack.currentIndex() + 1)
        if self.stack.currentIndex() == len(STEPS) - 1:
            self._render_ready()
        self._load_current()

    def _back(self) -> None:
        self._collect()
        self.stack.setCurrentIndex(max(0, self.stack.currentIndex() - 1))
        self._load_current()

    def _skip(self) -> None:
        self._finish()

    def _finish(self) -> None:
        self._collect()
        setup_guide.apply(self._answers)
        key_error = ""
        try:
            save_api_key(self._answers.get("provider", ""), self.key_edit.text())
        except Exception as exc:
            key_error = str(exc)
        for step in STEPS:
            setup_guide.complete(step["id"])
        if self.companion:
            self.companion.apply_permissions()
        if key_error:
            QMessageBox.warning(
                self,
                "API key not saved",
                f"{key_error}\n\nYou can add or fix the key later in Settings.",
            )
        self.finished_setup.emit()
        self.accept()


def _field(label: str, widget: QWidget) -> QWidget:
    holder = QWidget()
    lay = QVBoxLayout(holder)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(4)
    tag = QLabel(label)
    tag.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
    lay.addWidget(tag)
    lay.addWidget(widget)
    return holder


def _hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
    return label


__all__ = ["SetupWizard"]
