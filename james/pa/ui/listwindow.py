"""The floating reminders list (Today and Later)."""

from __future__ import annotations

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtWidgets import (
    QCheckBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..memory import memory_store
from ..store import fmt_when, now_ms
from .theme import CORAL, LINE, MUTED, app_font


class ListWindow(QWidget):
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.resize(340, 480)
        self._build()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(10000)

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame = QFrame()
        frame.setStyleSheet(
            f"QFrame#root {{ background: #161c25; border: 1px solid {LINE}; border-radius: 16px; }}"
            f"QLabel {{ background: transparent; border: none; }}"
        )
        frame.setObjectName("root")
        outer.addWidget(frame)
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(14, 12, 14, 12)

        top = QHBoxLayout()
        title = QLabel("Your list")
        title.setFont(app_font(13, 600))
        close = QPushButton("Close")
        close.setFixedHeight(26)
        close.clicked.connect(self.hide)
        top.addWidget(title)
        top.addStretch(1)
        top.addWidget(close)
        lay.addLayout(top)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        self.body = QWidget()
        self.body_lay = QVBoxLayout(self.body)
        self.body_lay.setContentsMargins(0, 4, 0, 4)
        self.body_lay.setSpacing(6)
        self.body_lay.addStretch(1)
        scroll.setWidget(self.body)
        lay.addWidget(scroll, 1)

        self.foot = QLabel("")
        self.foot.setStyleSheet(f"color: {MUTED}; font-size: 11px;")
        lay.addWidget(self.foot)

    def refresh(self) -> None:
        while self.body_lay.count() > 1:
            item = self.body_lay.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()
        buckets = memory_store.today_later()
        if not buckets["today"] and not buckets["later"]:
            empty = QLabel("Nothing on the list.")
            empty.setStyleSheet(f"color: {MUTED};")
            self.body_lay.insertWidget(0, empty)
        for label, items in (("TODAY", buckets["today"]), ("LATER", buckets["later"])):
            if not items:
                continue
            head = QLabel(label)
            head.setFont(app_font(9, 700))
            head.setStyleSheet(f"color: {MUTED}; padding-top: 6px;")
            self.body_lay.insertWidget(self.body_lay.count() - 1, head)
            for item in items:
                self.body_lay.insertWidget(self.body_lay.count() - 1, self._row(item))
        done = len(buckets["done"])
        self.foot.setText(f"{done} finished today" if done else "")

    def _row(self, item: dict) -> QWidget:
        row = QWidget()
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 1, 0, 1)
        check = QCheckBox()
        check.setChecked(bool(item.get("done")))
        check.stateChanged.connect(lambda state, cid=item["id"]: self._toggle(cid, state))
        text = QLabel(item.get("text", ""))
        text.setWordWrap(True)
        text.setStyleSheet(f"color: {CORAL if item.get('overdue') else '#e9f0fa'};")
        when = QLabel(fmt_when(item.get("due"), now_ms()) if item.get("due") else "")
        when.setStyleSheet(f"color: {MUTED}; font-size: 10.5px;")
        lay.addWidget(check)
        lay.addWidget(text, 1)
        lay.addWidget(when)
        return row

    def _toggle(self, commitment_id: str, state: int) -> None:
        memory_store.update_commitment(commitment_id, status="done" if state else "open")
        QTimer.singleShot(120, self.refresh)

    def show_list(self) -> None:
        self.refresh()
        screen = self.screen().availableGeometry() if self.screen() else None
        if screen:
            self.move(screen.left() + 32, screen.bottom() - self.height() - 60)
        self.show()
        self.raise_()


__all__ = ["ListWindow"]
