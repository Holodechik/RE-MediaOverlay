"""Offline regression tests. Never touch the user's clipboard, GitHub or logs."""

import os
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit
from zipfile import ZipFile

os.environ["QT_QPA_PLATFORM"] = "offscreen"
import main as m
import bug_report
from report_journal import ReportJournal
from report_export import build_report


def test_draft():
    item = build_report("en", "audio", r"Input C:\Users\PRIVATE\Music admin@example.org",
                        "Authorization: Bearer PRIVATE\nRMP_YANDEX_TOKEN=PRIVATE\n"
                        'RMP_VK_TOKEN = "PRIVATE"\naccess_token=PRIVATE\n'
                        'ghp_PRIVATE9999\nRMP_VK_TOKEN: PRIVATE\nunrelated')
    assert "unrelated" in item.body and "PRIVATE" not in item.body
    assert "admin@example.org" not in item.body
    assert "unrelated" not in item.issue_url
    url = urlsplit(item.issue_url)
    assert url.scheme == "https" and url.netloc == "github.com"
    assert url.path == "/Holodechik/RE-MediaOverlay/issues/new"
    assert parse_qs(url.query) == {"title": [item.title]}


def test_form(w, folder):
    journal = w.journal
    journal.record("track")
    journal.record("media_error")
    w.current_app_id = "Spotify_PRIVATE"
    w.title_label.setText("TITLE_PRIVATE")
    w.artist_label.setText("ARTIST_PRIVATE")
    for language in ("en", "ru"):
        w.set_language(language)
        w.settings_panel.report_bug.click()
        dialog = w.report_dialog
        assert dialog.isVisible() and dialog.language == language
        assert dialog.heading.text() == w.tray_report_action.text() == w.settings_panel.report_bug.text()
        w.tray_report_action.trigger()
        assert dialog is w.report_dialog
        assert dialog.events.isChecked() and dialog.system.isChecked()
        assert not dialog.screenshot.isChecked() and not dialog.image
        dialog.review_button.click()
        assert dialog.report is None and dialog.edit_status.isVisible()
        dialog.description.setPlainText("q" * 8001)
        dialog.review_button.click()
        assert dialog.report is None
        dialog.description.setPlainText("Нет текста в мини-плеере")
        dialog.steps.setPlainText("Reproduce\n2. Select mini player")
        dialog.category.setCurrentIndex(dialog.category.findData("lyrics"))
        journal.record("gpu_fallback")
        dialog.review_button.click()
        assert dialog.preview.isVisible() and dialog.report.screenshot == b""
        body = dialog.preview_text.toPlainText()
        assert "Spotify" in body and "PRIVATE" not in body and "Track changed" in body
        assert "Нет текста" in body and "2. Select mini" in body
        assert body.count("Media session error") >= 1
        if language == "en":
            assert "GPU unavailable, switched to CPU" not in body
        assert dialog.report.body == body and not dialog.preview_image.isVisible()
        dialog.back_button.click()
        dialog.system.setChecked(False)
        dialog.events.setChecked(False)
        dialog.category.setCurrentIndex(dialog.category.findData("idea"))
        assert not dialog.system.isChecked() and not dialog.events.isChecked()
        dialog.category.setCurrentIndex(dialog.category.findData("lyrics"))
        assert not dialog.system.isChecked() and not dialog.events.isChecked()
        dialog.screenshot.click()
        image = dialog.image
        assert image.startswith(b"\x89PNG")
        dialog.review_button.click()
        assert dialog.preview_image.isVisible()
        assert dialog.report.screenshot == image
        assert "Track changed" not in dialog.report.body and "Spotify" not in dialog.report.body
        path = folder / f"Снимок {language}.zip"
        with patch.object(bug_report.QFileDialog, "getSaveFileName", return_value=(str(path), "")):
            dialog.save_button.click()
        with ZipFile(path) as archive:
            assert archive.testzip() is None
            assert archive.namelist() == ["report.md", "overlay.png"]
            assert archive.read("report.md").decode() == dialog.preview_text.toPlainText()
            assert archive.read("overlay.png") == image
            shot = m.QImage.fromData(image)
            assert abs(shot.width() - w.width() * w.devicePixelRatioF()) <= 1
        dialog.back_button.click()
        dialog.screenshot.click()
        assert not dialog.image
        dialog.review_button.click()
        dialog.report.save(path)
        with ZipFile(path) as archive:
            assert archive.namelist() == ["report.md"]
        with patch.object(bug_report.QFileDialog, "getSaveFileName", return_value=("", "")):
            dialog.save_button.click()
        with patch.object(bug_report.QFileDialog, "getSaveFileName",
                          return_value=(str(folder / "missing" / "failed.zip"), "")):
            dialog.save_button.click()
        assert dialog.status.isVisible()
        with patch.object(bug_report.QApplication, "clipboard") as clipboard, \
             patch.object(bug_report.QDesktopServices, "openUrl", return_value=False) as browse:
            text = dialog.preview_text.toPlainText()
            clipboard.return_value.text.return_value = ""
            dialog.github_button.click()
            browse.assert_not_called()
            clipboard.return_value.text.return_value = text
            dialog.github_button.click()
            clipboard.return_value.setText.assert_called_with(text)
            browse.assert_called_once_with(m.QUrl(dialog.report.issue_url))
            assert dialog.isVisible() and dialog.status.isVisible()
            browse.return_value = True
            dialog.github_button.click()
            assert dialog.isMinimized()
            w.tray_report_action.trigger()
            assert not dialog.isMinimized()
        dialog.reject()
        assert w.report_dialog is None
    print("OK: locales, settings, tray, privacy, screenshot, ZIP, preview, GitHub handoff")


