"""A local draft and explicit review before handing off to a browser or ZIP."""

from PySide6.QtCore import QBuffer, QIODevice, QRectF, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import (
    QApplication, QDialog, QFileDialog, QFrame, QHBoxLayout,
    QLabel, QPlainTextEdit, QPushButton, QScrollArea, QStackedWidget, QVBoxLayout, QWidget,
)

from app_info import APP_NAME, APP_VERSION
from preference_controls import ChoiceBox, PreferenceSwitch
from report_details import collect_details
from report_export import CATEGORIES, build_report


def _label(text, name="hint"):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setObjectName(name)
    label.setWordWrap(True)
    return label


def _button(text, slot, name=""):
    button = QPushButton(text)
    button.setObjectName(name)
    button.setAutoDefault(False)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    button.clicked.connect(slot)
    return button


class ReportDialog(QDialog):
    """Independent of click-through, mini mode, and the lifetime of Settings."""

    def __init__(self, owner, language, interrupted=None):
        super().__init__(None, Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.WindowStaysOnTopHint)
        self.overlay = owner
        self.language = language
        self.previous = interrupted is not None
        # Freeze the incident before time spent writing a report pushes it out
        # of the journal. Never take a screenshot at startup or on a crash.
        self.history = interrupted if self.previous else (
            owner.journal.snapshot() if owner.journal is not None else None)
        self.details = None
        self._include = {False: (True, self.history is not None), True: (False, False)}
        self.report = None
        self.image = b""
        self.accent = owner.panel_colors()[1]
        self.setWindowTitle(f"{self.t('Обратная связь', 'Feedback')} — {APP_NAME}")
        self.setWindowIcon(owner.windowIcon())
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.setStyleSheet(owner.dialog_stylesheet() + """
            QPlainTextEdit { background: rgba(4,6,14,118); border: 1px solid rgba(255,255,255,34);
                             border-radius: 11px; padding: 7px; selection-background-color: #524786; }
            QPushButton:disabled { color: #9699a6; }
            QLabel#field { color: #f2f3fa; font-weight: 600; }
            QLabel#brand { font-size: 12px; font-weight: 600; letter-spacing: 1px; }
            QLabel#notice { background: rgba(255,255,255,11); padding: 9px 12px;
                            border-radius: 10px; color: #d7dbe8; }
            QPlainTextEdit#review { font-family: Consolas, monospace; font-size: 13px; }
        """ + f"""
            QPlainTextEdit:focus {{ border-color: {self.accent.name()}; }}
            QLabel#brand, QLabel#status {{ color: {self.accent.name()}; }}
        """)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(22, 16, 22, 19)
        outer.setSpacing(9)
        header = QHBoxLayout()
        brand = _label(f"{APP_NAME}    /    {APP_VERSION}", "brand")
        brand.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        header.addWidget(brand, 1)
        close = _button("×", self.reject, "windowControl")
        close.setAccessibleName(self.t("Закрыть", "Close"))
        close.setFixedSize(30, 30)
        header.addWidget(close)
        outer.addLayout(header)
        self.heading = _label("", "preferencesTitle")
        self.heading.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        outer.addWidget(self.heading)
        self.stack = QStackedWidget()
        outer.addWidget(self.stack, 1)
        self.editor = None
        if self.previous:
            self._prompt()
        else:
            self._edit()

    def t(self, ru, en):
        return ru if self.language == "ru" else en

    def paintEvent(self, event):
        rect = QRectF(self.rect()).adjusted(.7, .7, -.7, -.7)
        with QPainter(self) as painter:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor("#13151e"))
            painter.drawRoundedRect(rect, 19, 19)
            glow = QRadialGradient(30, 0, self.width() * .96)
            tint = QColor(self.accent)
            tint.setAlpha(46)
            glow.setColorAt(0, tint)
            tint.setAlpha(0)
            glow.setColorAt(1, tint)
            painter.setBrush(glow)
            painter.setPen(QPen(QColor(255, 255, 255, 51), 1))
            painter.drawRoundedRect(rect, 19, 19)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < 90:
            if self.windowHandle() and self.windowHandle().startSystemMove():
                return
        super().mousePressEvent(event)

    def _fit(self, height):
        screen = self.overlay.screen() or QApplication.primaryScreen()
        area = screen.availableGeometry()
        self.resize(min(554, area.width() - 22), min(height, area.height() - 22))
        anchor = self.overlay.settings_panel if self.overlay.settings_panel.isVisible() else self.overlay
        center = anchor.frameGeometry().center() if anchor.isVisible() else area.center()
        if anchor.isVisible() and anchor.screen():
            area = anchor.screen().availableGeometry()
        self.move(max(area.left(), min(center.x() - self.width() // 2, area.right() - self.width() + 1)),
                  max(area.top(), min(center.y() - self.height() // 2, area.bottom() - self.height() + 1)))

    def present(self):
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()

    def _page(self):
        page = QWidget()
        box = QVBoxLayout(page)
        box.setContentsMargins(0, 2, 0, 0)
        box.setSpacing(10)
        self.stack.addWidget(page)
        return page, box

    def _prompt(self):
        self.heading.setText(self.t("Сеанс прервался", "Session interrupted"))
        _, box = self._page()
        box.addWidget(_label(self.t(
            "В прошлый раз плеер закрылся неожиданно. Можно проверить последние события и подготовить отчёт. Данные останутся на этом компьютере до вашего решения.",
            "The player closed unexpectedly. You can review recent events and prepare a report. Nothing will be sent automatically."), "notice"))
        box.addStretch()
        row = QHBoxLayout()
        row.addWidget(_button(self.t("Пропустить", "Skip"), self.reject))
        row.addStretch()
        self.prepare_button = _button(self.t("Подготовить отчёт", "Prepare report"), self._edit, "done")
        row.addWidget(self.prepare_button)
        box.addLayout(row)
        self._fit(249)

    def _edit(self):
        if self.editor is not None:
            self._back()
            return
        t = self.t
        self.editor, box = self._page()
        scroll = QScrollArea()
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        content = QWidget()
        form = QVBoxLayout(content)
        form.setContentsMargins(0, 1, 6, 2)
        form.setSpacing(7)
        scroll.setWidget(content)
        box.addWidget(scroll, 1)
        self.category = ChoiceBox()
        for key, pair in CATEGORIES.items():
            self.category.addItem(t(*pair), key)
        self.category.setAccessibleName(t("Категория", "Category"))
        self.category.setMinimumHeight(35)
        form.addWidget(self.category)
        self.description = QPlainTextEdit()
        self.steps = QPlainTextEdit()
        self.description_label = _label("", "field")
        self.steps_label = _label("", "field")
        for field, label, height in ((self.description, self.description_label, 94),
                                     (self.steps, self.steps_label, 75)):
            field.setFixedHeight(height)
            field.setTabChangesFocus(True)
            label.setBuddy(field)
            form.addWidget(label)
            form.addWidget(field)
        card = QFrame()
        card.setObjectName("preferenceCard")
        choices = QVBoxLayout(card)
        choices.setContentsMargins(14, 10, 14, 10)
        choices.setSpacing(3)
        self.system = PreferenceSwitch(t("Сведения о системе и плеере", "System and player details"))
        self.events = PreferenceSwitch(t("Последние 30 секунд прошлого сеанса", "Last 30 seconds of the previous session")
                                if self.previous else t("События плеера за 30 секунд", "Last 30 seconds of player events"))
        self.events.setEnabled(self.history is not None)
        self.screenshot = PreferenceSwitch(t("Снимок окна плеера в ZIP", "Player screenshot in ZIP"))
        for choice in (self.system, self.events, self.screenshot):
            choices.addWidget(choice)
        self.image_info = _label("")
        choices.addWidget(self.image_info)
        form.addWidget(card)
        form.addStretch()
        self.edit_status = _label("", "status")
        self.edit_status.hide()
        box.addWidget(self.edit_status)
        row = QHBoxLayout()
        row.addWidget(_button(t("Отмена", "Cancel"), self.reject))
        row.addStretch()
        self.review_button = _button(t("Предпросмотр", "Preview"), self._review, "done")
        row.addWidget(self.review_button)
        box.addLayout(row)
        self.screenshot.toggled.connect(self._capture)
        if self.previous:
            self.category.setCurrentIndex(self.category.findData("crash"))
            self.description.setPlainText(t("Плеер неожиданно закрылся.", "The player closed unexpectedly."))
        self.category.currentIndexChanged.connect(self._category_changed)
        self._category_changed()
        # Measure while the incident is fresh, before time spent typing
        # skews the recent paint rate or the user changes media sessions.
        self.details = collect_details(self.overlay, APP_VERSION)
        self._make_review()
        self._back()
        self._fit(609)
        self.description.setFocus()

    def _category_changed(self):
        t = self.t
        idea = self.category.currentData() == "idea"
        self.heading.setText(t("Предложить улучшение", "Suggest a feature") if idea
                             else t("Сообщить об ошибке", "Report a bug"))
        self.description_label.setText(t("Что вы хотите изменить?", "What would you like to change?") if idea
                                       else t("Что произошло?", "What happened?"))
        self.description.setPlaceholderText(
            t("Опишите идею и её пользу", "Describe your idea and why it would help") if idea else
            t("Что вы ожидали и что увидели вместо этого?", "What did you expect and what did you see?"))
        self.steps_label.setText(t("Пример использования", "Example") if idea
                                 else t("Как повторить?   ·   Необязательно", "Steps to reproduce   ·   Optional"))
        self.steps.setPlaceholderText(t("В каком случае это пригодится?", "When would you use it?") if idea else
                                      t("Например, включил караоке и свернул плеер", "For example, enabled karaoke and switched to mini mode"))
        for field, label in ((self.description, self.description_label), (self.steps, self.steps_label)):
            field.setAccessibleName(label.text())
        if hasattr(self, "_idea"):
            self._include[self._idea] = (self.system.isChecked(), self.events.isChecked())
        system, events = self._include[idea]
        self.system.setChecked(system)
        self.events.setChecked(events)
        self._idea = idea

    def _capture(self, enabled):
        self.image = b""
        if not enabled:
            return
        # QWidget.grab() renders only our own client area. Never read the
        # desktop, another window, or the settings/report form behind it.
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if (self.overlay.isVisible() and not self.overlay.isMinimized()
                and self.overlay.grab().save(buffer, "PNG")):
            self.image = bytes(buffer.data())
        else:
            self.screenshot.setChecked(False)
            self._warning(self.t("Сначала откройте окно плеера.", "Show the player first."))

    def _warning(self, text):
        self.edit_status.setText(text)
        self.edit_status.setVisible(bool(text))

    def _back(self):
        self.stack.setCurrentWidget(self.editor)
        self.report = None
        self.preview_text.clear()
        self.preview_image.clear()
        self._warning("")
        self.heading.setText(self.t("Предложить улучшение", "Suggest a feature") if self._idea
                             else self.t("Сообщить об ошибке", "Report a bug"))
        available = not self.previous and self.overlay.isVisible() and not self.overlay.isMinimized()
        self.screenshot.setEnabled(available or bool(self.image))
        if self.previous:
            hint = self.t("Диагностика описывает текущий запуск. Снимок прошлого сеанса не сохранялся.",
                          "System details describe this launch. No screenshot was taken during the previous session.")
        elif available:
            hint = self.t("На снимке могут быть видны обложка, название трека и слова песни.",
                          "The image may show artwork, track details and lyrics.")
        else:
            hint = self.t("Для снимка откройте плеер и заново откройте форму.", "Show the player and reopen the form for a screenshot.")
        self.image_info.setText(hint)

    def _make_review(self):
        t = self.t
        self.preview, box = self._page()
        self.preview_text = QPlainTextEdit()
        self.preview_text.setReadOnly(True)
        self.preview_text.setAccessibleName(t("Текст отчёта", "Report text"))
        self.preview_text.setObjectName("review")
        self.preview_text.setMinimumHeight(74)
        box.addWidget(self.preview_text, 1)
        self.preview_image = QLabel()
        self.preview_image.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.addWidget(self.preview_image)
        self.instructions = _label("", "notice")
        box.addWidget(self.instructions)
        self.status = _label("", "status")
        box.addWidget(self.status)
        row = QHBoxLayout()
        row.setSpacing(6)
        self.back_button = _button(t("Назад", "Back"), self._back)
        self.save_button = _button(t("Сохранить ZIP", "Save ZIP"), self._save)
        self.github_button = _button(t("Скопировать и открыть GitHub", "Copy and open GitHub"), self._github, "done")
        row.addWidget(self.back_button)
        row.addStretch()
        row.addWidget(self.save_button)
        row.addWidget(self.github_button)
        box.addLayout(row)

    def _review(self):
        t = self.t
        description, steps = self.description.toPlainText().strip(), self.steps.toPlainText().strip()
        if not description:
            self._warning(t("Добавьте описание.", "Add a description."))
            self.description.setFocus()
            return
        if len(description) + len(steps) > 8000:
            self._warning(t("Сократите описание и шаги до 8 000 символов.", "Keep the description and steps under 8,000 characters."))
            return
        self.report = build_report(
            self.language, self.category.currentData(), description, steps,
            details=self.details if self.system.isChecked() else None,
            history=self.history if self.events.isChecked() else None,
            previous_version=self.history["version"] if self.previous else None,
            screenshot=self.image if self.screenshot.isChecked() else b"")
        self.heading.setText(t("Предпросмотр", "Preview"))
        self.stack.setCurrentWidget(self.preview)
        self.preview_text.setPlainText(self.report.body)
        self.preview_image.setVisible(bool(self.report.screenshot))
        if self.report.screenshot:
            image = QPixmap()
            image.loadFromData(self.report.screenshot, "PNG")
            self.preview_image.setPixmap(image.scaled(
                min(460, self.width() - 65), min(140, self.height() // 5),
                Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        note = t("Задачи на GitHub публичны. Проверьте текст. Вставьте его в описание через Ctrl+V и подтвердите публикацию на сайте.",
                 "GitHub issues are public. Review the text, paste it into the description with Ctrl+V and submit on GitHub.")
        if self.report.screenshot:
            note += t(" Снимок сохранится только в ZIP. Прикрепите его вручную.",
                      " The screenshot is only in the ZIP. Attach it manually.")
        self.instructions.setText(note)
        self.status.hide()

    def _save(self):
        path, _ = QFileDialog.getSaveFileName(
            self, self.t("Сохранить отчёт", "Save report"),
            f"RE-MediaOverlay-{APP_VERSION}-report.zip", "ZIP (*.zip)")
        if not path:
            return
        try:
            self.report.save(path)
            self.status.setText(self.t("ZIP сохранён на этом компьютере.", "ZIP saved locally."))
        except OSError:
            self.status.setText(self.t("Не удалось сохранить ZIP. Выберите другую папку.", "Cannot save ZIP. Try another folder."))
        self.status.show()

    def _github(self):
        t = self.t
        clipboard = QApplication.clipboard()
        clipboard.setText(self.report.body)
        if clipboard.text().replace("\r\n", "\n") != self.report.body:
            msg = t("Не удалось скопировать. Скопируйте текст вручную или сохраните ZIP.",
                    "Could not copy. Copy the text manually or save a ZIP.")
        elif QDesktopServices.openUrl(QUrl(self.report.issue_url)):
            msg = t("Скопировано. Вставьте текст в описание задачи на GitHub.", "Copied. Paste into the GitHub issue description.")
            self.showMinimized()
        else:
            msg = t("Текст скопирован. Откройте GitHub вручную или сохраните ZIP.", "Copied. Open GitHub manually or save a ZIP.")
        self.status.setText(msg)
        self.status.show()
