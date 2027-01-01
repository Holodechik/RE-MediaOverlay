"""Render a reviewed, local report. No network clients, profile dumps or raw logs."""

from dataclasses import dataclass
from io import BytesIO
import re
from urllib.parse import urlencode
from zipfile import ZipFile, ZIP_DEFLATED

from PySide6.QtCore import QIODevice, QSaveFile

from app_info import APP_NAME, APP_VERSION, PROJECT_URL

CATEGORIES = {
    "other": ("Общая проблема", "General issue"),
    "visual": ("Внешний вид и анимация", "Appearance and animation"),
    "crash": ("Вылет или зависание", "Crash or freeze"),
    "performance": ("Производительность", "Performance"),
    "lyrics": ("Субтитры и караоке", "Lyrics and karaoke"),
    "audio": ("Звук и управление", "Audio and controls"),
    "windows": ("Панель Windows", "Windows flyout"),
    "idea": ("Предложить улучшение", "Suggest a feature"),
}

# Best effort for pasted text. Generated fields come from allowlists, not this
# filter. The user still reviews the exact text and any optional image.
_PRIVATE = re.compile(
    r"(?i)(?:\b(?:gh[pousr]_|github_pat_|y0_)[a-z0-9_-]{6,}"
    r"|\b(?:bearer|oauth)\s+[^\s,;]+"
    r"|\b(?:\w{0,64}(?:token|password|secret|api_key)|authorization)[\"']?\s*[:=]\s*"
    r"(?:[\"'][^\"'\r\n]*[\"']|(?:bearer\s+|oauth\s+)?[^\s,;]+)"
    r"|[a-z]:[\\/]+(?:users|пользователи)[\\/]+[^\\/\r\n]+"
    r"|\b[\w.+-]+@[\w.-]+\.[a-z]{2,}\b)"
)


def _clean(value):
    return _PRIVATE.sub("[…]", value.strip())


@dataclass(frozen=True)
class Report:
    title: str
    body: str
    screenshot: bytes = b""

    @property
    def issue_url(self):
        # Title is generated from category and version only. Never place user
        # text, diagnostics or attachments in browser history / URL queries.
        return PROJECT_URL + "/issues/new?" + urlencode({"title": self.title})

    def save(self, path):
        # Generate the whole archive in memory first, then atomically replace
        # the selected destination. No scratch files containing report text.
        payload = BytesIO()
        with ZipFile(payload, mode="w", compression=ZIP_DEFLATED) as archive:
            archive.writestr("report.md", self.body)
            if self.screenshot:
                archive.writestr("overlay.png", self.screenshot, compress_type=0)
        data = payload.getvalue()
        target = QSaveFile(str(path))
        if not target.open(QIODevice.OpenModeFlag.WriteOnly):
            raise OSError(target.errorString())
        if target.write(data) != len(data):
            target.cancelWriting()
            raise OSError(target.errorString())
        if not target.commit():
            raise OSError(target.errorString())


def build_report(language, category, description, steps, *, details=None,
                 history=None, previous_version=None, screenshot=b""):
    idx = int(language != "ru")
    heading = CATEGORIES[category][idx]
    previous = previous_version is not None
    version = previous_version if previous else APP_VERSION
    title = f"{heading} · {APP_NAME} {version}"
    lines = ["## " + title, "", _clean(description)]
    if steps.strip():
        step_title = (("Сценарий использования", "Use case") if category == "idea" else
                      ("Как повторить", "Steps to reproduce"))
        lines.extend(("", "### " + step_title[idx], "", _clean(steps)))
    if details:
        caption = (("Текущий запуск после перерыва", "Current session after restart") if previous
                   else ("Сведения о системе и плеере", "System and player"))
        lines.extend(("", "### " + caption[idx], "~~~text"))
        lines.extend(f"{key}: {value}" for key, value in details.items())
        lines.append("~~~")
    if history is not None:
        caption = (("Предыдущий сеанс · 30 с до прерывания", "Previous session · last 30 s")
                   if previous else ("Последние 30 секунд", "Last 30 seconds"))
        lines.extend(("", "### " + caption[idx], "~~~text"))
        events = history.get("events", [])
        # An error event should appear only once. The native crash log may
        # also supply a small number of validated module names/line numbers.
        lines.extend(events)
        errors = [line for line in history.get("errors", []) if line not in events]
        lines.extend(errors)
        if not errors and not events:
            lines.append(("Нет сохранённых событий", "No events recorded")[idx])
        lines.append("~~~")
    return Report(title, "\n".join(lines) + "\n", screenshot)