def test_recovery(w):
    w.hide()
    previous = {"version": "1.1.8", "events": ["Previous data"], "errors": ["main.py:42"]}
    w.open_report(interrupted=previous)
    prompt = w.report_dialog
    assert not w.isVisible() and prompt.editor is None and not prompt.image
    prompt.reject()
    assert w.report_dialog is None
    w.open_report(interrupted=previous)
    dialog = w.report_dialog
    dialog.prepare_button.click()
    assert dialog.category.currentData() == "crash" and not dialog.screenshot.isEnabled()
    dialog.review_button.click()
    text = dialog.report.body
    assert "1.1.8" in text and "Previous data" in text and "main.py:42" in text
    assert "Track changed" not in text
    dialog.back_button.click()
    dialog.events.setChecked(False)
    dialog.review_button.click()
    assert "1.1.8" in dialog.report.title and "Previous data" not in dialog.report.body
    dialog.reject()
    w.tray_report_action.trigger()
    assert not w.report_dialog.screenshot.isEnabled() and not w.isVisible()
    print("OK: interrupted session review, skip, missing window, previous version")


if __name__ == "__main__":
    test_draft()
    app = m.QApplication([])
    with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, LOCALAPPDATA=temp):
        path = Path(temp)
        settings = m.QSettings(str(path / "test.ini"), m.QSettings.Format.IniFormat)
        settings.setValue("online_lyrics", False)
        journal = ReportJournal(path, m.APP_VERSION)
        journal.begin()
        with (
            patch.object(m, "QSettings", return_value=settings),
            patch.object(m.MediaWorker, "start", return_value=None),
            patch.object(m.AudioWorker, "start", return_value=None),
            patch.object(m.QSystemTrayIcon, "show", return_value=None),
            patch.object(m.Overlay, "_register_hotkeys", return_value=False),
            patch.object(m.Overlay, "_read_autostart_state", return_value=False),
            patch.object(m.Overlay, "_apply_click_through", return_value=False),
            patch.object(m.QDesktopServices, "openUrl") as unexpected_browser,
            patch.object(m.QApplication, "clipboard") as unexpected_clipboard,
        ):
            window = m.Overlay(journal)
            window.worker.submit = window.audio_worker.submit = Mock()
            window.setAttribute(m.Qt.WidgetAttribute.WA_DontShowOnScreen)
            window.show()
            try:
                test_form(window, path)
                test_recovery(window)
                unexpected_browser.assert_not_called()
                unexpected_clipboard.assert_not_called()
            finally:
                window._shutdown()
                assert window.report_dialog is None
                journal.finish()
                settings.sync()
