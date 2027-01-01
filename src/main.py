from __future__ import annotations

import sys

if __name__ == "__main__" and sys.argv[1:] == ["--flyout-guard"]:
    from flyout_guard import serve
    raise SystemExit(serve())

import asyncio
import hashlib
import sqlite3
from bisect import bisect_right
import ctypes
from ctypes import wintypes
import json
import faulthandler
import logging
import threading
import os
import queue
import math
import random
import re
import time
from collections import deque
from pathlib import Path
from typing import Any
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import brush_art
import brush_motion
from app_info import APP_NAME, APP_VERSION, PROJECT_URL
from bug_report import ReportDialog
from preference_controls import ChoiceBox, PreferenceSwitch, scroll_settings_page
from report_journal import ReportJournal
from updates import StartupUpdateCheck
from ink_reveal import DropLayer, FrameAnimation, ImpactWave, PlayerEntrance
from ink_gpu import InkGPU
from ink_margin import DEPTH, InkMargin, RenderLane, gpu_fields_available, paint_edges, silhouette, warm_paper
import system_flyout
import win_osd
from settings_help import SettingsHelp
from lyrics import fetch_synced_lyrics, parse_lrc, has_word_timing

from PySide6.QtCore import (
    Qt, QtMsgType, qInstallMessageHandler, Slot, QEvent, QSettings, QThread, Signal, QSize, QPoint, QPointF, QRect, QRectF, QTimer,
    QVariantAnimation, QThreadPool, QEasingCurve, QStandardPaths, QLockFile, QUrl, QAbstractAnimation,
)
from PySide6.QtGui import (
    QAction, QIcon, QPixmap, QBrush, QPainter, QColor, QFont, QPen, QImage,
    QLinearGradient, QRadialGradient, QPainterPath, QKeySequence, QCursor, QDesktopServices,
    QTextLayout, QTextOption, QRegion, QTextCharFormat,
)
from PySide6.QtWidgets import (
    QApplication, QGraphicsDropShadowEffect, QGraphicsOpacityEffect, QWidget, QLabel, QPushButton, QSlider, QVBoxLayout, QBoxLayout,
    QHBoxLayout, QMenu, QFormLayout, QToolTip, QStackedWidget,
    QSystemTrayIcon, QStyle, QMessageBox, QSizePolicy,
    QFileDialog, QKeySequenceEdit, QLineEdit, QComboBox, QScrollArea, QFrame,
)

# Only UI strings pass through this catalog. Track metadata, lyrics,
# saved profiles and provider identifiers stay in their original language.
_LANGUAGE = "en"
_EN = {
    "Панель Windows": "Windows flyout",
    "Заменять панель громкости Windows": "Replace the Windows volume flyout",
    "Показывать панель RE:MediaOverlay": "Show the RE:MediaOverlay flyout",
    "Показать панель сейчас": "Show flyout now",
    "В Windows 11 панель RE:MediaOverlay работает вместе с системным индикатором громкости.": "On Windows 11, RE:MediaOverlay appears alongside the system volume indicator.",
    "Показывать при смене трека или плеера": "Show on track or player change",
    "Угол экрана": "Screen corner",
    "Слева сверху": "Top left", "Справа сверху": "Top right",
    "Слева снизу": "Bottom left", "Справа снизу": "Bottom right",
    "Время показа": "Show for", "Показать пример": "Preview flyout",
    "Громкость Windows и управление музыкой. Нажмите на обложку, чтобы открыть плеер.": "Controls Windows volume and music playback. Click the artwork to open the player.",
    "Панель доступна в Windows 10 и 11.": "The flyout is available on Windows 10 and 11.",
    "Воспроизведение / пауза": "Play / pause",
    "Следующий трек": "Next track",
    "Предыдущий трек": "Previous track",
    "Показать / скрыть оверлей": "Show / hide overlay",
    "Пропуск кликов": "Click-through",
    "Не найдены компоненты Windows Media API.\n": "Windows Media API components are missing.\\n",
    "Запусти install.bat и проверь, что установлен Python 3.11 или новее.\n\n": "Run install.bat and check that Python 3.11 or later is installed.\\n\\n",
    "Без названия": "Untitled",
    "Неизвестный исполнитель": "Unknown artist",
    "Яндекс Музыка": "Yandex Music",
    "YouTube Music / браузер": "YouTube Music / browser",
    "Медиаплеер": "Media player",
    "Потяни, чтобы изменить размер": "Drag to resize",
    "Мазки кистью": "Brush strokes",
    "Детализация": "Detail level",
    "Анимация кисти": "Animate brush strokes",
    "Мощность": "Animation power",
    "Низкая": "Low",
    "Персонально": "Custom",
    "Способ отрисовки": "Painting method",
    "Быстрый проход": "Quick sweep",
    "По слоям": "Layer by layer",
    "По мазкам": "Stroke by stroke",
    "Несколько широких движений быстро открывают готовый фон.": "A few broad sweeps reveal the finished background.",
    "Кисть проходит по холсту в четыре слоя, от основы до бликов.": "The brush paints four layers, from the base to the highlights.",
    "Несколько кистей одновременно рисуют мазки, тонкие штрихи и блики.": "Several brushes paint strokes, fine lines and highlights at once.",
    "Ширина, изгиб и густота щетины влияют на первый проход кисти.": "Width, curvature and bristle density control the first pass.",
    "Кистей одновременно": "Simultaneous brushes",
    "Блеск краски": "Wet paint sheen",
    "Густота щетины": "Bristle density",
    "Пауза между мазками": "Stroke pause",
    "Скорость деталей": "Detail speed",
    "Повторить анимацию": "Replay animation",
    "Завершить рисунок": "Finish painting",
    "Минимальная": "Minimum",
    "Средняя": "Medium",
    "Максимальная": "Maximum",
    "Крупные мазки и меньше мелких деталей.": "Broad strokes with fewer fine details.",
    "Классический рисунок с каплями и бликами.": "Classic strokes with droplets and highlights.",
    "Цвета и контуры обложки задают направление и форму мазков.": "Cover colours and contours shape the flow of each stroke.",
    "Северное сияние": "Northern lights",
    "Размытая обложка": "Blurred artwork",
    "Мягкий градиент": "Soft gradient",
    "Однотонный": "Solid color",
    "Скорость кисти": "Brush speed",
    "Ширина мазков": "Stroke width",
    "Изгиб": "Curvature",
    "Прозрачность мини-фона": "Mini transparency",
    "Прозрачность фона": "Background transparency",
    "Свернуть через": "Collapse after",
    " с": " s",
    "Размер текста": "Font size",
    "Расстояние между строками": "Line spacing",
    " пкс": " px",
    "Подсветка текущей строки": "Active line glow",
    "Сдвиг текста (+ раньше)": "Global offset (+ earlier)",
    " мс": " ms",
    "Задержка скрытия": "Hide delay",
    "Оттенок панелей": "Panel tint",
    "Перемотка трека": "Seek",
    "Проект на GitHub": "Project on GitHub",
    "Не удалось открыть GitHub": "Could not open GitHub",
    "Выбор плеера": "Select player",
    "АВТО": "AUTO",
    "Настройки — ": "Settings — ",
    "Настройки": "Settings",
    "Свернуть": "Minimize",
    "Развернуть или восстановить": "Maximize or restore",
    "Закрыть": "Close",
    "Плеер": "Player",
    "Оформление": "Appearance",
    "Субтитры": "Lyrics",
    "Управление": "Controls",
    "Окно плеера": "Player window",
    "Поверх остальных окон": "Always on top",
    "Пропускать клики сквозь плеер": "Allow clicks through the player",
    "Скрывать в полноэкранных играх": "Hide during full-screen games",
    "Запускать вместе с Windows": "Start with Windows",
    "Закрывать приложение по кнопке ×": "Quit the app when I click ×",
    "Притягивать к краям экрана": "Snap to screen edges",
    "Приоритетный плеер": "Preferred player",
    "Приоритет в авторежиме": "Preferred in auto mode",
    "Пока выбранный плеер играет, другие приложения не перехватывают управление.": "While this player is playing, other apps won’t take control.",
    "Мини-плеер": "Mini player",
    "Уменьшать при бездействии": "Collapse when idle",
    "Перетащите мини-плеер за любую часть. Двойной щелчок вернёт полный размер.": "Drag anywhere to move the mini player. Double-click to restore it.",
    "Режим слабого ПК": "Low power mode",
    "Производительность": "Performance",
    "Потоки отрисовки": "Rendering threads",
    "Частота переходов": "Transition frame rate",
    "Частота чернил": "Ink frame rate",
    "Расчёт чернил": "Ink rendering",
    "Видеокарта (OpenCL)": "GPU (OpenCL)",
    "Процессор": "CPU",
    "Чернильные края выключены.": "Ink edges are off.",
    "Проверяем поддержку OpenCL…": "Checking OpenCL support…",
    "Для расчёта чернил используется {name}.": "Rendering ink with {name}.",
    "Чернила рассчитывает процессор.": "Rendering ink on the CPU.",
    "Видеокарта недоступна. Чернила рассчитывает процессор.": "GPU rendering unavailable. Using the CPU for ink.",
    "В режиме слабого ПК чернила отключены.": "Ink is off in low power mode.",
    "Авто": "Auto",
    "Без ограничения": "Uncapped",
    "Доступно логических процессоров — {count}. Чтобы снизить нагрузку, уменьшите число потоков или частоту кадров.": "Available logical processors — {count}. Reduce the thread count or frame rate to lower CPU usage.",
    "Реже обновляет позицию, отключает прорисовку фона, размытие и прокрутку строк.": "Updates playback less often and disables brush animation, lyric blur and scrolling.",
    "Фон плеера": "Player background",
    "Чернильные края (бета)": "Ink edges (beta)",
    "Растекание чернил": "Ink flow",
    "Качество чернил": "Ink quality",
    "Низкое": "Low",
    "Среднее": "Medium",
    "Максимальное": "Maximum",
    "Максимум+": "Maximum+",
    "Выход за край": "Outward spread",
    "Глубина наплывов": "Inward spread",
    "Скорость растекания": "Flow speed",
    "Плотность чернил": "Ink opacity",
    "Размер пятен": "Blot size",
    "Рисунок фона": "Style",
    "Подбирать цвета по обложке": "Match colors to album artwork",
    "Кисть": "Brush",
    "Рисовать фон по слоям": "Paint the background in layers",
    "Повторить на текущей обложке": "Replay on current artwork",
    "Для фона «Мазки кистью». В режиме слабого ПК фон появляется сразу.": "Applies to Brush strokes. Low power mode shows the finished background immediately.",
    "Цвет и прозрачность": "Color and transparency",
    "Плотность подложки": "Tint opacity",
    "Мягкость фона": "Background softness",
    "Свечение обложки": "Artwork glow",
    "Профили оформления": "Appearance profiles",
    "Профиль оформления": "Appearance profile",
    "Работа": "Work",
    "Вечер": "Evening",
    "Игры": "Gaming",
    "Сохранить": "Save",
    "Применить": "Apply",
    "Текст песни": "Lyrics",
    "Показывать синхронизированный текст": "Show synced lyrics",
    "Караоке": "Karaoke",
    "Размывать дальние строки": "Blur distant lines",
    "Караоке выделяет слова, если источник передаёт время каждого слова.": "Karaoke highlights individual words when word timing is available.",
    "Искать текст в интернете": "Search online for lyrics",
    "Текущий трек": "Current track",
    "Сдвиг этой песни": "Track offset",
    "Выбрать LRC": "Import LRC",
    "Убрать LRC": "Remove LRC",
    "Сдвиг 0": "Reset offset",
    "Файл и сдвиг запоминаются для этой записи. Положительный сдвиг показывает текст раньше.": "The file and offset are saved for this recording. Positive values show lyrics earlier.",
    "Оформление и синхронизация": "Style and timing",
    "Положительный сдвиг показывает строки раньше, отрицательный — позже.": "Positive values show lyrics earlier. Negative values show them later.",
    "Панель громкости": "Volume panel",
    "В браузере изменение громкости может затронуть другие вкладки.": "Changing volume in a browser may affect other tabs.",
    "Глобальные горячие клавиши": "Global shortcuts",
    "Новые сочетания применятся при закрытии настроек.": "Changes take effect when you close Settings.",
    "Открыть папку логов": "Open logs folder",
    "Сообщить об ошибке": "Report a bug",
    "Вернуть плеер на экран": "Bring player on screen",
    "Сбросить края": "Reset ink edges",
    "Сбросить ползунки и фон": "Reset sliders and background",
    "Готово": "Done",
    "Профиль сохранён. Повторное сохранение заменит его.": "Profile saved. Saving again will replace it.",
    "Пустой профиль. Настройте фон и текст, затем сохраните.": "Empty profile. Adjust the background and lyrics, then save.",
    "Профиль применён.": "Profile applied.",
    "Профиль не читается. Сохраните настройки заново.": "Could not read the profile. Save your settings again.",
    "Без приоритета": "No preference",
    " · не запущен": " · offline",
    "Локальный LRC": "Local LRC",
    "Из кэша": "Cached",
    "Нет синхронизированного текста": "No synced lyrics",
    "Включите песню, чтобы настроить её текст.": "Play a song to adjust its lyrics.",
    "Автозапуск": "Startup",
    "Не удалось изменить запись автозапуска Windows. Проверьте доступ к пользовательскому разделу реестра.": "Could not change Windows startup settings. Check your registry permissions.",
    "Горячие клавиши": "Shortcuts",
    "Не удалось зарегистрировать одну или несколько комбинаций.": "Could not register one or more shortcuts.",
    "Выбор любого обнаруженного плеера Windows или автоматической активной медиасессии": "Select a Windows media player or follow the active session automatically",
    "Автоматический выбор": "Automatic selection",
    "Показать или скрыть субтитры": "Show or hide lyrics",
    "Свернуть в мини-плеер": "Switch to mini player",
    "Закрепить поверх окон": "Keep on top",
    "Скрыть оверлей": "Hide overlay",
    "Ожидание музыки…": "Waiting for music…",
    "Запусти любой медиаплеер": "Start a media player",
    "Выключить или включить звук плеера": "Mute or unmute the player",
    "Громкость плеера": "Player volume",
    "Копировать название": "Copy track name",
    "Перемешивание": "Shuffle",
    "Повтор": "Repeat",
    "Выключен": "Off",
    "Один трек": "One track",
    "Весь список": "All tracks",
    "Таймер сна": "Sleep timer",
    "Развернуть": "Expand",
    "Показать оверлей": "Show overlay",
    "Пропускать клики сквозь оверлей": "Allow clicks through the overlay",
    "Скрыть": "Hide",
    "Выход": "Exit",
    "Источник не найден": "Source not found",
    "Выбери обнаруженный медиаплеер или режим автоматического выбора активной медиасессии.": "Select a player or follow the active media session automatically.",
    "Переключение источника…": "Switching sources…",
    "Выбери другой источник": "Choose another source",
    "Запусти медиаплеер": "Start a player",
    "Громкость выбранного плеера недоступна": "Volume unavailable for the selected player",
    "Включить звук": "Unmute",
    "Выключить звук": "Mute",
    "Ищем синхронизированный текст…": "Searching for synced lyrics…",
    "Текст для текущего трека": "Lyrics for current track",
    "Трек сменился. Выберите файл заново.": "Track changed. Select the file again.",
    "Импорт LRC": "Import LRC",
    "Выберите трек и LRC-файл до 500 КБ.": "Select a track and an LRC file up to 500 KB.",
    "Нужны хотя бы две строки с метками времени [мм:сс.xx].": "At least two lines with [mm:ss.xx] timestamps are required.",
    "Не удалось сохранить файл в локальной библиотеке.": "Could not save the file to the local library.",
    "Не найден start.vbs или wscript.exe": "Could not find start.vbs or wscript.exe",
    "Click-through включён": "Click-through on",
    "Click-through выключен": "Click-through off",
    "Это приложение предназначено для Windows 10/11.": "This application requires Windows 10 or 11.",
    "Язык интерфейса": "Language",
    "Не удалось запустить Windows Media API: {exc}": "Could not start the Windows Media API: {exc}",
    "Ошибка чтения медиасессии: {message}": "Could not read the media session: {message}",
    "Отменить · осталось {left} мин": "Cancel · {left} min left",
    "Пауза через {minutes} мин": "Pause in {minutes} min",
    "Активный источник: {active_label}. Нажми, чтобы переключить плеер.": "Playing from {active_label}. Click to switch players.",
    "Не удалось изменить click-through: {exc}": "Could not change click-through: {exc}"
}
_RU = {value: key for key, value in _EN.items()}


def ui_text(text):
    return _EN.get(text, text) if _LANGUAGE == "en" else text


def flyout_label():
    return ui_text("Показывать панель RE:MediaOverlay" if win_osd.is_windows_11()
                   else "Заменять панель громкости Windows")


HOTKEY_DEFAULTS = {
    "toggle_play": "Ctrl+Alt+Space",
    "next": "Ctrl+Alt+Right",
    "previous": "Ctrl+Alt+Left",
    "toggle_visibility": "Ctrl+Alt+M",
    "toggle_clickthrough": "Ctrl+Alt+O",
}
HOTKEY_LABELS = {
    "toggle_play": "Воспроизведение / пауза",
    "next": "Следующий трек",
    "previous": "Предыдущий трек",
    "toggle_visibility": "Показать / скрыть оверлей",
    "toggle_clickthrough": "Пропуск кликов",
}



APP_RESOURCE_ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
ICON_ASSET_DIR = APP_RESOURCE_ROOT / "assets" / "icons"
_UI_ICON_CACHE: dict[str, QIcon] = {}

DEFAULT_ACCENT = QColor("#526174")  # subdued slate; never fall back to brand yellow

def _rgba(color: QColor, alpha: int) -> str:
    """Return a Qt stylesheet rgba() value with a clamped alpha channel."""
    alpha = max(0, min(255, int(alpha)))
    return f"rgba({color.red()}, {color.green()}, {color.blue()}, {alpha})"

def make_ui_icon(name: str) -> QIcon:
    """Load and cache a bundled SVG utility icon (no runtime network access)."""
    if name not in _UI_ICON_CACHE:
        path = ICON_ASSET_DIR / f"{name}.svg"
        _UI_ICON_CACHE[name] = QIcon(str(path)) if path.exists() else QIcon()
    return _UI_ICON_CACHE[name]


def make_tinted_ui_icon(name: str, color: QColor) -> QIcon:
    """Tint a bundled monochrome SVG icon while keeping antialiased edges."""
    source = make_ui_icon(name)
    if source.isNull():
        return QIcon()
    pixmap = QPixmap(72, 72)
    pixmap.setDevicePixelRatio(3.0)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    source.paint(painter, QRect(0, 0, 24, 24), Qt.AlignmentFlag.AlignCenter)
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(QRectF(0, 0, 24, 24), QColor(color))
    painter.end()
    return QIcon(pixmap)


def make_transport_icon(kind: str, color: QColor) -> QIcon:
    """Render a crisp transport glyph at 3x scale for HiDPI screens."""
    pixmap = QPixmap(72, 72)
    pixmap.setDevicePixelRatio(3.0)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    pen = QPen(color, 1.85, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(color)

    if kind == "play":
        path = QPainterPath()
        path.moveTo(8.0, 5.0)
        path.lineTo(19.0, 12.0)
        path.lineTo(8.0, 19.0)
        path.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPath(path)
    elif kind == "pause":
        # Slim capsule-shaped pause bars: the Play/Pause control keeps the same
        # circular adaptive-accent button in both states; only this glyph changes.
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(7.6, 5.5, 3.4, 13.0, 1.7, 1.7)
        painter.drawRoundedRect(13.0, 5.5, 3.4, 13.0, 1.7, 1.7)
    elif kind == "previous":
        painter.setPen(pen)
        painter.drawLine(5.5, 5.0, 5.5, 19.0)
        path = QPainterPath()
        path.moveTo(18.5, 5.0)
        path.lineTo(8.5, 12.0)
        path.lineTo(18.5, 19.0)
        path.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPath(path)
    elif kind == "next":
        painter.setPen(pen)
        painter.drawLine(18.5, 5.0, 18.5, 19.0)
        path = QPainterPath()
        path.moveTo(5.5, 5.0)
        path.lineTo(15.5, 12.0)
        path.lineTo(5.5, 19.0)
        path.closeSubpath()
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawPath(path)
    elif kind == "shuffle":
        painter.setPen(pen)
        top = QPainterPath()
        top.moveTo(3.5, 7.0)
        top.cubicTo(7.5, 7.0, 9.0, 17.0, 14.5, 17.0)
        top.lineTo(19.0, 17.0)
        painter.drawPath(top)
        bottom = QPainterPath()
        bottom.moveTo(3.5, 17.0)
        bottom.cubicTo(7.5, 17.0, 9.0, 7.0, 14.5, 7.0)
        bottom.lineTo(19.0, 7.0)
        painter.drawPath(bottom)
        painter.drawLine(15.5, 3.8, 19.0, 7.0)
        painter.drawLine(19.0, 7.0, 15.5, 10.2)
        painter.drawLine(15.5, 13.8, 19.0, 17.0)
        painter.drawLine(19.0, 17.0, 15.5, 20.2)

    painter.end()
    return QIcon(pixmap)


class CircularPlayButton(QPushButton):
    """A play/pause button whose background is painted as a true circle.

    Qt style-sheet border-radius is intentionally not used for this control:
    some platform styles recalculate its corner radius differently after a
    layout resize. Painting the ellipse directly keeps the silhouette circular
    in the regular layout and during live window resizing.
    """

    def __init__(self, text: str = "", tooltip: str = "", parent=None) -> None:
        super().__init__(text, parent)
        self.setToolTip(tooltip)
        self.setObjectName("playButton")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setMouseTracking(True)
        self._accent_color = QColor(DEFAULT_ACCENT)
        self._is_playing = False
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        # IMPORTANT: this is a child widget inside the translucent top-level
        # overlay. Do not mark the child itself translucent: on Windows that
        # can punch transparent pixels through the entire layered window.
        # Leaving the child composited normally lets the parent's acrylic-like
        # panel show through the corners around the circular adaptive-accent button.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, False)
        self.setAutoFillBackground(False)
        self.setFlat(True)
        # Prevent any platform stylesheet from drawing a rectangular surface.
        self.setStyleSheet("background: transparent; border: none; padding: 0px;")

    def set_accent_color(self, color: QColor) -> None:
        if self._accent_color != color:
            self._accent_color = QColor(color)
            self.update()

    def set_playing_state(self, playing: bool) -> None:
        playing = bool(playing)
        if self._is_playing != playing:
            self._is_playing = playing
            self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        # Do not clear the child widget with transparent pixels here. The
        # parent overlay is translucent only at its rounded outer corners;
        # clearing this child with CompositionMode_Source created alpha holes
        # that exposed the desktop through the accent button's square bounds.
        # Qt now composites this child normally over the already-painted panel.

        diameter = max(0, min(self.width(), self.height()))
        if diameter <= 0:
            painter.end()
            return

        # Center a circle inside the available bounds. Even if a parent layout
        # briefly gives the widget a non-square rect, the painted control stays round.
        left = (self.width() - diameter) / 2.0
        top = (self.height() - diameter) / 2.0
        circle = QRectF(left + 0.6, top + 0.6, max(0.0, diameter - 1.2), max(0.0, diameter - 1.2))

        # The button follows the dark, cover-derived accent. A white glyph
        # preserves contrast even when the artwork's dominant hue is dark.
        fill = QColor(self._accent_color)
        if not self.isEnabled():
            fill = fill.darker(150)
            fill.setAlpha(165)
        elif not self._is_playing:
            # Paused: a subtly pressed/dimmed treatment. Playing: vivid accent.
            fill = fill.darker(128)
        else:
            fill = fill.lighter(120)
        if self.isDown():
            fill = fill.darker(118)
        elif self.underMouse():
            fill = fill.lighter(108)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(fill)
        painter.drawEllipse(circle)

        icon = self.icon()
        if not icon.isNull():
            requested = self.iconSize()
            icon_side = max(1, min(diameter - 4, requested.width(), requested.height()))
            icon_rect = self.rect().adjusted(0, 0, 0, 0)
            icon_rect.setX(int((self.width() - icon_side) / 2))
            icon_rect.setY(int((self.height() - icon_side) / 2))
            icon_rect.setWidth(icon_side)
            icon_rect.setHeight(icon_side)
            mode = QIcon.Mode.Disabled if not self.isEnabled() else QIcon.Mode.Normal
            icon.paint(painter, icon_rect, Qt.AlignmentFlag.AlignCenter, mode, QIcon.State.Off)

        painter.end()

    def enterEvent(self, event) -> None:
        super().enterEvent(event)
        self.update()

    def leaveEvent(self, event) -> None:
        super().leaveEvent(event)
        self.update()

    def mousePressEvent(self, event) -> None:
        super().mousePressEvent(event)
        self.update()

    def mouseReleaseEvent(self, event) -> None:
        super().mouseReleaseEvent(event)
        self.update()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        self.update()


# -------------------------- Windows media worker --------------------------

class ArtworkHistory:
    """Small per-user cache. Only the media thread touches the database."""
    def __init__(self, path):
        self.db = None
        self.images = {}
        self.following = {}
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            self.db = sqlite3.connect(path, timeout=0.1, isolation_level=None)
            self.db.execute("""CREATE TABLE IF NOT EXISTS art(
                id BLOB PRIMARY KEY, raw BLOB NOT NULL, successor BLOB, touched INTEGER NOT NULL)""")
        except (OSError, sqlite3.Error):
            self.close()

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None

    @staticmethod
    def identity(key):
        return hashlib.sha256(json.dumps(key, ensure_ascii=False).encode("utf-8")).digest()

    def _decode(self, ident, raw):
        image = QImage.fromData(raw)
        if image.isNull():
            return None
        if max(image.width(), image.height()) > 640:
            image = image.scaled(640, 640, Qt.AspectRatioMode.KeepAspectRatio,
                                 Qt.TransformationMode.SmoothTransformation)
        if len(self.images) >= 8:
            self.images.pop(next(iter(self.images)))
        self.images[ident] = (hash(raw), image)
        return image

    def get(self, ident):
        if ident in self.images:
            pair = self.images.pop(ident)
            self.images[ident] = pair
            return pair[1]
        if self.db is not None:
            try:
                row = self.db.execute("SELECT raw FROM art WHERE id=?", (ident,)).fetchone()
                if row:
                    return self._decode(ident, row[0])
            except sqlite3.Error:
                self.close()
        return None

    def remember(self, ident, raw):
        if ident in self.images and self.images[ident][0] == hash(raw):
            return None
        image = self._decode(ident, raw)
        if image is not None and self.db is not None:
            try:
                if len(raw) > 1024*1024:
                    self.db.execute("DELETE FROM art WHERE id=?", (ident,))
                else:
                    self.db.execute("""INSERT INTO art(id,raw,touched) VALUES(?,?,?)
                        ON CONFLICT(id) DO UPDATE SET raw=excluded.raw,touched=excluded.touched""",
                        (ident, raw, time.time_ns()))
                    self.db.execute("""DELETE FROM art WHERE id IN (SELECT id FROM (
                        SELECT id, row_number() OVER (ORDER BY touched DESC) n,
                        sum(length(raw)) OVER (ORDER BY touched DESC) bytes FROM art)
                        WHERE n>160 OR bytes>33554432)""")
            except sqlite3.Error:
                self.close()
        return image

    def recent(self, exclude):
        # Warm the small working set even for shuffled playlists and after
        # an application restart, before the next media notification arrives.
        if self.db is not None:
            try:
                rows = self.db.execute("SELECT id FROM art ORDER BY touched DESC LIMIT 8")
                return [item for (item,) in rows if item not in exclude][:5]
            except sqlite3.Error:
                self.close()
        return [item for item in reversed(self.images) if item not in exclude][:5]

    def advance(self, previous, current):
        # A prediction is only a warm-up hint, never a playback command.
        try:
            if previous and previous != current:
                self.following[previous] = current
                if len(self.following) > 160:
                    self.following.pop(next(iter(self.following)))
                if self.db is not None:
                    self.db.execute("UPDATE art SET successor=?,touched=? WHERE id=?",
                                    (current, time.time_ns(), previous))
            if current not in self.following and self.db is not None:
                row = self.db.execute("SELECT successor FROM art WHERE id=?", (current,)).fetchone()
                if row and row[0]:
                    return row[0]
        except sqlite3.Error:
            self.close()
        return self.following.get(current)


class MediaWorker(QThread):
    """Poll Windows media sessions and route controls to the chosen source."""

    updated = Signal(dict)
    problem = Signal(str)
    artwork = Signal(object, QImage)
    upcoming_art = Signal(object, QImage, object)

    def __init__(self, selected_source_id: str = "auto") -> None:
        super().__init__()
        self.commands: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._stop_requested = False
        self.selected_source_id = selected_source_id or "auto"
        self.preferred_source = ""
        self._wake = None

    def submit(self, name: str, value: Any = None) -> None:
        self.commands.put((name, value))
        wake = self._wake
        if wake:
            wake()

    def stop(self) -> None:
        self._stop_requested = True
        self.submit("stop")
        self.wait(2500)

    def run(self) -> None:
        try:
            asyncio.run(self._main())
        except Exception as exc:
            self.problem.emit(ui_text("Не удалось запустить Windows Media API: {exc}").format(exc=exc))

    async def _main(self) -> None:
        try:
            from winrt.windows.media.control import (
                GlobalSystemMediaTransportControlsSessionManager as MediaManager,
                GlobalSystemMediaTransportControlsSessionPlaybackStatus as PlaybackStatus,
            )
            from winrt.windows.storage.streams import InputStreamOptions
        except Exception as exc:
            self.problem.emit(
                ui_text("Не найдены компоненты Windows Media API.\n")
                + ui_text("Запусти install.bat и проверь, что установлен Python 3.11 или новее.\n\n")
                + str(exc)
            )
            return

        manager = None
        last_track_key = None
        last_error = ""
        loop = asyncio.get_running_loop()
        changed = asyncio.Event()
        subscribed = None
        token = None
        artwork_task = None
        next_read = 0.0
        attempts = 0
        local = Path(os.environ.get("LOCALAPPDATA") or QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation))
        cache = ArtworkHistory(local / "YandexMusicOverlay" / "artwork-v1.sqlite")
        skip_link = False
        pending_art = []
        warm_at = 0.0
        rapid_until = 0.0

        def wake(*args):
            try:
                loop.call_soon_threadsafe(changed.set)
            except RuntimeError:
                pass  # The worker has already closed its event loop.

        def art_changed(*args):
            def invalidate():
                nonlocal next_read, attempts
                next_read = 0.0
                attempts = 0
                changed.set()
            try:
                loop.call_soon_threadsafe(invalidate)
            except RuntimeError:
                pass

        def watch(session):
            nonlocal subscribed, token
            if subscribed is not None and token is not None:
                try:
                    subscribed.remove_media_properties_changed(token)
                except Exception:
                    pass
            subscribed, token = session, None
            if session is not None:
                try:
                    token = session.add_media_properties_changed(art_changed)
                except Exception:
                    pass  # Polling still works with players lacking notifications.

        async def load_art(props, key):
            nonlocal next_read
            try:
                raw = await asyncio.wait_for(self._read_thumbnail(props, InputStreamOptions), 4.0)
            except TimeoutError:
                return
            if not raw or key != last_track_key or self._stop_requested:
                return
            # A skip may expose the old stream alongside new metadata.
            # Do not let it replace an already prepared, correct cover.
            if previous_key and attempts == 1:
                last = cache.images.get(cache.identity(previous_key))
                if last and last[0] == hash(raw):
                    next_read = time.monotonic() + 0.10
                    return
            image = cache.remember(cache.identity(key), raw)
            if image is not None:
                self.artwork.emit(key, image)
            # Some providers publish the previous thumbnail briefly on a
            # metadata change. Verify once even for a warm cache hit.
            next_read = time.monotonic()+0.55 if attempts <= 2 else float("inf")

        async def wait_for_update(delay):
            try:
                await asyncio.wait_for(changed.wait(), timeout=delay)
            except TimeoutError:
                pass

        self._wake = wake
        while not self._stop_requested:
            changed.clear()
            delay = 0.45
            while True:
                try:
                    command, value = self.commands.get_nowait()
                except queue.Empty:
                    break
                if command == "stop":
                    self._stop_requested = True
                    break
                if command == "priority":
                    self.preferred_source = str(value or "")
                    continue
                if command == "select_source":
                    self.selected_source_id = str(value or "auto")
                    last_track_key = None
                    if artwork_task:
                        artwork_task.cancel()
                    watch(None)
                    continue

                session = self._choose_session(manager, self.selected_source_id, preferred=self.preferred_source)
                if session is None:
                    continue
                try:
                    if command == "toggle":
                        await session.try_toggle_play_pause_async()
                    elif command == "previous":
                        rapid_until = time.monotonic()+1.25
                        skip_link = bool(await session.try_skip_previous_async())
                    elif command == "next":
                        rapid_until = time.monotonic()+1.25
                        skip_link = False
                        await session.try_skip_next_async()
                    elif command == "pause_source":
                        if session.source_app_user_model_id == value:
                            await session.try_pause_async()
                    elif command == "repeat":
                        from winrt.windows.media import MediaPlaybackAutoRepeatMode
                        await session.try_change_auto_repeat_mode_async(MediaPlaybackAutoRepeatMode(value))
                    elif command == "shuffle":
                        await session.try_change_shuffle_active_async(bool(value))
                    elif command == "seek":
                        await session.try_change_playback_position_async(int(float(value) * 10_000_000))
                except Exception:
                    pass

            if self._stop_requested:
                break

            try:
                if manager is None:
                    manager = await MediaManager.request_async()

                sessions = list(manager.get_sessions() or [])
                sources = self._build_source_list(sessions)
                session = self._choose_session(manager, self.selected_source_id, sessions, self.preferred_source)
                if session is None:
                    if artwork_task:
                        artwork_task.cancel()
                    last_track_key = None
                    watch(None)
                    self.updated.emit({
                        "available": False,
                        "sources": sources,
                        "selected_source_id": self.selected_source_id,
                    })
                    await wait_for_update(0.45)
                    continue

                props = await session.try_get_media_properties_async()
                playback = session.get_playback_info()
                timeline = session.get_timeline_properties()
                title = (props.title or ui_text("Без названия")).strip()
                artist = (props.artist or props.album_artist or ui_text("Неизвестный исполнитель")).strip()
                album = (props.album_title or "").strip()
                status = playback.playback_status if playback else None
                is_playing = status == PlaybackStatus.PLAYING
                try:
                    playback_rate = float(playback.playback_rate)
                    if playback_rate <= 0:
                        playback_rate = 1.0
                except Exception:
                    playback_rate = 1.0

                app_id = session.source_app_user_model_id or ""
                app_label = self._friendly_app_label(app_id)
                duration = 0.0
                position = 0.0
                try:
                    if timeline:
                        duration = max(0.0, (timeline.end_time - timeline.start_time).total_seconds())
                        position = max(0.0, timeline.position.total_seconds() - timeline.start_time.total_seconds())
                except Exception:
                    pass

                try:
                    timeline_stamp = timeline.last_updated_time.timestamp()
                except (AttributeError, OSError, OverflowError, TypeError, ValueError):
                    timeline_stamp = None

                track_key = (title, artist, album, app_id)
                now = time.monotonic()
                new_track = track_key != last_track_key
                if new_track:
                    if artwork_task:
                        artwork_task.cancel()
                    artwork_task = None
                    previous_key = last_track_key
                    last_track_key = track_key
                    watch(session)
                    attempts = 0
                    next_read = 0.0
                controls = playback.controls if playback else None
                try:
                    repeat_mode = int(playback.auto_repeat_mode or 0) if controls and controls.is_repeat_enabled else None
                except (AttributeError, ImportError, RuntimeError, TypeError, ValueError):
                    repeat_mode = None
                update_data = {
                    "available": True,
                    "title": title,
                    "artist": artist,
                    "album": album,
                    "app": app_label,
                    "app_id": app_id,
                    "active_source_id": app_id,
                    "selected_source_id": self.selected_source_id,
                    "sources": sources,
                    "playing": is_playing,
                    "playback_rate": playback_rate,
                    "timeline_stamp": timeline_stamp,
                    "position": position,
                    "duration": duration,
                    "repeat_mode": repeat_mode,
                    "can_pause": bool(controls and controls.is_pause_enabled),
                    "shuffle_enabled": bool(controls and controls.is_shuffle_enabled),
                    "shuffle_active": bool(playback and playback.is_shuffle_active),
                    "can_previous": bool(controls and controls.is_previous_enabled),
                    "can_next": bool(controls and controls.is_next_enabled),
                    "can_seek": bool(controls and controls.is_playback_position_enabled and duration > 0),
                }
                # Publish track metadata and playback state before asking Windows
                # for the thumbnail. Some media providers take several seconds
                # to materialize their artwork stream.
                self.updated.emit(update_data)
                if new_track:
                    ident = cache.identity(track_key)
                    cached = cache.get(ident)
                    if cached is not None:
                        self.artwork.emit(track_key, cached)
                    prediction = None
                    if not update_data["shuffle_active"]:
                        link = (previous_key and previous_key[3] == app_id and not skip_link)
                        prediction = cache.advance(cache.identity(previous_key) if link else None, ident)
                    pending_art = [prediction] if prediction and prediction != ident else []
                    pending_art.extend(cache.recent({ident, prediction}))
                    warm_at = now + 0.16
                    skip_link = False
                elif pending_art and now >= warm_at:
                    upcoming_id = pending_art.pop(0)
                    upcoming = cache.get(upcoming_id)
                    if upcoming is not None:
                        self.upcoming_art.emit(track_key, upcoming, upcoming_id)
                    warm_at = now + 0.72
                if now >= next_read and (artwork_task is None or artwork_task.done()):
                    artwork_task = asyncio.create_task(load_art(props, track_key))
                    delay = (0.12, 0.24, 0.45)[min(attempts, 2)]
                    attempts += 1
                    next_read = now + (delay if attempts <= 3 else 1.8)
                # Faster detection while a skip is in flight or an automatic
                # transition is imminent, without polling rapidly all song.
                elapsed = position
                if timeline_stamp and is_playing:
                    elapsed += max(0, time.time()-timeline_stamp) * playback_rate
                if now < rapid_until or (is_playing and duration and -0.8 < duration-elapsed <= 1.1):
                    delay = min(delay, 0.08)
                last_error = ""
            except Exception as exc:
                message = str(exc)
                if message != last_error:
                    self.problem.emit(ui_text("Ошибка чтения медиасессии: {message}").format(message=message))
                    last_error = message
                manager = None
            await wait_for_update(delay)

        self._wake = None
        cache.close()
        watch(None)
        if artwork_task:
            artwork_task.cancel()

    @staticmethod
    def _friendly_app_label(app_id: str) -> str:
        """Turn an arbitrary Windows AUMID into a readable player label.

        The app list is not a hard-coded allow-list: every app that publishes a
        Windows Global System Media Transport Controls session is eligible.
        Known IDs get polished names; unknown IDs are converted to a readable
        fallback label so new players work without an application update.
        """
        raw = str(app_id or "").strip()
        value = raw.casefold()
        labels = (
            (("music.yandex", "yandex"), ui_text("Яндекс Музыка")),
            (("spotify",), "Spotify"),
            (("applemusic", "apple.music", "itunes"), "Apple Music"),
            (("tidal",), "TIDAL"),
            (("deezer",), "Deezer"),
            (("amazonmusic", "amazon music"), "Amazon Music"),
            (("youtube",), ui_text("YouTube Music / браузер")),
            (("firefox",), "Mozilla Firefox"),
            (("chrome",), "Google Chrome"),
            (("msedge", "microsoftedge", "edge"), "Microsoft Edge"),
            (("opera",), "Opera"),
            (("brave",), "Brave"),
            (("vivaldi",), "Vivaldi"),
            (("arc",), "Arc"),
            (("vlc",), "VLC media player"),
            (("foobar",), "foobar2000"),
            (("musicbee",), "MusicBee"),
            (("aimp",), "AIMP"),
            (("winamp",), "Winamp"),
            (("potplayer", "daum"), "PotPlayer"),
            (("mpc-hc", "mpchc"), "MPC-HC"),
            (("plex",), "Plex"),
            (("kodi",), "Kodi"),
            (("zune", "windowsmediaplayer", "wmplayer"), "Windows Media Player"),
        )
        for tokens, label in labels:
            if any(token in value for token in tokens):
                return label

        # AUMIDs are commonly shaped like PackageFamily!ApplicationId.
        # Prefer the application part, but fall back to the package name when
        # Windows provides only a generic suffix such as "App".
        parts = raw.split("!")
        candidates = list(reversed(parts)) + list(reversed(parts[:-1]))
        candidate = ""
        for part in candidates:
            cleaned = re.sub(r"_[a-z0-9]{8,}$", "", part, flags=re.IGNORECASE)
            cleaned = os.path.basename(cleaned.replace("\\", "/")).strip()
            cleaned = re.sub(r"(?i)\.exe$", "", cleaned)
            if cleaned and cleaned.casefold() not in {"app", "application", "default", "shell"}:
                candidate = cleaned
                break
        if not candidate:
            return ui_text("Медиаплеер")

        # Namespaced package IDs often look like com.vendor.PlayerName;
        # the final namespace segment is the useful user-facing application name.
        if "." in candidate:
            candidate = candidate.rsplit(".", 1)[-1]
        candidate = re.sub(r"(?<=[a-zа-я])(?=[A-ZА-Я])", " ", candidate)
        candidate = re.sub(r"[._-]+", " ", candidate)
        candidate = re.sub(r"\s+", " ", candidate).strip()
        # Strip frequent package publisher prefixes while keeping the useful name.
        candidate = re.sub(r"^(Microsoft|Windows|Google|Mozilla|VideoLAN)\s+", "", candidate, flags=re.IGNORECASE)
        return candidate[:36] or ui_text("Медиаплеер")

    @classmethod
    def _build_source_list(cls, sessions: list[Any]) -> list[dict[str, str]]:
        """Discover sources dynamically from every Windows media session."""
        found: dict[str, dict[str, str]] = {}
        for session in sessions:
            try:
                app_id = str(session.source_app_user_model_id or "").strip()
            except Exception:
                app_id = ""
            if not app_id:
                # GSMTC commands require an app/session identifier. Sessions
                # without one cannot be reliably selected or addressed.
                continue
            found.setdefault(app_id, {"id": app_id, "label": cls._friendly_app_label(app_id)})
        return sorted(found.values(), key=lambda item: item["label"].casefold())

    @staticmethod
    def _choose_session(manager, selected_source_id: str = "auto", sessions: list[Any] | None = None, preferred=""):
        """Resolve the manually selected source or the current active player.

        After any user preference, the currently focused Windows
        media session is preferred when playing; otherwise any playing session
        can be selected. An explicit source choice remains sticky.
        """
        if manager is None:
            return None
        try:
            sessions = sessions if sessions is not None else list(manager.get_sessions() or [])
            if selected_source_id and selected_source_id != "auto":
                for session in sessions:
                    if (session.source_app_user_model_id or "") == selected_source_id:
                        return session
                return None

            current = None
            try:
                current = manager.get_current_session()
            except Exception:
                current = None

            def is_playing(candidate: Any) -> bool:
                try:
                    info = candidate.get_playback_info()
                    status = getattr(info, "playback_status", None)
                    return getattr(status, "name", "") == "PLAYING"
                except Exception:
                    return False

            if preferred:
                for candidate in sessions:
                    if candidate.source_app_user_model_id == preferred and is_playing(candidate):
                        return candidate
            if current is not None and is_playing(current):
                return current

            for candidate in sessions:
                if is_playing(candidate):
                    return candidate

            return current if current is not None else (sessions[0] if sessions else None)
        except Exception:
            return None

    @staticmethod
    async def _read_thumbnail(props, InputStreamOptions) -> bytes:
        stream = None
        try:
            if not props.thumbnail:
                return b""
            stream = await props.thumbnail.open_read_async()
            size = int(stream.size)
            if size <= 0 or size > 12 * 1024 * 1024:
                return b""
            buffer = bytearray(size)
            result = await stream.read_async(buffer, size, InputStreamOptions.NONE)
            return bytes(buffer[: int(result.length)])
        except Exception:
            return b""
        finally:
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass

