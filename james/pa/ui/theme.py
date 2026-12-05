"""Shared colours and small painters for the companion UI."""

from __future__ import annotations

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen

BG = "#11151c"
BG_2 = "#171d26"
CARD = "#1d2430"
LINE = "#2b3545"
TEXT = "#e9f0fa"
MUTED = "#93a1b5"
ACCENT = "#7ff3ff"
TEAL = "#38e07b"
AMBER = "#f6b73c"
CORAL = "#ff6b6b"
LILAC = "#b07cd9"

TONE = {
    "accent": ACCENT,
    "teal": TEAL,
    "amber": AMBER,
    "coral": CORAL,
    "lilac": LILAC,
    "sky": "#4aa8ff",
    "lime": "#a6e22e",
    "red": CORAL,
    "white": TEXT,
}


def color(value: str, alpha: int | None = None) -> QColor:
    c = QColor(value)
    if alpha is not None:
        c.setAlpha(alpha)
    return c


def rounded(path: QPainterPath, rect: QRectF, radius: float) -> QPainterPath:
    path.addRoundedRect(rect, radius, radius)
    return path


def fill_card(p: QPainter, rect: QRectF, radius: float = 14.0, *, base: str = CARD, border: str = LINE) -> None:
    p.setPen(QPen(color(border), 1))
    grad = QLinearGradient(rect.topLeft(), rect.bottomLeft())
    grad.setColorAt(0.0, color("#232c39"))
    grad.setColorAt(1.0, color(base))
    p.setBrush(grad)
    p.drawRoundedRect(rect, radius, radius)


def app_font(size: int = 10, weight: int = QFont.Normal) -> QFont:
    f = QFont("Segoe UI", size)
    f.setWeight(weight)
    return f


def text_color(alpha: int = 255) -> QColor:
    return color(TEXT, alpha)


def draw_pill(p: QPainter, rect: QRectF, radius: float, fill: str, alpha: int = 220, border: str | None = None) -> None:
    p.setBrush(color(fill, alpha))
    p.setPen(QPen(color(border), 1) if border else Qt.NoPen)
    p.drawRoundedRect(rect, radius, radius)


def draw_dot(p: QPainter, center: QPointF, radius: float, fill: str, alpha: int = 255) -> None:
    p.setPen(Qt.NoPen)
    p.setBrush(color(fill, alpha))
    p.drawEllipse(center, radius, radius)


STYLESHEET = f"""
QWidget {{
    color: {TEXT};
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}}
QFrame#panel {{
    background: {BG};
    border: 1px solid {LINE};
    border-radius: 16px;
}}
QFrame#card {{
    background: {CARD};
    border: 1px solid {LINE};
    border-radius: 12px;
}}
QLabel#title {{ font-size: 17px; font-weight: 600; }}
QLabel#subtitle {{ color: {MUTED}; }}
QLabel#pill {{ background: {BG_2}; border-radius: 9px; padding: 3px 9px; color: {MUTED}; }}
QPushButton {{
    background: {BG_2};
    border: 1px solid {LINE};
    border-radius: 9px;
    padding: 7px 12px;
}}
QPushButton:hover {{ background: #222b38; border-color: #3a4759; }}
QPushButton:pressed {{ background: #1a212c; }}
QPushButton#accent {{ background: {ACCENT}; color: #07222a; border: none; font-weight: 600; }}
QPushButton#accent:hover {{ background: #a5f8ff; }}
QPushButton#danger {{ background: transparent; color: {CORAL}; border-color: #4a2a2f; }}
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox {{
    background: {BG_2};
    border: 1px solid {LINE};
    border-radius: 9px;
    padding: 7px 9px;
    selection-background-color: {ACCENT};
    selection-color: #07222a;
}}
QLineEdit:focus, QTextEdit:focus, QComboBox:focus {{ border-color: {ACCENT}; }}
QComboBox QAbstractItemView {{ background: {BG_2}; border: 1px solid {LINE}; selection-background-color: #26313f; }}
QListWidget, QTreeWidget, QTableWidget {{
    background: transparent;
    border: none;
    outline: 0;
}}
QListWidget::item {{ padding: 7px; border-radius: 8px; }}
QListWidget::item:selected {{ background: #26313f; }}
QListWidget::item:hover {{ background: #1e2632; }}
QTabWidget::pane {{ border: 1px solid {LINE}; border-radius: 12px; top: -1px; }}
QTabBar::tab {{
    background: transparent;
    color: {MUTED};
    padding: 8px 13px;
    border-bottom: 2px solid transparent;
}}
QTabBar::tab:selected {{ color: {TEXT}; border-bottom: 2px solid {ACCENT}; }}
QScrollBar:vertical {{ background: transparent; width: 9px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #33404f; border-radius: 4px; min-height: 28px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 5px; border: 1px solid #3a4759; background: {BG_2}; }}
QCheckBox::indicator:checked {{ background: {TEAL}; border-color: {TEAL}; }}
QToolTip {{ background: {CARD}; color: {TEXT}; border: 1px solid {LINE}; padding: 5px; }}
"""


__all__ = [
    "ACCENT",
    "AMBER",
    "BG",
    "BG_2",
    "CARD",
    "CORAL",
    "LILAC",
    "LINE",
    "MUTED",
    "STYLESHEET",
    "TEAL",
    "TEXT",
    "TONE",
    "app_font",
    "color",
    "draw_dot",
    "draw_pill",
    "fill_card",
    "rounded",
    "text_color",
]
