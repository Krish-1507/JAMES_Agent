"""System tray icon and menu."""

from __future__ import annotations

import contextlib

from PyQt5.QtCore import QObject, QPointF, Qt, pyqtSignal
from PyQt5.QtGui import QColor, QIcon, QPainter, QPixmap, QRadialGradient
from PyQt5.QtWidgets import QAction, QMenu, QSystemTrayIcon

from ..config import load_settings
from ..looks import get_look


class Tray(QObject):
    summon = pyqtSignal()
    talk = pyqtSignal()
    reminders = pyqtSignal()
    settings = pyqtSignal()
    quit = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.icon = QSystemTrayIcon(_icon())
        self.icon.setToolTip("PA — JAMES companion")
        menu = QMenu()
        menu.addAction(_action("Show companion", self.summon.emit))
        menu.addAction(_action("Talk", self.talk.emit))
        menu.addAction(_action("Your list", self.reminders.emit))
        menu.addAction(_action("Settings", self.settings.emit))
        menu.addSeparator()
        menu.addAction(_action("Quit", self.quit.emit))
        self.icon.setContextMenu(menu)
        self.icon.activated.connect(self._activated)
        self.menu = menu

    def _activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.summon.emit()

    def show(self) -> None:
        self.icon.show()

    def notify(self, title: str, message: str) -> None:
        with contextlib.suppress(Exception):
            self.icon.showMessage(title, message, QSystemTrayIcon.Information, 6000)

    def update_look(self) -> None:
        self.icon.setIcon(_icon())


def _action(text: str, slot):
    action = QAction(text)
    action.triggered.connect(slot)
    return action


def _icon() -> QIcon:
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing, True)
    look = get_look(load_settings().look)
    center = QPointF(32, 32)
    grad = QRadialGradient(center, 30)
    grad.setColorAt(0.0, QColor(look.palette[3]))
    grad.setColorAt(0.6, QColor(look.accent))
    grad.setColorAt(1.0, QColor(look.palette[2]))
    p.setBrush(grad)
    p.setPen(Qt.NoPen)
    p.drawEllipse(center, 28, 28)
    p.setBrush(QColor("#0d1117"))
    p.drawEllipse(QPointF(23, 28), 4.5, 6.5)
    p.drawEllipse(QPointF(41, 28), 4.5, 6.5)
    p.setBrush(QColor("#ffffff"))
    p.drawEllipse(QPointF(24, 26), 1.6, 1.8)
    p.drawEllipse(QPointF(42, 26), 1.6, 1.8)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(look.accent))
    p.drawRoundedRect(24, 40, 16, 4, 2, 2)
    p.end()
    return QIcon(pix)


__all__ = ["Tray"]