class AudioWorker(QThread):
    """Per-app volume I/O runs off the GUI thread to keep resizing and input responsive."""

    updated = Signal(dict)
    master_changed = Signal(int, bool, bool)

    def __init__(self) -> None:
        super().__init__()
        self.commands: queue.Queue[tuple[str, Any]] = queue.Queue()
        self._stop_requested = False

    def submit(self, name: str, value: Any = None) -> None:
        self.commands.put((name, value))

    def stop(self) -> None:
        self._stop_requested = True
        self.commands.put(("stop", None))
        self.wait(2500)

    def run(self) -> None:
        comtypes_module = None
        master = None
        try:
            try:
                import comtypes as comtypes_module
                comtypes_module.CoInitialize()
            except Exception:
                comtypes_module = None

            from pycaw.pycaw import AudioUtilities
            master = win_osd.MasterVolume(AudioUtilities, self.master_changed.emit)
            sessions: list[Any] = []
            target_names: set[str] = set()

            while not self._stop_requested:
                try:
                    if master.enabled and time.monotonic() >= master.next_read:
                        master.command("master_poll")
                    # submit() and stop() both wake the queue. No idle polling
                    # is needed when Windows volume monitoring is disabled.
                    timeout = max(.01, master.next_read-time.monotonic()) if master.enabled else None
                    command, value = self.commands.get(timeout=timeout)
                except queue.Empty:
                    continue
                if command.startswith("master_"):
                    master.command(command, value)
                    continue
                if command == "stop":
                    self._stop_requested = True
                    break
                try:
                    if command == "refresh":
                        target_names = {str(name).lower() for name in (value or [])}
                        sessions = self._find_sessions(AudioUtilities, target_names)
                        self._emit_state(sessions, target_names)
                    elif command == "set_volume":
                        level = max(0.0, min(1.0, float(value) / 100.0))
                        success = False
                        for volume in list(sessions):
                            try:
                                volume.SetMasterVolume(level, None)
                                volume.SetMute(0, None)
                                success = True
                            except Exception:
                                continue
                        self._emit_state(sessions, target_names, success=success)
                    elif command == "toggle_mute":
                        current_muted = bool(sessions) and all(bool(v.GetMute()) for v in sessions)
                        muted = not current_muted
                        success = False
                        for volume in list(sessions):
                            try:
                                volume.SetMute(1 if muted else 0, None)
                                success = True
                            except Exception:
                                continue
                        self._emit_state(sessions, target_names, success=success)
                except Exception as exc:
                    sessions = []
                    self.updated.emit({"available": False, "error": str(exc), "target_names": sorted(target_names)})
        except Exception as exc:
            self.updated.emit({"available": False, "error": str(exc), "target_names": []})
        finally:
            # Release interfaces on the COM thread before teardown.
            if master is not None:
                master.close()
            sessions = []
            volume = None
            if comtypes_module is not None:
                try:
                    comtypes_module.CoUninitialize()
                except Exception:
                    pass

    @staticmethod
    def _find_sessions(AudioUtilities, target_names: set[str]) -> list[Any]:
        if not target_names:
            return []
        found = []
        try:
            for session in AudioUtilities.GetAllSessions():
                try:
                    process = session.Process
                    if process is None or process.name().lower() not in target_names:
                        continue
                    volume = session.SimpleAudioVolume
                    if volume is not None:
                        found.append(volume)
                except Exception:
                    continue
        except Exception:
            return []
        return found

    def _emit_state(self, sessions: list[Any], target_names: set[str], success: bool | None = None) -> None:
        try:
            if not sessions:
                self.updated.emit({"available": False, "target_names": sorted(target_names), "success": bool(success)})
                return
            volumes = [float(item.GetMasterVolume()) for item in sessions]
            mutes = [bool(item.GetMute()) for item in sessions]
            value = int(round(sum(volumes) / len(volumes) * 100))
            self.updated.emit({
                "available": True,
                "value": max(0, min(100, value)),
                "muted": all(mutes),
                "target_names": sorted(target_names),
                "success": bool(success) if success is not None else True,
            })
        except Exception:
            self.updated.emit({"available": False, "target_names": sorted(target_names)})


# ------------------------------- Lyrics worker -------------------------------

class LyricLibrary:
    """Small song index. Imported files are never evicted with automatic results."""
    def __init__(self):
        self.db = None
        try:
            root = Path(os.getenv("LOCALAPPDATA") or Path.home()) / "YandexMusicOverlay"
            root.mkdir(exist_ok=True, parents=True)
            self.db = sqlite3.connect(root / "lyrics-v1.sqlite", timeout=.08)
            self.db.execute("""CREATE TABLE IF NOT EXISTS songs(
                id TEXT, local INTEGER, payload TEXT NOT NULL, used INTEGER,
                PRIMARY KEY(id,local))""")
        except (OSError, sqlite3.Error):
            logging.warning("Lyric cache unavailable", exc_info=True)
            self.close()

    def get(self, key):
        if self.db is not None:
            try:
                row = self.db.execute("SELECT payload FROM songs WHERE id=? ORDER BY local DESC LIMIT 1", (key,)).fetchone()
                if row:
                    return json.loads(row[0])
            except (sqlite3.Error, ValueError):
                logging.warning("Could not read lyric cache", exc_info=True)
        return None

    def save(self, key, payload, local=False):
        if self.db is None:
            return False
        try:
            with self.db:
                self.db.execute("INSERT OR REPLACE INTO songs VALUES(?,?,?,?)",
                                (key, int(local), json.dumps(payload, ensure_ascii=False), time.time_ns()))
                if not local:
                    self.db.execute("""DELETE FROM songs WHERE rowid IN
                        (SELECT rowid FROM songs WHERE local=0 ORDER BY used DESC LIMIT -1 OFFSET 1000)""")
            return True
        except sqlite3.Error:
            logging.warning("Could not save lyrics", exc_info=True)
            return False

    def forget_local(self, key):
        if self.db is not None:
            try:
                with self.db:
                    self.db.execute("DELETE FROM songs WHERE id=? AND local=1", (key,))
                return True
            except sqlite3.Error:
                logging.warning("Could not remove local lyrics", exc_info=True)
        return False

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None


class LyricsWorker(QThread):
    result = Signal(dict)

    def __init__(self, track: dict) -> None:
        super().__init__()
        self.track = track

    def run(self) -> None:
        # All provider requests run off the UI thread. The provider chain only
        # returns validated, timestamped lines; plain lyrics are never exposed.
        try:
            if self.isInterruptionRequested():
                return
            def preview(result):
                if not self.isInterruptionRequested():
                    self.result.emit(dict(result, request_id=self.track["request_id"]))
            payload = fetch_synced_lyrics(self.track, self.isInterruptionRequested, preview)
        except Exception as exc:
            payload = {
                "signature": self.track.get("signature", ""),
                "synced": [],
                "found": False,
                "instrumental": False,
                "source": "",
                "error": str(exc),
                "attempted": [],
            }
        if not self.isInterruptionRequested():
            if self.track.get("upgrade") and not has_word_timing(payload.get("timing")):
                return
            payload["request_id"] = self.track["request_id"]
            self.result.emit(payload)


# ------------------------------- UI helpers -------------------------------

