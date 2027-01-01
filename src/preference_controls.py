"""Shared Qt controls for preferences and feedback."""

from PySide6.QtCore import Qt, QPointF, QRect, QRectF
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QApplication, QCheckBox, QComboBox, QScrollArea, QSizePolicy


def scroll_settings_page(control, event):
    ancestor = control.parentWidget()
    while ancestor is not None and not isinstance(ancestor, QScrollArea):
        ancestor = ancestor.parentWidget()
    if ancestor is None:
        event.ignore()
        return
    QApplication.sendEvent(ancestor.verticalScrollBar(), event)
    event.accept()


class ChoiceBox(QComboBox):
    def wheelEvent(self, event):
        scroll_settings_page(self, event)


class PreferenceSwitch(QCheckBox):
    def __init__(self, title, checked=False, action=None):
        super().__init__(title)
        self.setChecked(checked)
        if action is not None:
            self.toggled.connect(action)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(28)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            if not self.isEnabled():
                p.setOpacity(.55)
            accent = self.window().overlay.panel_colors()[1]
            w, y = self.width(), self.height()/2
            p.setPen(QColor("#f4f6fb"))
            p.drawText(QRect(0,0,w-48,self.height()), Qt.AlignmentFlag.AlignVCenter,
                       self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, w-49))
            on = self.isChecked()
            p.setPen(QPen(accent, 1) if self.hasFocus() or self.underMouse() else Qt.PenStyle.NoPen)
            p.setBrush(accent if on else QColor(255,255,255,48))
            p.drawRoundedRect(QRectF(w-37, y-10, 36, 20), 10, 10)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#171a20") if on else QColor("#e6e9ef"))
            p.drawEllipse(QPointF(w-(11 if on else 27),y), 7,7)
