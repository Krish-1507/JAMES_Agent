"""Wire the companion, pet, panel, overlay, tray and voice together."""

from __future__ import annotations

import contextlib
import queue
import sys
import tempfile
from datetime import datetime

from PyQt5.QtCore import QObject, QPoint, Qt, QTimer, pyqtSignal
from PyQt5.QtWidgets import QApplication, QLabel, QMenu, QMessageBox, QWidget

from ..companion import Companion
from ..config import load_settings
from ..focus import focus_timer
from ..jobs import job_store
from ..looks import get_look
from ..memory import memory_store
from ..store import fmt_when, now_ms
from ..tools import configure_roamies
from ..voice import voice
from .askbar import AskBar
from .listwindow import ListWindow
from .overlay import CardHost, DrawOverlay
from .panel import PanelWindow
from .pet import PetWindow
from .setup import SetupWizard
from .theme import ACCENT, STYLESHEET
from .tray import Tray


class EventBridge(QObject):
    event = pyqtSignal(str, object)
    hotkey = pyqtSignal(str)


class CapsuleWindow(QWidget):
    """A slim notch-style capsule for state and short messages."""

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(300, 38)
        self.label = QLabel("", self)
        self.label.setAlignment(Qt.AlignCenter)
        self.label.setStyleSheet(
            f"background: rgba(17,21,28,235); color: {ACCENT}; border: 1px solid #2b3545;"
            "border-radius: 18px; padding: 6px 14px; font-size: 12px;"
        )
        self.label.setGeometry(0, 0, 300, 38)

    def set_text(self, text: str) -> None:
        self.label.setText(" ".join(str(text or "").split())[:70])
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.center().x() - self.width() // 2, screen.top() + 12)
        self.show()
        self.raise_()

    def hide_capsule(self) -> None:
        self.hide()


