"""The desktop companion itself.

A frameless, always-on-top, transparent window that draws the chosen look with
QPainter. It bobs when idle, pulses when listening, spins while thinking and
moves its mouth while speaking, follows the cursor or stays pinned, and shows a
short speech bubble.
"""

from __future__ import annotations

import math

from PyQt5.QtCore import QPoint, QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt5.QtGui import QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PyQt5.QtWidgets import QApplication, QWidget

from ..looks import Look
from .theme import CARD, LINE, TEXT, color

_SIZES = {"default": 1.0, "small": 0.64, "cursor": 0.5}


class PetWindow(QWidget):
    clicked = pyqtSignal()
    double_clicked = pyqtSignal()
    context_requested = pyqtSignal(QPoint)

    def __init__(self, look: Look, size: str = "default"):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setWindowTitle("PA")
        self.look = look
        self.scale = _SIZES.get(size, 1.0)
        self.state = "idle"  # idle | listening | thinking | speaking
        self.mouth_level = 0.0
        self.bubble_text = ""
        self.phase = 0.0
        self.follow = True
        self.pinned: dict | None = None
        self._dragging = False
        self._drag_offset = QPoint()
        self._moved = False
        self._resize()
        self._place_near_cursor(initial=True)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._tick)
        self.timer.start(33)

    # ---- geometry --------------------------------------------------------
    def _base(self) -> tuple[int, int]:
        return int(150 * self.scale), int(160 * self.scale)

    def _resize(self) -> None:
        bw, bh = self._base()
        self.bubble_h = int(86 * self.scale)
        self.setFixedSize(bw + int(40 * self.scale), bh + self.bubble_h + int(8 * self.scale))

    def body_rect(self) -> QRectF:
        bw, bh = self._base()
        return QRectF((self.width() - bw) / 2, self.height() - bh - 4, bw, bh)

    def _place_near_cursor(self, initial: bool = False) -> None:
        screen = QApplication.screenAt(QPoint(*self._cursor_xy())) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        x = area.right() - self.width() - 24
        y = area.bottom() - self.height() - 24
        if not initial:
            cx, cy = self._cursor_xy()
            x, y = cx + 24, cy + 20
        self.move(int(max(area.left(), min(x, area.right() - self.width()))),
                  int(max(area.top(), min(y, area.bottom() - self.height()))))

    @staticmethod
    def _cursor_xy() -> tuple[int, int]:
        from PyQt5.QtGui import QCursor

        p = QCursor.pos()
        return p.x(), p.y()

    # ---- public API ------------------------------------------------------
    def set_look(self, look: Look) -> None:
        self.look = look
        self.update()

    def set_size(self, size: str) -> None:
        old = self.scale
        self.scale = _SIZES.get(size, 1.0)
        if self.scale != old:
            self._resize()
            self.update()

    def set_state(self, state: str) -> None:
        if state != self.state:
            self.state = state
            self.update()

    def set_mouth(self, level: float) -> None:
        self.mouth_level = max(0.0, min(1.0, float(level)))
        self.update()

    def say(self, text: str, seconds: int = 7) -> None:
        self.bubble_text = " ".join(str(text or "").split())[:180]
        self.update()
        if self.bubble_text:
            QTimer.singleShot(seconds * 1000, self._clear_bubble)

    def _clear_bubble(self) -> None:
        self.bubble_text = ""
        self.update()

    def pin(self, *, corner: str | None = None, x=None, y=None, margin: int = 14, release: bool = False) -> None:
        if release:
            self.pinned = None
            self.follow = True
            return
        self.follow = False
        self.pinned = {"corner": corner, "x": x, "y": y, "margin": margin}
        self._move_pinned()

    def _move_pinned(self) -> None:
        if not self.pinned:
            return
        screen = QApplication.primaryScreen()
        area = screen.availableGeometry()
        m = int(self.pinned.get("margin") or 14)
        corner = self.pinned.get("corner")
        if corner:
            x = area.left() + m
            if corner in ("top-right", "bottom-right"):
                x = area.right() - self.width() - m
            if corner == "center":
                x = area.center().x() - self.width() // 2
            y = area.top() + m
            if corner in ("bottom-left", "bottom-right"):
                y = area.bottom() - self.height() - m
            if corner == "center":
                y = area.center().y() - self.height() // 2
        else:
            x = self.pinned.get("x") if self.pinned.get("x") is not None else self.x()
            y = self.pinned.get("y") if self.pinned.get("y") is not None else self.y()
        self.move(int(x), int(y))

    # ---- animation -------------------------------------------------------
    def _tick(self) -> None:
        self.phase += 0.08
        if self.follow and not self._dragging:
            cx, cy = self._cursor_xy()
            tx, ty = cx + 26, cy + 18
            screen = QApplication.screenAt(QPoint(cx, cy)) or QApplication.primaryScreen()
            area = screen.availableGeometry()
            tx = max(area.left(), min(tx, area.right() - self.width()))
            ty = max(area.top(), min(ty, area.bottom() - self.height()))
            self.move(int(self.x() + (tx - self.x()) * 0.16), int(self.y() + (ty - self.y()) * 0.16))
        elif not self.follow and self.pinned:
            self._move_pinned()
        self.update()

    # ---- painting --------------------------------------------------------
    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        if self.bubble_text:
            self._paint_bubble(p)
        self._paint_body(p)

    def _paint_bubble(self, p: QPainter) -> None:
        rect = QRectF(2, 2, self.width() - 4, self.bubble_h)
        p.setPen(QPen(color(LINE), 1))
        p.setBrush(color(CARD, 238))
        p.drawRoundedRect(rect, 14, 14)
        tail = QPainterPath()
        tail.moveTo(self.width() / 2 - 8, rect.bottom() - 1)
        tail.lineTo(self.width() / 2, rect.bottom() + 10)
        tail.lineTo(self.width() / 2 + 8, rect.bottom() - 1)
        p.setBrush(color(CARD, 238))
        p.setPen(Qt.NoPen)
        p.drawPath(tail)
        p.setPen(color(TEXT))
        p.setFont(QFont("Segoe UI", max(8, int(9.5 * self.scale))))
        p.drawText(
            rect.adjusted(12, 9, -12, -9),
            Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignVCenter,
            self.bubble_text,
        )

    def _paint_body(self, p: QPainter) -> None:
        rect = self.body_rect()
        bob = math.sin(self.phase) * 3 * self.scale
        rect = rect.translated(0, bob)
        cx = rect.center().x()
        cy = rect.center().y()
        accent = self.look.accent
        pal = self.look.palette

        if self.state == "listening":
            pulse = 0.5 + 0.5 * math.sin(self.phase * 2.2)
            p.setPen(QPen(color(accent, int(90 + 110 * pulse)), 2))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(rect.center(), rect.width() * 0.46, rect.height() * 0.44)

        glow = QRadialGradient(QPointF(cx, cy), rect.width() * 0.7)
        glow.setColorAt(0.0, color(accent, 70))
        glow.setColorAt(1.0, color(accent, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(cx, cy), rect.width() * 0.7, rect.height() * 0.7)

        self._paint_james(p, rect, pal, accent)

        if self.state == "thinking":
            self._paint_thinking(p, rect, accent)

    def _paint_james(self, p: QPainter, rect: QRectF, pal, accent) -> None:
        radius = min(rect.width(), rect.height()) * 0.40
        center = QPointF(rect.center().x(), rect.center().y() + 2)
        pulse = self.mouth_level if self.state == "speaking" else 0.0
        glow = 0.5 + 0.5 * math.sin(self.phase * 1.7)

        for i, tilt in enumerate((0.30, 0.48, 0.20)):
            p.save()
            p.translate(center)
            p.rotate(self.phase * (22 + i * 13) + i * 62)
            p.setPen(QPen(color(accent, 38 + int(42 * glow)), 1.1 + i * 0.25))
            p.setBrush(Qt.NoBrush)
            p.drawEllipse(QRectF(-radius * 1.16, -radius * tilt, radius * 2.32, radius * tilt * 2))
            p.restore()

        shell = QRadialGradient(center, radius)
        shell.setColorAt(0.0, color(pal[3], 250))
        shell.setColorAt(0.38, color(pal[1], 230))
        shell.setColorAt(0.78, color(pal[2], 245))
        shell.setColorAt(1.0, color(pal[2], 225))
        p.setBrush(shell)
        p.setPen(QPen(color(pal[0], 170), 1.3))
        p.drawEllipse(center, radius, radius)

        halo = QRadialGradient(center, radius * (0.72 + 0.08 * pulse))
        halo.setColorAt(0.0, color(pal[0], 235))
        halo.setColorAt(0.35, color(accent, 140 + int(70 * pulse)))
        halo.setColorAt(1.0, color(accent, 0))
        p.setBrush(halo)
        p.setPen(Qt.NoPen)
        p.drawEllipse(center, radius * (0.72 + 0.08 * pulse), radius * (0.72 + 0.08 * pulse))

        core = radius * (0.20 + 0.05 * pulse)
        p.setBrush(color("#ffffff", 245))
        p.drawEllipse(center, core, core)
        p.setBrush(color(accent, 90))
        p.drawEllipse(center, core * 1.9, core * 1.9)

        for i in range(16):
            angle = self.phase * 0.75 + i * (math.tau / 16)
            orbit = radius * (0.62 + 0.18 * abs(math.sin(self.phase * 0.6 + i)))
            x = center.x() + math.cos(angle) * orbit
            y = center.y() + math.sin(angle) * orbit * 0.72
            size = 1.6 + (i % 3) * 0.6
            p.setBrush(color(pal[0], 150 if i % 2 else 235))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(x, y), size, size)

        p.setBrush(color("#ffffff", 105))
        p.drawEllipse(
            QPointF(center.x() - radius * 0.30, center.y() - radius * 0.34),
            radius * 0.16,
            radius * 0.10,
        )

    def _paint_globe(self, p: QPainter, rect: QRectF, pal, accent) -> None:
        radius = min(rect.width(), rect.height()) * 0.40
        center = QPointF(rect.center().x(), rect.center().y() + 2)
        grad = QRadialGradient(center, radius)
        grad.setColorAt(0.0, color(pal[3], 245))
        grad.setColorAt(0.55, color(pal[1], 220))
        grad.setColorAt(1.0, color(pal[2], 235))
        p.setBrush(grad)
        p.setPen(QPen(color(pal[0], 160), 1.5))
        p.drawEllipse(center, radius, radius)
        for i in range(14):
            a = self.phase * 0.9 + i * (math.tau / 14)
            r = radius * (0.55 + 0.35 * abs(math.sin(self.phase * 0.7 + i)))
            x = center.x() + math.cos(a) * r
            y = center.y() + math.sin(a) * r * 0.55
            p.setBrush(color(pal[0], 150 if i % 2 else 235))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(x, y), 2.2, 2.2)
        self._paint_eyes(p, center, radius, accent, spread=0.34, y=0.0)
        self._paint_mouth(p, center, radius, accent, y=0.34)

    def _paint_blob(self, p: QPainter, rect: QRectF, pal, accent) -> None:
        w, h = rect.width() * 0.62, rect.height() * 0.56
        center = rect.center()
        path = QPainterPath()
        path.addEllipse(QPointF(center.x(), center.y()), w / 2, h / 2)
        grad = QLinearGradient(center.x(), center.y() - h / 2, center.x(), center.y() + h / 2)
        grad.setColorAt(0.0, color(pal[0]))
        grad.setColorAt(1.0, color(pal[1]))
        p.setBrush(grad)
        p.setPen(QPen(color(pal[2], 180), 2))
        p.drawPath(path)
        p.setBrush(color(pal[0], 90))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(center.x() - w * 0.18, center.y() - h * 0.22), w * 0.12, h * 0.09)
        self._paint_eyes(p, center, min(w, h) / 2, accent, spread=0.36, y=-0.08, big=True)
        self._paint_mouth(p, center, min(w, h) / 2, accent, y=0.34)

    def _paint_robot(self, p: QPainter, rect: QRectF, pal, accent) -> None:
        w, h = rect.width() * 0.56, rect.height() * 0.56
        body = QRectF(rect.center().x() - w / 2, rect.center().y() - h / 2, w, h)
        p.setBrush(color(pal[0]))
        p.setPen(QPen(color(pal[1], 180), 2))
        p.drawRoundedRect(body, w * 0.24, w * 0.24)
        visor = body.adjusted(w * 0.13, h * 0.22, -w * 0.13, -h * 0.34)
        p.setBrush(color(pal[2]))
        p.setPen(QPen(color(pal[1], 120), 1))
        p.drawRoundedRect(visor, visor.height() * 0.35, visor.height() * 0.35)
        ex = visor.center().x()
        ey = visor.center().y()
        p.setBrush(color(accent))
        p.setPen(Qt.NoPen)
        r = visor.height() * 0.22
        p.drawEllipse(QPointF(ex, ey), r * 1.3, r)
        p.setBrush(color("#ffffff", 230))
        p.drawEllipse(QPointF(ex - r * 0.45, ey - r * 0.3), r * 0.35, r * 0.3)
        p.setPen(QPen(color(pal[1], 200), max(2.0, 2 * self.scale)))
        p.drawLine(QPointF(rect.center().x(), body.top()), QPointF(rect.center().x(), body.top() - h * 0.14))
        p.setBrush(color(pal[1]))
        p.setPen(Qt.NoPen)
        p.drawEllipse(QPointF(rect.center().x(), body.top() - h * 0.16), 3.2, 3.2)
        self._paint_mouth(p, QPointF(rect.center().x(), visor.bottom() + h * 0.08), w * 0.3, accent, y=0.0, small=True)

    def _paint_person(self, p: QPainter, rect: QRectF, pal, accent) -> None:
        w = rect.width() * 0.52
        head = QRectF(rect.center().x() - w / 2, rect.top() + rect.height() * 0.16, w, w * 1.05)
        skin = color(pal[0])
        hair = color(pal[1])
        p.setBrush(hair)
        p.setPen(Qt.NoPen)
        p.drawEllipse(head.adjusted(-w * 0.06, -w * 0.10, w * 0.06, w * 0.18))
        if self.look.id == "anime":
            for sign in (-1, 1):
                tail = QPainterPath()
                x = head.center().x() + sign * head.width() * 0.46
                tail.moveTo(x, head.top() + head.height() * 0.34)
                tail.cubicTo(x + sign * w * 0.34, head.top(), x + sign * w * 0.52, head.bottom() * 0.92, x + sign * w * 0.18, head.bottom() + w * 0.26)
                p.setPen(QPen(hair, max(4.0, w * 0.11), Qt.SolidLine, Qt.RoundCap))
                p.setBrush(Qt.NoBrush)
                p.drawPath(tail)
        if self.look.id == "rita":
            p.setBrush(color(pal[1]))
            p.setPen(Qt.NoPen)
            p.drawEllipse(head.adjusted(-w * 0.10, -w * 0.16, -w * 0.10, w * 0.30))
        p.setBrush(skin)
        p.setPen(QPen(color(pal[2], 120), 1.4))
        p.drawEllipse(head)
        p.setBrush(hair)
        p.setPen(Qt.NoPen)
        fringe = QPainterPath()
        fringe.moveTo(head.left() + head.width() * 0.06, head.top() + head.height() * 0.36)
        fringe.cubicTo(
            head.left() + head.width() * 0.28,
            head.top() - head.height() * 0.04,
            head.right() - head.width() * 0.22,
            head.top() - head.height() * 0.02,
            head.right() - head.width() * 0.04,
            head.top() + head.height() * 0.34,
        )
        fringe.lineTo(head.right() - head.width() * 0.08, head.top() + head.height() * 0.14)
        fringe.cubicTo(
            head.center().x(),
            head.top() + head.height() * 0.24,
            head.left() + head.width() * 0.24,
            head.top() + head.height() * 0.20,
            head.left() + head.width() * 0.06,
            head.top() + head.height() * 0.36,
        )
        p.drawPath(fringe)
        self._paint_eyes(p, head.center(), head.width() * 0.5, accent, spread=0.36, y=-0.12, iris="#20242c")
        self._paint_mouth(p, head.center(), head.width() * 0.5, accent, y=0.30)
        if self.look.id == "adrian":
            p.setBrush(hair)
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(
                QRectF(head.center().x() - head.width() * 0.30, head.bottom() - head.height() * 0.16, head.width() * 0.60, head.height() * 0.22),
                5,
                5,
            )
        if self.look.id == "rita":
            for sign in (-1, 1):
                gx = head.center().x() + sign * head.width() * 0.18
                gy = head.center().y() - head.height() * 0.12
                p.setBrush(color(pal[2], 40))
                p.setPen(QPen(color(pal[2], 230), max(1.4, 1.6 * self.scale)))
                p.drawEllipse(QPointF(gx, gy), head.width() * 0.13, head.width() * 0.11)
        p.setBrush(color(pal[1]))
        p.setPen(Qt.NoPen)
        body_top = head.bottom() - head.height() * 0.02
        p.drawRoundedRect(
            QRectF(head.center().x() - w * 0.42, body_top, w * 0.84, rect.bottom() - body_top + 2),
            w * 0.30,
            w * 0.24,
        )

    def _paint_eyes(self, p: QPainter, center: QPointF, radius: float, accent, *, spread=0.34, y=0.0, big=False, iris=None) -> None:
        eye_r = radius * (0.15 if big else 0.11)
        for sign in (-1, 1):
            ex = center.x() + sign * radius * spread
            ey = center.y() + radius * y
            if "blink" and math.sin(self.phase * 0.5) > 0.985:
                p.setPen(QPen(color(TEXT, 220), max(1.5, eye_r * 0.5)))
                p.drawLine(QPointF(ex - eye_r, ey), QPointF(ex + eye_r, ey))
                continue
            p.setBrush(color("#ffffff", 245))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(ex, ey), eye_r, eye_r * 1.18)
            p.setBrush(color(iris or "#14202a"))
            p.drawEllipse(QPointF(ex + sign * eye_r * 0.08, ey + eye_r * 0.12), eye_r * 0.52, eye_r * 0.66)
            p.setBrush(color(accent, 240))
            p.drawEllipse(QPointF(ex + sign * eye_r * 0.18, ey + eye_r * 0.18), eye_r * 0.20, eye_r * 0.24)
            p.setBrush(color("#ffffff", 230))
            p.drawEllipse(QPointF(ex - eye_r * 0.28, ey - eye_r * 0.30), eye_r * 0.22, eye_r * 0.20)

    def _paint_mouth(self, p: QPainter, center: QPointF, radius: float, accent, *, y: float, small: bool = False) -> None:
        mx = center.x()
        my = center.y() + radius * y
        width = radius * (0.28 if small else 0.40)
        if self.state == "speaking":
            openness = 0.25 + self.mouth_level * 0.9
            p.setBrush(color("#1a1116", 235))
            p.setPen(QPen(color(accent, 200), 1.2))
            p.drawEllipse(QPointF(mx, my), width * 0.5, radius * 0.10 * openness)
        else:
            p.setPen(QPen(color("#1a1116", 210), max(1.6, radius * 0.045)))
            p.setBrush(Qt.NoBrush)
            path = QPainterPath()
            path.moveTo(mx - width * 0.5, my)
            path.quadTo(mx, my + radius * 0.10, mx + width * 0.5, my)
            p.drawPath(path)

    def _paint_thinking(self, p: QPainter, rect: QRectF, accent: str) -> None:
        for i in range(3):
            level = 0.35 + 0.65 * abs(math.sin(self.phase * 1.6 - i * 0.7))
            x = rect.center().x() + (i - 1) * rect.width() * 0.10
            y = rect.top() + rect.height() * 0.06 - level * rect.height() * 0.05
            p.setBrush(color(accent, int(90 + 150 * level)))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(x, y), 3.2 * self.scale, 3.2 * self.scale)

    # ---- mouse -----------------------------------------------------------
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._dragging = True
            self._moved = False
            self._drag_offset = event.globalPos() - self.pos()
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._dragging:
            target = event.globalPos() - self._drag_offset
            if (target - self.pos()).manhattanLength() > 3:
                self._moved = True
            self.follow = False
            self.pinned = {"corner": None, "x": target.x(), "y": target.y(), "margin": 14}
            self.move(target)
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton and self._dragging:
            self._dragging = False
            if not self._moved:
                self.clicked.emit()
            event.accept()

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.double_clicked.emit()
            event.accept()

    def contextMenuEvent(self, event) -> None:
        self.context_requested.emit(event.globalPos())
        event.accept()


__all__ = ["PetWindow"]