class ResizeGrip(QWidget):
    """Bottom-right resize handle; pointer polling survives Qt mouse-ungrab on resize."""

    def __init__(self, overlay: "Overlay") -> None:
        super().__init__(overlay)
        self.overlay = overlay
        self._drag_origin: QPoint | None = None
        self._start_size: QSize | None = None
        self._pending_size: QSize | None = None
        self._resize_timer = QTimer(self)
        self._resize_timer.setSingleShot(False)
        self._resize_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._resize_timer.setInterval(16)
        self._resize_timer.timeout.connect(self._poll_resize)
        self.setFixedSize(16, 13)
        self.setCursor(Qt.CursorShape.SizeFDiagCursor)
        self.setToolTip(ui_text("Потяни, чтобы изменить размер"))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(QPen(QColor(220, 214, 232, 150), 1.25))
        painter.drawLine(self.width() - 12, self.height() - 3, self.width() - 3, self.height() - 12)
        painter.drawLine(self.width() - 7, self.height() - 3, self.width() - 3, self.height() - 7)
        painter.end()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_origin = event.globalPosition().toPoint()
            self._start_size = self.overlay.size()
            self._pending_size = QSize(self._start_size)
            self.overlay.begin_interactive_resize()
            self._resize_timer.start()
            event.accept()
            return
        super().mousePressEvent(event)

    def _poll_resize(self) -> None:
        if self._drag_origin is None or self._start_size is None:
            self._resize_timer.stop()
            return
        # When Qt releases the child mouse capture as the parent is resized, the
        # polling timer still tracks the physical pointer until the button comes up.
        if not (QApplication.mouseButtons() & Qt.MouseButton.LeftButton):
            self._finish_drag()
            return
        self._update_pending_size(QCursor.pos())
        self._apply_pending_resize(smooth=True)

    def _update_pending_size(self, global_pos: QPoint) -> None:
        if self._drag_origin is None or self._start_size is None:
            return
        delta = global_pos - self._drag_origin
        min_size = self.overlay.minimumSize()
        max_size = self.overlay.maximumSize()
        width = max(min_size.width(), min(max_size.width(), self._start_size.width() + delta.x()))
        height = max(min_size.height(), min(max_size.height(), self._start_size.height() + delta.y()))
        self._pending_size = QSize(width, height)

    def _apply_pending_resize(self, smooth=False):
        target = self._pending_size
        current = self.overlay.size()
        if target is None or current == target:
            return
        if smooth:
            # Coalesce pointer events, limiting lag even on a fast drag.
            def follow(a, b):
                return b + max(-24, min(24, round((a-b)*.42)))
            target = QSize(follow(current.width(), target.width()), follow(current.height(), target.height()))
        self.overlay.resize(target)

    def _finish_drag(self, release_pos=None) -> None:
        if self._drag_origin is None:
            return
        self._resize_timer.stop()
        self._update_pending_size(QCursor.pos() if release_pos is None else release_pos)
        self._apply_pending_resize()
        self._drag_origin = None
        self._start_size = None
        self._pending_size = None
        self.overlay.end_interactive_resize()
        self.overlay.save_size()

    def event(self, event) -> bool:
        # The polling timer owns drag lifetime; resize-related native ungrabs
        # must not leave the widget in a half-dragging state.
        return super().event(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_origin is not None:
            self._update_pending_size(event.globalPosition().toPoint())
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._finish_drag(event.globalPosition().toPoint())
            event.accept()
            return
        super().mouseReleaseEvent(event)


def performance_options():
    limit = max(1, min(16, QThread.idealThreadCount()))
    counts = [n for n in (1, 2, 4, 6, 8, 12) if n < limit] + [limit]
    return {
        "render_threads": {"auto": "Авто", **{str(n): str(n) for n in counts}},
        "render_fps": {"auto": "Без ограничения", **{str(n): f"{n} FPS" for n in (60, 45, 30, 24)}},
        "edge_fps": {"auto": "Авто", **{str(n): f"{n} FPS" for n in (60, 45, 30, 20, 15)}},
        "render_device": {"auto": "Авто", "gpu": "Видеокарта (OpenCL)", "cpu": "Процессор"},
    }


DEVICE_STATUS = {
    "idle": "Чернильные края выключены.",
    "checking": "Проверяем поддержку OpenCL…",
    "gpu": "Для расчёта чернил используется {name}.",
    "cpu": "Чернила рассчитывает процессор.",
    "fallback": "Видеокарта недоступна. Чернила рассчитывает процессор.",
    "eco": "В режиме слабого ПК чернила отключены.",
}
INK_QUALITIES = {"low": "Низкое", "medium": "Среднее", "high": "Максимальное", "ultra": "Максимум+"}
BRUSH_LEVELS = {"low": "Минимальная", "medium": "Средняя", "high": "Максимальная"}
BRUSH_POWERS = {"low": "Низкая", "medium": "Средняя", "high": "Максимальная", "custom": "Персонально"}
BRUSH_METHODS = {"low": "Быстрый проход", "medium": "По слоям", "high": "По мазкам"}
MOTION_DESCRIPTIONS = {
    "low": "Несколько широких движений быстро открывают готовый фон.",
    "medium": "Кисть проходит по холсту в четыре слоя, от основы до бликов.",
    "high": "Несколько кистей одновременно рисуют мазки, тонкие штрихи и блики.",
}
BRUSH_DESCRIPTIONS = {
    "low": "Крупные мазки и меньше мелких деталей.",
    "medium": "Классический рисунок с каплями и бликами.",
    "high": "Цвета и контуры обложки задают направление и форму мазков.",
}
BACKGROUND_STYLES = {
    "brush": "Мазки кистью", "aurora": "Северное сияние",
    "blur": "Размытая обложка", "gradient": "Мягкий градиент", "solid": "Однотонный",
}
SLIDER_OPTIONS = {
    "ink_out": ("Выход за край", 5, 72, 43, " пкс"),
    "ink_in": ("Глубина наплывов", 5, 62, 52, " пкс"),
    "ink_speed": ("Скорость растекания", 10, 200, 85, "%"),
    "ink_density": ("Плотность чернил", 10, 100, 96, "%"),
    "ink_size": ("Размер пятен", 50, 180, 110, "%"),
    "brush_parallel": ("Кистей одновременно", 1, brush_motion.MAX_PARALLEL, brush_motion.DEFAULT_PARALLEL, ""),
    "brush_sheen": ("Блеск краски", 0, 100, 55, "%"),
    "brush_pause": ("Пауза между мазками", 0, 300, 0, " мс"),
    "brush_bristles": ("Густота щетины", 40, 180, 100, "%"),
    "brush_fine_speed": ("Скорость деталей", 30, 200, 100, "%"),
    "brush_speed": ("Скорость кисти", 50, 200, 100, "%"),
    "brush_width": ("Ширина мазков", 70, 165, 100, "%"),
    "brush_curve": ("Изгиб", 0, 100, 65, "%"),
    "mini_transparency": ("Прозрачность мини-фона", 0, 100, 0, "%"),
    "player_transparency": ("Прозрачность фона", 0, 100, 0, "%"),
    "osd_duration": ("Время показа", 1, 10, 3, " с"),
    "idle_delay": ("Свернуть через", 5, 180, 30, " с"),
    "lyric_scale": ("Размер текста", 80, 145, 100, "%"),
    "lyric_spacing": ("Расстояние между строками", 0, 16, 5, " пкс"),
    "lyric_glow": ("Подсветка текущей строки", 0, 150, 100, "%"),
    "lyric_offset": ("Сдвиг текста (+ раньше)", -3000, 3000, 0, " мс"),
    "volume_delay": ("Задержка скрытия", 100, 1500, 350, " мс"),
    "panel_tint": ("Оттенок панелей", 0, 100, 70, "%"),
}


INK_SLIDERS = tuple(key for key in SLIDER_OPTIONS if key.startswith("ink_"))
DEFAULT_INK_QUALITY = "medium"


def panel_colors(accent, intensity):
    hue = max(0, accent.hsvHue())
    return (QColor.fromHsv(hue, round(48 + intensity * 1.08), 37 + intensity // 4),
            QColor.fromHsv(hue, 60 + intensity // 2, 255))


class TimelineScrubber(QSlider):
    """Shared timeline state and time preview during panel-wide dragging."""
    def __init__(self, overlay):
        super().__init__(Qt.Orientation.Horizontal)
        self.overlay = overlay
        self.preview = None
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.setAccessibleName(ui_text("Перемотка трека"))
        self.setRange(0, 100000)
        self.setFixedHeight(26)
        self._previous_value = self.value()
        self.valueChanged.connect(self._playhead_moved)
        # Press and release change the tint of the entire played area.
        self.sliderPressed.connect(self._seek_tint_changed)
        self.sliderReleased.connect(self._seek_tint_changed)

    def _seek_tint_changed(self):
        self.overlay.update()
        if self.overlay.ink_edges_active:
            self.overlay.ink_margin.refresh_fringe()

    def _playhead_moved(self, value):
        previous, self._previous_value = self._previous_value, value
        self.refresh_beam(previous)

    def refresh_beam(self, previous=None):
        """Repaint the changed tint and both positions of the moving beam."""
        host = self.overlay
        current = self.value()
        phase_only = previous is None
        if phase_only:
            previous = current
        lo, hi = sorted((previous / self.maximum(), current / self.maximum()))

        def repaint_strip(surface, width, offset, radius):
            # Include fractional DPI rounding and the edge of the glow.
            left = offset + math.floor(lo * width) - radius
            right = offset + math.ceil(hi * width) + radius
            if not surface.ink_margin.dragging:
                surface.update(QRect(left, 0, right - left, surface.height()))
            if host.ink_edges_active:
                surface.ink_margin.refresh_fringe(left - offset, right - offset)

        trim = 0 if host.ink_edges_active else 1
        mini = host._idle_geometry is not None
        if (mini or not phase_only) and host.isVisible() and not host.isMinimized():
            radius = 12 if mini or self.isSliderDown() else 3
            repaint_strip(host, host.width() - trim, 0, radius)
        flyout = getattr(host, "flyout", None)
        if flyout and flyout.isVisible() and flyout.card and flyout.progress >= 1:
            repaint_strip(flyout, flyout.panel_width - trim, system_flyout.HALO_MARGIN, 12)

    def scrub(self, x, preview=False):
        ratio = max(0.0, min(1.0, x / max(1, self.overlay.width()-1)))
        self.preview = ratio if preview else None
        self.setValue(round(ratio * self.maximum()))
        self.update()

    def cancel(self):
        self.setSliderDown(False)
        self.preview = None
        self.update()

    def wheelEvent(self, event):
        event.ignore()

    def keyPressEvent(self, event):
        duration = self.overlay.current_duration
        if duration <= 0:
            return
        step = round(self.maximum() * 5 / duration)
        targets = {Qt.Key.Key_Left: self.value() - step, Qt.Key.Key_Right: self.value() + step,
                   Qt.Key.Key_Home: 0, Qt.Key.Key_End: self.maximum()}
        if event.key() in targets:
            self.setValue(targets[event.key()])
            self.overlay.seek_to_position()
            event.accept()
        else:
            event.ignore()

    def paintEvent(self, event):
        if self.preview is None or not self.isEnabled():
            return
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            t = self.overlay._format_time(self.preview * self.overlay.current_duration)
            w = p.fontMetrics().horizontalAdvance(t) + 18
            x = max(0, min(self.width() - w, round(self.preview * (self.overlay.width()-1) - self.mapTo(self.overlay, QPoint()).x() - w / 2)))
            rect = QRect(x, 2, w, self.height() - 4)
            p.setPen(QPen(QColor(255, 255, 255, 60), 1))
            p.setBrush(QColor(10, 14, 22, 204))
            p.drawRoundedRect(rect, 11, 11)
            p.setPen(QColor("white"))
            p.drawText(rect, Qt.AlignmentFlag.AlignCenter, t)


# Folded RE: mark. The shadow faces use the same accent as the live artwork.
_RE_FACES = (
    ((182, 442), (375, 278), (663, 278), (577, 350), (402, 350), (267, 433)),
    ((402, 348), (491, 419), (618, 491), (626, 515), (461, 656), (340, 526)),
    ((919, 375), (1033, 279), (1094, 279), (1060, 375)),
    ((834, 614), (949, 517), (1010, 517), (975, 614)),
    ((182, 442), (284, 130), (751, 130), (867, 288), (464, 622), (402, 493), (663, 278), (375, 278)),
    ((76, 756), (165, 492), (402, 348), (260, 756)),
    ((461, 656), (626, 515), (727, 756), (506, 756)),
    ((728, 756), (946, 130), (1494, 130), (1520, 168), (1470, 279), (1033, 279), (919, 375), (1401, 375), (1427, 408), (1371, 519), (949, 517), (834, 614), (1380, 614), (1390, 628), (1324, 756)),
    ((1496, 429), (1550, 250), (1716, 250), (1663, 429)),
    ((1413, 696), (1469, 521), (1647, 521), (1590, 696)),
)
def paint_re(p):
    """Draw the 38 x 14.5 mark with the caller's accent colour."""
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    p.scale(38/1640,38/1640)
    p.translate(-76,-130)
    opacity = p.opacity()
    for i, face in enumerate(_RE_FACES):
        p.setOpacity(opacity * .53 if i < 4 else opacity)
        path=QPainterPath(QPointF(*face[0]))
        for point in face[1:]:
            path.lineTo(*point)
        path.closeSubpath()
        p.drawPath(path)
    p.restore()


class ProjectButton(QPushButton):
    """Inline GitHub button immediately before the source selector."""
    def __init__(self, overlay):
        super().__init__(overlay)
        self.overlay = overlay
        self.setFixedSize(46, 30)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        if not self.valid_link(PROJECT_URL):
            self.setAccessibleName("RE:MediaOverlay")
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            return
        self.setAccessibleName(ui_text("Проект на GitHub"))
        self.setToolTip(ui_text("Проект на GitHub"))
        self.clicked.connect(self.open_project)

    @staticmethod
    def valid_link(text):
        url = QUrl(text.strip(), QUrl.ParsingMode.StrictMode)
        return (url.isValid() and url.scheme() == "https" and url.host() in ("github.com", "www.github.com")
                and not url.userInfo() and url.port() in (-1, 443) and bool(url.path().strip("/")))

    def open_project(self):
        link = PROJECT_URL
        if not self.valid_link(link):
            return
        if not QDesktopServices.openUrl(QUrl(link)):
            QToolTip.showText(self.mapToGlobal(QPoint(32, 4)), ui_text("Не удалось открыть GitHub"), self)

    def paintEvent(self, event):
        surface, accent = self.overlay.panel_colors()
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            surface.setAlpha(78 if self.underMouse() else 0)
            p.setPen(QPen(QColor(255,255,255,85 if self.underMouse() else 0), 1))
            p.setBrush(surface)
            p.drawRoundedRect(QRectF(0.5,0.5,45,29), 10, 10)
            p.translate(4, 8.75 if self.isDown() else 7.75)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(accent.lighter(115) if self.underMouse() else accent)
            paint_re(p)


class PlayerSelector(QComboBox):
    """The expanding face and its scrollable list share one child widget."""
    bar, row = 33, 31

    def __init__(self, overlay, anchor):
        super().__init__(overlay)
        self.anchor = anchor
        self.active_label = ""
        self.expanded = False
        self._offset = 0
        self._hover = -1
        self._amount = 0.0
        self.setMouseTracking(True)
        self.setAccessibleName(ui_text("Выбор плеера"))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.anchor.installEventFilter(self)
        self.setGeometry(10, 8, 228, self.bar)

    def _position(self, amount):
        self._amount = float(amount)
        owner = self.parentWidget()
        pos = self.anchor.mapTo(owner, QPoint())
        self._capacity = max(1, min(10, (owner.height() - pos.y() - self.bar - 18) // self.row))
        self._offset = min(self._offset, max(0, self.count() - self._capacity))
        extra = 10 + min(self._capacity, self.count()) * self.row
        self.setGeometry(pos.x(), pos.y(), self.anchor.width(), self.bar + round(extra * self._amount))
        self.clip_underlying_content()
        self.update()

    def clip_underlying_content(self):
        # Reveal the artwork underneath the translucent menu, without
        # painting track labels or transport controls through its rows.
        content = getattr(self.parentWidget(), "body_widget", None)
        if content is None:
            return
        if self._amount <= 0 or not self.geometry().intersects(content.geometry()):
            content.clearMask()
            return
        panel = QPainterPath()
        panel.addRoundedRect(QRectF(self.geometry().translated(-content.pos())), 15, 15)
        content.setMask(QRegion(content.rect()) - QRegion(panel.toFillPolygon().toPolygon()))

    def _expand(self, enabled):
        if self.expanded == enabled:
            return
        self.expanded = enabled
        self._hover = -1
        if enabled:
            self.raise_()
            self.setFocus()
            self._position(self._amount)
            self._offset = max(0, self.currentIndex() - self._capacity + 1)
            QApplication.instance().installEventFilter(self)
        else:
            QApplication.instance().removeEventFilter(self)
        self._position(float(enabled))

    def showPopup(self):
        self._expand(True)

    def hidePopup(self):
        self._expand(False)

    def eventFilter(self, obj, event):
        if obj is self.anchor and event.type() in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show):
            self._position(self._amount)
        if self.expanded:
            if event.type() == QEvent.Type.MouseButtonPress and isinstance(obj, QWidget) and obj is not self and not self.isAncestorOf(obj):
                self.hidePopup()
            elif obj is self.parentWidget() and event.type() in (QEvent.Type.Hide, QEvent.Type.WindowDeactivate):
                self.hidePopup()
        return False

    def _row_at(self, y):
        index = self._offset + int((y - self.bar - 4) // self.row)
        return index if self._offset <= index < min(self.count(), self._offset + self._capacity) else -1

    def mousePressEvent(self, event):
        event.accept()
        if event.button() != Qt.MouseButton.LeftButton:
            return
        y = event.position().y()
        if y < self.bar:
            self._expand(not self.expanded)
        elif self.expanded:
            index = self._row_at(y)
            if index >= 0:
                self.setCurrentIndex(index)
                self.hidePopup()

    def mouseReleaseEvent(self, event):
        event.accept()

    def mouseMoveEvent(self, event):
        self._hover = self._row_at(event.position().y()) if self.expanded else -1
        self.update()
        event.accept()

    def leaveEvent(self, event):
        self._hover = -1
        self.update()
        super().leaveEvent(event)

    def wheelEvent(self, event):
        if self.expanded:
            step = -1 if event.angleDelta().y() > 0 else 1
            self._offset = max(0, min(self.count() - self._capacity, self._offset + step))
            self._hover = self._row_at(event.position().y())
            self.update()
        event.accept()

    def keyPressEvent(self, event):
        key = event.key()
        if key == Qt.Key.Key_Escape:
            self.hidePopup()
        elif key in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter, Qt.Key.Key_F4):
            if self.expanded and self._hover >= 0:
                self.setCurrentIndex(self._hover)
            self._expand(not self.expanded)
        elif self.expanded and key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
            start = self._hover if self._hover >= 0 else self.currentIndex()
            self._hover = max(0, min(self.count()-1, start + (1 if key == Qt.Key.Key_Down else -1)))
            self._offset = max(0, min(self._hover, max(self._offset, self._hover-self._capacity+1)))
            self.update()
        else:
            super().keyPressEvent(event)

    def _draw_options(self, p, accent):
        p.setClipRect(QRect(5, self.bar, self.width()-10, max(0, self.height()-self.bar-5)))
        p.setPen(QColor(255,255,255,30))
        p.drawLine(13, self.bar, self.width()-13, self.bar)
        font = QFont(self.font())
        font.setPixelSize(12)
        font.setWeight(QFont.Weight.Medium)
        p.setFont(font)
        for i in range(self._offset, min(self.count(), self._offset+self._capacity)):
            y = self.bar + 4 + (i-self._offset)*self.row
            selected = i == self.currentIndex()
            if selected or i == self._hover:
                fill = QColor(accent if selected else QColor("white"))
                fill.setAlpha(38 if selected else 18)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(fill)
                p.drawRoundedRect(QRectF(6,y,self.width()-12,self.row-2),9,9)
            p.setPen(accent if selected else QColor("#e6e9f1"))
            text = p.fontMetrics().elidedText(self.itemText(i), Qt.TextElideMode.ElideRight, self.width()-52)
            p.drawText(QRect(16,y,self.width()-52,self.row-2),Qt.AlignmentFlag.AlignVCenter,text)
            if selected:
                p.setPen(QPen(accent,1.8,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
                p.drawLine(198,y+14,202,y+18)
                p.drawLine(202,y+18,209,y+10)
        if self.count() > self._capacity:
            h = self.row*self._capacity
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(255,255,255,90))
            p.drawRoundedRect(QRectF(self.width()-8,self.bar+4+h*self._offset/self.count(),
                                     2,h*self._capacity/self.count()),1,1)

    def paintEvent(self, event):
        auto = self.currentData() == "auto"
        title = (self.active_label or ui_text("Выбор плеера")) if auto else self.currentText()
        playing = self.property("status") == "playing"
        expanded = self.expanded
        hot = self.underMouse()
        surface, accent = self.parentWidget().panel_colors()
        if not playing:
            accent.setHsv(accent.hsvHue(), 51, 229)
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            shell = QRectF(self.rect()).adjusted(0.6, 0.6, -0.6, -0.6)
            p.setPen(QPen(QColor(255, 255, 255, 80 if hot else 0), 1))
            surface.setAlpha(round(36 + 30*hot + 68*self._amount))
            p.setBrush(surface)
            p.drawRoundedRect(shell, 15, 15)
            cy = self.bar / 2
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(accent)
            font = QFont(self.font())
            font.setPixelSize(13)
            font.setWeight(QFont.Weight.DemiBold)
            p.setFont(font)
            p.setPen(QColor("#f4f6fb"))
            right = self.width() - (79 if auto else 32)
            text = p.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight, right - 15)
            p.drawText(QRect(15, 0, right - 15, self.bar), Qt.AlignmentFlag.AlignVCenter, text)
            if auto:
                badge = QRectF(self.width() - 73, cy - 9, 43, 18)
                tint = QColor(accent)
                tint.setAlpha(30)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(tint)
                p.drawRoundedRect(badge, 8, 8)
                font.setPixelSize(10)
                font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.7)
                p.setFont(font)
                p.setPen(accent)
                p.drawText(badge, Qt.AlignmentFlag.AlignCenter, ui_text("АВТО"))
            p.setPen(QPen(QColor("#dee3ef"), 1.55, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            x, dy = self.width() - 16, 2 - 4*self._amount
            p.drawLine(QPointF(x-4, cy-dy), QPointF(x, cy+dy))
            p.drawLine(QPointF(x, cy+dy), QPointF(x+4, cy-dy))
            if self._amount:
                self._draw_options(p, accent)


class LyricsStackWidget(QWidget):
    """Right-side synchronized lyric panel with a smooth multi-line roll.

    Several timestamped lines are visible at once. The active line is prominent
    and neighboring lines are subdued. On each timestamp, the entire stack
    glides by one line, so the next lyric naturally takes the center position.
    Only synchronized, validated lines supplied by the lyric engine are used.
    """


    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("lyricsPanel")
        self.options = {key: spec[3] for key, spec in SLIDER_OPTIONS.items()}
        self._highlight = QColor("#c1ddff")
        self.setMinimumSize(180, 82)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMouseTracking(True)
        self._lines: tuple[str, ...] = ()
        self._timing = {}
        self._word = None
        self._cue_row = 0
        self._dots = 0
        self._blur_cache = {}
        self._layout_key = None
        self._row_layouts: dict[int, tuple[QTextLayout, float]] = {}
        self._scroll_position: float | None = None
        self._target_index: int | None = None
        self._flow_animation = QVariantAnimation(self)
        self._flow_animation.setDuration(480)
        self._flow_animation.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._flow_animation.valueChanged.connect(self._set_scroll_position)
        self._flow_animation.finished.connect(self._finish_scroll)

    def _set_scroll_position(self, value) -> None:
        try:
            self._scroll_position = float(value)
        except (TypeError, ValueError):
            return
        self.update()

    def _finish_scroll(self) -> None:
        if self._target_index is not None:
            self._scroll_position = float(self._target_index)
        self.update()

    def has_content(self) -> bool:
        return self._target_index is not None

    def shows_row(self, index: int) -> bool:
        return self._target_index == index

    def clearContent(self, reset_lines: bool = True) -> None:
        if self._scroll_position is None and not self._lines:
            return
        self._flow_animation.stop()
        self._target_index = None
        self._cue_row = self._dots = 0
        self._scroll_position = None
        if reset_lines:
            self._lines = ()
            self._row_layouts.clear()
            self._blur_cache.clear()
        self.update()

    def setTimedLines(
        self,
        rows: list[tuple[float, str]],
        current_index: int,
        animated: bool = True,
    ) -> None:
        normalized = tuple(str(text).strip() for _, text in rows if str(text).strip())
        if not normalized:
            self.clearContent(reset_lines=True)
            return
        current_index = max(-4, min(len(normalized) - 1, int(current_index)))

        if normalized != self._lines:
            self._flow_animation.stop()
            self._row_layouts.clear()
            self._blur_cache.clear()
            self._lines = normalized
            self._scroll_position = None
            self._target_index = None

        if self._target_index == current_index:
            return
        if (self._scroll_position is not None
                and abs(self._scroll_position - current_index) < 0.001
                and self._flow_animation.state() != QAbstractAnimation.State.Running):
            self._target_index = current_index
            return

        was_running = self._flow_animation.state() == QAbstractAnimation.State.Running
        start_position = self._scroll_position
        if was_running:
            # Keep the exact interpolated position when a fast lyric timestamp
            # interrupts the previous movement. Never jump back to a line edge.
            self._flow_animation.stop()
        if start_position is None:
            start_position = float(current_index)

        # A negative slot is relative to the next vocal, even mid-song.
        returning = start_position < 0 and current_index == self._cue_row
        destination = 0 if returning else current_index
        self._target_index = current_index
        delta = abs(destination - start_position)
        if animated and 0.001 < delta <= 2 and self.isVisible() and self.width() > 0:
            self._flow_animation.setStartValue(float(start_position))
            self._flow_animation.setEndValue(float(destination))
            self._flow_animation.setDuration(235 if start_position < 0 else max(330, min(680, 390 + int(max(0.0, delta - 1.0) * 85))))
            self._flow_animation.start()
        else:
            self._flow_animation.stop()
            self._scroll_position = float(current_index)
        self.update()

    def sync_cue(self, index, position, rows, duration):
        word = None
        dots = index == -4
        if index >= 0:
            start, text = rows[index]
            entry = self._timing.get(str(round(start*1000)), {})
            if not isinstance(entry, dict) or entry.get("text") != text:
                entry = {}
            spans = entry.get("words") or []
            if self.options.get("karaoke", True) and len(spans) > 1:
                n = bisect_right(spans, position, key=lambda span: span[0]) - 1
                if n >= 0:
                    word = (index, *spans[n][1:])
            next_start = rows[index+1][0] if index+1 < len(rows) else duration
            end = entry.get("end")
            # With line-only timing, reserve an interlude only for long gaps.
            if not end and next_start-start >= 12:
                end = start + max(6, min(12, len(text)/5))
            dots = bool(end and next_start-end >= 3 and end <= position < next_start)
            if index < self._cue_row and not dots:
                self._cue_row = 0
            if dots and index+1 < len(rows):
                self._cue_row = index+1
                index = -min(4, max(1, math.ceil(next_start-position)))
                dots = index == -4
                word = None
        else:
            self._cue_row = 0
        phase = 3 if dots else 0
        if (phase, word) != (self._dots, self._word):
            self._dots, self._word = phase, word
            self.update()
        return index

    def set_highlight(self, accent: QColor) -> None:
        hue = accent.hsvHue()
        self._highlight = QColor.fromHsv(hue if hue >= 0 else 210, 89, 255)
        if self._highlight.green() < 187:
            self._highlight = QColor.fromHsv(hue, 68, 255)
        self.update()

    def _layout_row(self, index: int, width: int, height: int, pixels: int) -> tuple[QTextLayout, float]:
        """Measure the same wrapped text that will be painted, including long words."""
        if index in self._row_layouts:
            return self._row_layouts[index]
        option = QTextOption()
        option.setAlignment(Qt.AlignmentFlag.AlignHCenter)
        option.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        font = QFont(self.font())
        font.setWeight(QFont.Weight.DemiBold)
        while True:
            font.setPixelSize(pixels)
            text = self._lines[index] if index >= 0 else ("…" if index == -4 else str(-index))
            layout = QTextLayout(text, font, self)
            layout.setTextOption(option)
            layout.setCacheEnabled(True)
            layout.beginLayout()
            row_height = 0.0
            while True:
                segment = layout.createLine()
                if not segment.isValid():
                    break
                segment.setLineWidth(width)
                segment.setPosition(QPointF(0, row_height))
                row_height += segment.height()
            layout.endLayout()
            if row_height <= height or pixels <= 10:
                break
            pixels -= 1
        self._row_layouts[index] = (layout, row_height)
        return layout, row_height

    def paintEvent(self, event) -> None:
        with QPainter(self) as painter:
            self._paint_lyrics(painter)

    def _blurred_row(self, index, layout, width, row_height, sigma):
        # Separable Gaussian convolution on premultiplied pixels at screen DPI.
        # Positive additive weights preserve the glyph's original coverage.
        dpr = self.devicePixelRatioF()
        key = (index, dpr, sigma)
        if key in self._blur_cache:
            return self._blur_cache[key]
        pad = 9
        source = QImage(math.ceil((width + 2*pad)*dpr), math.ceil((row_height + 2*pad)*dpr),
                        QImage.Format.Format_ARGB32_Premultiplied)
        source.fill(Qt.GlobalColor.transparent)
        with QPainter(source) as buf:
            buf.scale(dpr, dpr)
            buf.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            buf.setPen(QColor(247,248,251))
            layout.draw(buf, QPointF(pad,pad))
        sigma_px = sigma*dpr
        radius = math.ceil(3*sigma_px)
        weights = [math.exp(-0.5*(i/sigma_px)**2) for i in range(-radius,radius+1)]
        total = sum(weights)
        for dx, dy in ((1,0),(0,1)):
            target = QImage(source.size(), source.format())
            target.fill(Qt.GlobalColor.transparent)
            with QPainter(target) as buf:
                buf.setCompositionMode(QPainter.CompositionMode.CompositionMode_Plus)
                for i, weight in enumerate(weights, -radius):
                    buf.setOpacity(weight/total)
                    buf.drawImage(i*dx, i*dy, source)
            source = target
        source.setDevicePixelRatio(dpr)
        if len(self._blur_cache) >= 32:
            self._blur_cache.pop(next(iter(self._blur_cache)))
        self._blur_cache[key] = source
        return source

    def _paint_lyrics(self, painter: QPainter) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

        bounds = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        panel_path = QPainterPath()
        panel_path.addRoundedRect(bounds, 12.0, 12.0)
        painter.setPen(QPen(QColor(255, 255, 255, 18), 1.0))
        painter.setBrush(QColor(255, 255, 255, 8))
        painter.drawPath(panel_path)
        painter.setClipPath(panel_path)

        if not self._lines or self._scroll_position is None:
            return

        # Keep a symmetric gutter even when the volume control is folded.
        gutter = 36
        width = max(1, self.width() - 2 * gutter)
        height = max(1, self.height() - 10)
        pixels = max(13, min(18, 11 + min(width // 115, height // 44)))
        pixels = max(10, round(pixels * self.options["lyric_scale"] / 100))
        key = (width, height, pixels, self.font().key(), self.logicalDpiY())
        if self._layout_key != key:
            self._blur_cache.clear()
            self._layout_key = key
            self._row_layouts.clear()
        # Interpolate between actual row centres. A wrapped cue takes up its
        # full height during the animation, even if its neighbours are short.
        position = self._scroll_position
        # Negative indices are display-only cues. Roll them through one
        # slot so the upcoming lyric remains visible throughout the intro.
        if self._dots and self._target_index is not None and self._target_index >= 0:
            font = QFont(self.font())
            font.setPixelSize(pixels+5)
            painter.setFont(font)
            painter.setPen(self._highlight)
            painter.drawText(bounds, Qt.AlignmentFlag.AlignCenter, "• " * (self._dots-1) + "•")
            return
        if position < -1:
            slot = math.floor(position)
            fraction = position - slot
            for index, offset in ((slot, -fraction), (slot+1, 1-fraction)):
                if abs(offset) >= 1:
                    continue
                cue, cue_height = self._layout_row(index, width, height, pixels)
                painter.save()
                painter.setOpacity(1-abs(offset))
                painter.setPen(self._highlight)
                if index == -4:
                    painter.drawText(bounds.translated(0, offset*cue_height), Qt.AlignmentFlag.AlignCenter, "• " * (2) + "•")
                else:
                    cue.draw(painter, QPointF(gutter, bounds.center().y() - cue_height/2 + offset*cue_height))
                painter.restore()
        position = max(-1.0, position)
        base = math.floor(position)
        gap = self.options["lyric_spacing"]
        # Measure enough surrounding cues to fill even a tall portrait panel.
        count = math.ceil(height / (pixels + gap)) + 2
        # Keep the preceding verse above the viewport after the count-in.
        first = base if base < 0 else max(min(base, self._cue_row), base - count)
        offset = self._cue_row if base < 0 else 0
        last = min(len(self._lines) - 1 - offset, base + count)
        rows = {i: self._layout_row(i + offset if i >= 0 else i, width, height, pixels)
                for i in range(first, last + 1)}
        current_height = rows[base][1]
        next_height = rows.get(base + 1, rows[base])[1]
        step = (current_height + next_height) / 2 + gap
        y = bounds.center().y() - current_height / 2 - (position - base) * step
        y -= sum(rows[i][1] + gap for i in range(first, base))
        for index, (layout, row_height) in rows.items():
            top = y
            y += row_height + gap
            if index < 0 and self._scroll_position < -1:
                continue
            distance = abs(index - position)
            if index >= 0:
                index += offset
            if top >= self.height() or top + row_height <= 0:
                continue
            alpha = round(250 - 98 * distance if distance < 1 else 85 + 67 * math.exp((1 - distance) * 0.36))
            if distance >= 1:
                margin = min(top, self.height() - top - row_height)
                alpha = round(alpha * max(0.0, min(1.0, margin / 5)))
            if index < 0:
                alpha = round(alpha * (1.0 - distance))
            strength = max(0.0, 1.0 - distance)
            color = QColor(247, 248, 251, alpha)
            if strength > 0:
                tint = self._highlight
                color = QColor(*(round(a + (b-a)*strength) for a,b in
                                zip((247,248,251), tint.getRgb()[:3])), alpha)
                halo = QColor(tint)
                for radius, opacity in ((3.0, 10), (1.4, 18)):
                    halo.setAlpha(round(opacity * strength * self.options["lyric_glow"] / 100))
                    painter.setPen(halo)
                    for i in range(8):
                        angle = math.tau * i / 8
                        layout.draw(painter, QPointF(gutter + radius*math.cos(angle), top + radius*math.sin(angle)))
            if alpha == 0:
                continue
            origin = QPointF(gutter, top)
            if index >= 0 and not self._dots and self._word and self._word[0] == index:
                _, left, right = self._word
                selection = karaoke_range(self._highlight, left, right)
                painter.setPen(QColor(241,244,251,165))
                layout.draw(painter, origin, [selection])
                continue
            if distance > 1 and self.options.get("blur_lines", True) and not self.options.get("eco"):
                level = min(2.0, distance-1)
                painter.save()
                painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
                for step, sigma in ((1, 1.05), (2, 2.15)):
                    mix = 1 - abs(step-level)
                    if mix > 0:
                        image = self._blurred_row(index, layout, width, row_height, sigma)
                        painter.setOpacity(mix*alpha/255)
                        painter.drawImage(origin-QPointF(9,9), image)
                painter.restore()
                if level >= 1:
                    continue
                color.setAlpha(round(alpha*(1-level)))
            painter.setPen(color)
            layout.draw(painter, origin)


def karaoke_range(tint, left, right):
    fmt = QTextCharFormat()
    fmt.setForeground(tint.lighter(118))
    fmt.setFontUnderline(True)
    fmt.setUnderlineColor(tint)
    selection = QTextLayout.FormatRange()
    selection.start, selection.length, selection.format = left, right-left, fmt
    return selection


class MiniLyrics(QWidget):
    """Two clipped rows, drawn together so the incoming line keeps its position."""
    def __init__(self):
        super().__init__()
        self.setFixedHeight(41)
        self.rows = ()
        self.before = ()
        self.word = None
        self.tint = QColor("white")
        self.amount = 1.0
        self.roll = False
        self.flow = QVariantAnimation(self)
        self.flow.setDuration(335)
        self.flow.setStartValue(0.0)
        self.flow.setEndValue(1.0)
        self.flow.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.flow.valueChanged.connect(self._step)
        self.flow.finished.connect(self._finish)

    def _step(self, value):
        self.amount = float(value)
        self.update()

    def _finish(self):
        self.before = ()
        self._step(1.0)

    def clear(self):
        self.flow.stop()
        self.word = None
        self.rows = ()
        self._finish()

    def set_word(self, word):
        if self.word != word:
            self.word = word
            self.update()

    def display(self, rows, active, tint, animated):
        self.tint = QColor(tint)
        items = tuple((text, float(i == active)) for i, text in enumerate(rows))
        if self.rows == items:
            self.update()
            return
        self.flow.stop()
        self.before, self.rows = self.rows, items
        if not self.before or not animated:
            self._finish()
            return
        self.roll = self.before[1][0] == rows[0] and self.before[0][0] != rows[0]
        self._step(0)
        self.flow.start()

    def paintEvent(self, event):
        if not self.rows:
            return
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
            font = QFont(self.font())
            font.setPixelSize(13)
            font.setWeight(QFont.Weight.Medium)
            p.setFont(font)
            metrics = p.fontMetrics()
            def draw(text, slot, strength, opacity, current=False):
                if not text or opacity <= 0:
                    return
                ink = QColor(*(round(a+(b-a)*strength) for a,b in
                               zip((242,245,252), self.tint.getRgb()[:3])), round(165+90*strength))
                p.setPen(ink)
                p.setOpacity(opacity)
                if current and self.word:
                    _, left, right = self.word
                    layout = QTextLayout(text, font)
                    layout.beginLayout()
                    line = layout.createLine()
                    line.setLineWidth(100000)
                    layout.endLayout()
                    width = line.naturalTextWidth()
                    x = (self.width()-width)/2
                    if width > self.width()-10:
                        center = (line.cursorToX(left)[0]+line.cursorToX(right)[0])/2
                        x = max(self.width()-5-width, min(5., self.width()/2-center))
                    p.save()
                    p.setClipRect(QRectF(5, 0, self.width()-10, self.height()))
                    p.setPen(QColor(241,244,251,165))
                    layout.draw(p, QPointF(x, 21*slot+(20-line.height())/2),
                                [karaoke_range(self.tint, left, right)])
                    p.restore()
                    return
                shown = metrics.elidedText(text, Qt.TextElideMode.ElideRight, self.width()-10)
                p.drawText(QRectF(0, 21*slot, self.width(), 20), Qt.AlignmentFlag.AlignCenter, shown)
            t = self.amount
            if self.before and self.roll:
                draw(self.before[0][0], -t, 1-t, 1-t)
                draw(self.rows[0][0], 1-t, t, 1, True)
                draw(self.rows[1][0], 2-t, 0, t)
            else:
                for i, (text, weight) in enumerate(self.rows):
                    if self.before:
                        old, old_weight = self.before[i]
                        if text == old:
                            draw(text, i, old_weight+(weight-old_weight)*t, 1, bool(weight))
                            continue
                        draw(old, i-0.35*t, old_weight, 1-t)
                    draw(text, i+0.35*(1-t), weight, t, bool(weight))


class VolumePanel(QFrame):
    """Paint the speaker and the extending slider as one continuous pill."""
    def paintEvent(self, event):
        owner = self.parentWidget()
        fraction = owner._volume_fraction
        fill = QColor(owner.panel_colors()[0])
        fill.setAlpha(round(36 + 72 * fraction))
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setBrush(fill)
            p.setPen(QPen(QColor(255, 255, 255, round(80 * fraction)), 1.))
            radius = (self.width()-1)/2.
            p.drawRoundedRect(QRectF(self.rect()).adjusted(.5,.5,-.5,-.5), radius, radius)


class ManualSlider(QSlider):
    """Leave wheel and touchpad scrolling to the containing page."""
    def wheelEvent(self, event):
        scroll_settings_page(self, event)

    def mousePressEvent(self, event):
        if self.orientation() == Qt.Orientation.Horizontal and event.button() == Qt.MouseButton.LeftButton:
            handle = self.style().pixelMetric(QStyle.PixelMetric.PM_SliderLength, None, self)
            x = round(event.position().x()-handle/2)
            self.setValue(QStyle.sliderValueFromPosition(self.minimum(), self.maximum(), x,
                                                        max(1, self.width()-handle)))
        super().mousePressEvent(event)


def _legacy_power(values):
    # Honour user adjustments made before the power selector was added.
    for key in ("brush_speed", "brush_width", "brush_curve"):
        default = SLIDER_OPTIONS[key][3]
        if values.get(key, default) != default:
            return "custom"
    return "medium"


class SettingsDialog(QWidget):
    def __init__(self, parent: "Overlay") -> None:
        # A separate top-level window stays interactive even when the
        # overlay changes its native flags or passes mouse clicks through.
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.overlay = parent
        self.drop = DropLayer(self, parent)
        self.setObjectName("settingsWindow")
        self.setAttribute(Qt.WidgetAttribute.WA_AlwaysShowToolTips)
        self.tips = tips = SettingsHelp(self, _LANGUAGE)
        self.setWindowTitle(ui_text("Настройки — ") + APP_NAME)
        self.setWindowModality(Qt.WindowModality.NonModal)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setMinimumSize(480, 340)
        self.resize(600, 795)
        self.setStyleSheet(parent.dialog_stylesheet())

        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 15, 18, 15)
        outer.setSpacing(13)
        heading = QLabel(ui_text("Настройки"))
        heading.setObjectName("preferencesTitle")
        heading.setContentsMargins(66,0,0,0)
        heading.setFixedHeight(35)
        heading.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        header = QHBoxLayout()
        header.addWidget(heading, 1)
        for symbol, label, action in (("−", ui_text("Свернуть"), self.showMinimized),
                                      ("□", ui_text("Развернуть или восстановить"), self._toggle_size),
                                      ("×", ui_text("Закрыть"), self.close)):
            button = QPushButton(symbol)
            button.setAccessibleName(label)
            button.setToolTip(label)
            button.installEventFilter(tips)
            button.setObjectName("windowControl")
            button.setFixedSize(32,32)
            button.clicked.connect(action)
            header.addWidget(button)
        outer.addLayout(header)

        bar = QFrame()
        bar.setObjectName("navigation")
        tabs = QHBoxLayout(bar)
        tabs.setContentsMargins(4,4,4,4)
        tabs.setSpacing(3)
        outer.addWidget(bar)
        self.pages = QStackedWidget()
        outer.addWidget(self.pages, 1)
        self.tabs = []
        self.controls = {}

        def page(key, title):
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QFrame.Shape.NoFrame)
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            content = QWidget()
            layout = QVBoxLayout(content)
            layout.setContentsMargins(0,0,0,0)
            layout.setSpacing(12)
            layout.setAlignment(Qt.AlignmentFlag.AlignTop)
            scroll.setWidget(content)
            scroll.verticalScrollBar().valueChanged.connect(tips.close_tip)
            index = self.pages.addWidget(scroll)
            tab = QPushButton(title)
            tab.setObjectName("category")
            tips.bind(key, title, tab)
            tab.setCheckable(True)
            tab.setAutoExclusive(True)
            tab.setChecked(index == 0)
            tab.setCursor(Qt.CursorShape.PointingHandCursor)
            tab.clicked.connect(lambda: self.pages.setCurrentIndex(index))
            tabs.addWidget(tab, 1)
            self.tabs.append(tab)
            return layout

        def section(layout, title):
            card = QFrame()
            card.setObjectName("preferenceCard")
            card.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Maximum)
            layout.addWidget(card)
            form = QFormLayout(card)
            form.setContentsMargins(16,10,16,11)
            form.setVerticalSpacing(4)
            form.setHorizontalSpacing(12)
            form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
            label = QLabel(title)
            label.setObjectName("sectionTitle")
            form.addRow(label)
            return form

        def hint(form, text):
            label = QLabel(text)
            label.setWordWrap(True)
            label.setObjectName("hint")
            form.addRow(label)
            return label

        def caption(title):
            label = QLabel(title)
            label.setFixedWidth(183)
            return label

        def choice_row(form, key, title, widget):
            name = caption(title)
            name.setBuddy(widget)
            tips.bind(key, title, name, widget)
            form.addRow(name, widget)

        def choices(form, title, key, values):
            widget = ChoiceBox()
            widget.setAccessibleName(title)
            for code, name in values.items():
                widget.addItem(ui_text(name), code)
            widget.setCurrentIndex(widget.findData(getattr(parent, key)))
            widget.currentIndexChanged.connect(lambda _: parent.set_visual_option(key, widget.currentData()))
            widget.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            self.controls[key] = widget
            tips.options(key, widget)
            choice_row(form, key, title, widget)

        def scale(form, key, title, lo, hi, value, action, unit="%", step=1):
            row = QHBoxLayout()
            row.setSpacing(12)
            widget = ManualSlider(Qt.Orientation.Horizontal)
            widget.setAccessibleName(title)
            widget.setRange(lo, hi)
            widget.setValue(value)
            widget.setSingleStep(step)
            widget.setFixedHeight(27)
            widget.setCursor(Qt.CursorShape.PointingHandCursor)
            label = QLabel(str(value) + unit)
            label.setObjectName("readout")
            label.setFixedSize(72, 23)
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            widget.valueChanged.connect(lambda v: label.setText(str(v) + unit))
            widget.valueChanged.connect(action)
            row.addWidget(widget, 1)
            row.addWidget(label)
            name = caption(title)
            name.setBuddy(widget)
            tips.bind(key, title, name, widget, label)
            form.addRow(name, row)
            return widget

        def slider(form, key):
            title, lo, hi, _, unit = SLIDER_OPTIONS[key]
            self.controls[key] = scale(form, key, ui_text(title), lo, hi, parent.options[key],
                                       lambda v: parent.set_visual_option(key, v), ui_text(unit),
                                       50 if key == "lyric_offset" else 1)

        def switch(form, key, title, checked, action):
            widget = PreferenceSwitch(title, checked, action)
            tips.bind(key, title, widget)
            form.addRow(widget)
            return widget

        def toggle(form, key, title):
            return switch(form, key, title, parent.options[key], lambda v: parent.set_visual_option(key, v))

        general = page("player_page", ui_text("Плеер"))
        visual = page("visual_page", ui_text("Оформление"))
        words = page("lyrics_page", ui_text("Субтитры"))
        inputs = page("control_page", ui_text("Управление"))

        window = section(general, ui_text("Окно плеера"))
        self.language = ChoiceBox()
        self.language.setAccessibleName(ui_text("Язык интерфейса"))
        self.language.addItem("English", "en")
        self.language.addItem("Русский", "ru")
        tips.options("language", self.language)
        self.language.setCurrentIndex(self.language.findData(_LANGUAGE))
        choice_row(window, "language", ui_text("Язык интерфейса"), self.language)
        self.language.currentIndexChanged.connect(lambda _: parent.set_language(self.language.currentData()))
        self.always_top = switch(window, "always_top", ui_text("Поверх остальных окон"), parent.pinned, parent.set_pinned)
        self.click_through = switch(window, "click_through", ui_text("Пропускать клики сквозь плеер"), parent.click_through, parent.set_click_through)
        self.auto_hide = switch(window, "auto_hide", ui_text("Скрывать в полноэкранных играх"), parent.auto_hide_fullscreen, parent.set_auto_hide)
        self.autostart = switch(window, "autostart", ui_text("Запускать вместе с Windows"), parent.autostart_enabled, self._on_autostart_toggled)
        self.close_on_x = switch(window, "close_on_x", ui_text("Закрывать приложение по кнопке ×"), parent.close_button_quits, parent.set_close_button_quits)
        toggle(window, "snap_edges", ui_text("Притягивать к краям экрана"))
        self.priority = ChoiceBox()
        self.priority.setAccessibleName(ui_text("Приоритетный плеер"))
        self.priority.setMinimumWidth(80)
        self.priority.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self._last_choices = None
        self.update_sources([])
        self.priority.currentIndexChanged.connect(lambda _: parent.set_priority(self.priority.currentData()))
        choice_row(window, "priority", ui_text("Приоритет в авторежиме"), self.priority)
        hint(window, ui_text("Пока выбранный плеер играет, другие приложения не перехватывают управление."))
        osd = section(general, ui_text("Панель Windows"))
        self.osd_enabled = switch(osd, "osd_enabled", flyout_label(),
                                  parent.osd_enabled, parent.set_osd_enabled)
        self.osd_enabled.setEnabled(win_osd.supported())
        self.osd_on_change = switch(osd, "osd_on_change", ui_text("Показывать при смене трека или плеера"),
                                    parent.osd_on_change, parent.set_osd_on_change)
        self.osd_on_change.setEnabled(win_osd.supported())
        choices(osd, ui_text("Угол экрана"), "osd_position", system_flyout.POSITIONS)
        slider(osd, "osd_duration")
        self.osd_preview = QPushButton(ui_text("Показать пример"))
        self.osd_preview.clicked.connect(lambda: parent.flyout.preview())
        tips.bind("osd_preview", self.osd_preview.text(), self.osd_preview)
        osd.addRow(self.osd_preview)
        if win_osd.is_windows_11():
            hint(osd, ui_text("В Windows 11 панель RE:MediaOverlay работает вместе с системным индикатором громкости."))
        elif win_osd.supported():
            hint(osd, ui_text("Громкость Windows и управление музыкой. Нажмите на обложку, чтобы открыть плеер."))
        else:
            hint(osd, ui_text("Панель доступна в Windows 10 и 11."))
        mini = section(general, ui_text("Мини-плеер"))
        self.idle_compact = toggle(mini, "idle_compact", ui_text("Уменьшать при бездействии"))
        slider(mini, "idle_delay")
        slider(mini, "mini_transparency")
        hint(mini, ui_text("Перетащите мини-плеер за любую часть. Двойной щелчок вернёт полный размер."))
        performance = section(general, ui_text("Производительность"))
        for key, title in (("render_threads", "Потоки отрисовки"), ("render_fps", "Частота переходов"),
                           ("edge_fps", "Частота чернил"), ("render_device", "Расчёт чернил")):
            choices(performance, ui_text(title), key, parent.performance_options[key])
        self.device_status = hint(performance, "")
        self.device_status.setTextFormat(Qt.TextFormat.PlainText)
        self.set_device_status("eco" if parent.options["eco"] else "idle")

        def refresh_auto_limits():
            for key, limit in (("render_threads", self.overlay._auto_render_threads()),
                               ("edge_fps", f"{self.overlay._auto_edge_fps()} FPS")):
                field = self.controls[key]
                field.setItemText(field.findData("auto"), f'{ui_text("Авто")} ({limit})')
                tips.options(key, field)

        self.controls["render_threads"].currentIndexChanged.connect(refresh_auto_limits)
        refresh_auto_limits()
        hint(performance, ui_text("Доступно логических процессоров — {count}. Чтобы снизить нагрузку, уменьшите число потоков или частоту кадров.").format(count=max(1, QThread.idealThreadCount())))
        self.eco = toggle(performance, "eco", ui_text("Режим слабого ПК"))
        hint(performance, ui_text("Реже обновляет позицию, отключает прорисовку фона, размытие и прокрутку строк."))
        for key in parent.performance_options:
            self.controls[key].setDisabled(self.eco.isChecked())
            self.eco.toggled.connect(self.controls[key].setDisabled)

        style = section(visual, ui_text("Фон плеера"))
        choices(style, ui_text("Рисунок фона"), "background_style", BACKGROUND_STYLES)
        choices(style, ui_text("Детализация"), "brush_detail", BRUSH_LEVELS)
        detail = self.controls["brush_detail"]
        description = QLabel()
        description.setObjectName("hint")
        description.setWordWrap(True)
        style.addRow(description)

        self.dynamic_colors = switch(style, "dynamic_colors", ui_text("Подбирать цвета по обложке"), parent.dynamic_colors, parent.set_dynamic_colors)
        self.ink_edges = toggle(style, "ink_edges", ui_text("Чернильные края (бета)"))
        self.ink_edges.setEnabled(not parent.options["eco"])
        flow = section(visual, ui_text("Растекание чернил"))
        self.ink_card = flow.parentWidget()
        choices(flow, ui_text("Качество чернил"), "ink_quality", INK_QUALITIES)
        for key in INK_SLIDERS:
            slider(flow, key)
        self.reset_ink = QPushButton(ui_text("Сбросить края"))
        self.reset_ink.clicked.connect(self.reset_ink_options)
        tips.bind("reset_ink", self.reset_ink.text(), self.reset_ink)
        flow.addRow(self.reset_ink)

        def show_ink_controls():
            self.ink_card.setVisible(self.ink_edges.isChecked() and not self.eco.isChecked())

        self.ink_edges.toggled.connect(show_ink_controls)
        self.eco.toggled.connect(show_ink_controls)
        show_ink_controls()
        brush = section(visual, ui_text("Кисть"))
        self.draw_brush = toggle(brush, "draw_brush", ui_text("Анимация кисти"))
        choices(brush, ui_text("Мощность"), "brush_power", BRUSH_POWERS)
        power = self.controls["brush_power"]
        motion_note = QLabel()
        motion_note.setObjectName("hint")
        motion_note.setWordWrap(True)
        brush.addRow(motion_note)

        self.personal = QWidget()
        personal = QFormLayout(self.personal)
        personal.setContentsMargins(0, 0, 0, 0)
        personal.setHorizontalSpacing(12)
        personal.setVerticalSpacing(4)
        personal.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        choices(personal, ui_text("Способ отрисовки"), "brush_method", BRUSH_METHODS)
        method = self.controls["brush_method"]
        for key in ("brush_speed", "brush_width", "brush_curve", "brush_bristles", "brush_pause"):
            slider(personal, key)
        fine_row = personal.rowCount()
        slider(personal, "brush_parallel")
        slider(personal, "brush_fine_speed")
        slider(personal, "brush_sheen")
        hint(personal, ui_text("Ширина, изгиб и густота щетины влияют на первый проход кисти."))
        fine_rows = range(fine_row, personal.rowCount())
        brush.addRow(self.personal)

        actions = QHBoxLayout()
        actions.setSpacing(10)
        self.preview = QPushButton(ui_text("Повторить анимацию"))
        self.preview.clicked.connect(parent.preview_brush)
        actions.addWidget(self.preview)
        self.finish_brush = QPushButton(ui_text("Завершить рисунок"))
        self.finish_brush.clicked.connect(parent.finish_brush)
        actions.addWidget(self.finish_brush)
        brush.addRow(actions)

        def describe_brush():
            enabled = self.controls["background_style"].currentData() == "brush"
            detail.setEnabled(enabled)
            style.setRowVisible(detail, enabled)
            style.setRowVisible(description, enabled)
            description.setText(ui_text(BRUSH_DESCRIPTIONS[detail.currentData()]))
            animate = enabled and not self.eco.isChecked()
            self.draw_brush.setEnabled(animate)
            active = animate and self.draw_brush.isChecked()
            power.setEnabled(active)
            custom = power.currentData() == "custom"
            mode = method.currentData() if custom else power.currentData()
            motion_note.setText(ui_text(MOTION_DESCRIPTIONS[mode]))
            motion_note.setVisible(active)
            brush.setRowVisible(self.personal, custom and active)
            for row in fine_rows:
                personal.setRowVisible(row, mode == "high")
            self.preview.setEnabled(active)
            self.finish_brush.setEnabled(active)

        for choice in (detail, power, method, self.controls["background_style"]):
            choice.currentIndexChanged.connect(describe_brush)
        self.draw_brush.toggled.connect(describe_brush)
        self.eco.toggled.connect(describe_brush)
        describe_brush()
        hint(brush, ui_text("Для фона «Мазки кистью». В режиме слабого ПК фон появляется сразу."))
        appearance = section(visual, ui_text("Цвет и прозрачность"))
        slider(appearance, "player_transparency")
        self.opacity = scale(appearance, "opacity", ui_text("Плотность подложки"), 30, 100, round(parent.background_opacity*100), parent.set_opacity)
        self.blur = scale(appearance, "blur", ui_text("Мягкость фона"), 0, 100, parent.blur_intensity, parent.set_blur_intensity)
        self.glow = scale(appearance, "glow", ui_text("Свечение обложки"), 0, 100, parent.ambient_glow, parent.set_ambient_glow)
        slider(appearance, "panel_tint")

        profiles = section(visual, ui_text("Профили оформления"))
        profile_row = QHBoxLayout()
        profile_row.setSpacing(6)
        self.profile = ChoiceBox()
        self.profile.setAccessibleName(ui_text("Профиль оформления"))
        self.profile.addItems([ui_text("Работа"), ui_text("Вечер"), ui_text("Игры")])
        self.save_profile = QPushButton(ui_text("Сохранить"))
        self.load_profile = QPushButton(ui_text("Применить"))
        tips.bind("profile", self.profile.accessibleName(), self.profile)
        profile_row.addWidget(self.profile, 1)
        profile_row.addWidget(self.save_profile)
        profile_row.addWidget(self.load_profile)
        profiles.addRow(profile_row)
        self.profile_note = QLabel()
        self.profile_note.setObjectName("hint")
        self.profile_note.setWordWrap(True)
        profiles.addRow(self.profile_note)
        self.profile.currentIndexChanged.connect(self._profile_state)
        self.save_profile.clicked.connect(self._store_profile)
        self.load_profile.clicked.connect(self._restore_profile)
        self._profile_state()

        subtitles = section(words, ui_text("Текст песни"))
        self.lyrics_auto = switch(subtitles, "lyrics_auto", ui_text("Показывать синхронизированный текст"), parent.lyrics_enabled and parent._lyrics_open, parent.set_lyrics_enabled)
        self.karaoke = toggle(subtitles, "karaoke", ui_text("Караоке"))
        self.blur_lines = toggle(subtitles, "blur_lines", ui_text("Размывать дальние строки"))
        hint(subtitles, ui_text("Караоке выделяет слова, если источник передаёт время каждого слова."))
        toggle(subtitles, "online_lyrics", ui_text("Искать текст в интернете"))
        song = section(words, ui_text("Текущий трек"))
        self.song_status = QLabel()
        self.song_status.setWordWrap(True)
        self.song_status.setTextFormat(Qt.TextFormat.PlainText)
        self.song_status.setObjectName("hint")
        song.addRow(self.song_status)
        self.syncing_song = False
        self.song_shift = scale(song, "song_shift", ui_text("Сдвиг этой песни"), -5000, 5000, 0, parent.set_song_shift, ui_text(" мс"), 50)
        self.song_shift.setFixedHeight(27)
        actions = QHBoxLayout()
        actions.setSpacing(6)
        self.import_button = QPushButton(ui_text("Выбрать LRC"))
        self.revert_button = QPushButton(ui_text("Убрать LRC"))
        self.zero_shift = QPushButton(ui_text("Сдвиг 0"))
        for button, callback in ((self.import_button, parent.import_lrc),
                                 (self.revert_button, parent.revert_lrc),
                                 (self.zero_shift, lambda: self.song_shift.setValue(0))):
            actions.addWidget(button)
            button.clicked.connect(callback)
        song.addRow(actions)
        self.refresh_song()
        hint(song, ui_text("Файл и сдвиг запоминаются для этой записи. Положительный сдвиг показывает текст раньше."))
        typography = section(words, ui_text("Оформление и синхронизация"))
        for key in ("lyric_scale", "lyric_spacing", "lyric_glow", "lyric_offset"):
            slider(typography, key)
        hint(typography, ui_text("Положительный сдвиг показывает строки раньше, отрицательный — позже."))

        volume = section(inputs, ui_text("Панель громкости"))
        slider(volume, "volume_delay")
        hint(volume, ui_text("В браузере изменение громкости может затронуть другие вкладки."))
        hotkey_form = section(inputs, ui_text("Глобальные горячие клавиши"))
        self.hotkey_edits = {}
        for key, label in HOTKEY_LABELS.items():
            edit = QKeySequenceEdit(QKeySequence(parent.hotkeys.get(key, HOTKEY_DEFAULTS[key])))
            edit.setClearButtonEnabled(True)
            self.hotkey_edits[key] = edit
            title = ui_text(label)
            edit.setAccessibleName(title)
            name = QLabel(title)
            name.setBuddy(edit)
            tips.bind(key, title, name, edit, *edit.findChildren(QLineEdit), shortcut=True)
            hotkey_form.addRow(name, edit)
        hint(hotkey_form, ui_text("Новые сочетания применятся при закрытии настроек."))
        utility_row = QHBoxLayout()
        self.open_logs = QPushButton(ui_text("Открыть папку логов"))
        self.open_logs.clicked.connect(parent.open_logs_folder)
        utility_row.addWidget(self.open_logs)
        self.recenter = QPushButton(ui_text("Вернуть плеер на экран"))
        self.recenter.clicked.connect(parent.reposition_to_visible_screen)
        utility_row.addWidget(self.recenter)
        inputs.addLayout(utility_row)

        footer = QHBoxLayout()
        reset = QPushButton(ui_text("Сбросить ползунки и фон"))
        reset.clicked.connect(self.reset_visual_options)
        footer.addWidget(reset)
        footer.addStretch(1)
        self.report_bug = QPushButton(ui_text("Сообщить об ошибке"))
        self.report_bug.clicked.connect(parent.open_report)
        footer.addWidget(self.report_bug)
        self.save_button = QPushButton(ui_text("Готово"))
        self.save_button.setObjectName("done")
        self.save_button.setMinimumWidth(82)
        self.save_button.clicked.connect(self.close)
        footer.addWidget(self.save_button)
        outer.addLayout(footer)

        tips.bind("reset", reset.text(), reset)
        for key in ("preview", "finish_brush", "save_profile", "load_profile",
                    "import_button", "revert_button", "zero_shift", "open_logs",
                    "recenter", "report_bug", "save_button"):
            button = getattr(self, key)
            tips.bind(key, button.text(), button)

    def paintEvent(self, event):
        with QPainter(self) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            border = QPainterPath()
            radius = 0 if self.isMaximized() else 19
            border.addRoundedRect(QRectF(self.rect()).adjusted(.6,.6,-.6,-.6), radius, radius)
            p.setClipPath(border)
            p.fillRect(self.rect(), QColor("#101218"))
            self.overlay._paint_backdrop(p, self.rect(), static=True)
            p.fillRect(self.rect(), QColor(10,12,19,217))
            accent = self.overlay.panel_colors()[1]
            glow = QRadialGradient(40, 0, self.width()*0.9)
            glow.setColorAt(0, QColor(accent.red(), accent.green(), accent.blue(), 49))
            glow.setColorAt(1, QColor(0,0,0,0))
            p.fillRect(self.rect(), glow)
            sheen = QLinearGradient(0,0,self.width()*.4,self.height())
            sheen.setColorAt(0, QColor(255,255,255,24))
            sheen.setColorAt(.42, QColor(255,255,255,0))
            sheen.setColorAt(1, QColor(255,255,255,8))
            p.fillPath(border, sheen)
            p.setClipping(False)
            sheen.setColorAt(0, QColor(255,255,255,102))
            sheen.setColorAt(.42, QColor(255,255,255,29))
            sheen.setColorAt(1, QColor(255,255,255,52))
            p.setPen(QPen(QBrush(sheen),1))
            p.drawPath(border)
            p.translate(22, 23)
            p.scale(1.31, 1.31)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(accent)
            paint_re(p)

    def _profile_key(self, index=None):
        return "appearance/v1/" + str(self.profile.currentIndex() if index is None else index)

    def _profile_state(self):
        stored = self.overlay.settings.contains(self._profile_key())
        self.load_profile.setEnabled(stored)
        self.tips.options("profile", self.profile,
                          lambda i: self.overlay.settings.contains(self._profile_key(i)))
        self.profile_note.setText(ui_text("Профиль сохранён. Повторное сохранение заменит его.")
                                  if stored else ui_text("Пустой профиль. Настройте фон и текст, затем сохраните."))

    def _profile_sliders(self):
        keys = ("player_transparency", "mini_transparency", "brush_width", "brush_curve",
                "brush_speed", "brush_bristles", "brush_pause", "brush_fine_speed", "brush_sheen",
                "brush_parallel", "panel_tint", "lyric_glow", "lyric_scale", "lyric_spacing")
        return dict({key: self.controls[key] for key in keys},
                    glow=self.glow, blur=self.blur, opacity=self.opacity)

    def _store_profile(self):
        data = {key: control.value() for key, control in self._profile_sliders().items()}
        data.update(background=self.overlay.background_style, brush_detail=self.overlay.brush_detail,
                    brush_power=self.overlay.brush_power, brush_method=self.overlay.brush_method,
                    ink_quality=self.overlay.ink_quality,
                    dynamic=self.dynamic_colors.isChecked(),
                    draw=self.draw_brush.isChecked(), blur_lines=self.blur_lines.isChecked())
        self.overlay.settings.setValue(self._profile_key(), json.dumps(data))
        self._profile_state()

    def _restore_profile(self):
        try:
            data = json.loads(self.overlay.settings.value(self._profile_key(), "{}"))
            if not isinstance(data, dict):
                return
            for key, control in self._profile_sliders().items():
                if type(data.get(key)) is int:
                    control.setValue(max(control.minimum(), min(control.maximum(), data[key])))
            for key, widget in (("draw", self.draw_brush), ("dynamic", self.dynamic_colors),
                                ("blur_lines", self.blur_lines)):
                if type(data.get(key)) is bool:
                    widget.setChecked(data[key])
            if data.get("ink_quality") in INK_QUALITIES:
                quality = self.controls["ink_quality"]
                quality.setCurrentIndex(quality.findData(data["ink_quality"]))
            for key in ("brush_detail", "brush_method", "brush_power"):
                level = self.controls[key]
                default = _legacy_power(data) if key == "brush_power" else "medium"
                saved = level.findData(data.get(key, default))
                level.setCurrentIndex(saved if saved >= 0 else level.findData("medium"))
            choice = self.controls["background_style"]
            index = choice.findData(data.get("background"))
            if index >= 0:
                choice.setCurrentIndex(index)
            self.profile_note.setText(ui_text("Профиль применён."))
        except (ValueError, TypeError):
            self.profile_note.setText(ui_text("Профиль не читается. Сохраните настройки заново."))

    def update_sources(self, items):
        preferred = self.overlay.preferred_source
        choices = [(ui_text("Без приоритета"), "")] + list(items)
        if preferred and not any(code == preferred for _, code in items):
            choices.append((MediaWorker._friendly_app_label(preferred) + ui_text(" · не запущен"), preferred))
        if self._last_choices == choices:
            return
        self._last_choices = choices
        self.priority.blockSignals(True)
        self.priority.clear()
        for title, code in choices:
            self.priority.addItem(title, code)
        self.tips.options("priority", self.priority, lambda i: bool(self.priority.itemData(i)))
        self.priority.setCurrentIndex(max(0, self.priority.findData(preferred)))
        self.priority.blockSignals(False)

    def refresh_song(self):
        owner = self.overlay
        enabled = bool(owner._song_key)
        self.syncing_song = True
        self.song_shift.setValue(owner._song_shift)
        self.syncing_song = False
        for widget in (self.song_shift, self.zero_shift, self.import_button):
            widget.setEnabled(enabled)
        self.revert_button.setEnabled(enabled and owner._lyrics_source == "Локальный LRC")
        if enabled:
            item = owner._pending_track
            name = f'{item["artist"]} — {item["title"]}'
            source = ui_text(owner._lyrics_source) or (ui_text("Из кэша") if owner._lyrics_lines else ui_text("Нет синхронизированного текста"))
            self.song_status.setText(name[:75] + "  ·  " + source)
        else:
            self.song_status.setText(ui_text("Включите песню, чтобы настроить её текст."))

    def _toggle_size(self):
        if self.isMaximized():
            self.showNormal()
        else:
            self.showMaximized()

    def _edges(self, pos):
        e = Qt.Edge
        edges = e(0)
        if not self.isMaximized():
            if pos.x() < 8:
                edges |= e.LeftEdge
            elif pos.x() >= self.width()-8:
                edges |= e.RightEdge
            if pos.y() < 8:
                edges |= e.TopEdge
            elif pos.y() >= self.height()-8:
                edges |= e.BottomEdge
        return edges

    def mouseMoveEvent(self, event):
        e, c = Qt.Edge, Qt.CursorShape
        edges = self._edges(event.position())
        if edges in (e.LeftEdge|e.TopEdge, e.RightEdge|e.BottomEdge):
            self.setCursor(c.SizeFDiagCursor)
        elif edges in (e.LeftEdge|e.BottomEdge, e.RightEdge|e.TopEdge):
            self.setCursor(c.SizeBDiagCursor)
        elif edges & (e.LeftEdge|e.RightEdge):
            self.setCursor(c.SizeHorCursor)
        elif edges:
            self.setCursor(c.SizeVerCursor)
        else:
            self.unsetCursor()

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            edges = self._edges(event.position())
            if edges:
                self.windowHandle().startSystemResize(edges)
                return
            if event.position().y() < 55:
                self.windowHandle().startSystemMove()
                return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and 8 <= event.position().y() < 55:
            self._toggle_size()
            return
        super().mouseDoubleClickEvent(event)

    def set_device_status(self, state, name=""):
        message = ui_text(DEVICE_STATUS.get(state, DEVICE_STATUS["idle"]))
        self.device_status.setText(message.format(name=name or ui_text("Видеокарта (OpenCL)")))

    def reset_ink_options(self):
        for key in INK_SLIDERS:
            self.controls[key].setValue(SLIDER_OPTIONS[key][3])
        quality = self.controls["ink_quality"]
        quality.setCurrentIndex(quality.findData(DEFAULT_INK_QUALITY))

    def reset_visual_options(self):
        self.reset_ink_options()
        for widget, value in ((self.opacity,74), (self.blur,66), (self.glow,42)):
            widget.setValue(value)
        for key, widget in self.controls.items():
            if key in self.overlay.performance_options or key.startswith("ink_"):
                continue
            if key in SLIDER_OPTIONS:
                widget.setValue(SLIDER_OPTIONS[key][3])
            elif key in ("brush_detail", "brush_power", "brush_method"):
                widget.setCurrentIndex(widget.findData("medium"))
            else:
                widget.setCurrentIndex(0)

    def _on_autostart_toggled(self, checked: bool) -> None:
        if self.overlay.set_autostart(checked):
            return
        self.autostart.blockSignals(True)
        self.autostart.setChecked(self.overlay.autostart_enabled)
        self.autostart.blockSignals(False)
        QMessageBox.warning(
            self,
            ui_text("Автозапуск"),
            ui_text("Не удалось изменить запись автозапуска Windows. Проверьте доступ к пользовательскому разделу реестра."),
        )

    def landing_point(self):
        owner = self.overlay
        if (owner._shutdown_done or owner.options["eco"] or not owner.isVisible()
                or owner.isMinimized() or owner.drop.kind or not owner.windowOpacity()):
            return None
        target = owner.settings_btn if owner.settings_btn.isVisibleTo(owner) else owner
        return target.mapToGlobal(target.rect().center())

    def present(self):
        if self.drop.kind == "settings" and self.drop.returning:
            if self.drop.sinking:
                # The previous return lost its target. A fresh launch must
                # start at the current gear, never replay the sinking path.
                self.hide()
            else:
                self.drop.turn_settings(False)
        if not self.isVisible():
            saved = self.overlay.settings.value("preferences_geometry")
            if not saved or not self.restoreGeometry(saved):
                player = self.overlay.frameGeometry()
                area = self.overlay.screen().availableGeometry()
                self.resize(min(600, area.width()-32), min(795, area.height()-70))
                width, height = self.width(), self.height()
                gap = 16
                candidates = (
                    QPoint(player.right()+gap, player.top()),
                    QPoint(player.left()-width-gap, player.top()),
                    QPoint(player.left(), player.bottom()+gap),
                    QPoint(player.left(), player.top()-height-gap),
                )
                def fit(point):
                    return QRect(max(area.left(), min(point.x(), area.right()-width+1)),
                                 max(area.top(), min(point.y(), area.bottom()-height+1)), width, height)
                def overlap(rect):
                    covered = rect.intersected(player)
                    return covered.width()*covered.height()
                self.move(min(map(fit, candidates), key=overlap).topLeft())
            owner = self.overlay
            animate = (not owner.options["eco"] and owner.isVisible() and
                       owner.settings_btn.isVisibleTo(owner) and not owner.drop.kind)
            if animate:
                origin = owner.settings_btn.mapToGlobal(owner.settings_btn.rect().center())
                self.setWindowOpacity(0.)
            else:
                self.setWindowOpacity(1.)
            if self.isMinimized():
                self.showNormal()
            else:
                self.show()
            if animate:
                self.drop.start("settings", origin=origin, opacity=1.)
        elif self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        if self.drop.kind == "settings":
            self.drop.raise_()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def hideEvent(self, event):
        self.drop.release()
        if self is getattr(self.overlay, "settings_panel", None) and not self.overlay._shutdown_done:
            self.overlay._settings_state(False)
        super().hideEvent(event)

    def keep_above_player(self):
        if not self.isVisible() or self.isMinimized() or self.overlay._shutdown_done:
            return
        window = self.windowHandle()
        player = self.overlay.windowHandle()
        if window is not None and player is not None:
            # Owned windows stay above their owner without disabling its input.
            # The player may get a new native handle when pinning is toggled.
            if window.transientParent() != player:
                window.setTransientParent(player)
            window.setFlag(Qt.WindowType.WindowStaysOnTopHint, self.overlay.pinned)
        self.raise_()
        if self.drop.kind == "settings":
            self.drop.raise_()

    def showEvent(self, event):
        super().showEvent(event)
        if self is getattr(self.overlay, "settings_panel", None) and not self.overlay._shutdown_done:
            self.keep_above_player()
            self.overlay._settings_state(True)

    def closeEvent(self, event):
        self.overlay.settings.setValue("preferences_geometry", self.saveGeometry())
        if self.overlay._shutdown_done:
            event.accept()
            return
        if self.drop.kind == "settings" and self.drop.returning:
            event.ignore()
            return
        new_hotkeys = {
            key: edit.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
            for key, edit in self.hotkey_edits.items()
        }
        if new_hotkeys != self.overlay.hotkeys and not self.overlay.set_hotkeys(new_hotkeys):
            QMessageBox.warning(self, ui_text("Горячие клавиши"), ui_text("Не удалось зарегистрировать одну или несколько комбинаций."))
        self.overlay._settings_state(False)
        if self.isVisible() and not self.isMinimized() and not self.overlay.options["eco"]:
            event.ignore()
            self.tips.close_tip()
            if self.drop.kind == "settings":
                self.drop.turn_settings(True)
            else:
                self.drop.start("settings", origin=self.landing_point(), closing=True)
            return
        event.accept()


# --------------------------------- Overlay ---------------------------------

class Overlay(QWidget):
    backdrop_ready = Signal(int, object)
    prepared_backdrop = Signal(object, object)
    gpu_checked = Signal(object, bool)
    gpu_retired = Signal(object)

    def __init__(self, journal=None) -> None:
        super().__init__()
        global _LANGUAGE
        self.journal = journal
        self.report_dialog = None
        self._paint_samples = deque(maxlen=1024)
        self.settings = QSettings("OpenAI", "YandexMusicOverlay")
        _LANGUAGE = "ru" if self.settings.value("language", "en") == "ru" else "en"
        self.pinned = self.settings.value("pinned", True, type=bool)
        self.background_opacity = max(0.30, min(1.0, float(self.settings.value("background_opacity", 0.74))))
        self.blur_intensity = max(0, min(100, self.settings.value("blur_intensity", 66, type=int)))
        self.ambient_glow = max(0, min(100, self.settings.value("ambient_glow", 42, type=int)))
        self.dynamic_colors = self.settings.value("dynamic_colors", True, type=bool)
        self.performance_options = performance_options()
        for key, choices in self.performance_options.items():
            saved = self.settings.value(key, "auto", type=str)
            setattr(self, key, saved if saved in choices else "auto")
        self.ink_quality = self.settings.value("ink_quality", DEFAULT_INK_QUALITY, type=str)
        if self.ink_quality not in INK_QUALITIES:
            self.ink_quality = DEFAULT_INK_QUALITY
        self.brush_detail = self.settings.value("brush_detail", "medium", type=str)
        if self.brush_detail not in BRUSH_LEVELS:
            self.brush_detail = "medium"
        self.background_style = self.settings.value("background_style", "brush", type=str)
        if self.background_style not in BACKGROUND_STYLES:
            self.background_style = "brush"
            self.settings.setValue("background_style", self.background_style)
        self.options = {key: max(lo, min(hi, self.settings.value(key, default, type=int)))
                        for key, (_, lo, hi, default, _) in SLIDER_OPTIONS.items()}
        self.brush_power = self.settings.value("brush_power", _legacy_power(self.options), type=str)
        if self.brush_power not in BRUSH_POWERS:
            self.brush_power = "medium"
        self.brush_method = self.settings.value("brush_method", "medium", type=str)
        if self.brush_method not in BRUSH_METHODS:
            self.brush_method = "medium"
        for name, default in (("eco", False), ("ink_edges", False),
                              ("idle_compact", True),
                              ("karaoke", True), ("blur_lines", True), ("online_lyrics", True),
                              ("snap_edges", True), ("draw_brush", True)):
            self.options[name] = self.settings.value(name, default, type=bool)
        self._idle_geometry = None
        self._folding = False
        self._fold = FrameAnimation(self, self)
        self._fold.setDuration(1000)
        self._fold.setEasingCurve(QEasingCurve.Type.Linear)
        self._fold.setStartValue(0.0)
        self._fold.setEndValue(1.0)
        self._fold.valueChanged.connect(self._fold_frame)
        self._fold.finished.connect(self._finish_fold)
        self._unfolding = False
        self._mini_target = QSize(320, 76)
        self._last_interaction = time.monotonic()
        self._cover_light = 0.0
        self._target_light = 0.0
        self._pool_colors = []
        self._target_colors = []
        self._pending_theme = None
        self.autostart_enabled = self._read_autostart_state()
        # Upgrading Windows should not opt an existing user into a second
        # volume indicator or reuse the top-left position of the old one.
        win11 = win_osd.is_windows_11()
        self._osd_key = "windows11_flyout" if win11 else "windows_flyout"
        self._osd_position_key = "windows11_osd_position" if win11 else "osd_position"
        default_corner = "br" if win11 else "tl"
        self.osd_enabled = win_osd.supported() and self.settings.value(self._osd_key, False, type=bool)
        self.osd_on_change = self.settings.value("osd_on_change", False, type=bool)
        self.osd_position = self.settings.value(self._osd_position_key, default_corner, type=str)
        if self.osd_position not in system_flyout.POSITIONS:
            self.osd_position = default_corner
        self.close_button_quits = self.settings.value("close_button_quits", False, type=bool)
        self.click_through = self.settings.value("click_through", False, type=bool)
        self.auto_hide_fullscreen = self.settings.value("auto_hide_fullscreen", True, type=bool)
        self.settings.remove("mini_mode")
        self.settings.remove("history")
        self.settings.remove("hotkeys/toggle_mini")
        self.lyrics_enabled = self.settings.value("lyrics_enabled", True, type=bool)
        self._lyrics_open = self.settings.value("lyrics_open", True, type=bool)
        self._settings_open = False
        self.hotkeys = self._load_hotkeys()
        self.preferred_source = self.settings.value("preferred_source", "", type=str)
        self.selected_source_id = str(self.settings.value("selected_source_id", "auto") or "auto")
        self._hotkey_ids: dict[int, str] = {}
        self._lyrics_workers: list[LyricsWorker] = []
        self._is_resizing = False
        self._responsive_layout_running = False
        self._last_audio_refresh = 0.0
        self._scaled_cover_cache_key: tuple[int | None, int] | None = None
        self._resize_art = None
        self._layout_debounce = QTimer(self)
        self._layout_debounce.setSingleShot(True)
        self._layout_debounce.setInterval(75)
        self._layout_debounce.timeout.connect(self._apply_responsive_layout)
        self._backdrop_rebuild_timer = QTimer(self)
        self._backdrop_rebuild_timer.setSingleShot(True)
        self._backdrop_rebuild_timer.setInterval(140)
        self._backdrop_rebuild_timer.timeout.connect(self._refresh_backdrop_for_current_cover)

        self.drag_origin: QPoint | None = None
        self.drag_window_origin: QPoint | None = None
        self._drag_started = False
        self._drag_pending = self._dock_target = None
        self._last_move_time = 0.0
        self._drag_timer = QTimer(self)
        self._drag_timer.setSingleShot(True)
        self._drag_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._drag_timer.timeout.connect(self._flush_drag)
        self._dock_motion = QVariantAnimation(self)
        self._dock_motion.setDuration(185)
        self._dock_motion.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._dock_motion.valueChanged.connect(self._step_dock)
        self._dock_motion.finished.connect(self._finish_drag)
        self.current_duration = 0.0
        self.current_app_id = ""
        self._updating_slider = False
        self._cover_pixmap = QPixmap()
        self._cover_timeout = QTimer(self)
        self._cover_timeout.setSingleShot(True)
        self._cover_timeout.timeout.connect(self._clear_art)
        self._cover_data_hash: int | None = None
        self._art_ids: dict[int, int] = {}
        self._glass_layer = None
        self._backdrop = QPixmap()
        self._painted = QPixmap()
        self._paint_key = None
        self._paint_progress = 0.0
        self._brush_paused_by_drag = False
        self._drawing = FrameAnimation(self, self)
        self._drawing.setStartValue(0.0)
        self._drawing.setEndValue(1.0)
        self._drawing.valueChanged.connect(self._paint_step)
        self._paint_layers = []
        self._pending_painting = None
        self._replay = None
        self._preview_requested = False
        self._drawing.finished.connect(self._next_layer)
        self._panel_color = QColor(16, 16, 16)
        # A subdued accent is derived from the artwork; slate is the neutral fallback.
        self._accent_color = QColor(DEFAULT_ACCENT)
        self._has_track = False
        self._capabilities = {}
        self._sleep_timer = QTimer(self)
        self._sleep_timer.setSingleShot(True)
        self._sleep_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._sleep_timer.timeout.connect(self._sleep_elapsed)
        self._sleep_source = ""
        self._position_anchor = 0.0
        self._position_anchor_time = time.monotonic()
        self._last_reported_position: float | None = None
        self._last_timeline_stamp: float | None = None
        self._seek_pending_until = 0.0
        self._track_signature = None
        self._was_playing = False
        # Optimistic playback state makes the Play/Pause glyph react instantly;
        # the worker's next media-session poll confirms or corrects it.
        self._optimistic_play_state: bool | None = None
        self._optimistic_play_deadline = 0.0
        self._playback_rate = 1.0
        self._volume_poll_ticks = 0
        self._audio_sessions: list[Any] = []  # retained for settings compatibility; COM objects stay in AudioWorker
        self._syncing_volume = False
        self._audio_available = False
        self._muted = False
        self._lyrics_lines: list[tuple[float, str]] = []
        self._lyrics_source = ""
        self._lyrics_signature = None
        self._lyrics_cache: dict[str, dict] = {}
        self._load_lyrics_cache()
        self._library = LyricLibrary()
        self._song_key = ""
        self._song_shift = 0
        self._request_id = 0
        self._lookup_delay = QTimer(self)
        self._lookup_delay.setSingleShot(True)
        self._lookup_delay.timeout.connect(self._start_lookup)
        self._auto_hidden = False
        self._shutdown_done = False
        self._gpu = self._active_gpu = None
        self._gpu_failed = False
        self._retiring_gpu = set()
        self.gpu_checked.connect(self._on_gpu_checked, Qt.ConnectionType.QueuedConnection)
        self.gpu_retired.connect(self._retiring_gpu.discard, Qt.ConnectionType.QueuedConnection)
        self._render_pool = QThreadPool(self)
        self._apply_render_limit()
        self._art_pool = RenderLane(self._render_pool)
        self._art_generation = 0
        self._background_cache = {}
        self._warm_pool = RenderLane(self._render_pool)
        self._warm_jobs = set()
        self._render_spec = None
        self.prepared_backdrop.connect(self._remember_backdrop, Qt.ConnectionType.QueuedConnection)
        self.backdrop_ready.connect(self._accept_backdrop, Qt.ConnectionType.QueuedConnection)
        self._screen_signal_connections: list[Any] = []

        self.setWindowTitle(f"{APP_NAME} v{APP_VERSION}")
        self.setWindowFlags(self._window_flags())
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(560, 196)
        self.setMaximumSize(1200, 680)
        saved_width = self.settings.value("width", 680, type=int)
        saved_height = self.settings.value("height", 210, type=int)
        self._normal_size = QSize(max(560, min(1200, saved_width)), max(196, min(680, saved_height)))
        self.resize(self._normal_size)
        self._build_ui()
        self.entrance = PlayerEntrance(self)
        self.ink_margin = InkMargin(self, self)
        self.drop = DropLayer(self, self)
        self.impact = ImpactWave(self)
        self._restore_position()
        self._connect_screen_events()
        self._make_tray()

        self._pending_volume_value = 50
        self._volume_debounce_timer = QTimer(self)
        self._volume_debounce_timer.setSingleShot(True)
        self._volume_debounce_timer.setInterval(90)
        self._volume_debounce_timer.timeout.connect(self._send_app_volume)

        self._edge_time = 0.0
        self._edge_tick = None
        self.position_timer = QTimer(self)
        # 50 ms refreshes only the local UI interpolation (20 FPS). The Windows
        # Media API worker remains independently polled at its lower cadence, so
        # this does not increase COM/API traffic or create a request backlog.
        self.position_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.position_timer.setInterval(150 if self.options["eco"] else 50)
        self.position_timer.timeout.connect(self.update_position_display)
        self.position_timer.start()
        self._edge_timer = QTimer(self)
        self._edge_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._edge_timer.timeout.connect(self._step_edges)
        self.auto_hide_timer = QTimer(self)
        self.auto_hide_timer.setInterval(650)
        self.auto_hide_timer.timeout.connect(self._poll_fullscreen)
        self.auto_hide_timer.start()
        self.idle_timer = QTimer(self)
        self.idle_timer.setInterval(500)
        self.idle_timer.timeout.connect(self._poll_idle)
        self.idle_timer.start()

        self.worker = MediaWorker(self.selected_source_id)
        self.worker.preferred_source = self.preferred_source
        self.worker.updated.connect(self.on_media_update)
        self.worker.artwork.connect(self._receive_cover)
        self.worker.upcoming_art.connect(self._prepare_upcoming)
        self.worker.problem.connect(self.on_problem)
        self.worker.start()
        self.audio_worker = AudioWorker()
        self.audio_worker.updated.connect(self._on_audio_state)
        self.flyout = system_flyout.SystemFlyout(self, make_ui_icon, make_transport_icon, paint_re, ui_text)
        self.audio_worker.master_changed.connect(self.flyout.audio)
        self.audio_worker.start()
        self._update_gpu()
        if self.osd_enabled:
            self.flyout.enable(True)
        if self.ink_edges_active:
            warm_paper(self.ink_quality)
            QTimer.singleShot(260, self._prepare_flyout)
        QTimer.singleShot(0, self._register_hotkeys)
        QTimer.singleShot(120, self._apply_click_through)

    def _window_flags(self):
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self.pinned:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        return flags

    def _build_ui(self) -> None:
        self.setStyleSheet(self.stylesheet())
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 7)
        root.setSpacing(5)
        self.root_layout = root

        self.header_widget = QWidget()
        header = QHBoxLayout(self.header_widget)
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(2)
        # Reserve a separate hit area for the folded mark.
        self.project_btn = ProjectButton(self)
        header.addWidget(self.project_btn, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addSpacing(2)
        self.source_anchor = QWidget()
        self.source_anchor.setFixedSize(228, 33)
        header.addWidget(self.source_anchor)
        self.source_selector = PlayerSelector(self, self.source_anchor)
        self.source_selector.setObjectName("sourceSelector")
        self.source_selector.setToolTip(ui_text("Выбор любого обнаруженного плеера Windows или автоматической активной медиасессии"))
        source_font = QFont("Segoe UI Variable", 9)
        source_font.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 0.15)
        source_font.setWeight(QFont.Weight.DemiBold)
        self.source_selector.setFont(source_font)
        self.source_selector.setProperty("status", "idle")
        self._source_status = "idle"
        self.source_selector.addItem(ui_text("Автоматический выбор"), "auto")
        self.source_selector.currentIndexChanged.connect(self._on_source_selected)
        header.addStretch(1)

        self.lyrics_btn = self._button("", ui_text("Показать или скрыть субтитры"), "captions")
        self.lyrics_btn.clicked.connect(self.toggle_lyrics_panel)
        self.mini_btn = self._button("", ui_text("Свернуть в мини-плеер"))
        self.mini_btn.setAccessibleName(ui_text("Мини-плеер"))
        icon = QPixmap(72, 72)
        icon.setDevicePixelRatio(3)
        icon.fill(Qt.GlobalColor.transparent)
        with QPainter(icon) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(QPen(QColor("#f4f6fb"), 1.8))
            painter.drawRoundedRect(QRectF(2, 4, 20, 16), 3, 3)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#f4f6fb"))
            painter.drawRoundedRect(QRectF(11, 11, 8, 6), 1.3, 1.3)
        self.mini_btn.setIcon(QIcon(icon))
        self.mini_btn.clicked.connect(self._enter_mini)
        self.settings_btn = self._button("", ui_text("Настройки"), "settings")
        self.settings_btn.clicked.connect(self._toggle_settings)
        self.pin_btn = self._button("", ui_text("Закрепить поверх окон"), "pin-filled" if self.pinned else "pin")
        self.pin_btn.setProperty("active", bool(self.pinned))
        # Keep the pin control visibly outlined even when it is inactive.
        # When pinned, the same outline picks up the album-derived accent.
        self.pin_btn.setProperty("outlined", True)
        self.pin_btn.clicked.connect(lambda: self.set_pinned(not self.pinned))
        self.hide_btn = self._button("", ui_text("Скрыть оверлей"), "x")
        self.hide_btn.setProperty("danger", True)
        self.hide_btn.clicked.connect(self.close_button_action)
        # Corner utility controls are slightly larger and easier to hit. The
        # source selector keeps its full label width beside them.
        for button in (self.lyrics_btn, self.mini_btn, self.settings_btn, self.pin_btn, self.hide_btn):
            button.setFixedSize(24, 24)
            header.addWidget(button)
        root.addWidget(self.header_widget)

        self.body_widget = QWidget()
        body = QHBoxLayout(self.body_widget)
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(10)
        self.cover_slot = QWidget()
        self.cover = QLabel(self)
        self.cover.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.cover.setObjectName("cover")
        shadow = QGraphicsDropShadowEffect(self.cover)
        shadow.setOffset(0, 2)
        shadow.setBlurRadius(10)
        shadow.setColor(QColor(0, 0, 0, 98))
        self.cover.setGraphicsEffect(shadow)
        self.cover_slot.setFixedSize(64, 64)
        self.cover.resize(64, 64)
        self.cover.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._set_placeholder_cover()
        body.addWidget(self.cover_slot, 0, Qt.AlignmentFlag.AlignVCenter)

        right = QVBoxLayout()
        right.setContentsMargins(0, 0, 0, 0)
        right.setSpacing(4)
        self.title_label = QLabel(ui_text("Ожидание музыки…"))
        self.title_label.setObjectName("trackTitle")
        self.title_label.setWordWrap(False)
        self.title_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.artist_label = QLabel(ui_text("Запусти любой медиаплеер"))
        self.artist_label.setObjectName("artist")
        self.artist_label.setWordWrap(False)
        self.artist_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        right.addWidget(self.title_label)
        right.addWidget(self.artist_label)

        controls = QHBoxLayout()
        controls.setContentsMargins(0, 1, 0, 0)
        controls.setSpacing(5)
        self.prev_btn = self._button("", "")
        self.prev_btn.setObjectName("transportButton")
        self.prev_btn.clicked.connect(lambda: self.worker.submit("previous"))
        self.play_btn = CircularPlayButton("", "")
        self.play_btn.setFixedSize(40, 40)
        self.play_btn.clicked.connect(self._toggle_playback)
        self.next_btn = self._button("", "")
        self.next_btn.setObjectName("transportButton")
        self.next_btn.clicked.connect(lambda: self.worker.submit("next"))
        self.controls_layout = controls
        for button in (self.prev_btn, self.play_btn, self.next_btn):
            controls.addWidget(button)
        controls.addStretch(1)
        self._controls_centered = False
        self.controls_widget = QWidget()
        self.controls_widget.setLayout(controls)
        right.addWidget(self.controls_widget)

        self.track_info_widget = QWidget()
        self.track_info_widget.setObjectName("trackInfo")
        self.track_info_widget.setLayout(right)
        self.track_info_widget.setMinimumWidth(170)
        self.track_info_widget.setMaximumWidth(270)
        body.addWidget(self.track_info_widget, 2)

        self.lyrics_label = LyricsStackWidget()
        self.lyrics_label.options = self.options
        self.lyrics_label.hide()
        body.addWidget(self.lyrics_label, 5)
        root.addWidget(self.body_widget, 1)
        self._update_transport_icons(False)

        progress = QHBoxLayout()
        progress.setContentsMargins(0, 0, 0, 0)
        progress.setSpacing(6)
        self._scrub_track = None
        self._playhead_position = 0.0
        self.progress = TimelineScrubber(self)
        self.progress.setEnabled(False)
        progress.addWidget(self.progress, 1)
        self.progress_widget = QWidget()
        self.progress_widget.setLayout(progress)
        root.addWidget(self.progress_widget)

        volume = QVBoxLayout()
        volume.setContentsMargins(2, 6, 2, 9)
        volume.setSpacing(3)
        self.volume_mute_btn = self._button("", "", "volume-2")
        self.volume_mute_btn.setFixedSize(26, 26)
        self.volume_mute_btn.setEnabled(False)
        self.volume_mute_btn.setAccessibleName(ui_text("Выключить или включить звук плеера"))
        self.volume_mute_btn.clicked.connect(self.toggle_app_mute)
        self.volume_slider = ManualSlider(Qt.Orientation.Vertical)
        self.volume_slider.setObjectName("volumeSlider")
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(50)
        self.volume_slider.setAccessibleName(ui_text("Громкость плеера"))
        self.volume_slider.setFixedWidth(30)
        self.volume_slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.volume_slider.valueChanged.connect(self.set_app_volume)
        self.volume_label = QLabel("—")
        self.volume_label.setObjectName("time")
        self.volume_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.volume_label.setFixedHeight(16)
        volume.addWidget(self.volume_label)
        volume.addWidget(self.volume_slider, 1, Qt.AlignmentFlag.AlignHCenter)
        # Only the anchor participates in layout. The outer pill grows
        # upwards, with the speaker fixed at its original screen position.
        self.volume_anchor = QWidget()
        self.volume_anchor.setFixedSize(28, 28)
        progress.addWidget(self.volume_anchor)
        self.volume_widget = VolumePanel(self)
        self.volume_widget.setObjectName("volumePanel")
        self.volume_mute_btn.setParent(self.volume_widget)
        self.volume_mute_btn.setObjectName("speaker")
        self.volume_popup = QWidget(self.volume_widget)
        self.volume_popup.hide()
        self.volume_panel = QWidget(self.volume_popup)
        self.volume_panel.setLayout(volume)
        self._volume_fraction = 0.0
        self._volume_fade = QGraphicsOpacityEffect(self.volume_popup)
        self._volume_fade.setOpacity(0.)
        self.volume_popup.setGraphicsEffect(self._volume_fade)
        self._volume_motion = QVariantAnimation(self)
        self._volume_motion.setStartValue(0.)
        self._volume_motion.setEndValue(1.)
        self._volume_motion.setEasingCurve(QEasingCurve.Type.InOutSine)
        self._volume_motion.setDuration(270)
        self._volume_motion.valueChanged.connect(self._place_volume)
        self._volume_motion.finished.connect(self._volume_motion_finished)
        self._volume_hide_timer = QTimer(self)
        self._volume_hide_timer.setSingleShot(True)
        self._volume_hide_timer.setInterval(self.options["volume_delay"])
        self._volume_hide_timer.timeout.connect(self._collapse_volume)
        self.volume_slider.sliderPressed.connect(self._volume_hide_timer.stop)
        self.volume_slider.sliderReleased.connect(lambda: self._volume_hide_timer.start())
        self.volume_widget.installEventFilter(self)
        self.volume_anchor.installEventFilter(self)
        self.progress_widget.installEventFilter(self)

        grip_row = QHBoxLayout()
        grip_row.setContentsMargins(0, -1, -1, -2)
        grip_row.addStretch(1)
        self.resize_grip = ResizeGrip(self)
        grip_row.addWidget(self.resize_grip, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignBottom)
        root.addLayout(grip_row)
        self.compact_bar = QWidget()
        self.compact_bar.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        stack = QVBoxLayout(self.compact_bar)
        stack.setContentsMargins(0,0,0,0)
        stack.setSpacing(3)
        mini = QHBoxLayout()
        stack.addLayout(mini)
        mini.setContentsMargins(0,0,0,0)
        mini.setSpacing(12)
        self.mini_cover = QWidget()
        self.mini_cover.setFixedSize(54, 54)
        mini.addWidget(self.mini_cover)
        labels = QVBoxLayout()
        labels.setSpacing(2)
        labels.setAlignment(Qt.AlignmentFlag.AlignVCenter)
        self.mini_title = QLabel()
        self.mini_artist = QLabel()
        for label, style in ((self.mini_title, "trackTitle"), (self.mini_artist, "artist")):
            label.setObjectName(style)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
            labels.addWidget(label)
        mini.addLayout(labels, 1)
        self._mini_state = None
        self.mini_lyrics = MiniLyrics()
        self.mini_lyrics.hide()
        stack.addWidget(self.mini_lyrics)
        self.compact_bar.hide()
        root.addWidget(self.compact_bar)
        self.settings_panel = SettingsDialog(self)
        for anchor in (self.body_widget, self.cover_slot, self.compact_bar, self.mini_cover):
            anchor.installEventFilter(self)
        self.cover.raise_()
        # Header and body have now been parented. The selector must own
        # hit testing above both, including when it is folded.
        self.volume_widget.raise_()
        self.source_selector.raise_()
        self._update_body_layout()
        self._update_utility_icons()
        self._render_cover()

    def _update_body_layout(self) -> None:
        if not hasattr(self, "lyrics_label"):
            return
        has_lyrics = self.lyrics_enabled and self._lyrics_open and self.lyrics_label.has_content()
        self.lyrics_label.setVisible(has_lyrics)
        enabled = self.lyrics_enabled and self._lyrics_open
        if self.lyrics_btn.property("active") != enabled:
            self.lyrics_btn.setProperty("active", enabled)
            self.lyrics_btn.style().unpolish(self.lyrics_btn)
            self.lyrics_btn.style().polish(self.lyrics_btn)
        # No lyric column: the speaker can share the transport row.
        # Keep the title and artist together beneath the artwork at every size.
        self.progress_widget.setFixedHeight(28 if has_lyrics else 0)
        body_layout = self.body_widget.layout()
        self.root_layout.setAlignment(self.body_widget, Qt.AlignmentFlag(0) if has_lyrics else Qt.AlignmentFlag.AlignVCenter)
        if has_lyrics:
            body_layout.setDirection(QBoxLayout.Direction.LeftToRight)
            body_layout.setAlignment(self.cover_slot, Qt.AlignmentFlag.AlignVCenter)
            body_layout.setAlignment(self.track_info_widget, Qt.AlignmentFlag.AlignVCenter)
            self.track_info_widget.setMaximumWidth(246)
            body_layout.setSpacing(10)
            if self._controls_centered:
                self.controls_layout.takeAt(0)
                self._controls_centered = False
        else:
            body_layout.setDirection(QBoxLayout.Direction.TopToBottom)
            body_layout.setAlignment(self.cover_slot, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter)
            body_layout.setAlignment(self.track_info_widget, Qt.AlignmentFlag.AlignVCenter)
            self.track_info_widget.setMaximumWidth(1200)
            body_layout.setSpacing(3)
            if not self._controls_centered:
                self.controls_layout.insertStretch(0, 1)
                self._controls_centered = True
        self._apply_responsive_layout(force=True)
        self.body_widget.updateGeometry()

    def _button(self, text: str, tooltip: str, icon_name: str | None = None) -> QPushButton:
        button = QPushButton(text)
        button.setObjectName("utilityButton")
        button.setToolTip(tooltip)
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFixedSize(20, 20)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if icon_name:
            button.setIcon(make_ui_icon(icon_name))
            button.setIconSize(QSize(14, 14))
        return button

    def _update_utility_icons(self) -> None:
        """Refresh secondary SVG icons after state changes."""
        if not hasattr(self, "pin_btn"):
            return
        pin_name = "pin-filled" if self.pinned else "pin"
        pin_color_key = self._accent_color.name() if self.pinned else "neutral"
        if (getattr(self, "_pin_icon_name", None) != pin_name
                or getattr(self, "_pin_icon_color", None) != pin_color_key):
            if self.pinned:
                self.pin_btn.setIcon(make_tinted_ui_icon(pin_name, self._accent_color))
            else:
                self.pin_btn.setIcon(make_ui_icon(pin_name))
            self._pin_icon_name = pin_name
            self._pin_icon_color = pin_color_key
        pin_active = bool(self.pinned)
        if self.pin_btn.property("active") != pin_active:
            self.pin_btn.setProperty("active", pin_active)
            style = self.pin_btn.style()
            style.unpolish(self.pin_btn)
            style.polish(self.pin_btn)
        volume_name = "volume-x" if self._muted else "volume-2"
        if getattr(self, "_volume_icon_name", None) != volume_name:
            self.volume_mute_btn.setIcon(make_ui_icon(volume_name))
            self._volume_icon_name = volume_name
        for button in (self.lyrics_btn, self.mini_btn, self.settings_btn, self.pin_btn, self.hide_btn):
            button.setIconSize(QSize(16, 16))
        self.volume_mute_btn.setIconSize(QSize(17, 17))
    def _set_sleep(self, minutes, source):
        self._sleep_timer.stop()
        self._sleep_source = source if minutes else ""
        if minutes:
            self._sleep_timer.start(minutes*60000)

    def _sleep_elapsed(self):
        source, self._sleep_source = self._sleep_source, ""
        if source and source == self.current_app_id and self._has_track:
            self.worker.submit("pause_source", source)

    def _player_menu(self):
        menu = QMenu(self)
        accent = self.panel_colors()[1].name()
        menu.setStyleSheet("""
            QMenu { background: #191d26; color: #f5f7fb; border: 1px solid #474c58; padding: 5px; }
            QMenu::item { padding: 7px 30px 7px 22px; border-radius: 6px; }
            QMenu::item:selected { background: #303845; color: ACCENT; }
            QMenu::item:disabled { color: #9298a6; }
            QMenu::separator { height: 1px; background: #353a44; margin: 4px; }
        """.replace("ACCENT", accent))
        data = self._capabilities
        source = self.current_app_id
        if self._has_track:
            track = " — ".join(v for v in (data.get("artist"), data.get("title")) if v)
            menu.addAction(ui_text("Копировать название"), lambda: QApplication.clipboard().setText(track))
            if data.get("shuffle_enabled"):
                shuffle = menu.addAction(ui_text("Перемешивание"))
                shuffle.setCheckable(True)
                shuffle.setChecked(bool(data.get("shuffle_active")))
                shuffle.triggered.connect(lambda checked: self.worker.submit("shuffle", checked)
                                           if source == self.current_app_id else None)
            if data.get("repeat_mode") is not None:
                repeat = menu.addMenu(ui_text("Повтор"))
                for i, label in enumerate((ui_text("Выключен"), ui_text("Один трек"), ui_text("Весь список"))):
                    action = repeat.addAction(label)
                    action.setCheckable(True)
                    action.setChecked(i == data["repeat_mode"])
                    action.triggered.connect(lambda checked, mode=i: self.worker.submit("repeat", mode)
                                             if source == self.current_app_id else None)
        if data.get("can_pause") or self._sleep_timer.isActive():
            sleep = menu.addMenu(ui_text("Таймер сна"))
            if self._sleep_timer.isActive():
                left = math.ceil(self._sleep_timer.remainingTime()/60000)
                sleep.addAction(ui_text("Отменить · осталось {left} мин").format(left=left), lambda: self._set_sleep(0, ""))
                sleep.addSeparator()
            if data.get("can_pause"):
                for minutes in (15, 30, 45, 60, 90):
                    action = sleep.addAction(ui_text("Пауза через {minutes} мин").format(minutes=minutes))
                    action.triggered.connect(lambda checked, n=minutes: self._set_sleep(n, source))
        if not menu.isEmpty():
            menu.addSeparator()
        if self._idle_geometry is None:
            menu.addAction(ui_text("Мини-плеер"), self._enter_mini)
        else:
            menu.addAction(ui_text("Развернуть"), self._restore_idle)
        menu.addAction(ui_text("Настройки"), lambda: self.open_settings(True))
        return menu

    def contextMenuEvent(self, event):
        menu = self._player_menu()
        menu.aboutToHide.connect(menu.deleteLater)
        menu.popup(event.globalPos())
        event.accept()

    def _toggle_playback(self) -> None:
        """Update the transport control immediately, then ask Windows to toggle."""
        if not self._has_track or not hasattr(self, "worker"):
            return
        expected = not bool(self._was_playing)
        self.record_event("playback_start" if expected else "playback_pause")
        now = time.monotonic()
        position = self.current_position()
        self._was_playing = expected
        self._position_anchor = position
        self._position_anchor_time = now
        self._optimistic_play_state = expected
        # Give the next media-session poll time to report the new state. If the
        # command fails, the UI naturally reconciles to the actual state later.
        self._optimistic_play_deadline = now + 1.8
        self._update_transport_icons(expected)
        self._set_source_status(expected, True)
        self.update_position_display()
        self.worker.submit("toggle")

    def _update_transport_icons(self, playing: bool | None = None) -> None:
        if not hasattr(self, "play_btn"):
            return
        if playing is None:
            playing = bool(getattr(self, "_was_playing", False))
        state = (bool(playing), self.prev_btn.isEnabled(), self.next_btn.isEnabled(),
                 self.prev_btn.size(), self.play_btn.size(), self.next_btn.size(),
                 self._accent_color.rgba())
        if state == getattr(self, "_transport_state", None):
            return
        self._transport_state = state
        white = QColor("#F5F5F5")
        muted = QColor(245, 245, 245, 78)
        glyph = QColor("#F8F9FC")
        self.prev_btn.setIcon(make_transport_icon("previous", white if self.prev_btn.isEnabled() else muted))
        self.next_btn.setIcon(make_transport_icon("next", white if self.next_btn.isEnabled() else muted))
        self.play_btn.set_accent_color(self._accent_color)
        self.play_btn.set_playing_state(bool(playing))
        self.play_btn.setIcon(make_transport_icon("pause" if playing else "play", glyph))
        self.prev_btn.setIconSize(QSize(max(13, self.prev_btn.width() - 12), max(13, self.prev_btn.height() - 12)))
        self.next_btn.setIconSize(QSize(max(13, self.next_btn.width() - 12), max(13, self.next_btn.height() - 12)))
        self.play_btn.setIconSize(QSize(max(15, int(min(self.play_btn.width(), self.play_btn.height()) * 0.43)), max(15, int(min(self.play_btn.width(), self.play_btn.height()) * 0.43))))
        self.play_btn.update()

    def _set_placeholder_cover(self) -> None:
        if not hasattr(self, "cover"):
            return
        size = max(40, self.cover.width())
        pix = QPixmap(size, size)
        pix.fill(QColor("#1b1b1b"))
        painter = QPainter(pix)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(self._accent_color).lighter(128))
        painter.translate(size / 2, size / 2)
        painter.scale(size / 50, size / 50)
        painter.translate(-19.0, -7.25)
        paint_re(painter)
        painter.end()
        self.cover.setPixmap(pix)

    @staticmethod
    def _styled_background(art, mode, blur):
        size = QSize(720, 400)
        smooth = Qt.TransformationMode.SmoothTransformation
        stretch = Qt.AspectRatioMode.IgnoreAspectRatio
        if mode == "blur":
            small = max(4, round(32 - 0.28 * blur))
            return art.scaled(small, small, stretch, smooth).scaled(size, stretch, smooth)
        sample = art.scaled(5, 5, stretch, smooth)
        colors = [sample.pixelColor(x, y) for x, y in ((0,0), (4,0), (2,2), (0,4), (4,4))]
        base = art.scaled(1, 1, stretch, smooth).pixelColor(0, 0)
        image = QImage(size, QImage.Format.Format_RGB32)
        image.fill(base.darker(150))
        if mode == "solid":
            return image
        with QPainter(image) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            if mode == "gradient":
                gradient = QLinearGradient(0, 0, 720, 400)
                for pos, index in ((0,0), (0.33,3), (0.65,1), (1,4)):
                    gradient.setColorAt(pos, colors[index])
                p.fillRect(image.rect(), gradient)
                light = QRadialGradient(QPointF(340, 90), 200+blur*3)
                light.setColorAt(0, colors[2].lighter(130))
                light.setColorAt(1, QColor(0,0,0,0))
                p.fillRect(image.rect(), light)
            else:
                p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Screen)
                for i, color in enumerate(colors):
                    hue = color.hue() if color.hue() >= 0 else 210
                    tint = QColor.fromHsv((hue + (i-2)*23) % 360, 205, 244)
                    curve = QPainterPath(QPointF(-60, 380-i*58))
                    curve.cubicTo(160, -190+i*30, 500, 640-i*60, 780, -60+i*49)
                    for width, alpha in ((175+blur, 22), (68+blur, 49), (12+blur*0.35, 101)):
                        tint.setAlpha(alpha)
                        p.setPen(QPen(tint, width))
                        p.drawPath(curve)
        if mode == "aurora":
            small = max(20, 100 - round(blur*0.8))
            image = image.scaled(small*2, small, stretch, smooth).scaled(size, stretch, smooth)
        return image

    @staticmethod
    def _build_brushstroke_backdrop(art: QImage, cover: QRectF, seed: int, blur: int, publish=None, simple=False, plan=None) -> QImage:
        """Create an edge-aware colour continuation from the album art.

        The cover is sampled as pixels along its edges and slightly inside the
        artwork. Those colours are extended into the rest of the panel through
        a smooth, warped colour field. Decorative marks then sample the colour
        field at their own position, so they inherit the local tones of the
        cover instead of picking unrelated colours from a global palette.
        The cover image itself is never painted into the background.
        """
        # Keep the generated texture small: Qt scales it to the window during
        # painting, while the reduced pixel count avoids stalling art updates.
        target = QSize(720, 400)
        rng = random.Random(seed & 0xFFFFFFFF)
        source = art.convertToFormat(QImage.Format.Format_RGB32)
        source = source.scaled(
            96, 96,
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        sw, sh = source.width(), source.height()

        map_w, map_h = (54, 31) if simple else (80, 46)
        cover_l, cover_t = cover.left() * map_w, cover.top() * map_h
        cover_r, cover_b = cover.right() * map_w, cover.bottom() * map_h

        edge_map = QImage(map_w, map_h, QImage.Format.Format_RGB32)

        def clamp(value: float, low: float, high: float) -> float:
            return max(low, min(high, value))

        def sample_cover_edge(side: str, along: float, depth: int) -> QColor:
            """Average a short pixel strip from the matching cover edge."""
            along = clamp(along, 0.0, 1.0)
            if side in ("left", "right"):
                base_y = int(round(along * (sh - 1)))
                base_x = min(sw - 1, depth) if side == "left" else max(0, sw - 1 - depth)
                points = [
                    (base_x, int(clamp(base_y + offset, 0, sh - 1)))
                    for offset in (-2, 0, 2)
                ]
                # Two pixels toward the image interior keep the edge sample
                # connected to nearby artwork tones without expensive full-image scans.
                inner_x = min(sw - 1, base_x + 4) if side == "left" else max(0, base_x - 4)
                points.extend((inner_x, y) for _, y in points[:2])
            else:
                base_x = int(round(along * (sw - 1)))
                base_y = min(sh - 1, depth) if side == "top" else max(0, sh - 1 - depth)
                points = [
                    (int(clamp(base_x + offset, 0, sw - 1)), base_y)
                    for offset in (-2, 0, 2)
                ]
                inner_y = min(sh - 1, base_y + 4) if side == "top" else max(0, base_y - 4)
                points.extend((x, inner_y) for x, _ in points[:2])

            red = green = blue = 0
            for px, py in points:
                c = source.pixelColor(px, py)
                red += c.red()
                green += c.green()
                blue += c.blue()
            count = max(1, len(points))
            return QColor(red // count, green // count, blue // count)

        # Sample nearby cover edges with a small warp to vary the stroke colours.
        for gy in range(map_h):
            for gx in range(map_w):
                dx = cover_l - gx if gx < cover_l else (gx - cover_r if gx > cover_r else 0.0)
                dy = cover_t - gy if gy < cover_t else (gy - cover_b if gy > cover_b else 0.0)
                inside = dx == 0.0 and dy == 0.0

                if inside:
                    tx = int(clamp((gx - cover_l) / max(1.0, cover_r - cover_l) * (sw - 1), 0, sw - 1))
                    ty = int(clamp((gy - cover_t) / max(1.0, cover_b - cover_t) * (sh - 1), 0, sh - 1))
                    sampled = source.pixelColor(tx, ty)
                else:
                    distance = math.hypot(abs(dx), abs(dy)) * target.width() / map_w
                    # For a corner, use the nearer side. Along-edge coordinates
                    # stay clamped at the corner so colours meet without seams.
                    if abs(dx) > 0.0 and (abs(dy) == 0.0 or abs(dx) <= abs(dy)):
                        side = "left" if gx < cover_l else "right"
                        along = clamp((gy - cover_t) / max(1.0, cover_b - cover_t), 0.0, 1.0)
                    else:
                        side = "top" if gy < cover_t else "bottom"
                        along = clamp((gx - cover_l) / max(1.0, cover_r - cover_l), 0.0, 1.0)

                    # Gradually move from the outermost cover pixels toward
                    # deeper pixels as distance grows, extending the artwork's
                    # own colour transitions rather than repeating one edge hue.
                    depth = int(clamp(distance / 18.0, 0, 62))
                    warp = (
                        math.sin(distance * 0.006 + along * 10.0) * 0.018
                        + math.sin(along * 24.0 + distance * 0.0025) * 0.008
                    )
                    sampled = sample_cover_edge(side, along + warp, depth)

                hue, sat, val, _ = sampled.getHsv()
                if hue >= 0 and sat > 10:
                    # Keep the original cover hue relationship; only add a
                    # restrained variance so nearby effects feel related.
                    hue = (hue + int(3 * math.sin(gx * 0.035 + gy * 0.062))) % 360
                    sat = int(clamp(sat * 0.96 + 5, 28, 245))
                    val = int(clamp(val * 0.98 + 6, 28, 232))
                    sampled = QColor.fromHsv(hue, sat, val)

                edge_map.setPixel(gx, gy, sampled.rgb())

        # Spatial samples colour individual strokes only. The ground is an
        # independent canvas, with no enlarged source image underneath.
        edge_field = edge_map.scaled(target, Qt.AspectRatioMode.IgnoreAspectRatio,
                                     Qt.TransformationMode.SmoothTransformation)
        image = brush_art.primer(art)
        painter = brush_motion.RecordingPainter(image, plan) if plan is not None else QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        def local_color_at(x: float, y: float) -> QColor:
            ix = int(clamp(x, 0, target.width() - 1))
            iy = int(clamp(y, 0, target.height() - 1))
            color = edge_field.pixelColor(ix, iy)
            hue, sat, val, _ = color.getHsv()
            if hue < 0:
                hue = 0
                sat = 0
            elif sat > 18:
                hue = (hue + rng.randint(-5, 5)) % 360
                sat = int(clamp(sat * rng.uniform(0.94, 1.10), 30, 250))
            val = int(clamp(val * rng.uniform(1.10, 1.25) + 8, 78, 238))
            return QColor.fromHsv(hue, sat, val)

        # Broad soft blooms use the colours that naturally extend from the
        # cover region at each bloom's position.
        for index in range(9 if simple else 14):
            cx = rng.uniform(-60, target.width() + 60)
            cy = rng.uniform(-70, target.height() + 70)
            radius = rng.uniform(155, 365)
            color = local_color_at(cx, cy)
            color.setAlpha(rng.randint(58, 105))
            bloom = QRadialGradient(QPointF(cx, cy), radius)
            bloom.setColorAt(0.0, color)
            mid = QColor(color)
            mid.setAlpha(int(color.alpha() * 0.50))
            bloom.setColorAt(0.48, mid)
            bloom.setColorAt(1.0, QColor(0, 0, 0, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(bloom)
            painter.drawEllipse(QRectF(cx - radius, cy - radius, radius * 2, radius * 2))

        def publish_layer(stage: int) -> None:
            if publish is None:
                return
            painter.end()
            publish(image.copy(), stage)
            painter.begin(image)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)

        publish_layer(0)

        def bezier(p0: QPointF, p1: QPointF, p2: QPointF, p3: QPointF, t: float) -> QPointF:
            u = 1.0 - t
            return QPointF(
                u*u*u*p0.x() + 3*u*u*t*p1.x() + 3*u*t*t*p2.x() + t*t*t*p3.x(),
                u*u*u*p0.y() + 3*u*u*t*p1.y() + 3*u*t*t*p2.y() + t*t*t*p3.y(),
            )

        def ribbon_points(p0: QPointF, p1: QPointF, p2: QPointF, p3: QPointF,
                          width: float, steps: int = 42):
            centers: list[QPointF] = []
            normals: list[QPointF] = []
            left: list[QPointF] = []
            right: list[QPointF] = []
            for step in range(steps + 1):
                t = step / steps
                center = bezier(p0, p1, p2, p3, t)
                u = 1.0 - t
                dx = 3*u*u*(p1.x()-p0.x()) + 6*u*t*(p2.x()-p1.x()) + 3*t*t*(p3.x()-p2.x())
                dy = 3*u*u*(p1.y()-p0.y()) + 6*u*t*(p2.y()-p1.y()) + 3*t*t*(p3.y()-p2.y())
                length = max(0.001, math.hypot(dx, dy))
                nx, ny = -dy / length, dx / length
                taper = max(0.0, math.sin(math.pi * t)) ** 0.58
                local_width = width * taper * rng.uniform(0.82, 1.12)
                jitter = rng.uniform(-1.5, 1.5)
                centers.append(center)
                normals.append(QPointF(nx, ny))
                left.append(QPointF(center.x() + nx * (local_width + jitter),
                                    center.y() + ny * (local_width + jitter)))
                right.append(QPointF(center.x() - nx * (local_width - jitter),
                                     center.y() - ny * (local_width - jitter)))
            return centers, normals, left, right

        # Large, irregular ribbons continue the local hue flow from the cover.
        for index in range(15 if simple else 21):
            orientation = rng.choice(("diag_a", "diag_b", "horizontal", "vertical"))
            if orientation == "horizontal":
                p0 = QPointF(rng.uniform(-180, 90), rng.uniform(30, 570))
                p3 = QPointF(rng.uniform(810, 1080), rng.uniform(30, 570))
            elif orientation == "vertical":
                p0 = QPointF(rng.uniform(20, 1060), rng.uniform(-150, 70))
                p3 = QPointF(rng.uniform(20, 1060), rng.uniform(520, 750))
            elif orientation == "diag_a":
                p0 = QPointF(rng.uniform(-180, 180), rng.uniform(-100, 220))
                p3 = QPointF(rng.uniform(850, 1260), rng.uniform(380, 720))
            else:
                p0 = QPointF(rng.uniform(-180, 180), rng.uniform(380, 720))
                p3 = QPointF(rng.uniform(850, 1260), rng.uniform(-100, 220))
            p1 = QPointF(rng.uniform(100, 980), rng.uniform(-100, 700))
            p2 = QPointF(rng.uniform(100, 980), rng.uniform(-100, 700))
            width = rng.uniform(42.0, 132.0)
            centers, normals, left, right = ribbon_points(p0, p1, p2, p3, width, 26 if simple else 42)
            path = QPainterPath()
            path.moveTo(left[0])
            for point in left[1:]:
                path.lineTo(point)
            for point in reversed(right):
                path.lineTo(point)
            path.closeSubpath()

            middle = bezier(p0, p1, p2, p3, 0.5)
            color = local_color_at(middle.x(), middle.y())
            color.setAlpha(rng.randint(112, 184))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            if plan is not None:
                painter.ribbon(left, right)
            painter.drawPath(path)

            detail_path = QPainterPath()
            detail_offset = rng.uniform(-width * 0.18, width * 0.18)
            for point_index, (center, normal) in enumerate(zip(centers, normals)):
                point = QPointF(center.x() + normal.x() * detail_offset,
                                center.y() + normal.y() * detail_offset)
                if point_index == 0:
                    detail_path.moveTo(point)
                else:
                    detail_path.lineTo(point)
            detail_color = QColor(color)
            detail_color.setAlpha(rng.randint(36, 58))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(detail_color, rng.uniform(1.2, 3.2),
                                Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                                Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(detail_path)

            for _ in range(2 if simple else rng.randint(3, 6)):
                offset = rng.uniform(-width * 0.58, width * 0.58)
                filament = QPainterPath()
                for point_index, (center, normal) in enumerate(zip(centers[4:-4:3], normals[4:-4:3])):
                    point = QPointF(center.x() + normal.x() * offset,
                                    center.y() + normal.y() * offset)
                    if point_index == 0:
                        filament.moveTo(point)
                    else:
                        filament.lineTo(point)
                filament_color = QColor(color)
                filament_color.setAlpha(rng.randint(30, 58))
                painter.setPen(QPen(filament_color, rng.uniform(0.65, 1.6),
                                    Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                                    Qt.PenJoinStyle.RoundJoin))
                painter.drawPath(filament)

        publish_layer(1)

        # Fine pigment flecks are individually tinted from the local extended edge.
        for _ in range(68 if simple else 220):
            x1, y1 = rng.uniform(0, target.width()), rng.uniform(0, target.height())
            color = local_color_at(x1, y1)
            color.setAlpha(rng.randint(26, 56))
            length = rng.uniform(16, 94)
            angle = rng.uniform(-0.9, 0.9)
            x2 = x1 + math.cos(angle) * length
            y2 = y1 + math.sin(angle) * length
            painter.setPen(QPen(color, rng.uniform(1.0, 3.8),
                                Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        # Large soft light blooms with radial rays.
        for flash_index in range(6 if simple else 18):
            cx = rng.uniform(35, target.width() - 35)
            cy = rng.uniform(35, target.height() - 35)
            rx = rng.uniform(58, 185)
            ry = rng.uniform(30, 104)
            color = local_color_at(cx, cy)
            color.setAlpha(rng.randint(42, 84))
            flash = QRadialGradient(QPointF(cx, cy), max(rx, ry) * 1.35)
            flash.setColorAt(0.0, color)
            mid = QColor(color)
            mid.setAlpha(int(color.alpha() * 0.58))
            flash.setColorAt(0.34, mid)
            flash.setColorAt(1.0, QColor(0, 0, 0, 0))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(flash)
            painter.drawEllipse(QRectF(cx - rx, cy - ry, rx * 2, ry * 2))

            ray_color = QColor(color)
            ray_color.setAlpha(rng.randint(34, 66))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(ray_color, rng.uniform(0.7, 1.45),
                                Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for _ in range(2 if simple else rng.randint(3, 6)):
                angle = rng.uniform(0, math.tau)
                inner = rng.uniform(5, 15)
                length = rng.uniform(42, 150)
                painter.drawLine(
                    QPointF(cx + math.cos(angle) * inner, cy + math.sin(angle) * inner),
                    QPointF(cx + math.cos(angle) * length, cy + math.sin(angle) * length * 0.62),
                )

        # Star-like highlights.
        for _ in range(10 if simple else 26):
            cx = rng.uniform(18, target.width() - 18)
            cy = rng.uniform(18, target.height() - 18)
            radius = rng.uniform(4.5, 13.5)
            color = local_color_at(cx, cy)
            color.setAlpha(rng.randint(58, 116))
            glint = QPainterPath()
            glint.moveTo(cx, cy - radius * 1.9)
            glint.quadTo(cx + radius * 0.22, cy - radius * 0.22, cx + radius * 1.9, cy)
            glint.quadTo(cx + radius * 0.22, cy + radius * 0.22, cx, cy + radius * 1.9)
            glint.quadTo(cx - radius * 0.22, cy + radius * 0.22, cx - radius * 1.9, cy)
            glint.quadTo(cx - radius * 0.22, cy - radius * 0.22, cx, cy - radius * 1.9)
            glint.closeSubpath()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawPath(glint)
            painter.setBrush(QColor(255, 255, 255, rng.randint(18, 44)))
            painter.drawEllipse(QRectF(cx - 1.0, cy - 1.0, 2.0, 2.0))

        # Translucent droplets use local cover-derived hues.
        for _ in range(23 if simple else 60):
            cx = rng.uniform(-12, target.width() + 12)
            cy = rng.uniform(-12, target.height() + 12)
            radius = rng.uniform(7.0, 31.0)
            color = local_color_at(cx, cy)
            color.setAlpha(rng.randint(52, 124))
            drop = QPainterPath()
            drop.moveTo(0, -radius)
            drop.cubicTo(radius * 0.20, -radius * 0.63, radius * 0.92, radius * 0.17, radius * 0.48, radius * 0.69)
            drop.cubicTo(radius * 0.18, radius * 1.08, -radius * 0.25, radius * 1.03, -radius * 0.52, radius * 0.64)
            drop.cubicTo(-radius * 0.96, radius * 0.08, -radius * 0.24, -radius * 0.65, 0, -radius)
            drop.closeSubpath()
            painter.save()
            painter.translate(cx, cy)
            painter.rotate(rng.uniform(-42, 42))
            painter.scale(rng.uniform(0.78, 1.72), rng.uniform(0.82, 1.68))
            drop_gradient = QLinearGradient(-radius, -radius, radius, radius)
            drop_gradient.setColorAt(0.0, QColor(color.lighter(145)))
            drop_gradient.setColorAt(0.48, color)
            shadow = QColor(color.darker(150))
            shadow.setAlpha(max(10, int(color.alpha() * 0.62)))
            drop_gradient.setColorAt(1.0, shadow)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(drop_gradient)
            painter.drawPath(drop)
            painter.setBrush(QColor(255, 255, 255, rng.randint(16, 38)))
            painter.drawEllipse(QRectF(-radius * 0.27, -radius * 0.31,
                                       max(1.2, radius * 0.22), max(1.8, radius * 0.52)))
            painter.restore()

        # Groups of dots and larger outlined pigment bubbles.
        cluster_centers = [
            (rng.uniform(20, target.width() - 20), rng.uniform(20, target.height() - 20), rng.uniform(48, 150))
            for _ in range(6 if simple else 18)
        ]
        for cluster_x, cluster_y, spread in cluster_centers:
            cluster_color = local_color_at(cluster_x, cluster_y)
            for _ in range(rng.randint(18, 32)):
                x = clamp(rng.gauss(cluster_x, spread * 0.46), -4.0, target.width() + 4.0)
                y = clamp(rng.gauss(cluster_y, spread * 0.40), -4.0, target.height() + 4.0)
                radius = rng.choices((1.1, 1.8, 2.8, 4.2, 6.0), weights=(10, 20, 28, 25, 17), k=1)[0]
                dot = QColor(cluster_color)
                dot.setAlpha(rng.randint(28, 88))
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(dot)
                painter.drawEllipse(QRectF(x - radius, y - radius, radius * 2, radius * 2))

        for _ in range(7 if simple else 32):
            cx = rng.uniform(12, target.width() - 12)
            cy = rng.uniform(12, target.height() - 12)
            radius = rng.uniform(4.0, 16.0)
            color = local_color_at(cx, cy)
            color.setAlpha(rng.randint(42, 92))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(color, rng.uniform(0.8, 1.65)))
            painter.drawEllipse(QRectF(cx - radius, cy - radius, radius * 2, radius * 2))

        # Splash clusters, islands and their satellite droplets.
        for _ in range(5 if simple else 19):
            cx = rng.uniform(25, target.width() - 25)
            cy = rng.uniform(25, target.height() - 25)
            color = local_color_at(cx, cy)
            color.setAlpha(rng.randint(48, 98))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawEllipse(QRectF(cx - rng.uniform(3.0, 8.0), cy - rng.uniform(3.0, 8.0),
                                       rng.uniform(7.0, 16.0), rng.uniform(7.0, 16.0)))
            for _ in range(rng.randint(8, 18)):
                angle = rng.uniform(0, math.tau)
                distance = rng.uniform(14, 58)
                bead_radius = rng.uniform(1.2, 5.0)
                bx = cx + math.cos(angle) * distance
                by = cy + math.sin(angle) * distance * 0.72
                bead = QColor(color)
                bead.setAlpha(rng.randint(38, 90))
                painter.setBrush(bead)
                painter.drawEllipse(QRectF(bx - bead_radius, by - bead_radius,
                                           bead_radius * 2, bead_radius * 2))

        for _ in range(6 if simple else 15):
            cx = rng.uniform(-35, target.width() + 35)
            cy = rng.uniform(-35, target.height() + 35)
            base_radius = rng.uniform(24.0, 70.0)
            color = local_color_at(cx, cy)
            color.setAlpha(rng.randint(42, 92))
            island = QPainterPath()
            lobes = rng.randint(7, 11)
            points = []
            for point_index in range(lobes):
                angle = math.tau * point_index / lobes
                radius = base_radius * rng.uniform(0.62, 1.34)
                points.append(QPointF(cx + math.cos(angle) * radius * rng.uniform(1.0, 1.75),
                                      cy + math.sin(angle) * radius * rng.uniform(0.58, 1.12)))
            island.moveTo(points[0])
            for point_index in range(lobes):
                current = points[point_index]
                following = points[(point_index + 1) % lobes]
                midpoint = QPointF((current.x() + following.x()) * 0.5 + rng.uniform(-10, 10),
                                   (current.y() + following.y()) * 0.5 + rng.uniform(-10, 10))
                island.quadTo(current, midpoint)
            island.closeSubpath()
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(color)
            painter.drawPath(island)
            for _ in range(rng.randint(3, 7)):
                angle = rng.uniform(0, math.tau)
                distance = rng.uniform(base_radius * 0.8, base_radius * 2.15)
                drop_radius = rng.uniform(4.5, 13.5)
                drop_color = QColor(color)
                drop_color.setAlpha(rng.randint(34, 80))
                dx = cx + math.cos(angle) * distance
                dy = cy + math.sin(angle) * distance * 0.72
                painter.setBrush(drop_color)
                painter.drawEllipse(QRectF(dx - drop_radius, dy - drop_radius * 0.72,
                                           drop_radius * 2, drop_radius * 1.44))

        # Long streaks and fluid paint trails complete the extended artwork.
        for _ in range(7 if simple else 22):
            x = rng.uniform(-110, target.width() + 110)
            y = rng.uniform(-40, target.height() + 40)
            length = rng.uniform(70.0, 220.0)
            thickness = rng.uniform(4.0, 14.0)
            angle = rng.uniform(-0.75, 0.75)
            color = local_color_at(x, y)
            color.setAlpha(rng.randint(32, 74))
            painter.save()
            painter.translate(x, y)
            painter.rotate(math.degrees(angle))
            painter.setPen(QPen(color, thickness, Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawLine(QPointF(-length * 0.5, 0), QPointF(length * 0.5, rng.uniform(-5.0, 5.0)))
            painter.restore()

        for _ in range(9 if simple else 38):
            cx = rng.uniform(-20, target.width() + 20)
            cy = rng.uniform(-20, target.height() + 20)
            length = rng.uniform(20.0, 82.0)
            width = rng.uniform(2.2, 8.0)
            angle = rng.uniform(-math.pi, math.pi)
            color = local_color_at(cx, cy)
            color.setAlpha(rng.randint(34, 86))
            painter.save()
            painter.translate(cx, cy)
            painter.rotate(math.degrees(angle))
            drip = QPainterPath()
            drip.moveTo(-length * 0.5, 0)
            drip.cubicTo(-length * 0.18, -width * 1.1, length * 0.18, width * 0.95, length * 0.5, 0)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(color, width, Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.drawPath(drip)
            painter.restore()

        painter.end()

        # Soften only the generated pigment layers. The original cover pixels
        # remain untouched and are never resampled as a stretched image.
        softness = blur / 100.0
        sample_width = max(660, int(round(target.width() - softness * 360)))
        sample_height = max(360, int(round(sample_width * target.height() / target.width())))
        if sample_width < target.width():
            image = image.scaled(
                sample_width, sample_height,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            ).scaled(target, Qt.AspectRatioMode.IgnoreAspectRatio,
                      Qt.TransformationMode.SmoothTransformation)
        return image

    def _motion_mode(self):
        return self.brush_method if self.brush_power == "custom" else self.brush_power

    def _brush_value(self, key):
        return self.options[key] if self.brush_power == "custom" else SLIDER_OPTIONS[key][3]

    def _begin_strokes(self, stage, current, layer):
        # Keep the texture anchored while the brush moves across it.
        self._painted = current
        # Tint the incoming paint, never the portion of the old canvas
        # that the brush has yet to reach.
        self._brush = QBrush(self._brush_surface(layer))
        # Randomize once per pass, never per repaint. Adjacent strokes share
        # a curved boundary so even a skipped frame cannot leave a dry seam.
        rng = self._stroke_rng
        vertical = self._first_vertical != (stage % 2 == 1)
        length, breadth = (400, 720) if vertical else (720, 400)
        count = rng.choice((4, 5, 6) if vertical else (3, 4))
        if self.brush_detail == "low":
            count -= 1
        elif self.brush_detail == "high" and stage >= 2:
            count += 1
        quick = self._motion_mode() == "low"
        if quick:
            count = 3 if vertical else 2
        count = max(1 if quick else 2, min(9, round(count*100/self._brush_value("brush_width"))))
        pitch = breadth / count
        curve = self._brush_value("brush_curve") / (180 if quick else 100)
        slope = rng.uniform(-.42, .42)
        bend = rng.uniform(.14, .36)
        wave = rng.uniform(3.0, 7.5)
        phase = rng.uniform(0, math.tau)
        boundaries = [(i + rng.uniform(-.1, .1)) * pitch for i in range(count+1)]
        boundaries[0], boundaries[-1] = 0, breadth
        ripples = [rng.uniform(0, math.tau) for _ in boundaries]
        order = list(range(count))
        if rng.random() < .5:
            order.reverse()
        direction = rng.choice((-1, 1))
        self._strokes = []
        start = 0.
        for band in order:
            # Fine hairs at the leading edge and a broad, off-centre belly.
            skew = rng.uniform(-.18, .18)
            hairs = []
            # Blend continuous pressure, slant and wear instead of selecting
            # a fixed outline. Limit the tip to the offscreen travel margin.
            textured = not quick and self.brush_detail == "high"
            if textured:
                pressure = rng.uniform(.14, 1.12)
                slant = rng.uniform(-57, 57)
                cleft, gap = rng.uniform(.18, .82), rng.uniform(.055, .24)
                wear = rng.uniform(0, 29)
                frequency = rng.uniform(13, 47)
                bristles = rng.uniform(1, 12)
            samples = 18 if quick else (32 if self.brush_detail == "low" else 64)
            samples = max(8, round(samples * self._brush_value("brush_bristles") / 100))
            for j in range(samples+1):
                v = j/samples
                lead = 35*(1-4*(v-.5+skew)**2) + rng.uniform(-13, 13)
                if textured:
                    lead = (pressure*lead + (v-.5)*slant
                            - wear*math.exp(-((v-cleft)/gap)**2)
                            + bristles*math.sin(frequency*v+phase))
                    lead = max(-54., min(54., lead))
                hairs.append((v, lead))
            duration = rng.uniform(150, 195) if vertical else rng.uniform(198, 246)
            if self.brush_detail == "high" and stage >= 2:
                duration *= .82
            if self._motion_mode() == "high":
                duration *= 1.6
            duration *= 100/self._brush_value("brush_speed")
            self._strokes.append((start, duration, direction, band, hairs))
            direction *= -1
            pause = self._brush_value("brush_pause")
            start += duration + pause if pause else duration * rng.uniform(.73, .84)
        self._stroke_duration = math.ceil(self._strokes[-1][0] + duration)

        def point(x, band, v):
            u = x / length
            shift = pitch * curve * (slope*(2*u-1) + bend*math.sin(phase+wave*u)
                             + .055*math.sin(13*u+phase))
            lo = boundaries[band] - 7
            hi = boundaries[band+1] + 7
            if band:
                lo += shift + pitch*curve*.074*math.sin(9*u+ripples[band])
            if band+1 < count:
                hi += shift + pitch*curve*.074*math.sin(9*u+ripples[band+1])
            y = lo + (hi-lo)*v
            return QPointF(y, x) if vertical else QPointF(x, y)

        self._stroke_point = point
        self._stroke_length = length
        # Qt can emit valueChanged synchronously while retiming a stopped
        # animation. Never apply the previous layer's clock to a new path.
        self._reset_brush_timer(self._stroke_duration)

    def _reset_brush_timer(self, duration):
        self._drawing.blockSignals(True)
        try:
            self._drawing.setCurrentTime(0)
            self._drawing.setDuration(duration)
        finally:
            self._drawing.blockSignals(False)

    def _advance_strokes(self, previous, current):
        if self._painted.isNull() or current <= previous:
            return
        length = self._stroke_length
        point = self._stroke_point
        with QPainter(self._painted) as p:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(self._brush)
            for start, duration, direction, band, hairs in self._strokes:
                if previous*self._stroke_duration >= start+duration:
                    continue
                t = (current*self._stroke_duration-start)/duration
                if t <= 0:
                    continue
                t = min(1., t)
                # Ease pressure into each pass and lift just as the next starts.
                travel = .64*t + .36*t*t*(3-2*t)
                edge = -56 if direction > 0 else length+56
                tip = edge + direction*(length+112)*travel
                path = QPainterPath()
                path.moveTo(point(edge, band, 0))
                # Trace a complete ribbon up to the moving bristle front.
                # The brush texture stays fixed in canvas coordinates.
                first_edge = tip + direction*hairs[0][1]
                last_edge = tip + direction*hairs[-1][1]
                steps = max(1, math.ceil(abs(tip-edge)/10))
                for i in range(1, steps+1):
                    path.lineTo(point(edge+(first_edge-edge)*i/steps, band, 0))
                for v, lead in hairs:
                    path.lineTo(point(tip+direction*lead, band, v))
                for i in range(steps-1, -1, -1):
                    path.lineTo(point(edge+(last_edge-edge)*i/steps, band, 1))
                path.closeSubpath()
                p.drawPath(path)

    def _brush_surface(self, frame):
        surface = QPixmap(720, 400)
        surface.fill(Qt.GlobalColor.transparent)
        rect = self.rect().adjusted(0, 0, -1, -1)
        with QPainter(surface) as painter:
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.scale(720/max(1,rect.width()), 400/max(1,rect.height()))
            if not frame.isNull():
                painter.drawPixmap(rect, frame)
            self._tint_surface(painter, rect)
        return surface

    def _tint_surface(self, painter, rect):
        path = QPainterPath()
        path.addRect(QRectF(rect))
        panel = QColor(self._panel_color)
        panel.setAlpha(int(255 * self.background_opacity * 0.88))
        painter.fillPath(path, panel)
        if self._cover_light > 0:
            # Keep white lettering and button glyphs legible on bright artwork.
            shade = round(180*self._cover_light*(1-0.60*self.background_opacity))
            painter.fillPath(path, QColor(4, 7, 14, shade))

        # Two restrained ambient pools add depth without turning the panel into
        # a flat tinted rectangle. Their opacity follows the user's glow setting.
        glow_amount = 0.0 if self.background_style == "solid" else self.ambient_glow / 100.0
        if glow_amount > 0:
            colors = self._pool_colors if self.dynamic_colors and self._pool_colors else [self._accent_color]*2
            for i, color in enumerate(colors):
                x = 0.22 if i == 0 else 0.78
                y = 0.12 if i == 0 else 0.88
                radius = max(rect.width(), rect.height())*0.54
                pool = QRadialGradient(rect.width()*x, rect.height()*y, radius)
                tint = QColor(color)
                tint.setAlpha(round(54*glow_amount*self.background_opacity))
                pool.setColorAt(0, tint)
                tint.setAlpha(0)
                pool.setColorAt(1, tint)
                painter.fillPath(path, pool)

    def _paint_backdrop(self, painter, rect, *, static=False):
        if not static and self._replay is not None:
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawImage(rect, self._replay.frame)
            painter.restore()
            self._tint_surface(painter, rect)
            return
        frame = self._backdrop if static or self._painted.isNull() else self._painted
        if not frame.isNull():
            painter.save()
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            painter.drawPixmap(rect, frame)
            painter.restore()
        if not static and self._painted.isNull():
            self._tint_surface(painter, rect)

    def _paint_step(self, progress):
        if self._replay is not None:
            self._replay.advance(progress)
        else:
            self._advance_strokes(self._paint_progress, progress)
        self._paint_progress = progress
        if self.ink_margin.dragging:
            return
        self.update()
        if self.ink_edges_active:
            self.ink_margin.refresh_fringe()

    def _hold_drag_brush(self):
        if self._drawing.state() == QAbstractAnimation.State.Running:
            self._brush_paused_by_drag = True
            self._drawing.pause()

    def _resume_drag_brush(self):
        if not self._brush_paused_by_drag:
            return
        self._brush_paused_by_drag = False
        if not self._shutdown_done and self._drawing.state() == QAbstractAnimation.State.Paused:
            self._drawing.resume()

    def _next_layer(self):
        if self._pending_painting is not None and not self._paint_layers:
            self._replay = brush_motion.Playback(
                self._pending_painting, self._backdrop.toImage(), self._brush_value("brush_speed"),
                self._brush_value("brush_pause"), self._brush_value("brush_fine_speed"),
                self._brush_value("brush_sheen"), self._brush_value("brush_parallel"))
            self._pending_painting = None
            self._reset_brush_timer(self._replay.duration)
        elif self._paint_layers:
            stage, image = self._paint_layers.pop(0)
            self._paint_progress = 0.0
            self._begin_strokes(stage, self._painted, QPixmap.fromImage(image))
        else:
            self._finish_drawing()
            return
        self._drawing.start()
        if self.ink_margin.dragging:
            self._hold_drag_brush()

    def _freeze_replay(self):
        if self._replay is not None:
            self._painted = self._brush_surface(QPixmap.fromImage(self._replay.frame))
        self._pending_painting = self._replay = None

    def _finish_drawing(self):
        self._pending_painting = self._replay = None
        self._preview_requested = False
        self._paint_layers.clear()
        self._drawing.stop()
        self._painted = QPixmap()
        self._brush = QBrush()
        self.update()

    def _brush_key(self):
        return (self._cover_data_hash, self.background_style, self.brush_power,
                self._motion_mode(), self.brush_detail)

    def finish_brush(self):
        if self._cover_pixmap.isNull():
            return
        # The user may finish a preview while its worker is still rendering.
        self._paint_key = self._brush_key()
        self._finish_drawing()

    def preview_brush(self):
        if (self.options["eco"] or not self.options["draw_brush"]
                or self.background_style != "brush" or self._cover_pixmap.isNull()):
            return
        self._paint_key = None
        self._preview_requested = True
        self._refresh_backdrop_for_current_cover()

    def _set_backdrop(self, frames):
        if not frames or any(layer.isNull() for layer in frames):
            return
        target = QPixmap.fromImage(frames[-1])
        if target.isNull():
            return
        key = self._brush_key()
        draw = (key and self.background_style == "brush" and self.options["draw_brush"] and not self.options["eco"]
                and self.isVisible())
        start = draw and key != self._paint_key
        if start:
            self._drawing.stop()
            self._freeze_replay()
            if self._preview_requested and self._motion_mode() == "low":
                # A single sweep over an identical image would be invisible.
                self._painted = self._brush_surface(QPixmap.fromImage(brush_art.primer(self._cover_pixmap.toImage())))
            elif self._painted.isNull():
                self._painted = self._brush_surface(self._backdrop)
        self._preview_requested = False
        self._backdrop = target
        if self._pending_theme is not None:
            self._pool_colors = self._target_colors
            self._apply_theme(*self._pending_theme)
            self._pending_theme = None
        if start:
            self._stroke_rng = random.Random()
            self._first_vertical = self._stroke_rng.choice((False, True))
            self._pending_painting = getattr(frames, "plan", None)
            if self._pending_painting is not None:
                self._paint_layers = [(0, frames[0])]
            else:
                self._paint_layers = list(enumerate(frames, 4-len(frames)))
            self._next_layer()
        elif not draw:
            self._finish_drawing()
        elif self._replay is not None:
            self._replay.final = target.toImage()
        # A refined render for the same cover replaces the final frame
        # without restarting the brush mid-stroke.
        self._paint_key = key
        if self.flyout.isVisible():
            self.flyout.update()
        self.update()
        self.settings_panel.update()

    def _hold_backdrop(self):
        # Keep even a half-painted frame when the user skips several tracks.
        self._art_generation += 1
        self._art_pool.clear()
        self._backdrop_rebuild_timer.stop()
        self._pending_theme = None
        self._drawing.stop()
        self._freeze_replay()
        self._preview_requested = False
        self._paint_layers.clear()
        self._brush = QBrush()
        self._paint_key = None

    def _clear_art(self):
        self._cover_timeout.stop()
        self._cover_pixmap = QPixmap()
        self._cover_data_hash = self._scaled_cover_cache_key = None
        self._hold_backdrop()
        self._set_placeholder_cover()
        self._refresh_mini()

    @staticmethod
    def _square(pix, side):
        size = min(pix.width(), pix.height())
        return pix.copy((pix.width()-size)//2, (pix.height()-size)//2, size, size).scaled(
            side, side, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)

    def _render_cover(self) -> None:
        if not hasattr(self, "cover"):
            return
        if self._cover_pixmap.isNull():
            self._set_placeholder_cover()
            self._scaled_cover_cache_key = None
            return
        side = max(38, self.cover.width())
        cache_key = (self._cover_data_hash, side)
        if cache_key == self._scaled_cover_cache_key and self.cover.pixmap() is not None:
            return
        source = self._cover_pixmap
        if self._is_resizing and min(source.width(), source.height()) > 304:
            # Sample large artwork once at twice the largest displayed side.
            # Only the small intermediary changes size on each pointer tick.
            if self._resize_art is None or self._resize_art[0] != source.cacheKey():
                self._resize_art = (source.cacheKey(), self._square(source, 304))
            source = self._resize_art[1]
        self.cover.setPixmap(self._square(source, side))
        self._scaled_cover_cache_key = cache_key

    def _set_theme_from_cover(self, pixmap: QPixmap) -> None:
        if self._cover_data_hash is None:
            return
        try:
            self._art_generation += 1
            self._art_pool.clear()
            self._backdrop_rebuild_timer.stop()
            spec, _ = self._background_spec(self._cover_data_hash)
            prepared = self._background_cache.get(spec)
            # Waiting for lyrics can temporarily centre the cover. Use the
            # primed frame immediately and refine only if the layout changed.
            if prepared is None and spec[0] is not None:
                prepared = next((v for k,v in reversed(self._background_cache.items()) if k[:5] == spec[:5]), None)
                if prepared is not None:
                    self._backdrop_rebuild_timer.start(550)
            self._pending_theme = self._cover_theme(pixmap)
            if prepared is not None:
                self._set_backdrop(prepared)
            else:
                self._backdrop_rebuild_timer.start(0)
        except Exception:
            logging.exception("Could not prepare backdrop, keeping the previous frame")

    def _cover_theme(self, pixmap):
        if not self.dynamic_colors:
            return QColor("#101010"), QColor(DEFAULT_ACCENT)
        try:
            image = pixmap.toImage().convertToFormat(QImage.Format.Format_RGB32)
            image = image.scaled(32, 32, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
            buckets: dict[int, list[float]] = {}
            for y in range(image.height()):
                for x in range(image.width()):
                    color = image.pixelColor(x, y)
                    hue, saturation, value = color.hue(), color.saturation(), color.value()
                    if hue < 0 or value < 22 or value > 252 or saturation < 32:
                        continue
                    bucket = buckets.setdefault(int(hue // 15), [0.0, 0.0, 0.0])
                    bucket[0] += 1
                    bucket[1] += saturation
                    bucket[2] += value
            if buckets:
                chosen_bin, chosen = max(buckets.items(), key=lambda item: item[1][0] * (0.6 + item[1][1] / max(1.0, item[1][0]) / 255.0))
                mean_sat = chosen[1] / chosen[0]
                mean_val = chosen[2] / chosen[0]
                hue = min(359, int(chosen_bin * 15 + 7))
                # Keep the actual surface near-black, as in Yandex Music. The
                # dominant cover color is used for the ambient glow only.
                tint_sat = max(28, min(78, int(mean_sat * 0.30)))
                tint_val = max(17, min(26, int(mean_val * 0.10)))
                target_panel = QColor.fromHsv(hue, tint_sat, tint_val)
                # Pick the cover's dominant hue, then deliberately lower its
                # value and slightly mute saturation. This creates a dark
                # accent that belongs to the artwork instead of a fixed brand colour.
                accent_sat = max(108, min(188, int(mean_sat * 0.78)))
                # Cap the HSV value low enough to keep white glyphs readable
                # even for warm/yellow album palettes.
                accent_value = max(92, min(120, int(mean_val * 0.56)))
                target_accent = QColor.fromHsv(hue, accent_sat, accent_value)
            else:
                target_panel, target_accent = QColor("#101010"), QColor(DEFAULT_ACCENT)
            return target_panel, target_accent
        except Exception:
            logging.exception("Cannot sample cover palette")
            return QColor("#101010"), QColor(DEFAULT_ACCENT)

    def _apply_theme(self, panel, accent):
        self._cover_light = self._target_light
        self._panel_color = QColor(panel)
        self._accent_color = QColor(accent)
        self.lyrics_label.set_highlight(accent)
        self.source_selector.update()
        self._apply_accent_styles()
        self.update()

    def _apply_accent_styles(self) -> None:
        if not hasattr(self, "source_selector"):
            return
        style = self.stylesheet()
        if self.styleSheet() != style:
            self.setStyleSheet(style)
        self.project_btn.update()
        dialog_style = self.dialog_stylesheet()
        if self.settings_panel.styleSheet() != dialog_style:
            self.settings_panel.setStyleSheet(dialog_style)
        self.settings_panel.update()
        if hasattr(self, "play_btn"):
            self.play_btn.set_accent_color(self._accent_color)
        self._update_utility_icons()


    def panel_colors(self):
        return panel_colors(self._accent_color, self.options["panel_tint"])

    def stylesheet(self) -> str:
        surface, bright = self.panel_colors()
        accent = QColor(self._accent_color)
        accent_hover = QColor(accent).lighter(106)
        accent_pressed = QColor(accent).darker(118)
        accent_hex = accent.name()
        accent_focus_rgba = _rgba(accent_hover, 178)
        accent_pressed_rgba = _rgba(accent_pressed, 40)
        accent_active_rgba = _rgba(accent, 38)
        accent_active_hover_rgba = _rgba(accent_hover, 52)
        accent_border_rgba = _rgba(accent, 150)
        accent_border_hover_rgba = _rgba(accent_hover, 188)
        accent_subtle_selection = accent.darker(165).name()
        return f"""
        QWidget {{
            color: #f7f7f7;
            font-family: 'Segoe UI Variable', 'Segoe UI';
            font-size: 9pt;
            background: transparent;
        }}
        Overlay {{ background: transparent; }}
        QLabel#cover {{
            background: #1b1b1b;
            border: 1px solid rgba(255,255,255,26);
            border-radius: 12px;
        }}
        QLabel#trackTitle {{
            color: #ffffff;
            font-size: 10pt;
            font-weight: 700;
            padding: 0px;
        }}
        QLabel#artist {{
            color: rgba(255,255,255,158);
            font-size: 8pt;
            font-weight: 450;
        }}
        QLabel#time {{
            color: rgba(255,255,255,128);
            font-size: 7pt;
            min-width: 27px;
            font-weight: 500;
        }}
        QPushButton {{
            background: rgba(255,255,255,5);
            border: 1px solid rgba(255,255,255,0);
            border-radius: 9px;
            color: rgba(255,255,255,224);
            font-size: 9.5pt;
            font-weight: 600;
            padding: 0px;
        }}
        QPushButton:hover {{
            background: rgba(255,255,255,17);
            color: #ffffff;
            border: 1px solid rgba(255,255,255,13);
        }}
        QPushButton:pressed {{ background: rgba(255,255,255,25); }}
        QPushButton:disabled {{ color: rgba(255,255,255,62); background: transparent; }}
        /* Quiet, borderless utility buttons with soft hover surfaces. */
        QPushButton#utilityButton {{
            background: transparent;
            border: none;
            border-radius: 8px;
            padding: 0px;
        }}
        QPushButton#utilityButton:hover {{ background: rgba(255,255,255,16); border: none; }}
        QPushButton#utilityButton:pressed {{ background: {accent_pressed_rgba}; border: none; }}
        QPushButton#utilityButton:disabled {{ background: transparent; border: none; }}
        QPushButton#utilityButton[active="true"] {{ background: {accent_active_rgba}; }}
        QPushButton#utilityButton[active="true"]:hover {{ background: {accent_active_hover_rgba}; }}
        /* The pin control gets a persistent, quiet outline so its hit target
           remains visible against album-derived glass and dark backgrounds. */
        QPushButton#utilityButton[outlined="true"] {{
            background: rgba(255,255,255,8);
            border: 1px solid rgba(255,255,255,42);
            border-radius: 8px;
        }}
        QPushButton#utilityButton[outlined="true"]:hover {{
            background: rgba(255,255,255,20);
            border: 1px solid rgba(255,255,255,76);
        }}
        QPushButton#utilityButton[outlined="true"][active="true"] {{
            background: {accent_active_rgba};
            border: 1px solid {accent_border_rgba};
        }}
        QPushButton#utilityButton[outlined="true"][active="true"]:hover {{
            background: {accent_active_hover_rgba};
            border: 1px solid {accent_border_hover_rgba};
        }}
        QPushButton#utilityButton[danger="true"]:hover {{ background: rgba(235,78,78,34); }}
        QPushButton#utilityButton[danger="true"]:pressed {{ background: rgba(235,78,78,54); }}
        /* Transport controls use fixed square hit targets so 50% radius is a true circle. */
        QPushButton#transportButton {{
            background: transparent;
            border: none;
            border-radius: 10px;
            padding: 0px;
        }}
        QPushButton#transportButton:hover {{
            background: rgba(255,255,255,18);
            border: none;
        }}
        QPushButton#transportButton:pressed {{
            background: {accent_pressed_rgba};
            border: none;
        }}
        QPushButton#transportButton:disabled {{
            background: transparent;
            border: none;
        }}
        /* Play/Pause is custom-painted by CircularPlayButton to guarantee a true circle. */
        QPushButton#playButton {{ background: transparent; border: none; padding: 0px; }}
        QComboBox#sourceSelector {{ background: transparent; border: 0; }}
        QSlider::groove:horizontal {{
            height: 4px;
            background: rgba(255,255,255,38);
            border-radius: 2px;
        }}
        QSlider::sub-page:horizontal {{ background: {accent_hex}; border-radius: 2px; }}
        QSlider::handle:horizontal {{
            width: 10px;
            margin: -4px 0;
            border-radius: 5px;
            background: #ffffff;
            border: 1px solid rgba(20,20,20,95);
        }}
        QFrame#volumePanel {{ background: transparent; border: none; }}
        QFrame#volumePanel QPushButton#speaker {{
            background: transparent;
            border: none;
            padding: 0;
        }}
        QFrame#volumePanel QLabel#time {{ color: #f1f3f7; font-size: 8pt; }}
        QSlider#volumeSlider::groove:vertical {{
            width: 5px;
            background: rgba(255,255,255,48);
            border-radius: 2px;
        }}
        QSlider#volumeSlider::add-page:vertical {{ background: {bright.name()}; border-radius: 2px; }}
        QSlider#volumeSlider::handle:vertical {{
            height: 13px;
            margin: 0 -4px;
            border-radius: 6px;
            background: #ffffff;
        }}
        """

    def dialog_stylesheet(self) -> str:
        surface, bright = self.panel_colors()
        accent = bright.name()
        return f"""
        QWidget {{ background: transparent; color: #eef0f6; font-family: 'Segoe UI Variable', 'Segoe UI'; font-size: 13px; }}
        QLabel#preferencesTitle {{ font-weight: 700; font-size: 23px; color: white; }}
        QFrame#navigation {{ background: rgba(5,8,15,140); border-radius: 17px; }}
        QFrame#preferenceCard {{ background: rgba(18,21,30,166); border: 1px solid rgba(255,255,255,24); border-radius: 15px; }}
        QLabel#hint {{ color: #acb3c3; font-size: 12px; padding: 2px 0; }}
        QLabel#sectionTitle {{ color: {accent}; font-size: 15px; font-weight: 650; padding-bottom: 4px; }}
        QLabel#readout {{ background: {_rgba(bright,24)}; border-radius: 8px; color: {accent}; font-weight: 600; font-size: 12px; }}
        QSlider::groove:horizontal {{ height: 4px; background: rgba(255,255,255,42); border-radius: 2px; }}
        QSlider::sub-page:horizontal {{ background: {accent}; border-radius: 2px; }}
        QSlider::handle:horizontal {{ width: 14px; margin: -5px 0; border-radius: 7px; background: #f5f7fb; }}
        QSlider::handle:horizontal:hover, QSlider::handle:horizontal:focus {{ background: {accent}; }}
        QComboBox {{ background: rgba(255,255,255,13); padding: 6px 10px; border: 1px solid rgba(255,255,255,29); border-radius: 9px; selection-background-color: {surface.name()}; }}
        QComboBox:focus {{ border-color: {accent}; }}
        QComboBox::drop-down {{ border: 0; width: 25px; }}
        QComboBox::down-arrow {{ image: url("{(ICON_ASSET_DIR / 'chevron-down.svg').as_posix()}"); width: 12px; height: 12px; }}
        QComboBox QAbstractItemView {{ background: #20232a; selection-background-color: {surface.name()}; padding: 4px; }}
        QScrollBar:vertical {{ background: transparent; width: 7px; }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
        QScrollBar::handle:vertical {{ background: rgba(255,255,255,75); border-radius: 3px; min-height: 28px; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0px; }}
        QPushButton {{ background: rgba(255,255,255,15); border: 1px solid rgba(255,255,255,26); border-radius: 12px; padding: 8px 10px; }}
        QPushButton:hover, QPushButton:focus {{ background: rgba(255,255,255,32); border-color: {accent}; }}
        QPushButton#category {{ background: transparent; color: #bec4d0; border: none; padding: 7px 2px; font-weight: 600; }}
        QPushButton#category:hover {{ background: rgba(255,255,255,15); color: white; }}
        QPushButton#category:checked {{ background: {_rgba(bright,43)}; color: {accent}; }}
        QPushButton#windowControl {{ padding: 0; border: 0; border-radius: 16px; background: transparent; font-size: 19px; }}
        QPushButton#windowControl:hover, QPushButton#windowControl:focus {{ background: {_rgba(bright,44)}; }}
        QPushButton#done {{ background: {accent}; border: 0; color: #111620; font-weight: 700; }}
        QPushButton#done:hover {{ background: {bright.lighter(115).name()}; }}
        """

    @property
    def ink_edges_active(self):
        return self.options["ink_edges"] and not self.options["eco"]

    def _prepare_flyout(self):
        if self._shutdown_done or not self.ink_edges_active or self.flyout.isVisible():
            return
        self.flyout._place()
        self.flyout.ink_margin.prepare(self._edge_time, preload=True)

    def _step_edges(self):
        if self._edge_timer.isActive() and (
                not self.position_timer.isActive() or not self.ink_edges_active or
                not any(w.isVisible() and not w.isMinimized() for w in (self, self.flyout))):
            self._sync_edge_clock()
            return
        if self._shutdown_done or not self.ink_edges_active:
            return
        now = time.monotonic()
        elapsed = min(.15, now - self._edge_tick) if self._edge_tick is not None else 0
        self._edge_tick = now
        if not self.drop.kind or self.flyout.isVisible():
            self._edge_time += elapsed * self.options["ink_speed"] / 100
        for surface in (self, self.flyout):
            if surface.isVisible() and not surface.isMinimized() and not surface.drop.kind:
                pearl = surface is self and not self.entrance.isHidden() and self.entrance.t < .225
                surface.ink_margin.prepare(self._edge_time, preload=pearl)
                # The reveal already repaints the complete window and margin.
                if (surface is self and not self.entrance.isHidden()) or (
                        surface is self.flyout and surface.progress < 1):
                    continue
                surface.ink_margin.sync()
                if surface.ink_margin.dragging:
                    continue
                rect = surface.rect()
                dx = DEPTH + (system_flyout.HALO_MARGIN if surface is self.flyout else 0)
                surface.update(QRegion(rect) - QRegion(rect.adjusted(dx, DEPTH, -dx, -DEPTH)))

    def _paint_elapsed(self, painter, width, height, mini, bleed=0):
        """Use identical shading and seek geometry across the glass and outer ink."""
        if not self._has_track or self.current_duration <= 0:
            return
        x = width * self.progress.value() / self.progress.maximum()
        span = height + 2 * bleed
        if x > 0:
            fill = QColor(self._accent_color)
            fill.setAlpha(48 if self.progress.isSliderDown() else 31)
            elapsed = QRectF(-bleed, -bleed, x + bleed, span)
            painter.fillRect(elapsed, fill)
            painter.fillRect(elapsed, QColor(255, 255, 255, 10))
            if not mini:
                painter.fillRect(QRectF(x - 1, -bleed, 1, span), QColor(255, 255, 255, 38))
        if self.progress.isSliderDown():
            light = self._accent_color.lighter(205)
            band = QLinearGradient(x-9, 0, x+9, 0)
            for stop, opacity in ((0,0), (.5,145), (1,0)):
                light.setAlpha(opacity)
                band.setColorAt(stop, light)
            painter.fillRect(QRectF(x-9, -bleed, 18, span), band)
            painter.fillRect(QRectF(x-0.8, -bleed, 1.6, span), QColor(255,255,255,245))
        if mini and self.ink_edges_active:
            self.paint_playhead(painter, width, height, bleed=bleed)

    def paint_playhead(self, painter, width, height, *, shade=False, bleed=0):
        """Use the track clock for both the location and the moving glint."""
        if not self._has_track or self.current_duration <= 0 or height < 1:
            return
        x = width * self.progress.value() / self.progress.maximum()
        if x <= 0:
            return
        accent = self.panel_colors()[1]
        colors = self._target_colors if self.dynamic_colors and self._cover_data_hash is not None else []
        tones = []
        for color in (colors or (accent, accent)):
            if color.hsvHue() < 0 or color.saturation() < 28:
                tones.append(accent)
            else:
                tones.append(QColor.fromHsv(color.hsvHue(), min(174, max(95, color.saturation())), 255))
        if shade:
            tint = QColor(accent)
            tint.setAlpha(23)
            painter.fillRect(QRectF(-bleed, -bleed, x + bleed, height + 2 * bleed), tint)

        # The same phased gradient is sampled in both windows. Repainting on
        # hover, while paused, or during a fold never advances the animation.
        phase = (self._playhead_position / 3.8) % 1.0
        wave = height * 1.32
        top = -phase * wave
        beam = QLinearGradient(0, top, 0, top + wave)
        beam.setSpread(QLinearGradient.Spread.RepeatSpread)
        for stop, color in ((0., tones[0]), (.23, accent), (.40, tones[1]),
                            (.54, tones[1].lighter(136)), (.62, QColor(255,255,255)),
                            (.73, accent.lighter(117)), (1., tones[0])):
            beam.setColorAt(stop, color)
        painter.save()
        strength = painter.opacity()
        for span, opacity in ((19, .035), (12, .055), (7, .095), (3.8, .19), (1.55, .91)):
            painter.setOpacity(strength * opacity)
            painter.fillRect(QRectF(x - span / 2, -bleed, span, height + 2 * bleed), beam)
        painter.restore()

    def _glass_key(self):
        frame = self._backdrop if self._painted.isNull() else self._painted
        if self._replay is not None:
            frame = self._replay.frame
        return (frame.cacheKey(), self._painted.isNull(), self._replay is not None,
                self._panel_color.rgba(), self._accent_color.rgba(), self.background_opacity,
                self.ambient_glow, self._cover_light, self.dynamic_colors, self.background_style,
                tuple(c.rgba() for c in self._pool_colors))

    def _glass_for_frame(self, rect, path, ratio):
        """Share one native-resolution background between the window and its ink."""
        ink = self.ink_edges_active
        # A changing background is worth caching only if the fringe will
        # immediately reuse the same frame. The QImage/QPixmap keys track edits.
        moving = self._replay is not None or not self._painted.isNull()
        if self._is_resizing or (moving and not ink):
            self._glass_layer = None
            return None
        key = (self._glass_key(), rect.size(), ink, ratio)
        if self._glass_layer is None or self._glass_layer[0] != key:
            # Rounded surfaces use a 1 px inset. Apply their AA clip exactly
            # once, here, so cached corners have the original alpha coverage.
            layer = QPixmap(self.size() * ratio)
            if layer.isNull():
                return None
            layer.setDevicePixelRatio(ratio)
            layer.fill(Qt.GlobalColor.transparent)
            with QPainter(layer) as buf:
                if not ink:
                    buf.setRenderHint(QPainter.RenderHint.Antialiasing)
                    buf.setClipPath(path)
                self._paint_glass(buf, rect, path)
            self._glass_layer = (key, layer)
        return self._glass_layer[1]

    def _paint_glass(self, painter, rect, path):
        self._paint_backdrop(painter, rect)

        # A soft vignette keeps title and controls readable while preserving
        # the coloured brush marks around the edges of the glass surface.
        vignette = QRadialGradient(rect.width() * 0.5, rect.height() * 0.43, max(rect.width(), rect.height()) * 0.82)
        vignette.setColorAt(0.0, QColor(0, 0, 0, 0))
        vignette.setColorAt(0.66, QColor(0, 0, 0, 8))
        vignette.setColorAt(1.0, QColor(0, 0, 0, 54))
        painter.fillPath(path, vignette)

        top = QLinearGradient(0, 0, 0, max(1, rect.height()))
        top.setColorAt(0, QColor(255, 255, 255, 25))
        top.setColorAt(0.18, QColor(255, 255, 255, 7))
        top.setColorAt(0.52, QColor(255, 255, 255, 0))
        top.setColorAt(1, QColor(0, 0, 0, 17))
        painter.fillPath(path, top)

    def paintEvent(self, event) -> None:
        if self.ink_margin._capturing:
            return
        if self.ink_margin.dragging:
            # Controls/text have changed on the invisible mouse-capture
            # window. Refresh them once on the next live frame.
            self.ink_margin._drag_dirty = True
            return
        # The entrance layer clears the entire canvas behind its pearl.
        if not self.entrance.isHidden() and self.entrance.t < .225:
            return
        self._paint_samples.append(time.monotonic())
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = self.rect() if self.ink_edges_active else self.rect().adjusted(0, 0, -1, -1)
        path = silhouette(rect, self.ink_edges_active, 15)
        if self.ink_edges_active:
            # At 125/150% DPI an antialiased rectangle cuts the last physical
            # pixel twice. Only the wet mask should determine edge coverage.
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        glass = self._glass_for_frame(rect, path, painter.device().devicePixelRatioF())
        if glass is not None:
            painter.drawPixmap(0, 0, glass)
        if not self.ink_edges_active:
            painter.setClipPath(path)
        if glass is None:
            self._paint_glass(painter, rect, path)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        mini = self.compact_bar.isVisibleTo(self)
        # Extend fractional last rows to the same full pixel as the outer ink.
        self._paint_elapsed(painter, rect.width(), rect.height(), mini, bleed=int(self.ink_edges_active))
        self.impact.paint(painter)
        paint_edges(painter, self, rect, path)
        # Fade the composited backdrop once, before Qt draws child controls.
        # A nonzero alpha keeps the transparent area draggable on Windows.
        key = "mini_transparency" if mini else "player_transparency"
        if self.options[key]:
            if self.ink_edges_active:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            alpha = max(1, round(255*(100-self.options[key])/100))
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
            painter.fillRect(self.rect(), QColor(0,0,0,alpha))
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationOver)
            painter.fillPath(path, QColor(0,0,0,1))
        if mini and not self.ink_edges_active:
            # Above the translucent glass, under the cover and lyrics.
            painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
            self.paint_playhead(painter, rect.width(), rect.height())
        painter.end()

    def _make_tray(self) -> None:
        self.tray = QSystemTrayIcon(QIcon(str(ICON_ASSET_DIR / "re.ico")), self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu(self)
        self.tray_show_action = QAction(ui_text("Показать оверлей"), self)
        self.tray_show_action.triggered.connect(self._show_overlay)
        self.tray_click_action = QAction(ui_text("Пропускать клики сквозь оверлей"), self)
        self.tray_click_action.setCheckable(True)
        self.tray_click_action.setChecked(self.click_through)
        self.tray_click_action.triggered.connect(self.set_click_through)
        self.tray_osd_action = QAction(flyout_label(), self)
        self.tray_osd_action.setCheckable(True)
        self.tray_osd_action.setChecked(self.osd_enabled)
        self.tray_osd_action.setEnabled(win_osd.supported())
        self.tray_osd_action.triggered.connect(self.set_osd_enabled)
        self.tray_hide_action = QAction(ui_text("Скрыть"), self)
        self.tray_hide_action.triggered.connect(self._dismiss)
        self.tray_settings_action = QAction(ui_text("Настройки"), self)
        self.tray_settings_action.triggered.connect(lambda: self.open_settings(True))
        self.tray_report_action = QAction(ui_text("Сообщить об ошибке"), self)
        self.tray_report_action.triggered.connect(self.open_report)
        quit_action = QAction(ui_text("Выход"), self)
        quit_action.triggered.connect(self.quit_app)
        for action in (self.tray_show_action, self.tray_click_action, self.tray_osd_action, self.tray_hide_action, self.tray_settings_action):
            menu.addAction(action)
        if win_osd.is_windows_11():
            self.tray_flyout_now_action = QAction(ui_text("Показать панель сейчас"), self)
            self.tray_flyout_now_action.triggered.connect(lambda: self.flyout.preview())
            menu.insertAction(self.tray_hide_action, self.tray_flyout_now_action)
        menu.addAction(self.tray_report_action)
        menu.addSeparator()
        menu.addAction(quit_action)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self._show_overlay() if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

    def _refresh_mini(self):
        if self._idle_geometry is None:
            return
        self._sync_mini_lines()

    def _align_cover(self):
        slot = self.mini_cover if self._idle_geometry is not None else self.cover_slot
        self._place_cover(slot.mapTo(self, QPoint()), slot.width())

    def _place_cover(self, pos, side):
        changed = side != self.cover.width()
        self.cover.setGeometry(pos.x(), pos.y(), side, side)
        if changed:
            self._render_cover()

    def _sync_mini_lines(self):
        # Keep both endpoints stable until the drop finishes.
        # Read the latest lyrics once the real mini widgets are visible again.
        if self._idle_geometry is None or self._folding:
            return
        panel = self.lyrics_label
        index = panel._target_index
        enabled = bool(self.lyrics_enabled and self._lyrics_open and self._lyrics_lines
                       and index is not None and index < len(self._lyrics_lines))
        state = (enabled, index, panel._dots, panel._cue_row, panel._highlight.rgba(), self._lyrics_signature)
        target = QSize(378, 116) if enabled else QSize(320, 76)
        if not self._unfolding:
            self._mini_target = target
            if self.root_layout.isEnabled() and (self.size() != target or self.minimumSize() != target
                                                  or self.maximumSize() != target):
                # Lyrics can arrive after the mini player is already visible.
                # A resize is not a drag. Keep the saved full-size position.
                here = self.pos()
                origin = self._resize_origin(here, self.size(), target, here)
                self.setFixedSize(target)
                self.move(origin)
                self._clamp_position_to_screens()
                self._mini_origin += self.pos() - here
        word = panel._word if enabled and panel._word and panel._word[0] == index else None
        self.mini_lyrics.set_word(word)
        if state == self._mini_state:
            return
        previous = self._mini_state
        self._mini_state = state
        self.mini_lyrics.setVisible(enabled)
        if not enabled:
            self.mini_lyrics.clear()
        for dest, src in ((self.mini_title, self.title_label), (self.mini_artist, self.artist_label)):
            dest.setText(dest.fontMetrics().elidedText(src.text(), Qt.TextElideMode.ElideRight, target.width()-90))
        if not enabled:
            return
        rows = self._lyrics_lines
        active = 0
        if panel._dots or index < 0:
            cue = "• " * (panel._dots-1) + "•" if panel._dots else str(-index)
            upcoming = panel._cue_row if index < 0 else index+1
            texts = (cue, rows[upcoming][1] if upcoming < len(rows) else "")
        elif index == panel._cue_row and index == len(rows)-1:
            texts = (rows[index][1], "")
        elif index+1 < len(rows):
            texts = (rows[index][1], rows[index+1][1])
        else:
            texts = (rows[index-1][1] if index else "", rows[index][1])
            active = 1
        animated = (previous is not None and previous[0] and previous[-1] == self._lyrics_signature
                    and not self.options["eco"] and (abs(previous[1]-index) <= 1
                        or (previous[1] == -1 and index == panel._cue_row)))
        self.mini_lyrics.display(texts, active, panel._highlight, animated)

    def mouseDoubleClickEvent(self, event):
        if self._idle_geometry is not None and event.button() == Qt.MouseButton.LeftButton:
            self._restore_idle()
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def leaveEvent(self, event):
        self._last_interaction = time.monotonic()
        super().leaveEvent(event)

    def _poll_idle(self):
        if self._idle_geometry is not None or self.drop.kind:
            return
        if (not self.options["idle_compact"] or not self.isVisible() or not self._has_track
                or self._settings_open or (self.report_dialog is not None and not self.report_dialog.isMinimized())
                or self.click_through or self.source_selector.expanded
                or self._is_resizing or self.drag_origin is not None or self.progress.isSliderDown()
                or self.volume_slider.isSliderDown() or self.frameGeometry().contains(QCursor.pos())):
            self._last_interaction = time.monotonic()
            return
        if time.monotonic()-self._last_interaction < self.options["idle_delay"]:
            return
        self._enter_mini()

    def _resize_origin(self, pos, old_size, new_size, fallback):
        """Keep each magnetized edge on the same monitor's usable desktop."""
        current = QRect(pos, old_size)
        screen = QApplication.screenAt(current.center()) or self.screen()
        if screen is None:
            return QPoint(fallback)
        area = screen.availableGeometry()
        left, top = area.left(), area.top()
        right = max(left, area.right() + 1 - new_size.width())
        bottom = max(top, area.bottom() + 1 - new_size.height())
        x, y = fallback.x(), fallback.y()
        if self.options["snap_edges"]:
            # Allow for Qt rounding a logical pixel on a scaled display.
            if abs(current.left() - left) <= 1:
                x = left
            elif abs(current.right() - area.right()) <= 1:
                x = right
            if abs(current.top() - top) <= 1:
                y = top
            elif abs(current.bottom() - area.bottom()) <= 1:
                y = bottom
        return QPoint(max(left, min(right, x)), max(top, min(bottom, y)))

    def _restored_origin(self):
        # Re-evaluate the edges if the user moved the mini player, including
        # dragging it to a different display. Otherwise invert the same fold.
        if self.pos() == self._mini_origin:
            return QPoint(self._fold_origin)
        fallback = self._fold_origin + (self.pos() - self._mini_origin)
        return self._resize_origin(self.pos(), self.size(), self._idle_geometry.size(), fallback)

    def _enter_mini(self):
        if self._idle_geometry is not None or self._is_resizing or self.drop.kind:
            return
        self.record_event("mini")
        self._cancel_drag()
        self.entrance.finish()
        self.progress.cancel()
        self.source_selector.hidePopup()
        self._collapse_volume(force=True)
        if not self.options["eco"] and self.isVisible():
            # Save the exact displayed frame before the layout changes slots.
            self.drop.capture()
        self._mini_state = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)
        self._layout_debounce.stop()
        self.root_layout.activate()
        self.body_widget.layout().activate()
        self._idle_geometry = self.geometry()
        self._full_cover = QRect(self.cover_slot.mapTo(self, QPoint()), self.cover_slot.size())
        self._full_widgets = (self.header_widget, self.body_widget, self.progress_widget,
                              self.resize_grip, self.source_selector, self.volume_widget)
        self.root_layout.setEnabled(False)
        self.setMinimumSize(320, 76)
        self._refresh_mini()
        self.compact_bar.show()
        self.compact_bar.setGeometry(10,8,self._mini_target.width()-20,self._mini_target.height()-15)
        self.compact_bar.layout().activate()
        self._fold_origin = self.pos()
        pivot = self._fold_origin + self._full_cover.center() - self._mini_center()
        self._mini_origin = self._resize_origin(self._fold_origin, self._idle_geometry.size(),
                                                self._mini_target, pivot)
        self.compact_bar.hide()
        self._begin_fold(False)

    def _mini_center(self):
        return self.mini_cover.mapTo(self.compact_bar, self.mini_cover.rect().center()) + QPoint(10,8)

    def _begin_fold(self, reverse):
        self._unfolding = reverse
        self._fold_compact = reverse
        self._folding = True
        self._fold.setDirection(QAbstractAnimation.Direction.Backward if reverse else
                                QAbstractAnimation.Direction.Forward)
        if self.options["eco"] or not self.isVisible():
            self._finish_fold()
            return
        target = (QRect(self._fold_origin, self._idle_geometry.size()) if reverse
                  else QRect(self._mini_origin, self._mini_target))
        self.drop.start("unfold" if reverse else "fold",destination=target)
        self._fold.start()

    def _switch_fold_layout(self, compact):
        if self._fold_compact == compact:
            return
        self._fold_compact = compact
        self.compact_bar.setVisible(compact)
        for widget in self._full_widgets:
            widget.setVisible(not compact)
        if compact:
            self.setGeometry(QRect(self._mini_origin, self._mini_target))
            self.compact_bar.setGeometry(10,8,self.width()-20,self.height()-15)
            self.compact_bar.layout().activate()
            self._align_cover()
        else:
            size = self._idle_geometry.size()
            self.setGeometry(QRect(self._fold_origin, size))
            self._apply_responsive_layout(render_size=size)
            for index in range(self.root_layout.count()):
                nested = self.root_layout.itemAt(index).layout()
                if nested is not None:
                    nested.invalidate()
            self.root_layout.invalidate()
            self.root_layout.setGeometry(QRect(QPoint(), size))
            self.body_widget.layout().activate()
            self._full_cover = QRect(self.cover_slot.mapTo(self, QPoint()), self.cover_slot.size())
            self._place_cover(self._full_cover.topLeft(),self._full_cover.width())
            self._place_volume(0.)
            self.volume_widget.raise_()
            self.source_selector.raise_()
        self.cover.raise_()
        self._clamp_position_to_screens()

    def _fold_frame(self, amount):
        if not self._folding or self.drop.kind not in ("fold", "unfold"):
            return
        # The real widget changes size only once, behind an opaque pearl.
        compact = amount >= .5
        if compact != self._fold_compact:
            self._switch_fold_layout(compact)
            self.drop.capture()
        self.drop.step(1-amount if self.drop.kind=="unfold" else amount)

    def _finish_fold(self):
        if not self._folding:
            return
        self._fold.stop()
        self._switch_fold_layout(not self._unfolding)
        self._folding = False
        if self._unfolding:
            self._unfolding = False
            self._idle_geometry = None
            self.mini_lyrics.clear()
            self.setMinimumSize(560, 196)
            self.root_layout.setEnabled(True)
            self._update_body_layout()
            self._refresh_app_volume_state()
            self.unsetCursor()
        else:
            self.root_layout.setEnabled(True)
            self.setFixedSize(self._mini_target)
            self._mini_state = None
            self._sync_mini_lines()
        self.root_layout.invalidate()
        self.root_layout.activate()
        self._align_cover()
        self._clamp_position_to_screens()
        self.drop.release()

    def _restore_idle(self):
        self._last_interaction = time.monotonic()
        if self._idle_geometry is None or self._unfolding:
            return
        self.record_event("restore")
        self._cancel_drag()
        if self._folding:
            self._unfolding = True
            self._fold.setDirection(QAbstractAnimation.Direction.Backward)
            if self._fold.currentTime()==0 or not self.isVisible():
                self._finish_fold()
            return
        self._fold_origin = self._restored_origin()
        self._mini_origin = self.pos()
        self.root_layout.setEnabled(False)
        self.setMaximumSize(1200, 680)
        self._begin_fold(True)

    def showEvent(self, event):
        super().showEvent(event)
        if self.entrance.isHidden() and self.entrance._opacity is not None:
            self.entrance._restore_opacity()
        self._sync_edge_clock()
        self._last_interaction = time.monotonic()
        self._refresh_app_volume_state()


    def hideEvent(self, event):
        if hasattr(self, "entrance"):
            self._cancel_drag()
            self.impact.stop()
            self.entrance.finish()
            self._finish_fold()
            closing = self.drop.kind == "close"
            self.drop.release()
            if closing and not self._shutdown_done:
                self.entrance.park()
        self._glass_layer = None
        super().hideEvent(event)
        self._sync_edge_clock()

    def _dismiss(self, quit_app=False):
        if self.drop.kind=="close":
            return
        self._cancel_drag()
        self._finish_fold()
        finish = self._quit_now if quit_app else self.hide
        if self.options["eco"] or not self.isVisible() or self.isMinimized():
            finish()
            return
        self.source_selector.hidePopup()
        self.drop.start("close", done=finish, opacity=self.entrance._opacity)
        self.entrance.finish()
        self.setWindowOpacity(0.)

    def _show_overlay(self) -> None:
        if self.drop.kind=="close":
            self.drop.reverse()
            return
        opening = not self.isVisible() or self.isMinimized()
        self._restore_idle()
        if opening:
            self.entrance.begin()
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self.settings_panel.keep_above_player()

    def _update_source_selector(self, sources: list[dict], selected_id: str, active_id: str) -> None:
        if not hasattr(self, "source_selector"):
            return
        selected_id = str(selected_id or "auto")
        desired = [(ui_text("Автоматический выбор"), "auto")]
        seen = {"auto"}
        for item in sources:
            source_id = str(item.get("id") or "")
            label = str(item.get("label") or ui_text("Медиаплеер"))
            if source_id and source_id not in seen:
                desired.append((label, source_id))
                seen.add(source_id)
        self.settings_panel.update_sources(desired[1:])
        if selected_id not in seen:
            desired.append((ui_text("Источник не найден"), selected_id))

        current_items = [(self.source_selector.itemText(i), self.source_selector.itemData(i))
                         for i in range(self.source_selector.count())]
        if current_items != desired:
            self.source_selector.blockSignals(True)
            self.source_selector.clear()
            for label, source_id in desired:
                self.source_selector.addItem(label, source_id)
            self.source_selector.blockSignals(False)
        index = self.source_selector.findData(selected_id)
        if index >= 0 and self.source_selector.currentIndex() != index:
            self.source_selector.blockSignals(True)
            self.source_selector.setCurrentIndex(index)
            self.source_selector.blockSignals(False)
        if self.source_selector.expanded and current_items != desired:
            self.source_selector._position(self.source_selector._amount)
        active_label = next((str(item.get("label") or "") for item in sources if item.get("id") == active_id), "")
        if self.source_selector.active_label != active_label:
            self.source_selector.active_label = active_label
            self.source_selector.update()
        if active_label:
            self.source_selector.setToolTip(ui_text("Активный источник: {active_label}. Нажми, чтобы переключить плеер.").format(active_label=active_label))
        else:
            self.source_selector.setToolTip(ui_text("Выбери обнаруженный медиаплеер или режим автоматического выбора активной медиасессии."))

    def _set_source_status(self, playing: bool, available: bool = True) -> None:
        """Reflect media activity through the source pill itself; no separate logo/status dot."""
        if not hasattr(self, "source_selector"):
            return
        status = "playing" if available and playing else ("available" if available else "idle")
        if status == getattr(self, "_source_status", None):
            return
        self._source_status = status
        self.source_selector.setProperty("status", status)
        style = self.source_selector.style()
        style.unpolish(self.source_selector)
        style.polish(self.source_selector)
        self.source_selector.update()

    def set_priority(self, source):
        self.preferred_source = source or ""
        self.settings.setValue("preferred_source", self.preferred_source)
        self.worker.submit("priority", self.preferred_source)

    def _on_source_selected(self, index: int) -> None:
        if index < 0:
            return
        source_id = str(self.source_selector.itemData(index) or "auto")
        if source_id == self.selected_source_id:
            return
        self.selected_source_id = source_id
        self._optimistic_play_state = None
        self._optimistic_play_deadline = 0.0
        self.settings.setValue("selected_source_id", source_id)
        self.progress.cancel()
        self.worker.submit("select_source", source_id)
        self._disable_volume()
        if hasattr(self, "audio_worker") and self.audio_worker.isRunning():
            self.audio_worker.submit("refresh", [])
        self._last_audio_refresh = 0.0
        self._volume_poll_ticks = 14
        self.title_label.setText(ui_text("Переключение источника…"))
        self.artist_label.setText(self.source_selector.currentText())
        self._set_source_status(False, True)

    def _receive_cover(self, key: tuple, image: QImage) -> None:
        if self._shutdown_done or not self._track_signature or key != self._track_signature[:4]:
            return
        if image.isNull():
            return
        fingerprint = self._cached_art_id(image)
        if self._cover_data_hash == fingerprint:
            return
        self.record_event("cover")
        logging.info("Cover ready (%dx%d)", image.width(), image.height())
        self._cover_timeout.stop()
        self._cover_data_hash = fingerprint
        self._cover_pixmap = QPixmap.fromImage(image)
        self._scaled_cover_cache_key = None
        sample = image.scaled(8, 8, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
        colors = [sample.pixelColor(x,y) for x in range(8) for y in range(8)]
        light = sorted((.213*c.red()+.715*c.green()+.072*c.blue())/255 for c in colors)
        self._target_light = max(0.0, min(1.0, (light[48]-0.45)*2.1))
        self._target_colors = [max(colors[k:k+32], key=lambda c: c.saturation()+c.value()).lighter(118)
                             for k in (0,32)]
        self._render_cover()
        self._refresh_mini()
        self._set_theme_from_cover(self._cover_pixmap)
        if self.flyout.isVisible():
            self.flyout.update()

    def on_media_update(self, data: dict) -> None:
        if self._shutdown_done:
            return
        # A queued poll from the previous source can arrive after a click.
        if data.get("selected_source_id", self.selected_source_id) != self.selected_source_id:
            return
        self._capabilities = data
        self._update_source_selector(
            data.get("sources") or [],
            self.selected_source_id,
            data.get("active_source_id", ""),
        )
        if not data.get("available"):
            self.progress.cancel()
            had_track = self._has_track or bool(self.current_app_id) or not self._cover_pixmap.isNull()
            previous_app_id = self.current_app_id
            self._has_track = False
            if self._song_key:
                self._cancel_lookup()
                self._song_key = ""
                self._song_shift = 0
                self.settings_panel.refresh_song()
            self._track_signature = None
            self._lyrics_signature = None
            self._last_reported_position = None
            self._position_anchor = 0.0
            self._position_anchor_time = time.monotonic()
            self._was_playing = False
            self._optimistic_play_state = None
            self._optimistic_play_deadline = 0.0
            self.current_app_id = ""
            if previous_app_id and hasattr(self, "audio_worker") and self.audio_worker.isRunning():
                self._last_audio_refresh = time.monotonic()
                self.audio_worker.submit("refresh", [])
            self.title_label.setText(ui_text("Источник не найден") if self.selected_source_id != "auto" else ui_text("Ожидание музыки…"))
            self.artist_label.setText(ui_text("Выбери другой источник") if self.selected_source_id != "auto" else ui_text("Запусти медиаплеер"))
            self._update_transport_icons(False)
            self.progress.setEnabled(False)
            self.current_duration = 0
            self._set_source_status(False, False)
            if had_track:
                self.record_event("media_lost")
                self._clear_art()
                self._lyrics_lines = []
                self._lyrics_source = ""
                self.lyrics_label.clearContent()
                self._update_body_layout()
                self._refresh_mini()
            self._audio_sessions = []
            self._disable_volume()
            self.update_position_display()
            self.flyout.media(data)
            return

        if not self._has_track:
            self._last_interaction = time.monotonic()
        self._has_track = True
        title = data.get("title") or ui_text("Без названия")
        artist = data.get("artist") or ui_text("Неизвестный исполнитель")
        album = data.get("album") or ""
        self.title_label.setText(title)
        self.artist_label.setText(artist)
        previous_app_id = self.current_app_id
        self.current_app_id = data.get("app_id", "")
        if self.current_app_id != previous_app_id:
            self.record_event("source")
            self._disable_volume()
            self._last_audio_refresh = 0.0
            self._volume_poll_ticks = 14
            QTimer.singleShot(0, lambda: self._refresh_app_volume_state(force=True))
        reported_playing = bool(data.get("playing"))
        now = time.monotonic()
        optimistic = self._optimistic_play_state
        if optimistic is not None:
            if reported_playing == optimistic:
                # Windows confirmed the immediate visual state.
                self._optimistic_play_state = None
                playing = reported_playing
            elif now < self._optimistic_play_deadline:
                # Ignore a stale poll that raced with the command just sent.
                playing = optimistic
            else:
                # The media session did not accept the command; reconcile to reality.
                self._optimistic_play_state = None
                playing = reported_playing
        else:
            playing = reported_playing

        duration = max(0.0, float(data.get("duration") or 0))
        position = max(0.0, float(data.get("position") or 0))
        new_signature = (title, artist, album, data.get("app_id", ""), round(duration, 2))
        # A player may briefly omit the duration or round it differently
        # between polls. Keep the existing lyrics and pending request then.
        previous = self._track_signature
        if previous and previous[:4] == new_signature[:4]:
            # Some sessions clear both timeline fields when paused. Retain
            # this song's last position until a new timeline is available.
            if not playing and not duration and previous[4]:
                duration = self.current_duration or previous[4]
                if not position:
                    position = self.current_position()
            if not duration or (previous[4] and abs(duration - previous[4]) < 1.0):
                new_signature = previous
        track_changed = new_signature != self._track_signature
        if not previous or new_signature[:4] != previous[:4]:
            self.record_event("track")
            logging.info("Track changed, pending lyrics requests: %d", len(self._lyrics_workers))
            # Keep the old image until its replacement arrives, but never
            # leave unrelated artwork on a track without a thumbnail.
            self._hold_backdrop()
            self._cover_data_hash = None
            self._cover_timeout.start(1700)
            self._mini_state = None

        try:
            rate = max(0.1, min(4.0, float(data.get("playback_rate") or 1.0)))
        except (TypeError, ValueError):
            rate = 1.0

        # GSMTC reports a sample, often taken only once at track start.
        # Project it once, then use the monotonic clock until a new sample.
        stamp = data.get("timeline_stamp")
        first = track_changed or self._last_reported_position is None
        fresh = stamp is not None and stamp != self._last_timeline_stamp
        moved = not first and abs(position - self._last_reported_position) >= 0.30
        if first:
            self.progress.cancel()
            self._seek_pending_until = 0.0
        if first or ((fresh or moved) and now >= self._seek_pending_until):
            anchor = position
            if reported_playing and playing and stamp is not None and (first or fresh):
                age = time.time() - stamp
                projected = position + age * rate
                # Ignore future timestamps and samples older than the track.
                if 0 <= age and stamp > 0 and projected <= (duration or 86400):
                    anchor = projected
        else:
            anchor = self.current_position()
        self._position_anchor = anchor
        self._position_anchor_time = now
        self._last_reported_position = position
        self._last_timeline_stamp = stamp
        self._track_signature = new_signature
        self.current_duration = duration
        if playing != self._was_playing:
            self.record_event("playback_start" if playing else "playback_pause")
        self._was_playing = playing
        self._playback_rate = rate

        self.progress.setEnabled(bool(data.get("can_seek")) and duration > 0)
        self.prev_btn.setEnabled(bool(data.get("can_previous", True)))
        self.next_btn.setEnabled(bool(data.get("can_next", True)))
        self._update_transport_icons(playing)
        self._set_source_status(playing, True)
        # A cache hit draws immediately. Use this track's clock, not the old one.
        if track_changed:
            self._load_track_lyrics(new_signature, title, artist, album, duration)
        self.update_position_display()
        self.flyout.media(data)

    def current_position(self) -> float:
        if not self._has_track:
            return 0.0
        position = self._position_anchor
        if self._was_playing:
            position += max(0.0, time.monotonic() - self._position_anchor_time) * self._playback_rate
        if self.current_duration > 0:
            position = min(self.current_duration, position)
        return max(0.0, position)

    def update_position_display(self) -> None:
        position = self.current_position()
        previous = self.progress.value()
        if not self.progress.isSliderDown():
            if self.current_duration > 0:
                self.progress.setValue(int(max(0.0, min(1.0, position / self.current_duration)) * self.progress.maximum()))
            else:
                self.progress.setValue(0)
        if self._playhead_position != position:
            self._playhead_position = position
            # The mini-player and flyout glow can move between slider ticks.
            if self.current_duration > 0 and self.progress.value() == previous:
                self.progress.refresh_beam()
        self._update_lyrics_line(position)
        if not self._is_resizing:
            self._volume_poll_ticks += 1
            # Keep volume polling near its previous ~3 s cadence even though
            # the visual playback timer now ticks every 50 ms.
            if self._volume_poll_ticks >= (20 if self.options["eco"] else 60):
                self._volume_poll_ticks = 0
                self._refresh_app_volume_state()

    @staticmethod
    def _format_time(seconds: float) -> str:
        seconds = max(0, int(seconds))
        return f"{seconds // 60}:{seconds % 60:02d}"

    def seek_to_position(self) -> None:
        if self.current_duration > 0:
            self.record_event("seek")
            seconds = self.current_duration * self.progress.value() / self.progress.maximum()
            self._position_anchor = seconds
            self._position_anchor_time = time.monotonic()
            self._seek_pending_until = self._position_anchor_time + 2.5
            self.worker.submit("seek", seconds)

    # ---------------- Per-application volume (Pycaw) ----------------

    def _target_process_names(self) -> set[str]:
        app_id = (self.current_app_id or "").lower()
        names: set[str] = set()
        aliases = {
            "yandex": {"yandex.exe", "yandexmusic.exe", "yandex.music.exe", "yandexmusicapp.exe"},
            "spotify": {"spotify.exe"},
            "chrome": {"chrome.exe"},
            "msedge": {"msedge.exe"},
            "edge": {"msedge.exe"},
            "firefox": {"firefox.exe"},
            "opera": {"opera.exe", "opera_gx.exe"},
            "brave": {"brave.exe"},
            "vivaldi": {"vivaldi.exe"},
            "vlc": {"vlc.exe"},
            "foobar": {"foobar2000.exe"},
            "musicbee": {"musicbee.exe"},
            "aimp": {"aimp.exe"},
            "winamp": {"winamp.exe"},
            "potplayer": {"potplayer.exe"},
            "mpc-hc": {"mpc-hc.exe", "mpc-hc64.exe"},
            "tidal": {"tidal.exe"},
            "deezer": {"deezer.exe"},
            "applemusic": {"applemusic.exe", "music.exe"},
            "itunes": {"itunes.exe"},
            "plex": {"plex.exe"},
            "kodi": {"kodi.exe"},
            "amazonmusic": {"amazon music.exe", "amazonmusic.exe"},
            "windowsmediaplayer": {"wmplayer.exe", "music.ui.exe"},
            "zune": {"wmplayer.exe", "music.ui.exe"},
        }
        for token, candidates in aliases.items():
            if token in app_id:
                names.update(candidates)
        # AUMIDs are not guaranteed to match the executable name. Try both
        # the application ID and package-name leaf as best-effort process
        # candidates; volume control is optional when no matching audio
        # session can be resolved, while transport controls still work.
        for part in reversed(app_id.split("!")):
            candidate = os.path.basename(part.replace("\\", "/")).strip()
            candidate = re.sub(r"_[a-z0-9]{8,}$", "", candidate, flags=re.IGNORECASE)
            candidate = re.sub(r"(?i)\.exe$", "", candidate)
            if not candidate or candidate.casefold() in {"app", "application", "default", "shell"}:
                continue
            leaf = candidate.rsplit(".", 1)[-1].strip()
            if leaf and leaf.casefold() not in {"app", "application", "default", "shell"}:
                names.add(leaf + ".exe")
            if candidate and "." not in candidate:
                names.add(candidate + ".exe")
        return names

    def eventFilter(self, watched, event) -> bool:
        kind = event.type()
        if (kind in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show)
                and watched in (self.body_widget, self.cover_slot, self.compact_bar, self.mini_cover)
                and self.root_layout.isEnabled()):
            self._align_cover()
        if (watched is self.body_widget
                and kind in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show)):
            self.source_selector.clip_underlying_content()
        if watched is getattr(self, "volume_widget", None):
            if kind == QEvent.Type.Enter:
                self._volume_hide_timer.stop()
                if self._audio_available:
                    self._expand_volume()
            elif kind == QEvent.Type.Leave:
                self._volume_hide_timer.start()
        elif watched is getattr(self, "volume_anchor", None) or watched is getattr(self, "progress_widget", None):
            if kind == QEvent.Type.Hide:
                self._collapse_volume(force=True)
                self.volume_widget.hide()
            elif kind in (QEvent.Type.Move, QEvent.Type.Resize, QEvent.Type.Show):
                self._place_volume(self._volume_fraction)
                if kind == QEvent.Type.Show:
                    self.volume_widget.setVisible(self.volume_anchor.isVisible())
        return super().eventFilter(watched, event)

    def _place_volume(self, fraction: float) -> None:
        self._volume_fraction = float(fraction)
        top = self.volume_anchor.mapTo(self, QPoint(14, 0))
        if self.lyrics_label.isHidden():
            size = self._idle_geometry.size() if self._unfolding else self.size()
            top = QPoint(size.width()-24, size.height()-53)
        height = min(148, max(64, top.y() - self.header_widget.geometry().bottom() - 6))
        # Reserve one stable footprint for the glass. Expanding the slider
        # must not invalidate every ink strip at each animation step.
        self._volume_ink_rect = (top.x() - 20, top.y() - height, 40, height + 28)
        visible = round(height * fraction)
        width = 28 + 2 * round(6 * fraction)
        self.volume_widget.setGeometry(top.x() - width // 2, top.y() - visible, width, visible + 28)
        self.volume_mute_btn.setGeometry(width // 2 - 13, visible + 1, 26, 26)
        self.volume_popup.setGeometry(0, 0, width, visible)
        # Move the readout with the rounded cap, then grow the track below
        # it. Fade the contents in only once the label fits inside the cap.
        self.volume_panel.setGeometry((width - 40) // 2, 0, 40, max(64, visible))
        opacity = max(0., (visible - 22) / (height - 22))
        self._volume_fade.setOpacity(opacity * opacity * (3. - 2. * opacity))
        self.volume_widget.update()

    def _animate_volume(self, expand):
        # Reverse the current motion without resetting the panel height. Repeated
        # audio-state notifications must not restart the hover animation.
        direction = QAbstractAnimation.Direction.Forward if expand else QAbstractAnimation.Direction.Backward
        self._volume_motion.setDirection(direction)
        if self._volume_motion.state() != QAbstractAnimation.State.Running:
            if self._volume_fraction != float(expand):
                self._volume_motion.start()
            elif not expand:
                self.volume_popup.hide()

    def _volume_motion_finished(self):
        if self._volume_fraction == 0.:
            self.volume_popup.hide()

    def _expand_volume(self) -> None:
        if self._idle_geometry is not None or self._shutdown_done:
            return
        self._volume_hide_timer.stop()
        if self.volume_popup.isHidden():
            self._place_volume(0.)
            self.volume_popup.show()
            self.volume_widget.raise_()
        self._animate_volume(True)

    def _collapse_volume(self, force: bool = False) -> None:
        if not force and (self.volume_slider.isSliderDown() or self.volume_widget.underMouse()
                          or self.volume_popup.underMouse()):
            return
        self._volume_hide_timer.stop()
        if force:
            # There is no visible panel to animate when hiding the window,
            # folding it, or losing the audio session.
            self._volume_motion.stop()
            self._volume_motion.setCurrentTime(0)
            self._place_volume(0.)
            self.volume_popup.hide()
        else:
            self._animate_volume(False)

    def _disable_volume(self) -> None:
        self._audio_available = False
        self._volume_debounce_timer.stop()
        self.volume_mute_btn.setEnabled(False)
        self.volume_mute_btn.setToolTip(ui_text("Громкость выбранного плеера недоступна"))
        self._collapse_volume(force=True)

    def _refresh_app_volume_state(self, force: bool = False) -> None:
        """Request a background audio-session refresh; never call COM on the GUI thread."""
        if self._is_resizing or self.volume_slider.isSliderDown():
            return
        now = time.monotonic()
        if not force and (not self.isVisible() or self.isMinimized() or self._idle_geometry is not None
                          or not self.current_app_id or now - self._last_audio_refresh < 2.8):
            return
        self._last_audio_refresh = now
        if hasattr(self, "audio_worker") and self.audio_worker.isRunning():
            self.audio_worker.submit("refresh", sorted(self._target_process_names()))

    def _on_audio_state(self, data: dict) -> None:
        # Ignore late results belonging to the source that was selected before a switch.
        expected = sorted(self._target_process_names())
        if data.get("target_names") is not None and data.get("target_names") != expected:
            return
        if not data.get("available"):
            if data.get("error"):
                self.record_event("audio_error")
            self._disable_volume()
            return

        if self.volume_slider.isSliderDown() or self._volume_debounce_timer.isActive():
            return
        self._audio_available = True
        value = int(data.get("value", 0))
        self._muted = bool(data.get("muted", False))
        self.volume_slider.blockSignals(True)
        self.volume_slider.setValue(max(0, min(100, value)))
        self.volume_slider.blockSignals(False)
        self.volume_mute_btn.setEnabled(True)
        self.volume_mute_btn.setToolTip(ui_text("Включить звук") if self._muted else ui_text("Выключить звук"))
        if self.volume_widget.underMouse() and self.volume_widget.isVisible():
            self._expand_volume()
        self._update_utility_icons()
        self.volume_label.setText(f"{value}%")

    def set_app_volume(self, value: int) -> None:
        if self._syncing_volume:
            return
        self._pending_volume_value = int(value)
        self._muted = False
        self.volume_label.setText(f"{value}%")
        self._update_utility_icons()
        # Coalesce rapid slider changes so the audio thread never builds a backlog.
        self._volume_debounce_timer.start()

    def _send_app_volume(self) -> None:
        if hasattr(self, "audio_worker") and self.audio_worker.isRunning() and self._audio_available:
            self.record_event("volume")
            self.audio_worker.submit("set_volume", self._pending_volume_value)

    def toggle_app_mute(self) -> None:
        if self._volume_debounce_timer.isActive():
            self._volume_debounce_timer.stop()
            self._send_app_volume()
        if hasattr(self, "audio_worker") and self.audio_worker.isRunning() and self._audio_available:
            self.record_event("volume")
            self.audio_worker.submit("toggle_mute")

    # ------------------------------- Lyrics -----------------------------------

    @staticmethod
    def _timed_rows(rows: Any) -> list[tuple[float, str]]:
        """Check both cached and newly received rows before using them."""
        lines = []
        for row in rows if isinstance(rows, list) else []:
            if not isinstance(row, (tuple, list)) or len(row) < 2 or not isinstance(row[1], str):
                continue
            try:
                stamp = float(row[0])
            except (TypeError, ValueError, OverflowError):
                continue
            text = row[1].strip()
            if math.isfinite(stamp) and stamp >= 0 and text:
                lines.append((stamp, text))
        lines.sort(key=lambda item: item[0])
        return lines if len(lines) >= 2 else []

    def _cancel_lookup(self):
        self._request_id += 1
        self._lookup_delay.stop()
        for worker in self._lyrics_workers:
            worker.requestInterruption()

    def _load_track_lyrics(self, signature, title, artist, album, duration):
        self._cancel_lookup()
        sig = "|".join(str(item) for item in signature)
        self._lyrics_signature = sig
        # Share the same recording across players, keeping versions distinct.
        identity = [str(x).strip().casefold() for x in (title, artist, album)]
        self._song_key = ArtworkHistory.identity(identity + [round(duration)]).hex()
        self._song_shift = max(-5000, min(5000, self.settings.value(
            "sync/"+self._song_key, 0, type=int)))
        self._pending_track = dict(signature=sig, title=title, artist=artist, album=album,
                                   duration=duration, request_id=self._request_id, karaoke=self.options["karaoke"])
        cached = self._library.get(self._song_key)
        if not cached:
            cached = self._lyrics_cache.get(sig)
        if isinstance(cached, dict):
            lines = self._timed_rows(cached.get("synced"))
            if lines:
                source = str(cached.get("source") or "")
                self._apply_lyrics(lines, source, cached.get("timing"))
                if (self.options["karaoke"] and self.options["online_lyrics"]
                        and self.lyrics_enabled and self._lyrics_open and source != "Локальный LRC"
                        and not has_word_timing(cached.get("timing"))):
                    self._pending_track["upgrade"] = True
                    self._lookup_delay.start(160)
                return
        self._apply_lyrics([], "")
        if self.lyrics_enabled and self._lyrics_open and self.options["online_lyrics"]:
            self._lookup_delay.start(160)
            self.settings_panel.song_status.setText(ui_text("Ищем синхронизированный текст…"))

    def _start_lookup(self):
        if self._shutdown_done or not self._has_track or not self._song_key or not self.options["online_lyrics"]:
            return
        track = self._pending_track
        worker = LyricsWorker(track)
        worker.result.connect(self._on_lyrics_result)
        worker.finished.connect(self._cleanup_lyrics_worker, Qt.ConnectionType.QueuedConnection)
        self._lyrics_workers.append(worker)
        worker.start()

    @Slot()
    def _cleanup_lyrics_worker(self) -> None:
        worker = self.sender()
        if worker is None:
            return
        try:
            self._lyrics_workers.remove(worker)
        except ValueError:
            pass
        worker.deleteLater()

    def _on_lyrics_result(self, payload: dict) -> None:
        sig = payload.get("signature")
        if (self._shutdown_done or not self._has_track or not sig or sig != self._lyrics_signature
                or payload.get("request_id") != self._request_id):
            return
        synced = self._timed_rows(payload.get("synced"))
        if self._lyrics_lines and (not synced or (
                synced == self._lyrics_lines and self._lyrics_source == payload.get("source")
                and self.lyrics_label._timing == payload.get("timing", {}))):
            return
        cached = {
            "synced": synced,
            "timing": payload.get("timing", {}),
            "found": bool(synced),
            "source": str(payload.get("source") or ""),
        }
        if len(cached["synced"]) >= 2:
            self._lyrics_cache[sig] = cached
            if len(self._lyrics_cache) > 40:
                self._lyrics_cache.pop(next(iter(self._lyrics_cache)))
            self._library.save(self._song_key, cached)
        else:
            # Do not keep negative/plain-only results. A later provider refresh
            # may add synchronized lyrics for this track.
            self._lyrics_cache.pop(sig, None)
        self._apply_lyrics(synced, cached["source"], cached["timing"])

    def _apply_lyrics(self, lines: list[tuple[float, str]], source: str, timing=None) -> None:
        self.record_event("lyrics_ready" if lines else "lyrics_missing")
        self.lyrics_label._timing = timing if isinstance(timing, dict) else {}
        self._lyrics_lines = lines
        self._lyrics_source = source if lines else ""
        self.settings_panel.refresh_song()
        self.lyrics_label.clearContent()
        self._update_lyrics_line(self.current_position(), animated=False)
        if not self.lyrics_label.has_content():
            self._update_body_layout()

    def _update_lyrics_line(self, position: float, animated: bool = True) -> None:
        if not self.lyrics_enabled or not self._lyrics_open or not self._lyrics_lines:
            self._sync_mini_lines()
            return
        position += (self.options["lyric_offset"] + self._song_shift) / 1000.0
        current_index = bisect_right(self._lyrics_lines, position + 0.02, key=lambda row: row[0]) - 1
        panel = self.lyrics_label
        had_content = panel.has_content()
        if current_index < 0:
            remaining = self._lyrics_lines[0][0] - position
            current_index = -min(4, max(1, math.ceil(remaining)))
        current_index = panel.sync_cue(current_index, position, self._lyrics_lines, self.current_duration)
        if not panel.shows_row(current_index):
            visible = animated and panel.isVisible() and not self._is_resizing and not self.options["eco"]
            panel.setTimedLines(self._lyrics_lines, current_index, animated=visible)
        self._sync_mini_lines()
        if had_content != panel.has_content():
            self._update_body_layout()

    def toggle_lyrics_panel(self) -> None:
        self.set_lyrics_enabled(not (self.lyrics_enabled and self._lyrics_open))

    def set_lyrics_enabled(self, enabled: bool) -> None:
        self.lyrics_enabled = enabled
        self._lyrics_open = bool(enabled)
        self.settings.setValue("lyrics_enabled", enabled)
        self.settings.setValue("lyrics_open", self._lyrics_open)
        checkbox = self.settings_panel.lyrics_auto
        blocked = checkbox.blockSignals(True)
        checkbox.setChecked(enabled)
        checkbox.blockSignals(blocked)
        if enabled:
            if not self._lyrics_lines or (self.options["karaoke"] and self._lyrics_source != "Локальный LRC"
                                         and not has_word_timing(self.lyrics_label._timing)):
                self.reload_song()
            self._update_lyrics_line(self.current_position(), animated=False)
        else:
            self._cancel_lookup()
            self.settings_panel.refresh_song()
            self.lyrics_label.clearContent()
            self._sync_mini_lines()
        self._update_body_layout()


    def _load_lyrics_cache(self) -> None:
        try:
            raw = self.settings.value("lyrics_cache", "{}")
            self._lyrics_cache = json.loads(raw) if isinstance(raw, str) else {}
            if not isinstance(self._lyrics_cache, dict):
                self._lyrics_cache = {}
        except Exception:
            self._lyrics_cache = {}

    def set_song_shift(self, value):
        if not self._song_key or self.settings_panel.syncing_song:
            return
        self._song_shift = value
        self.settings.setValue("sync/"+self._song_key, value)
        self._update_lyrics_line(self.current_position(), animated=False)

    def import_lrc(self):
        key = self._song_key
        path, _ = QFileDialog.getOpenFileName(self.settings_panel, ui_text("Текст для текущего трека"), "", "LRC (*.lrc)")
        if not path:
            return
        if key != self._song_key:
            self.settings_panel.song_status.setText(ui_text("Трек сменился. Выберите файл заново."))
            return
        try:
            self._import_lrc_file(Path(path))
        except (OSError, ValueError) as exc:
            QMessageBox.warning(self.settings_panel, ui_text("Импорт LRC"), str(exc))

    def _import_lrc_file(self, path):
        if not self._song_key or path.stat().st_size > 512000:
            raise ValueError(ui_text("Выберите трек и LRC-файл до 500 КБ."))
        raw = path.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1251")
        timing = {}
        track = self._pending_track
        lines = parse_lrc(text, track["duration"], track["title"], track["artist"], timing)
        if len(lines) < 2:
            raise ValueError(ui_text("Нужны хотя бы две строки с метками времени [мм:сс.xx]."))
        data = dict(synced=lines, source="Локальный LRC", timing=timing)
        if not self._library.save(self._song_key, data, local=True):
            raise OSError(ui_text("Не удалось сохранить файл в локальной библиотеке."))
        self._cancel_lookup()
        self._apply_lyrics(lines, data["source"], timing)
        self.set_lyrics_enabled(True)

    def revert_lrc(self):
        if self._song_key and self._library.forget_local(self._song_key):
            self.reload_song()

    def reload_song(self):
        if self._has_track and self._track_signature:
            title, artist, album, _, duration = self._track_signature
            self._load_track_lyrics(self._track_signature, title, artist, album, duration)

    # ------------------------------- Settings -------------------------------

    def set_pinned(self, enabled: bool) -> None:
        if sys.platform == "win32":
            try:
                user32 = ctypes.windll.user32
                old_hwnd = wintypes.HWND(int(self.winId()))
                for hotkey_id in list(self._hotkey_ids):
                    user32.UnregisterHotKey(old_hwnd, hotkey_id)
                self._hotkey_ids.clear()
            except Exception:
                pass
        self.pinned = enabled
        self._sync_checkbox(self.settings_panel.always_top, enabled)
        self.settings.setValue("pinned", enabled)
        self._update_utility_icons()
        self.setWindowFlags(self._window_flags())
        self.show()
        self.settings_panel.keep_above_player()
        QTimer.singleShot(120, self._register_hotkeys)
        QTimer.singleShot(180, self._apply_click_through)

    def set_opacity(self, value: int) -> None:
        self.background_opacity = max(0.30, min(1.0, value / 100))
        self.settings.setValue("background_opacity", self.background_opacity)
        self.update()

    def set_osd_on_change(self, enabled):
        self.osd_on_change = bool(enabled)
        self.settings.setValue("osd_on_change", self.osd_on_change)
        self._sync_checkbox(self.settings_panel.osd_on_change, self.osd_on_change)

    def set_osd_enabled(self, enabled):
        self.osd_enabled = bool(enabled and win_osd.supported())
        self.settings.setValue(self._osd_key, self.osd_enabled)
        self._sync_checkbox(self.settings_panel.osd_enabled, self.osd_enabled)
        self.tray_osd_action.setChecked(self.osd_enabled)
        self.flyout.enable(self.osd_enabled)
        if self.osd_enabled:
            self.flyout.preview()

    def _gpu_status(self):
        if self.options["eco"]:
            return "eco"
        if not self.ink_edges_active:
            return "idle"
        if self.render_device == "cpu" or (self.render_device == "auto" and
                                          self.ink_quality not in ("high", "ultra")):
            return "cpu"
        if not gpu_fields_available() or (self._gpu is not None and self._gpu.error):
            return "fallback"
        return "gpu" if self._active_gpu is not None else "checking"

    def _update_gpu(self):
        if self._shutdown_done:
            return
        status = self._gpu_status()
        if status in ("eco", "idle", "cpu"):
            if self._gpu is not None:
                # A driver call may still be in flight. Retire on the render
                # pool instead of waiting for that device lock on the GUI.
                previous = self._gpu
                self._gpu = self._active_gpu = None
                self._retiring_gpu.add(previous)
                def retire():
                    previous.close()
                    self.gpu_retired.emit(previous)
                self._render_pool.start(retire)
        elif status == "checking" and self._gpu is None:
            self._gpu_failed = False
            self._gpu = device = InkGPU()
            def initialize():
                self.gpu_checked.emit(device, device.warmup())
            self._render_pool.start(initialize, -1)
        self.settings_panel.set_device_status(status, self._active_gpu.name if self._active_gpu else "")

    @Slot(object, bool)
    def _on_gpu_checked(self, device, ready):
        if self._shutdown_done or device is not self._gpu or self._gpu_failed:
            return
        self._active_gpu = device if ready and not device.error else None
        if not self._active_gpu:
            self._gpu_failed = True
            self.record_event("gpu_fallback")
            logging.warning("Ink GPU unavailable, continuing on CPU: %s", device.error)
        self.settings_panel.set_device_status(
            "gpu" if self._active_gpu else "fallback", device.name)

    def _auto_render_threads(self):
        # Leave headroom for the GUI, compositor and media source.
        available = max(1, QThread.idealThreadCount())
        return min(12, max(1, available - max(1, available // 4)))

    def _auto_edge_fps(self):
        count = self._auto_render_threads() if self.render_threads == "auto" else int(self.render_threads)
        count = min(count, max(1, QThread.idealThreadCount()))
        return 60 if count >= 12 else 45 if count >= 8 else 30 if count >= 4 else 20

    def _apply_render_limit(self):
        count = self._auto_render_threads() if self.render_threads == "auto" else int(self.render_threads)
        self._render_pool.setMaxThreadCount(1 if self.options["eco"] else count)
        if hasattr(self, "_edge_timer"):
            self._sync_edge_clock()
            self._update_gpu()

    def _sync_edge_clock(self):
        # The ink has its own cadence. A higher rendering budget must never
        # increase media/volume polling, and hidden windows need no ink ticks.
        if not hasattr(self, "_edge_timer") or not hasattr(self, "flyout"):
            return
        visible = any(w.isVisible() and not w.isMinimized() for w in (self, self.flyout))
        if (self._shutdown_done or not self.ink_edges_active or not visible
                or not self.position_timer.isActive()):
            self._edge_timer.stop()
            self._edge_tick = None
            return
        fps = self._auto_edge_fps() if self.edge_fps == "auto" else int(self.edge_fps)
        interval = round(1000 / fps)
        if self._edge_timer.interval() != interval:
            self._edge_timer.setInterval(interval)
        if not self._edge_timer.isActive():
            self._edge_timer.start()

    def set_visual_option(self, key, value):
        if key in self.performance_options:
            if value in self.performance_options[key]:
                setattr(self, key, value)
                self.settings.setValue(key, value)
                self._apply_render_limit()
            return
        if key == "osd_position":
            if value in system_flyout.POSITIONS:
                self.osd_position = value
                self.settings.setValue(self._osd_position_key, value)
                if self.flyout.isVisible():
                    self.flyout._place()
            return
        if key == "osd_duration":
            self.options[key] = max(1,min(10,int(value)))
            self.settings.setValue(key,self.options[key])
            if self.flyout.isVisible():
                self.flyout._arm()
            return
        if key in ("brush_power", "brush_method"):
            choices = BRUSH_POWERS if key == "brush_power" else BRUSH_METHODS
            if value in choices:
                self.settings.setValue(key, value)
                setattr(self, key, value)
                if key == "brush_power" or self.brush_power == "custom":
                    self.preview_brush()
            return
        if key == "ink_quality" and value not in INK_QUALITIES:
            return
        if key == "brush_detail" and value not in BRUSH_LEVELS:
            return
        self.settings.setValue(key, value)
        if key == "brush_detail":
            self.brush_detail = value
            if self.background_style == "brush" and not self._cover_pixmap.isNull():
                self._set_theme_from_cover(self._cover_pixmap)
            return
        if key == "background_style":
            setattr(self, key, value)
            if not self._cover_pixmap.isNull():
                self._set_theme_from_cover(self._cover_pixmap)
            return
        if key == "ink_quality":
            self.ink_quality = value
            for surface in (self, self.flyout):
                surface.ink_margin.clear_frame()
                surface.ink_margin.sync()
        else:
            self.options[key] = value
        if key.startswith("ink_") or key == "eco":
            if key in ("ink_edges", "ink_quality", "eco"):
                self._update_gpu()
            if self.ink_edges_active and key in ("ink_edges", "ink_quality", "eco"):
                warm_paper(self.ink_quality)
                QTimer.singleShot(260, self._prepare_flyout)
            if key in ("ink_out", "ink_edges", "eco") and self.flyout.isVisible():
                self.flyout._place()
            if key in ("ink_edges", "eco"):
                self._edge_tick = None
                self._sync_edge_clock()
                self.settings_panel.ink_edges.setEnabled(not self.options["eco"])
                for surface in (self, self.flyout):
                    surface.ink_margin.sync()
            self.update()
            self.flyout.update()
            if key != "eco":
                return
        if key in ("online_lyrics", "karaoke"):
            self.reload_song()
            self.lyrics_label.update()
        elif key == "draw_brush":
            if value:
                self.preview_brush()
            else:
                self._finish_drawing()
        elif key == "snap_edges":
            if self._dock_motion.state() == QAbstractAnimation.State.Running:
                self._dock_motion.stop()
                self._finish_drag()
            self.ink_margin.sync()
            self.update()
        elif key.startswith("brush_"):
            return
        elif key in ("player_transparency", "mini_transparency"):
            self.update()
        elif key in ("eco", "idle_compact", "idle_delay"):
            self._last_interaction = time.monotonic()
            self.position_timer.setInterval(150 if self.options["eco"] else 50)
            if key == "eco":
                self._apply_render_limit()
                if self.options["eco"]:
                    self.impact.stop()
                    self.entrance.finish()
                    self._finish_drawing()
                    self._warm_pool.clear()
                    self._warm_jobs.clear()
                self._refresh_backdrop_for_current_cover()
            self.update()
        elif key == "volume_delay":
            self._volume_hide_timer.setInterval(value)
        elif key == "panel_tint":
            self.source_selector.update()
            self._apply_accent_styles()
        else:
            self._update_lyrics_line(self.current_position(), animated=False)
            self.lyrics_label.update()

    def set_blur_intensity(self, value: int) -> None:
        self.blur_intensity = max(0, min(100, int(value)))
        self.settings.setValue("blur_intensity", self.blur_intensity)
        if not self._cover_pixmap.isNull():
            self._backdrop_rebuild_timer.start(140)

    def _cached_art_id(self, image):
        # Shared QImage data keeps its key until modified. Remember only IDs,
        # never the full-size covers passed from the preload worker.
        key = image.cacheKey()
        if key not in self._art_ids:
            if len(self._art_ids) >= 16:
                del self._art_ids[next(iter(self._art_ids))]
            self._art_ids[key] = self._art_id(image)
        return self._art_ids[key]

    @staticmethod
    def _art_id(image):
        # QImage.cacheKey changes after decoding identical art again.
        small = image.scaled(48, 48, Qt.AspectRatioMode.IgnoreAspectRatio,
                             Qt.TransformationMode.SmoothTransformation).convertToFormat(QImage.Format.Format_RGB32)
        # Keep the old 64 bits for the low and medium renderers. In high
        # detail even different sleeves with the same thumbnail need separate
        # cache entries. Hash the decoded pixels, not a file name or URL.
        thumb = hashlib.blake2b(small.constBits(), digest_size=8).digest()
        pixels = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
        whole = hashlib.blake2b(digest_size=16)
        whole.update(pixels.width().to_bytes(4, "big"))
        whole.update(pixels.height().to_bytes(4, "big"))
        whole.update(pixels.constBits())
        return int.from_bytes(whole.digest() + thumb, "big")

    def _background_spec(self, image_id, track_id=None):
        # The compact bar hides the regular layout but keeps its geometry.
        size = self._idle_geometry.size() if self._idle_geometry is not None else self.size()
        cover = self._full_cover if self._idle_geometry is not None else self.cover.geometry()
        rect = QRectF(cover.x()/size.width(), cover.y()/size.height(),
                      cover.width()/size.width(), cover.height()/size.height())
        shape = rect.getRect() if self.background_style == "brush" else ()
        detail = self.brush_detail if self.background_style == "brush" else "medium"
        # Include the cached track identity in the high-detail seed. Preloads
        # and foreground renders must agree even on a shared album cover.
        if detail == "high" and image_id is not None:
            if track_id is None and self._track_signature:
                track_id = ArtworkHistory.identity(self._track_signature[:4])
            if track_id:
                image_id = (image_id << 128) | int.from_bytes(track_id[:16], "big")
        elif image_id is not None:
            image_id &= (1 << 64) - 1
        motion = self._motion_mode() if self.background_style == "brush" and self.options["draw_brush"] else "off"
        return (image_id, self.background_style, self.blur_intensity, detail, motion, shape), rect

    @staticmethod
    def _render_layers(image, rect, seed, mode, blur, layered=True, detail='medium', motion='medium'):
        if mode != "brush":
            return (Overlay._styled_background(image, mode, blur),)
        plan = brush_motion.Painting() if layered and motion == "high" else None
        layered = layered and motion == "medium"
        frames = []
        def keep(layer, stage):
            frames.append(layer.scaled(720, 400, Qt.AspectRatioMode.IgnoreAspectRatio,
                                       Qt.TransformationMode.SmoothTransformation))
        if layered:
            frames.append(brush_art.primer(image))
        publish = keep if layered else None
        if detail == "high":
            pixels = image.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
            frames.append(brush_art.render(pixels, rect, seed, blur, publish, plan))
        else:
            frames.append(Overlay._build_brushstroke_backdrop(image, rect, seed, blur, publish, detail == "low", plan))
        if plan is not None:
            return brush_motion.RecordedFrames(plan, frames[-1])
        return tuple(frames)

    def _remember_backdrop(self, spec, frame):
        self._warm_jobs.discard(spec)
        if self._shutdown_done or not frame or frame[-1].isNull():
            return
        self._background_cache.pop(spec, None)
        self._background_cache[spec] = frame
        if isinstance(frame, brush_motion.RecordedFrames):
            recordings = [k for k, v in self._background_cache.items() if isinstance(v, brush_motion.RecordedFrames)]
            for key in recordings[:-3]:
                del self._background_cache[key]
        while len(self._background_cache) > 12:
            self._background_cache.pop(next(iter(self._background_cache)))

    def _prepare_upcoming(self, current, image, track_id=None):
        if (self._shutdown_done or not self._track_signature or current != self._track_signature[:4]
                or image.isNull() or self.options["eco"]):
            return
        spec, rect = self._background_spec(self._cached_art_id(image), track_id)
        if spec in self._background_cache or spec in self._warm_jobs:
            return
        self._warm_jobs.add(spec)
        seed, mode, blur, detail, motion, _ = spec
        ready = self.prepared_backdrop
        def prepare():
            try:
                frame = Overlay._render_layers(image, rect, seed, mode, blur, detail=detail, motion=motion)
                ready.emit(spec, frame)
            except Exception:
                logging.exception("Could not prepare upcoming artwork")
                ready.emit(spec, ())
        self._warm_pool.start(prepare, -1)

    def _refresh_backdrop_for_current_cover(self) -> None:
        if self._cover_pixmap.isNull() or self._shutdown_done or self._cover_data_hash is None:
            return
        self._art_generation += 1
        generation = self._art_generation
        self._art_pool.clear()
        self._render_spec, rect = self._background_spec(self._cover_data_hash)
        if self._render_spec in self._background_cache:
            frame = self._background_cache[self._render_spec]
            self._set_backdrop(frame)
            return
        image = self._cover_pixmap.toImage()
        seed, mode, blur, detail, motion, _ = self._render_spec
        ready = self.backdrop_ready
        layered = not self.options["eco"]
        self.record_event("backdrop_start")

        def build() -> None:
            try:
                background = Overlay._render_layers(image, rect, seed, mode, blur, layered, detail, motion)
                ready.emit(generation, background)
            except Exception:
                self.record_event("backdrop_error")
                logging.exception("Background render failed")

        self._art_pool.start(build, 1)

    def _accept_backdrop(self, generation: int, image: tuple) -> None:
        if generation == self._art_generation and not self._shutdown_done and image and not image[-1].isNull():
            self.record_event("backdrop_ready")
            if self._render_spec and self._render_spec[0] is not None and not self.options["eco"]:
                self._remember_backdrop(self._render_spec, image)
            self._set_backdrop(image)

    def set_ambient_glow(self, value: int) -> None:
        self.ambient_glow = max(0, min(100, int(value)))
        self.settings.setValue("ambient_glow", self.ambient_glow)
        self.update()

    def set_dynamic_colors(self, enabled: bool) -> None:
        self.dynamic_colors = bool(enabled)
        self.settings.setValue("dynamic_colors", self.dynamic_colors)
        if self._cover_data_hash is not None and not self._cover_pixmap.isNull():
            self._set_theme_from_cover(self._cover_pixmap)
        self.update()

    def _autostart_command(self) -> str:
        if getattr(sys, "frozen", False):
            return f'"{Path(sys.executable).resolve()}" --startup'
        # A source installation has the same tray behaviour as the EXE.
        launcher = Path(__file__).resolve().with_name("launch_hidden.pyw")
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        if launcher.is_file() and pythonw.is_file():
            return f'"{pythonw}" "{launcher}" --startup'
        start_script = Path(__file__).resolve().parents[1] / "start.vbs"
        wscript = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "wscript.exe"
        if not start_script.exists() or not wscript.exists():
            raise FileNotFoundError(ui_text("Не найден start.vbs или wscript.exe"))
        return f'"{wscript}" "{start_script}"'

    def _read_autostart_state(self) -> bool:
        if sys.platform != "win32":
            return False
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0, winreg.KEY_QUERY_VALUE) as key:
                try:
                    value, _ = winreg.QueryValueEx(key, APP_NAME)
                except FileNotFoundError:
                    try:
                        value, _ = winreg.QueryValueEx(key, "R-MediaPlayer")
                    except FileNotFoundError:
                        value, _ = winreg.QueryValueEx(key, "YandexMusicOverlay")
            expected = self._autostart_command().casefold().replace("/", "\\")
            current = str(value).casefold().strip().replace("/", "\\")
            return current in (expected, expected.removesuffix(" --startup"))
        except Exception:
            return False

    def set_autostart(self, enabled: bool) -> bool:
        if sys.platform != "win32":
            return False
        try:
            import winreg
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
                if enabled:
                    winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, self._autostart_command())
                else:
                    try:
                        winreg.DeleteValue(key, APP_NAME)
                    except FileNotFoundError:
                        pass
                # Avoid two copies at login after upgrading an older installation.
                for previous in ("R-MediaPlayer", "YandexMusicOverlay"):
                    try:
                        winreg.DeleteValue(key, previous)
                    except FileNotFoundError:
                        pass
            self.autostart_enabled = bool(enabled)
            self.settings.setValue("autostart_enabled", self.autostart_enabled)
            return True
        except Exception:
            return False

    def record_event(self, kind: str) -> None:
        if self.journal is not None:
            self.journal.record(kind)

    @Slot()
    def open_report(self, *, interrupted=None) -> None:
        if self._shutdown_done:
            return
        if self.report_dialog is None:
            self.report_dialog = ReportDialog(self, _LANGUAGE, interrupted)
            self.report_dialog.finished.connect(self._report_closed)
        self.report_dialog.present()

    def _report_closed(self):
        dialog, self.report_dialog = self.report_dialog, None
        if dialog is not None:
            dialog.deleteLater()
        self._last_interaction = time.monotonic()

    def open_logs_folder(self) -> None:
        log_dir = _log_dir()
        log_dir.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(log_dir)))

    def set_close_button_quits(self, enabled: bool) -> None:
        self.close_button_quits = enabled
        self.settings.setValue("close_button_quits", enabled)

    def set_auto_hide(self, enabled: bool) -> None:
        self.auto_hide_fullscreen = enabled
        self.settings.setValue("auto_hide_fullscreen", enabled)

    @staticmethod
    def _sync_checkbox(box, value):
        if box.isChecked() != value:
            previous = box.blockSignals(True)
            box.setChecked(value)
            box.blockSignals(previous)

    def set_language(self, language):
        global _LANGUAGE
        if language not in ("en", "ru") or _LANGUAGE == language:
            return
        _LANGUAGE = language
        self.settings.setValue("language", language)
        # Rebuild the preferences form without interrupting playback or
        # committing key sequences that are still being edited.
        old = self.settings_panel
        panel = SettingsDialog(self)
        self.settings_panel = panel
        self._update_gpu()
        panel.restoreGeometry(old.saveGeometry())
        panel.profile.setCurrentIndex(old.profile.currentIndex())
        panel.tabs[old.pages.currentIndex()].click()
        for key, edit in old.hotkey_edits.items():
            panel.hotkey_edits[key].setKeySequence(edit.keySequence())
        if self._lookup_delay.isActive() or any(not w.isInterruptionRequested() for w in self._lyrics_workers):
            panel.song_status.setText(ui_text("Ищем синхронизированный текст…"))
        if old.isVisible():
            panel.show()
            panel.raise_()
            panel.activateWindow()
        old.hide()
        old.deleteLater()

        translate = _EN if language == "en" else _RU
        for widget in self.findChildren(QWidget):
            if widget.toolTip() in translate:
                widget.setToolTip(translate[widget.toolTip()])
            if widget.accessibleName() in translate:
                widget.setAccessibleName(translate[widget.accessibleName()])
        for action in self.findChildren(QAction):
            if action.text() in translate:
                action.setText(translate[action.text()])
        if not self._has_track:
            for label in (self.title_label, self.artist_label):
                label.setText(translate.get(label.text(), label.text()))
        sources = [dict(item, label=translate.get(item.get("label"), item.get("label")))
                   for item in self._capabilities.get("sources", [])]
        self._update_source_selector(sources, self.selected_source_id, self.current_app_id)
        self.source_selector.update()
        self._refresh_mini()
        self.update()

    def _toggle_settings(self):
        panel = self.settings_panel
        # A minimised, hidden or travelling panel is a request to bring it back.
        # A duplicate click during take-off should not send it straight home.
        ready = (panel.isVisible() and not panel.isMinimized()
                 and not panel.drop.kind and panel.windowOpacity() > 0)
        self.open_settings(not ready)

    def open_settings(self, enabled: bool = True) -> None:
        if not enabled:
            self.settings_panel.close()
            return
        if not self.isVisible() or self.isMinimized() or self.drop.kind == "close":
            self._show_overlay()
        self.record_event("settings")
        self.settings_panel.present()
        self._settings_state(True)

    def _settings_state(self, opened):
        if self._settings_open == opened:
            return
        self._settings_open = opened
        self._last_interaction = time.monotonic()
        self.settings_btn.setProperty("active", opened)
        self.settings_btn.style().unpolish(self.settings_btn)
        self.settings_btn.style().polish(self.settings_btn)
        self.settings_btn.update()

    def close_button_action(self) -> None:
        self._dismiss(self.close_button_quits)


    def set_click_through(self, enabled: bool) -> None:
        self._restore_idle()
        self.click_through = enabled
        self._sync_checkbox(self.settings_panel.click_through, enabled)
        self.settings.setValue("click_through", enabled)
        if hasattr(self, "tray_click_action"):
            self.tray_click_action.setChecked(enabled)
        QTimer.singleShot(0, self._apply_click_through)
        self.tray.showMessage(APP_NAME, ui_text("Click-through включён") if enabled else ui_text("Click-through выключен"), QSystemTrayIcon.MessageIcon.Information, 1200)

    def _apply_click_through(self) -> None:
        if sys.platform != "win32" or not self.winId():
            return
        try:
            user32 = ctypes.windll.user32
            hwnd = wintypes.HWND(int(self.winId()))
            get_long = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
            set_long = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
            GWL_EXSTYLE = -20
            WS_EX_TRANSPARENT = 0x00000020
            style = get_long(hwnd, GWL_EXSTYLE)
            style = (style | WS_EX_TRANSPARENT) if self.click_through else (style & ~WS_EX_TRANSPARENT)
            set_long(hwnd, GWL_EXSTYLE, style)
            user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0001 | 0x0002 | 0x0004 | 0x0020)
        except Exception as exc:
            self.tray.setToolTip(ui_text("Не удалось изменить click-through: {exc}").format(exc=exc))

    def toggle_click_through(self) -> None:
        self.set_click_through(not self.click_through)

    def _poll_fullscreen(self) -> None:
        if sys.platform != "win32" or not self.auto_hide_fullscreen:
            return
        fullscreen = self._is_fullscreen_foreground()
        if fullscreen and self.isVisible():
            self._auto_hidden = True
            self.hide()
        elif not fullscreen and self._auto_hidden:
            self._auto_hidden = False
            if self._idle_geometry is None:
                self.entrance.begin()
            self.showNormal()

    def _is_fullscreen_foreground(self) -> bool:
        if sys.platform != "win32":
            return False
        try:
            user32 = ctypes.windll.user32
            hwnd = user32.GetForegroundWindow()
            if not hwnd or int(hwnd) == int(self.winId()):
                return False
            rect = wintypes.RECT()
            if not user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return False
            monitor = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
            class MONITORINFO(ctypes.Structure):
                _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT), ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD)]
            info = MONITORINFO()
            info.cbSize = ctypes.sizeof(MONITORINFO)
            if not user32.GetMonitorInfoW(monitor, ctypes.byref(info)):
                return False
            mr, wr = info.rcMonitor, rect
            mw, mh = mr.right - mr.left, mr.bottom - mr.top
            ww, wh = wr.right - wr.left, wr.bottom - wr.top
            return (ww >= mw * 0.95 and wh >= mh * 0.95
                    and abs(wr.left - mr.left) <= 8 and abs(wr.top - mr.top) <= 8
                    and abs(wr.right - mr.right) <= 8 and abs(wr.bottom - mr.bottom) <= 8)
        except Exception:
            return False

    # ------------------------------ Hotkeys --------------------------------

    def _load_hotkeys(self) -> dict[str, str]:
        result = {}
        for key, default in HOTKEY_DEFAULTS.items():
            result[key] = self.settings.value(f"hotkeys/{key}", default, type=str)
        return result

    @staticmethod
    def _parse_hotkey(value: str) -> tuple[int, int] | None:
        if not value:
            return None
        parts = [part.strip().lower() for part in value.split("+") if part.strip()]
        if not parts:
            return None
        modifiers = 0
        names = {"ctrl": 0x0002, "control": 0x0002, "alt": 0x0001, "shift": 0x0004, "win": 0x0008, "meta": 0x0008}
        key_part = None
        for part in parts:
            if part in names:
                modifiers |= names[part]
            else:
                key_part = part
        if key_part is None:
            return None
        special = {
            "space": 0x20, "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
            "enter": 0x0D, "return": 0x0D, "escape": 0x1B, "tab": 0x09,
            "home": 0x24, "end": 0x23, "page up": 0x21, "page down": 0x22,
            "delete": 0x2E, "insert": 0x2D,
        }
        if key_part in special:
            vk = special[key_part]
        elif re.fullmatch(r"f([1-9]|1[0-9]|2[0-4])", key_part):
            vk = 0x70 + int(key_part[1:]) - 1
        elif len(key_part) == 1 and key_part.isalnum():
            vk = ord(key_part.upper())
        else:
            return None
        return modifiers, vk

    def _register_hotkeys(self) -> bool:
        if sys.platform != "win32":
            return False
        try:
            user32 = ctypes.windll.user32
            hwnd = wintypes.HWND(int(self.winId()))
            for hotkey_id in list(self._hotkey_ids):
                user32.UnregisterHotKey(hwnd, hotkey_id)
            self._hotkey_ids.clear()
            all_ok = True
            for hotkey_id, (key, value) in enumerate(self.hotkeys.items(), start=1):
                if not value:
                    continue
                parsed = self._parse_hotkey(value)
                if parsed is None:
                    all_ok = False
                    continue
                modifiers, vk = parsed
                if user32.RegisterHotKey(hwnd, hotkey_id, modifiers, vk):
                    self._hotkey_ids[hotkey_id] = key
                else:
                    all_ok = False
            return all_ok
        except Exception:
            return False

    def set_hotkeys(self, values: dict[str, str]) -> bool:
        cleaned = {}
        for key in HOTKEY_DEFAULTS:
            value = (values.get(key) or "").strip()
            if value and self._parse_hotkey(value) is None:
                return False
            cleaned[key] = value
        self.hotkeys = cleaned
        for key, value in cleaned.items():
            self.settings.setValue(f"hotkeys/{key}", value)
        return self._register_hotkeys()

    def nativeEvent(self, eventType, message):
        if sys.platform == "win32":
            try:
                msg = ctypes.cast(int(message), ctypes.POINTER(wintypes.MSG)).contents
                if msg.message and msg.message == getattr(self, "_show_message", 0):
                    QTimer.singleShot(0,self._show_overlay)
                    return True, 0
                if msg.message == 0x0312:  # WM_HOTKEY
                    action = self._hotkey_ids.get(int(msg.wParam))
                    self._handle_hotkey(action)
                    return True, 0
            except Exception:
                pass
        return super().nativeEvent(eventType, message)

    def _handle_hotkey(self, action: str | None) -> None:
        if action == "toggle_play":
            self.worker.submit("toggle")
        elif action == "next":
            self.worker.submit("next")
        elif action == "previous":
            self.worker.submit("previous")
        elif action == "toggle_visibility":
            self._show_overlay() if not self.isVisible() or self.drop.kind=="close" else self._dismiss()
        elif action == "toggle_clickthrough":
            self.toggle_click_through()

    # ------------------------------ Window events ------------------------------

    def _save_position(self):
        # Startup always opens the full layout, even after quitting in mini.
        pos = self.pos()
        if self._idle_geometry is not None:
            pos = self._fold_origin
            if not self._folding:
                pos = self._restored_origin()
        self.settings.setValue("position", pos)

    def save_size(self) -> None:
        if self._idle_geometry is not None:
            return
        self._normal_size = self.size()
        self.settings.setValue("width", self._normal_size.width())
        self.settings.setValue("height", self._normal_size.height())

    def _restore_position(self) -> None:
        saved = self.settings.value("position")
        if saved:
            try:
                if isinstance(saved, QPoint):
                    self.move(saved)
                elif isinstance(saved, (tuple, list)) and len(saved) >= 2:
                    self.move(int(saved[0]), int(saved[1]))
                else:
                    self.move(saved)
            except Exception:
                saved = None
        if not saved:
            screen = QApplication.primaryScreen()
            if screen:
                area = screen.availableGeometry()
                self.move(area.right() - self.width() - 18, area.top() + 24)
        self._clamp_position_to_screens()

    def _connect_screen_events(self) -> None:
        app = QApplication.instance()
        if app is None:
            return
        try:
            app.screenAdded.connect(self._on_screen_topology_changed)
            app.screenRemoved.connect(self._on_screen_topology_changed)
        except Exception:
            pass
        for screen in app.screens():
            try:
                screen.geometryChanged.connect(self._on_screen_topology_changed)
                screen.availableGeometryChanged.connect(self._on_screen_topology_changed)
            except Exception:
                pass

    def _on_screen_topology_changed(self, *args) -> None:
        if args:
            screen = args[0]
            try:
                if screen in QApplication.screens():
                    screen.geometryChanged.connect(self._on_screen_topology_changed)
                    screen.availableGeometryChanged.connect(self._on_screen_topology_changed)
            except Exception:
                pass
        QTimer.singleShot(450, self._clamp_position_to_screens)

    def _clamp_position_to_screens(self) -> None:
        screens = QApplication.screens()
        if not screens:
            return
        window_rect = QRect(self.pos(), self.size())
        candidates = [(screen, screen.availableGeometry()) for screen in screens]
        visible = []
        for screen, area in candidates:
            intersection = window_rect.intersected(area)
            visible_area = max(0, intersection.width()) * max(0, intersection.height())
            visible.append((visible_area, screen, area))
        best_visible = max(visible, key=lambda item: item[0])
        if best_visible[0] > 0:
            _, _screen, area = best_visible
        else:
            center = window_rect.center()
            def distance_to_area(item):
                candidate = item[2].center()
                return (candidate.x() - center.x()) ** 2 + (candidate.y() - center.y()) ** 2
            _, _screen, area = min(visible, key=distance_to_area)
        width = min(max(self.width(), self.minimumWidth()), max(self.minimumWidth(), area.width()))
        height = min(max(self.height(), self.minimumHeight()), max(self.minimumHeight(), area.height()))
        x = min(max(self.x(), area.left()), max(area.left(), area.right() - width + 1))
        y = min(max(self.y(), area.top()), max(area.top(), area.bottom() - height + 1))
        if width != self.width() or height != self.height():
            self.resize(width, height)
        if QPoint(x, y) != self.pos():
            self.move(x, y)

    def reposition_to_visible_screen(self) -> None:
        self._clamp_position_to_screens()
        self.raise_()
        self._save_position()
        self.save_size()

    def _apply_responsive_layout(self, force: bool = False, *, render_size=None) -> None:
        """Keep controls and track metadata visible even in the shortest window."""
        if ((self._idle_geometry is not None and render_size is None)
                or not hasattr(self, "lyrics_label") or self._responsive_layout_running):
            return
        self._responsive_layout_running = True
        try:
            size = self.size() if render_size is None else render_size
            width, height = size.width(), size.height()
            has_lyrics = not self.lyrics_label.isHidden()
            info = self.track_info_widget.layout()
            alignment = Qt.AlignmentFlag.AlignLeft if has_lyrics else Qt.AlignmentFlag.AlignHCenter
            for label in (self.title_label, self.artist_label):
                label.setAlignment(alignment | Qt.AlignmentFlag.AlignVCenter)
                label.show()
            if has_lyrics:
                side = max(56, min(126, int(min(height * 0.39, width * 0.15))))
            else:
                # Reserve the header, seek/volume bars, grip, margins and gaps.
                reserved = (self.header_widget.sizeHint().height() + self.progress_widget.height()
                            + self.resize_grip.height()
                            + self.root_layout.contentsMargins().top() + self.root_layout.contentsMargins().bottom()
                            + 3 * self.root_layout.spacing() + self.body_widget.layout().spacing())
                side = max(36, min(152, height - reserved - info.sizeHint().height()))
            side = (side // 2) * 2
            if self.cover_slot.width() != side:
                self.cover_slot.setFixedSize(side, side)
            if render_size is None:
                if self._is_resizing or force:
                    # Resolve the nested size hint before positioning the floating
                    # cover. Otherwise it can overlap the title for one frame.
                    self.body_widget.layout().activate()
                    self.root_layout.activate()
                self._align_cover()
                self._place_volume(self._volume_fraction)
        finally:
            self._responsive_layout_running = False

    def begin_interactive_resize(self) -> None:
        self._layout_debounce.stop()
        if self._dock_motion.state() == QAbstractAnimation.State.Running:
            self._cancel_drag()
        self.ink_margin.begin_resize()
        self._is_resizing = True

    def end_interactive_resize(self) -> None:
        self.record_event("resize")
        self._is_resizing = False
        if self._resize_art is not None:
            self._resize_art = self._scaled_cover_cache_key = None
        self._apply_responsive_layout(force=True)
        self._render_cover()
        self.ink_margin.end_resize()
        # Let the normal low-frequency poll refresh audio sessions after resize.
        self._volume_poll_ticks = 0
        self._last_audio_refresh = 0.0

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "entrance") and not self.entrance.isHidden():
            self.entrance.setGeometry(self.rect())
        if self._idle_geometry is not None:
            return
        if hasattr(self, "source_selector"):
            self.source_selector._position(self.source_selector._amount)
        if self._is_resizing:
            self._apply_responsive_layout()
            if self.ink_margin.resizing:
                self.ink_margin.sync()
        else:
            self._layout_debounce.start()

    def _can_scrub_at(self, point: QPoint) -> bool:
        if (self._idle_geometry is not None or not self._has_track or not self.progress.isEnabled()
                or self.current_duration <= 0 or self._is_resizing):
            return False
        for widget in (self.source_selector, self.volume_widget, self.resize_grip):
            if widget.isVisible() and widget.geometry().contains(point):
                return False
        # The controls layout also contains stretch space. Only reserve
        # the actual transport cluster, including gaps between its buttons.
        local = self.controls_widget.mapFrom(self, point)
        cluster = self.prev_btn.geometry().united(self.play_btn.geometry()).united(self.next_btn.geometry())
        return not cluster.contains(local)

    @staticmethod
    def _magnet_axis(value, lower, upper):
        """Continuous pull on either side of the nearest work-area edge."""
        edge = min((lower, upper), key=lambda x: abs(value - x))
        gap = value - edge
        distance = abs(gap)
        if distance >= 38:
            return value, value
        # Flat contact within 5 px, smoothly matching the velocity of the
        # pointer at the outer boundary. Rounding happens only once.
        u = max(0.0, (distance - 5) / 33)
        position = edge + round(gap * u * (2 - u))
        return position, edge if distance <= 16 else position

    def _drag_target(self, raw, screen):
        if not self.options["snap_edges"] or screen is None:
            return raw, raw
        area = screen.availableGeometry()
        right = max(area.left(), area.right() + 1 - self.width())
        bottom = max(area.top(), area.bottom() + 1 - self.height())
        # Resist overshooting the physical desktop, but keep the path between
        # monitors open. The final screen is picked by visible window area.
        if len(QApplication.screens()) == 1:
            raw = QPoint(min(right, max(area.left(), raw.x())), min(bottom, max(area.top(), raw.y())))
        x, end_x = self._magnet_axis(raw.x(), area.left(), right)
        y, end_y = self._magnet_axis(raw.y(), area.top(), bottom)
        return QPoint(x, y), QPoint(end_x, end_y)

    def _queue_drag(self, cursor):
        delta = cursor - self.drag_origin
        if self._idle_geometry is not None and not self._drag_started:
            if delta.manhattanLength() < QApplication.startDragDistance():
                return
        self._drag_started = True
        self._drag_pending = cursor
        # Coalesce mouse packets above 240 Hz. Keep the latest pointer sample
        # rather than replaying obsolete positions after a busy frame.
        delay = self._last_move_time + .004 - time.monotonic()
        if delay <= 0:
            self._flush_drag()
        elif not self._drag_timer.isActive():
            self._drag_timer.start(max(1, math.ceil(delay * 1000)))

    def _flush_drag(self):
        self._drag_timer.stop()
        cursor, self._drag_pending = self._drag_pending, None
        if cursor is None or self.drag_origin is None:
            return
        raw = self.drag_window_origin + (cursor - self.drag_origin)
        screen = QApplication.screenAt(cursor) or self.screen()
        target, self._dock_target = self._drag_target(raw, screen)
        self._last_move_time = time.monotonic()
        if target != self.pos():
            self.ink_margin.begin_drag()
            self.move(target)

    def _release_drag(self, cursor):
        if self._drag_started:
            self._drag_pending = cursor
            self._flush_drag()
        self.drag_origin = self.drag_window_origin = None
        if self._idle_geometry is not None:
            self.setCursor(Qt.CursorShape.OpenHandCursor)
        target = self._dock_target
        if (self._drag_started and self.options["snap_edges"] and target is not None
                and target != self.pos() and self.isVisible()):
            self._dock_motion.setStartValue(self.pos())
            self._dock_motion.setEndValue(target)
            self._dock_motion.start()
        else:
            self._finish_drag()

    def _step_dock(self, position):
        if self._dock_motion.state() == QAbstractAnimation.State.Running:
            self.move(position)

    def _finish_drag(self):
        self._drag_started = False
        self._dock_target = None
        self._clamp_position_to_screens()
        self.ink_margin.end_drag()
        self._save_position()
        self.save_size()

    def _cancel_drag(self):
        self._drag_timer.stop()
        self._dock_motion.stop()
        self._drag_pending = self._dock_target = None
        self._drag_started = False
        self.drag_origin = self.drag_window_origin = None
        self.ink_margin.end_drag()

    def mousePressEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        point = event.position().toPoint()
        if self._idle_geometry is not None or point.y() <= self.header_widget.geometry().bottom() + self.root_layout.spacing():
            if self._idle_geometry is not None:
                self.setCursor(Qt.CursorShape.ClosedHandCursor)
            self._cancel_drag()
            self._last_move_time = 0.0
            self.drag_origin = event.globalPosition().toPoint()
            self.drag_window_origin = self.frameGeometry().topLeft()
        elif self._can_scrub_at(point):
            self._scrub_track = self._track_signature
            self.progress.setSliderDown(True)
            self.progress.scrub(point.x())
        event.accept()

    def mouseMoveEvent(self, event) -> None:
        if event.buttons() & Qt.MouseButton.LeftButton:
            if self.progress.isSliderDown():
                self.progress.scrub(event.position().x(), preview=True)
                event.accept()
                return
            if self.drag_origin is not None and self.drag_window_origin is not None:
                self._queue_drag(event.globalPosition().toPoint())
                event.accept()
                return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mouseReleaseEvent(event)
        if self.progress.isSliderDown():
            self.progress.cancel()
            if (self._scrub_track == self._track_signature and self.progress.isEnabled()
                    and self._has_track):
                self.progress.scrub(event.position().x())
                self.seek_to_position()
            self._scrub_track = None
            self.update_position_display()
        elif self.drag_origin is not None:
            self._release_drag(event.globalPosition().toPoint())
        event.accept()

    def on_problem(self, message: str) -> None:
        self.record_event("media_error")
        logging.warning("Media worker: %s", message)
        self.tray.setToolTip(f"{APP_NAME}\n{message[:180]}")

    def closeEvent(self, event) -> None:
        if self._shutdown_done:
            event.accept()
            return
        event.ignore()
        self._dismiss(self.close_button_quits)

    def _shutdown(self) -> None:
        if self._shutdown_done:
            return
        self._shutdown_done = True
        if self.report_dialog is not None:
            self.report_dialog.reject()
        self._cancel_drag()
        self.impact.stop()
        self._fold.stop()
        self.drop.release()
        self.entrance.finish()
        self.ink_margin.hide()
        self.flyout.stop()
        self._sleep_timer.stop()
        self._cancel_lookup()
        self._library.close()
        self._fold.stop()
        self._drawing.stop()
        if self.settings_panel.isVisible():
            self.settings_panel.close()
        self._cover_timeout.stop()
        self._collapse_volume(force=True)
        self._art_pool.clear()
        self._warm_pool.clear()
        self._render_pool.clear()
        self._render_pool.waitForDone()
        if self._gpu is not None:
            self._gpu.close()
        for device in self._retiring_gpu:
            device.close()
        self._retiring_gpu.clear()
        self._background_cache.clear()
        for timer_name in ("idle_timer", "position_timer", "_edge_timer", "auto_hide_timer", "_layout_debounce", "_volume_debounce_timer", "_backdrop_rebuild_timer"):
            timer = getattr(self, timer_name, None)
            if timer:
                timer.stop()
        if sys.platform == "win32":
            try:
                user32 = ctypes.windll.user32
                hwnd = wintypes.HWND(int(self.winId()))
                for hotkey_id in list(self._hotkey_ids):
                    user32.UnregisterHotKey(hwnd, hotkey_id)
            except Exception:
                pass
        self._hotkey_ids.clear()
        if hasattr(self, "worker") and self.worker.isRunning():
            self.worker.stop()
        if hasattr(self, "audio_worker") and self.audio_worker.isRunning():
            self.audio_worker.stop()
        self.tray.hide()
        # Do not let Python release running QThread wrappers during teardown.
        for worker in (self.worker, self.audio_worker, *self._lyrics_workers):
            if worker.isRunning():
                worker.wait()

    def quit_app(self) -> None:
        self._dismiss(True)

    def _quit_now(self) -> None:
        self._save_position()
        self.save_size()
        self._shutdown()
        QApplication.quit()


_crash_stream = None


def _log_dir():
    local = os.environ.get("LOCALAPPDATA")
    return Path(local) / "YandexMusicOverlay" / "logs" if local else Path(__file__).resolve().parent / "logs"


def _qt_message(kind, context, message):
    if kind == QtMsgType.QtFatalMsg:
        logging.critical("Qt fatal: %s", message)
        if _crash_stream is not None:
            faulthandler.dump_traceback(file=_crash_stream, all_threads=True)
    elif kind in (QtMsgType.QtCriticalMsg, QtMsgType.QtWarningMsg):
        logging.warning("Qt: %s", message)


def _start_diagnostics(journal) -> None:
    global _crash_stream
    folder = _log_dir()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        logging.basicConfig(filename=folder / "overlay.log", encoding="utf-8", level=logging.INFO,
                            format="%(asctime)s %(levelname)s %(message)s")
    except OSError:
        logging.basicConfig(handlers=[logging.NullHandler()])
    logging.info("Overlay %s started, PID %d, Python %s", APP_VERSION, os.getpid(), sys.version.split()[0])
    try:
        _crash_stream = (folder / "crash.log").open("a", encoding="utf-8", buffering=1)
        _crash_stream.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} PID {os.getpid()} started\n")
        faulthandler.enable(file=_crash_stream, all_threads=True)
    except (OSError, RuntimeError):
        logging.exception("Cannot enable native crash diagnostics")
    def python_error(kind, value, tb):
        journal.record("python_error")
        logging.error("Unhandled Python exception", exc_info=(kind, value, tb))

    def qt_message(kind, context, message):
        if kind in (QtMsgType.QtFatalMsg, QtMsgType.QtCriticalMsg):
            journal.record("qt_error")
        _qt_message(kind, context, message)

    sys.excepthook = python_error
    threading.excepthook = lambda args: python_error(args.exc_type, args.exc_value, args.exc_traceback)
    qInstallMessageHandler(qt_message)


def self_test():
    """Exercise packaging and both window layouts without accessing live sessions."""
    import tempfile
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager
    from winrt.windows.media import MediaPlaybackAutoRepeatMode
    from winrt.windows.storage.streams import InputStreamOptions
    from pycaw.pycaw import AudioUtilities

    class TestProfile(tempfile.TemporaryDirectory):
        def cleanup(self):
            # Windows can keep the ZIP or SQLite file pending deletion briefly
            # after close. Retry only cleanup, never the actual test assertions.
            for delay in (.05, .1, .2, .4, .8):
                try:
                    return super().cleanup()
                except OSError as exc:
                    if getattr(exc, "winerror", None) not in (5, 32, 145):
                        raise
                    time.sleep(delay)
            super().cleanup()

    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    with TestProfile(prefix="RE-MediaOverlay-self-test-") as folder:
        os.environ["LOCALAPPDATA"] = folder
        settings = QSettings(str(Path(folder)/"test.ini"), QSettings.Format.IniFormat)
        settings.setValue("online_lyrics", False)
        globals()["QSettings"] = lambda *args: settings
        MediaWorker.start = AudioWorker.start = lambda self: None
        Overlay._make_tray = lambda self: setattr(self, "tray", QSystemTrayIcon(self))
        Overlay._register_hotkeys = Overlay._apply_click_through = lambda self: None
        journal = ReportJournal(Path(folder), APP_VERSION)
        journal.begin()
        window = Overlay(journal)
        try:
            window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            window.settings_panel.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            window.show()
            window.auto_hide_timer.stop()
            window.on_media_update(dict(available=True, title="Demo", artist="Test", duration=90.,
                                        position=2., playing=False, app_id="test", can_pause=True))
            window.entrance.begin()
            for stamp in (170, 540, 770, window.entrance.motion.duration()):
                window.entrance.motion.setCurrentTime(stamp)
                if window.grab().isNull():
                    raise RuntimeError("Cannot paint the player entrance")
            flyout = window.flyout
            flyout.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            flyout.preview()
            flyout.fade.setCurrentTime(flyout.fade.duration())
            for stamp in (155, 440, flyout.intro.duration()):
                flyout.intro.setCurrentTime(stamp)
                if flyout.grab().isNull():
                    raise RuntimeError("Cannot paint the media flyout")
            flyout.stop()
            detail = window.settings_panel.controls["brush_detail"]
            if not all(field.toolTip() for field in window.settings_panel.controls.values()):
                raise RuntimeError("Missing settings tooltip")
            if detail.currentData() != "medium":
                raise RuntimeError("Unexpected brush default")
            test_art = QImage(32, 32, QImage.Format.Format_RGB32)
            test_art.fill(QColor("#634967"))
            for level in BRUSH_LEVELS:
                detail.setCurrentIndex(detail.findData(level))
                spec, rect = window._background_spec(window._art_id(test_art))
                layers = Overlay._render_layers(test_art, rect, spec[0], spec[1], spec[2], detail=spec[3])
                if spec[3] != level or len(layers) != 4 or layers[-1].size() != QSize(720, 400):
                    raise RuntimeError("Brush render failed: "+level)
            replay_frames = Overlay._render_layers(test_art, rect, spec[0], spec[1], spec[2],
                                                   detail="high", motion="high")
            replay = brush_motion.Playback(replay_frames.plan, replay_frames[-1])
            solo = brush_motion.Playback(replay_frames.plan, replay_frames[-1], parallel=1)
            if replay.duration >= solo.duration:
                raise RuntimeError("Parallel brush playback did not overlap strokes")
            replay.advance(.43)
            if replay.index == 0 or replay.frame == replay_frames[-1]:
                raise RuntimeError("Brush playback failed")
            replay.advance(1.)
            if replay.frame != layers[-1]:
                raise RuntimeError("Brush playback changed the final image")
            sample = Path(folder)/"test.lrc"
            sample.write_text("[00:01.00]Test line one\n[00:08.00]Test line two", encoding="utf-8")
            window._import_lrc_file(sample)
            window.open_settings()
            app.processEvents()
            if window.settings_panel.grab().isNull() or make_ui_icon("chevron-down").pixmap(16).isNull():
                raise RuntimeError("Settings or SVG rendering failed")
            # Exercise the packaged report path in isolation. No browser,
            # clipboard, real session marker or live media data is involved.
            draft = ReportDialog(window, _LANGUAGE)
            draft.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
            draft.description.setPlainText("Test report")
            draft.review_button.click()
            if draft.report is None or "Track changed" not in draft.report.body:
                raise RuntimeError("Report preview failed")
            draft.report.save(Path(folder) / "report.zip")
            draft.reject()
            window._enter_mini()
            window._fold.setCurrentTime(window._fold.duration())
            if window.grab().isNull():
                raise RuntimeError("Compact playhead failed to render")
            if window.width() != 378 or not window._lyrics_lines:
                raise RuntimeError("Compact mode or LRC import failed")
            window._restore_idle()
            window._fold.setCurrentTime(0)
            if window._idle_geometry is not None or window.grab().isNull():
                raise RuntimeError("Full mode failed")
        finally:
            window._shutdown()
            journal.finish()
            window.hide()
            settings.sync()
    return 0


def main() -> int:
    if sys.platform != "win32":
        print(ui_text("Это приложение предназначено для Windows 10/11."))
        return 1
    if "--self-test" in sys.argv:
        try:
            return self_test()
        except Exception:
            import tempfile, traceback
            Path(tempfile.gettempdir(), "RE-MediaOverlay-self-test.log").write_text(
                traceback.format_exc(), encoding="utf-8")
            return 1
    app = QApplication(sys.argv)
    app.setApplicationName("RE-MediaOverlay")
    app.setApplicationDisplayName(APP_NAME)
    app.setWindowIcon(QIcon(str(ICON_ASSET_DIR / "re.ico")))
    app.setOrganizationName("OpenAI")
    app.setQuitOnLastWindowClosed(False)

    # Prevent duplicate overlays and duplicate global-hotkey registrations.
    # Share the lock directory with installations made before the rename.
    data_dir = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppLocalDataLocation)).parent / "Universal Media Overlay"
    data_dir.mkdir(parents=True, exist_ok=True)
    instance_lock = QLockFile(str(data_dir / "instance.lock"))
    instance_lock.setStaleLockTime(0)
    if not instance_lock.tryLock(0):
        if "--startup" not in sys.argv:
            api = ctypes.WinDLL("user32")
            api.FindWindowW.restype = wintypes.HWND
            api.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
            hwnd = api.FindWindowW(None, f"{APP_NAME} v{APP_VERSION}")
            if hwnd:
                api.PostMessageW(wintypes.HWND(hwnd), api.RegisterWindowMessageW("RE:MediaOverlay.Show.1"), 0, 0)
        return 0
    # A second launch must not steal or clear the live session's marker.
    journal = ReportJournal(_log_dir(), APP_VERSION)
    interrupted = journal.begin()
    _start_diagnostics(journal)
    overlay = Overlay(journal)
    updates = StartupUpdateCheck(overlay)

    def shutdown():
        updates.stop()
        journal.record("shutdown")
        overlay._shutdown()
        journal.finish()
        instance_lock.unlock()
    app.aboutToQuit.connect(shutdown)
    overlay._show_message = ctypes.windll.user32.RegisterWindowMessageW("RE:MediaOverlay.Show.1")
    if "--startup" not in sys.argv or not overlay.osd_enabled:
        overlay.entrance.begin()
        overlay.show()
    else:
        overlay.winId()
        logging.info("Started in tray with Windows media flyout")
    if interrupted is not None:
        QTimer.singleShot(0, lambda: overlay.open_report(interrupted=interrupted))
    # Let the initial window paint before setting up the network manager.
    QTimer.singleShot(1200, updates.start)
    code = app.exec()
    logging.info("Overlay stopped, exit code %d", code)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
