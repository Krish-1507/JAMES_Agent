"""A quick type-to-ask bar that appears near the companion."""

from __future__ import annotations

from PyQt5.QtCore import Qt, pyqtSignal
from PyQt5.QtWidgets import QFrame, QHBoxLayout, QLineEdit, QPushButton, QVBoxLayout, QWidget

from .theme import LINE


class AskBar(QWidget):
    submitted = pyqtSignal(str)
    talk_requested = pyqtSignal()

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(380, 62)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame = QFrame()
        frame.setStyleSheet(f"QFrame {{ background: #161c25; border: 1px solid {LINE}; border-radius: 16px; }}")
        outer.addWidget(frame)
        lay = QHBoxLayout(frame)
        lay.setContentsMargins(12, 10, 10, 10)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText("Type to ask, or press Enter...")
        self.edit.returnPressed.connect(self._submit)
        mic = QPushButton("Talk")
        mic.clicked.connect(self.talk_requested.emit)
        lay.addWidget(self.edit, 1)
        lay.addWidget(mic)

    def _submit(self) -> None:
        text = self.edit.text().strip()
        if text:
            self.edit.clear()
            self.hide()
            self.submitted.emit(text)

    def reveal(self, near: QWidget | None = None) -> None:
        self.show()
        if near is not None:
            screen = self.screen().availableGeometry() if self.screen() else None
            x = near.x() + near.width() // 2 - self.width() // 2
            y = near.y() - self.height() - 10
            if screen:
                x = max(screen.left() + 10, min(x, screen.right() - self.width() - 10))
                y = max(screen.top() + 10, y)
            self.move(int(x), int(y))
        self.edit.setFocus()
        self.raise_()

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.hide()
        else:
            super().keyPressEvent(event)


__all__ = ["AskBar"]