class CompanionApp:
    def __init__(self, app: QApplication, show_setup: bool | None = None):
        self.app = app
        self.cfg = load_settings()
        self.bridge = EventBridge()
        self.bridge.event.connect(self._on_event)
        self.bridge.hotkey.connect(self._on_hotkey)
        self._confirm_queue: queue.Queue = queue.Queue()
        self._hotkeys: list = []

        self.companion = Companion(on_event=lambda kind, data: self.bridge.event.emit(kind, data))
        self.companion.confirm_fn = self._confirm_async

        self.pet = PetWindow(get_look(self.cfg.look), self.cfg.size)
        self.panel = PanelWindow(self.companion)
        self.overlay = DrawOverlay()
        self.cards = CardHost()
        self.list_window = ListWindow()
        self.askbar = AskBar()
        self.tray = Tray()
        self.capsule = CapsuleWindow()
        self._wizard: SetupWizard | None = None

        self._wire()
        configure_roamies(
            ui=lambda payload: self.bridge.event.emit("ui", payload),
            show_list=self.list_window.show_list,
            list_changed=self._refresh_lists,
            ask=self._ask_async,
            focus=focus_timer,
            screenshot=self._screenshot,
            draw=self.overlay.show_beats,
        )
        focus_timer.configure(front=self._front_window, on_event=lambda k, p: self.bridge.event.emit(k, p))
        voice.mouth = self.pet.set_mouth

        self.pet.show()
        if self.tray_supported:
            self.tray.show()
        self.companion.start_scheduler()
        self.companion.tick()
        self._register_hotkeys()

        confirm_timer = QTimer(self.app)
        confirm_timer.timeout.connect(self._process_confirmations)
        confirm_timer.start(150)

        should_setup = bool(show_setup) if show_setup is not None else not self.cfg.first_run_done
        if should_setup:
            QTimer.singleShot(350, self.show_setup)
        else:
            QTimer.singleShot(600, self._morning_brief)

    @property
    def tray_supported(self) -> bool:
        from PyQt5.QtWidgets import QSystemTrayIcon

        return QSystemTrayIcon.isSystemTrayAvailable()

    # ---- wiring ----------------------------------------------------------
    def _wire(self) -> None:
        self.pet.clicked.connect(self.toggle_panel)
        self.pet.double_clicked.connect(self.start_talk)
        self.pet.context_requested.connect(self._pet_menu)
        self.panel.talk_requested.connect(self.start_talk)
        self.panel.open_list_requested.connect(self.list_window.show_list)
        self.panel.quit_requested.connect(self.quit)
        self.askbar.submitted.connect(self.panel.ask)
        self.askbar.talk_requested.connect(self.start_talk)
        self.tray.summon.connect(self.toggle_panel)
        self.tray.talk.connect(self.start_talk)
        self.tray.reminders.connect(self.list_window.show_list)
        self.tray.settings.connect(lambda: (self.panel.show(), self.panel.show_page("Settings")))
        self.tray.quit.connect(self.quit)

    def _register_hotkeys(self) -> None:
        try:
            import keyboard
        except Exception:
            return
        mapping = {
            "talk": self.cfg.talk_keys,
            "write": self.cfg.write_keys,
            "summon": self.cfg.summon_keys,
        }
        for name, keys in mapping.items():
            combo = "+".join(str(k).lower() for k in (keys or []))
            if not combo:
                continue
            try:
                handle = keyboard.add_hotkey(combo, lambda n=name: self.bridge.hotkey.emit(n), suppress=False)
                self._hotkeys.append(handle)
            except Exception:
                continue

    def _on_hotkey(self, name: str) -> None:
        if name == "talk":
            self.start_talk()
        elif name == "write":
            self.askbar.reveal(self.pet)
        elif name == "summon":
            self.toggle_panel()

    # ---- window helpers --------------------------------------------------
    def toggle_panel(self) -> None:
        if self.panel.isVisible():
            self.panel.hide()
        else:
            self._show_panel()

    def _show_panel(self) -> None:
        screen = QApplication.primaryScreen().availableGeometry()
        if not self.panel.isVisible():
            self.panel.move(
                max(screen.left() + 20, min(self.pet.x() - self.panel.width() + self.pet.width(), screen.right() - self.panel.width() - 20)),
                max(screen.top() + 20, min(self.pet.y() - 60, screen.bottom() - self.panel.height() - 20)),
            )
        self.panel.show()
        self.panel.raise_()
        self.panel.activateWindow()

    def _pet_menu(self, pos: QPoint) -> None:
        menu = QMenu()
        menu.addAction("Show panel", self.toggle_panel)
        menu.addAction("Talk", self.start_talk)
        menu.addAction("Your list", self.list_window.show_list)
        menu.addAction("Settings", lambda: (self._show_panel(), self.panel.show_page("Settings")))
        menu.addSeparator()
        menu.addAction("Quit", self.quit)
        menu.exec_(pos)

    # ---- voice -----------------------------------------------------------
    def start_talk(self) -> None:
        if voice.speaking:
            return
        self.askbar.hide()
        self.pet.set_state("listening")
        self.panel.set_status("listening")
        self.capsule.set_text("Listening...") if self.cfg.notch_mode else None
        voice.listen_async(callback=lambda text: self.bridge.event.emit("voice_text", {"text": text}))

    def _on_voice_text(self, text: str) -> None:
        self.pet.set_state("idle")
        self.panel.set_status("ready")
        self.capsule.hide_capsule() if self.cfg.notch_mode else None
        if not text:
            self.askbar.reveal(self.pet)
            return
        self.pet.say(text, 3)
        self._show_panel()
        self.panel.ask(text)

    # ---- events ----------------------------------------------------------
    def _on_event(self, kind: str, data) -> None:
        data = data or {}
        if kind == "ui":
            self._on_event(data.get("kind", ""), {k: v for k, v in data.items() if k != "kind"})
            return
        if kind == "reply":
            self.pet.set_state("idle")
            self.pet.say(data.get("text", ""))
        elif kind == "thinking":
            self.pet.set_state("thinking" if data.get("on") else "idle")
            if data.get("on"):
                self.panel.set_status("thinking")
                if self.cfg.notch_mode:
                    self.capsule.set_text(f"{self.cfg.companion_name} is thinking...")
            else:
                self.panel.set_status("ready")
                if self.cfg.notch_mode:
                    self.capsule.hide_capsule()
        elif kind == "tool":
            name = data.get("name", "")
            if name:
                self.panel.set_status(f"{name}")
        elif kind == "reminder":
            commitment = data.get("commitment", {})
            text = commitment.get("text", "")
            self.pet.say(f"Reminder: {text}", 10)
            self.list_window.refresh()
            if self.tray_supported:
                self.tray.notify("Reminder", text)
            if self.cfg.notch_mode:
                self.capsule.set_text(f"Reminder: {text}")
        elif kind == "commitment_added" or kind == "commitment_changed":
            self._refresh_lists()
            if self.panel.isVisible():
                self.panel.refresh_all()
        elif kind == "job_added" or kind == "job_changed":
            if self.panel.isVisible():
                self.panel.show_page("Abilities")
                self.panel.refresh_all()
        elif kind == "agent_changed":
            agent = data.get("agent") or {}
            if self.panel.isVisible():
                self.panel.refresh_live()
            if agent.get("status") in ("done", "error") and self.tray_supported:
                title = "Agent finished" if agent.get("status") == "done" else "Agent failed"
                self.tray.notify(title, agent.get("name", ""))
                self.pet.say(f"{agent.get('name', 'Agent')} is {agent.get('status')}.", 6)
        elif kind == "card":
            self.cards.show(data.get("card", {}))
        elif kind == "avatar_pin":
            self.pet.pin(
                corner=data.get("corner"),
                x=data.get("x"),
                y=data.get("y"),
                margin=data.get("margin", 14),
                release=bool(data.get("release")),
            )
        elif kind == "show_list":
            self.list_window.show_list()
        elif kind == "skills_changed":
            if self.panel.isVisible():
                self.panel.refresh_live()
        elif kind == "learned":
            saved = data.get("saved", {})
            bits = []
            if saved.get("facts"):
                bits.append(f"{len(saved['facts'])} fact(s)")
            if saved.get("skill"):
                bits.append("a skill")
            if saved.get("lesson"):
                bits.append("a lesson")
            if bits:
                self.pet.say("I learned " + ", ".join(bits) + ".", 5)
        elif kind == "voice_text":
            self._on_voice_text(data.get("text", ""))
        elif kind == "wake":
            self.panel.show()
            self.start_talk()
        elif kind == "transcript":
            self._on_voice_text(data.get("text", ""))
        elif kind in ("focus_start", "focus_end", "focus_distracted"):
            self._focus_event(kind, data)
        elif kind == "error":
            self.pet.say(data.get("message", "Something went wrong."), 8)
        elif kind == "job_failed":
            if self.tray_supported:
                self.tray.notify("Job could not run", data.get("error", ""))
        elif kind == "draw":
            self.overlay.show_beats(data.get("beats", []))

    def _focus_event(self, kind: str, data: dict) -> None:
        if kind == "focus_start":
            task = data.get("task") or "focus"
            self.pet.say(f"Focus for {data.get('minutes', 25)} minutes: {task}", 5)
        elif kind == "focus_end":
            self.pet.say("Focus block finished. Nice work.", 8)
            if self.tray_supported:
                self.tray.notify("Focus finished", "Your focus block is over.")
        elif kind == "focus_distracted":
            app = data.get("app") or "something distracting"
            self.pet.say(f"Back to it? {app} can wait.", 6)

    def _refresh_lists(self) -> None:
        self.list_window.refresh()
        if self.panel.isVisible():
            self.panel.refresh_all()

    # ---- confirmations ---------------------------------------------------
    def _confirm_async(self, question: str, tool: str, arguments: dict) -> bool:
        box: queue.Queue = queue.Queue()
        self._confirm_queue.put(("confirm", question, [tool], box))
        try:
            return bool(box.get(timeout=180))
        except queue.Empty:
            return False

    def _ask_async(self, question: str, choices: list[str], box: queue.Queue | None = None) -> bool:
        box = box or queue.Queue()
        self._confirm_queue.put(("ask", question, choices, box))
        try:
            return bool(box.get(timeout=180))
        except queue.Empty:
            return False

    def _process_confirmations(self) -> None:
        while True:
            try:
                mode, question, choices, box = self._confirm_queue.get_nowait()
            except queue.Empty:
                return
            if mode == "confirm":
                answer = QMessageBox.question(
                    self.panel,
                    "Allow this action?",
                    f"{question}\n\nThis can change your computer.",
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                box.put(answer == QMessageBox.Yes)
            else:
                box = box if isinstance(box, queue.Queue) else queue.Queue()
                answer = QMessageBox.question(
                    self.panel,
                    choices[0] if choices else "Confirm",
                    question,
                    QMessageBox.Yes | QMessageBox.No,
                    QMessageBox.No,
                )
                box.put(answer == QMessageBox.Yes)

    # ---- screenshots / focus --------------------------------------------
    def _screenshot(self, target: str = "front") -> str:
        path = tempfile.mktemp(prefix="roamies-shot-", suffix=".png")
        try:
            from PIL import ImageGrab

            image = ImageGrab.grab()
            image.save(path, "PNG")
            return f"Screenshot saved to {path} ({image.width}x{image.height})."
        except Exception:
            try:
                import mss
                from PIL import Image

                with mss.mss() as grabber:
                    shot = grabber.grab(grabber.monitors[0])
                image = Image.frombytes("RGB", shot.size, shot.rgb)
                image.save(path, "PNG")
                return f"Screenshot saved to {path} ({image.width}x{image.height})."
            except Exception as exc:
                raise RuntimeError(f"no screenshot backend available: {exc}") from exc

    @staticmethod
    def _front_window() -> dict | None:
        if sys.platform != "win32":
            return None
        try:
            import ctypes

            user32 = ctypes.windll.user32
            hwnd = user32.GetForegroundWindow()
            length = user32.GetWindowTextLengthW(hwnd)
            buf = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buf, length + 1)
            title = buf.value
            return {"app": title, "title": title, "url": ""} if title else None
        except Exception:
            return None

    # ---- setup / brief ---------------------------------------------------
    def show_setup(self) -> None:
        self._wizard = SetupWizard(self.companion)
        self._wizard.finished_setup.connect(self._after_setup)
        self._wizard.exec_()

    def _after_setup(self) -> None:
        self.cfg = load_settings()
        self.pet.set_look(get_look(self.cfg.look))
        self.pet.set_size(self.cfg.size)
        self.tray.update_look()
        self.panel.refresh_all()
        self.pet.say(f"Hello, {self.cfg.user_name}. I'm {self.cfg.companion_name}.", 6)
        self._morning_brief()

    def _morning_brief(self) -> None:
        if not self.cfg.morning_brief:
            return
        if datetime.now().hour >= 12:
            return
        buckets = memory_store.today_later()
        today = len(buckets["today"])
        jobs = job_store.list()
        next_job = next((j for j in jobs if j.get("due") and not j.get("paused")), None)
        bits = []
        if today:
            bits.append(f"{today} thing(s) on the list today")
        if next_job:
            bits.append(f"next job \"{next_job['title']}\" at {fmt_when(next_job['due'], now_ms())}")
        if not bits:
            return
        message = "Good morning, " + self.cfg.user_name + ". " + "; ".join(bits) + "."
        self.pet.say(message, 10)
        if self.tray_supported:
            self.tray.notify("Morning brief", message)

    # ---- quit ------------------------------------------------------------
    def quit(self) -> None:
        with contextlib.suppress(Exception):
            self.companion.stop_scheduler()
        try:
            self.cards.close_all()
            self.overlay.close()
            self.tray.icon.hide()
        except Exception:
            pass
        if self._hotkeys:
            try:
                import keyboard

                keyboard.unhook_all_hotkeys()
            except Exception:
                pass
        self.app.quit()


def run(show_setup: bool | None = None) -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("JAMES")
    app.setQuitOnLastWindowClosed(False)
    app.setStyleSheet(STYLESHEET)
    controller = CompanionApp(app, show_setup=show_setup)
    app._roamies = controller  # keep a reference alive
    return app.exec_()


__all__ = ["CompanionApp", "run"]
