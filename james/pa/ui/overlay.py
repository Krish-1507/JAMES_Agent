"""Screen overlay for drawing and cards.

The overlay is a click-through, transparent, always-on-top sheet across every
screen. It draws rings, arrows, labels and other marks while the companion
talks. Cards are separate small windows that sit beside the work.

Click-through is best-effort: on Windows the sheet ignores the mouse, while
cards can be dragged and closed.
"""

from __future__ import annotations

import math

from PyQt5.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QFont, QPainter, QPen
from PyQt5.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..cards import (
    BarsCard,
    ChecklistCard,
    FlowCard,
    TableCard,
    TextCard,
    TimelineCard,
    card_from_dict,
)
from .theme import ACCENT, BG, CARD, LINE, MUTED, TEXT, TONE, color

_BEAT_MS = 2600
_MAX_CARDS = 3


class DrawOverlay(QWidget):
    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.marks: list[dict] = []
        self.caption = ""
        self.opacity = 1.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._fade)
        self._beats: list[dict] = []
        self._beat_index = 0
        self._beat_timer = QTimer(self)
        self._beat_timer.setSingleShot(True)
        self._beat_timer.timeout.connect(self._next_beat)
        self._relayout()

    def _relayout(self) -> None:
        screens = QApplication.screens()
        if not screens:
            return
        geo = screens[0].geometry()
        for screen in screens[1:]:
            geo = geo.united(screen.geometry())
        self._origin = geo.topLeft()
        self.setGeometry(geo)

    def show_beats(self, beats: list[dict]) -> None:
        self._beats = [b for b in (beats or []) if isinstance(b, dict)][:12]
        self._beat_index = 0
        if not self._beats:
            self.clear()
            return
        self._relayout()
        self.show()
        self.raise_()
        self._next_beat()

    def _next_beat(self) -> None:
        if self._beat_index >= len(self._beats):
            self.clear()
            return
        beat = self._beats[self._beat_index]
        self.marks = [m for m in beat.get("marks", []) if isinstance(m, dict)][:40]
        self.caption = str(beat.get("say", ""))[:180]
        self.opacity = 1.0
        self._beat_index += 1
        self.update()
        self._timer.start(60)
        wait = beat.get("wait")
        delay = 6500 if wait == "click" else _BEAT_MS
        self._beat_timer.start(delay)

    def _fade(self) -> None:
        self.opacity -= 0.02
        if self.opacity <= 0:
            self._timer.stop()
            self.marks = []
            self.caption = ""
        self.update()

    def clear(self) -> None:
        self._beats = []
        self.marks = []
        self.caption = ""
        self._timer.stop()
        self._beat_timer.stop()
        self.update()
        self.hide()

    def point_at(self, x: float, y: float, label: str = "") -> None:
        self._beats = []
        self.marks = [{"kind": "ring", "x": x - 34, "y": y - 34, "w": 68, "h": 68, "label": label}]
        self.caption = ""
        self.opacity = 1.0
        self._relayout()
        self.show()
        self.raise_()
        self._timer.start(60)

    def paintEvent(self, event) -> None:
        if not self.marks and not self.caption:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setOpacity(max(0.0, self.opacity))
        for mark in self.marks:
            self._paint_mark(p, mark)
        if self.caption:
            self._paint_caption(p)

    def _paint_mark(self, p: QPainter, mark: dict) -> None:
        tone = TONE.get(str(mark.get("tone", "accent")), ACCENT)
        x, y = float(mark.get("x", 0)), float(mark.get("y", 0))
        w, h = float(mark.get("w", 0)), float(mark.get("h", 0))
        rect = QRectF(x, y, w, h)
        kind = str(mark.get("kind", "ring"))
        p.setBrush(Qt.NoBrush)
        if kind in ("ring", "frame", "spotlight", "hover"):
            p.setPen(QPen(color(tone, 235), 3 if kind != "spotlight" else 1))
            if kind == "spotlight":
                p.setBrush(color("#000000", 120))
                p.drawRect(self.rect())
                p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(rect, min(18.0, max(6.0, min(w, h) / 4)), min(18.0, max(6.0, min(w, h) / 4)))
        elif kind == "point":
            p.setPen(QPen(color(tone, 120), 6))
            p.setBrush(color(tone, 235))
            p.drawEllipse(rect.center(), 7, 7)
        elif kind in ("underline", "strike"):
            yy = rect.bottom() if kind == "underline" else rect.center().y()
            p.setPen(QPen(color(tone, 235), 3, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(QPointF(rect.left(), yy), QPointF(rect.right(), yy))
        elif kind in ("check", "cross"):
            p.setPen(QPen(color(tone, 245), 4, Qt.SolidLine, Qt.RoundCap))
            c = rect.center()
            r = max(10.0, min(w, h) / 2)
            if kind == "check":
                p.drawLine(QPointF(c.x() - r * 0.6, c.y()), QPointF(c.x() - r * 0.15, c.y() + r * 0.5))
                p.drawLine(QPointF(c.x() - r * 0.15, c.y() + r * 0.5), QPointF(c.x() + r * 0.7, c.y() - r * 0.55))
            else:
                p.drawLine(QPointF(c.x() - r * 0.6, c.y() - r * 0.6), QPointF(c.x() + r * 0.6, c.y() + r * 0.6))
                p.drawLine(QPointF(c.x() + r * 0.6, c.y() - r * 0.6), QPointF(c.x() - r * 0.6, c.y() + r * 0.6))
        elif kind == "num":
            p.setPen(Qt.NoPen)
            p.setBrush(color(tone, 235))
            p.drawEllipse(rect.center(), 15, 15)
            p.setPen(color("#07222a"))
            p.setFont(QFont("Segoe UI", 10, QFont.Bold))
            p.drawText(rect, Qt.AlignCenter, str(mark.get("text") or mark.get("n") or ""))
        elif kind in ("label", "write", "text"):
            text = str(mark.get("text") or mark.get("label") or "")
            if not text:
                return
            size = 17 if kind == "write" else 12
            p.setFont(QFont("Segoe UI", size, QFont.DemiBold if kind != "label" else QFont.Normal))
            metrics = p.fontMetrics()
            pad = 7
            tw = min(metrics.horizontalAdvance(text) + pad * 2, 420)
            th = metrics.height() + pad * 2
            box = QRectF(x, y - th if y > th else y, tw, th)
            p.setPen(QPen(color(tone, 160), 1))
            p.setBrush(color(BG, 225))
            p.drawRoundedRect(box, 8, 8)
            p.setPen(color(TEXT))
            p.drawText(box.adjusted(pad, 2, -pad, -2), Qt.AlignVCenter | Qt.AlignLeft, text)
        elif kind in ("connect", "arrow", "trace"):
            start = QPointF(x, y)
            end = QPointF(float(mark.get("to_x", x + w)), float(mark.get("to_y", y + h)))
            p.setPen(QPen(color(tone, 235), 3, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(start, end)
            ang = math.atan2(end.y() - start.y(), end.x() - start.x())
            for delta in (2.6, -2.6):
                p.drawLine(
                    end,
                    QPointF(end.x() + 14 * math.cos(ang + delta), end.y() + 14 * math.sin(ang + delta)),
                )

    def _paint_caption(self, p: QPainter) -> None:
        p.setFont(QFont("Segoe UI", 12))
        metrics = p.fontMetrics()
        text = self.caption
        w = min(metrics.horizontalAdvance(text) + 28, 620)
        h = metrics.height() + 20
        x = self.width() / 2 - w / 2
        y = self.height() - h - 90
        p.setPen(QPen(color(LINE), 1))
        p.setBrush(color(BG, 232))
        p.drawRoundedRect(QRectF(x, y, w, h), 12, 12)
        p.setPen(color(TEXT))
        p.drawText(QRectF(x + 14, y, w - 28, h), Qt.AlignVCenter | Qt.AlignLeft, text)


class CardWindow(QWidget):
    closed = pyqtSignal(object)

    def __init__(self, card: dict):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.card = card
        self._drag = None
        self._build()
        self.adjustSize()
        self.resize(min(420, max(300, self.width())))

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        frame = QFrame()
        frame.setStyleSheet(
            f"QFrame {{ background: {CARD}; border: 1px solid {LINE}; border-radius: 14px; }}"
            f"QLabel {{ border: none; background: transparent; }}"
        )
        outer.addWidget(frame)
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(14, 12, 14, 12)
        top = QHBoxLayout()
        title = QLabel(str(self.card.get("title") or self.card.get("kind", "Card")).strip() or "Card")
        title.setStyleSheet(f"color: {TEXT}; font-size: 14px; font-weight: 600;")
        close = QPushButton("x")
        close.setFixedSize(24, 24)
        close.setStyleSheet(f"QPushButton {{ color: {ACCENT}; border: none; background: transparent; }}")
        close.clicked.connect(self.close)
        top.addWidget(title, 1)
        top.addWidget(close)
        lay.addLayout(top)
        body = QLabel(_card_html(self.card))
        body.setWordWrap(True)
        body.setTextFormat(Qt.RichText)
        body.setStyleSheet(f"color: {TEXT}; font-size: 12.5px;")
        lay.addWidget(body)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(screen.right() - self.width() - 32, screen.top() + 90)

    def closeEvent(self, event) -> None:
        self.closed.emit(self)
        super().closeEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._drag = event.globalPos() - self.pos()

    def mouseMoveEvent(self, event) -> None:
        if self._drag is not None and event.buttons() & Qt.LeftButton:
            self.move(event.globalPos() - self._drag)

    def mouseReleaseEvent(self, event) -> None:
        self._drag = None


def _card_html(card: dict) -> str:
    try:
        parsed = card_from_dict(card)
    except Exception:
        return ""
    if isinstance(parsed, TextCard):
        return _esc(parsed.text).replace("\n", "<br>")
    if isinstance(parsed, ChecklistCard):
        return "<br>".join(f"{'[x]' if it.get('done') else '[ ]'} {_esc(it['text'])}" for it in parsed.items)
    if isinstance(parsed, TableCard):
        head = "".join(f"<th align='left' style='padding:3px 8px;color:{MUTED};'>{_esc(c)}</th>" for c in parsed.columns)
        rows = "".join(
            "<tr>" + "".join(f"<td style='padding:3px 8px;'>{_esc(c)}</td>" for c in row) + "</tr>" for row in parsed.rows
        )
        return f"<table style='border-collapse:collapse;'><tr>{head}</tr>{rows}</table>"
    if isinstance(parsed, BarsCard):
        top = max([it["value"] for it in parsed.items] or [1.0])
        rows = []
        for it in parsed.items:
            pct = int(100 * it["value"] / (float(it.get("max") or top) or 1))
            rows.append(
                f"<div style='margin:3px 0;'>{_esc(it['label'])} "
                f"<span style='color:{ACCENT};'>{'|' * max(1, min(24, pct // 4))}</span> "
                f"{it['value']:g}{_esc(parsed.unit)}</div>"
            )
        return "".join(rows)
    if isinstance(parsed, TimelineCard):
        return "<br>".join(
            f"<b>{_esc(it.get('when', ''))}</b> {_esc(it['title'])}" + (f"<br><span style='color:{MUTED};'>{_esc(it['detail'])}</span>" if it.get("detail") else "")
            for it in parsed.items
        )
    if isinstance(parsed, FlowCard):
        by_id = {n["id"]: n["label"] for n in parsed.nodes}
        rows = [f"<b>{_esc(n['label'])}</b>" for n in parsed.nodes]
        rows += [f"<span style='color:{MUTED};'>{_esc(by_id.get(e['from'], ''))} -> {_esc(by_id.get(e['to'], ''))}</span>" for e in parsed.edges]
        return "<br>".join(rows)
    return ""


def _esc(value) -> str:
    return str(value).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class CardHost:
    """Keeps a few cards open, newest nearest the top."""

    def __init__(self):
        self.cards: list[CardWindow] = []

    def show(self, card: dict) -> CardWindow:
        window = CardWindow(card)
        window.closed.connect(self._closed)
        self.cards.append(window)
        while len(self.cards) > _MAX_CARDS:
            old = self.cards.pop(0)
            old.close()
        self._layout()
        window.show()
        return window

    def close_all(self) -> None:
        for window in list(self.cards):
            window.close()
        self.cards = []

    def _closed(self, window) -> None:
        if window in self.cards:
            self.cards.remove(window)
        self._layout()

    def _layout(self) -> None:
        screen = QApplication.primaryScreen().availableGeometry()
        y = screen.top() + 90
        for window in reversed(self.cards):
            window.move(screen.right() - window.width() - 32, y)
            y += window.height() + 12


__all__ = ["CardHost", "CardWindow", "DrawOverlay"]
