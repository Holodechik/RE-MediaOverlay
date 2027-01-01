"""Run both Windows profiles against the same overlay, offline and offscreen."""

import os
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

import main as m
import win_osd


def build(number):
    # Both Windows releases report kernel version 10.0.
    version = SimpleNamespace(major=10, minor=0, build=number)
    return patch.object(sys, "getwindowsversion", return_value=version)


def verify_platforms():
    for number, supported, win11, replace in (
        (9600, False, False, False),
        (10240, True, False, True),
        (19045, True, False, True),
        (21999, True, False, True),
        (22000, True, True, False),
        (22631, True, True, False),
        (26100, True, True, False),
    ):
        with build(number):
            assert win_osd.supported() == supported, number
            assert win_osd.is_windows_11() == win11, number
            assert win_osd.supports_replacement() == replace, number


@contextmanager
def overlay(settings):
    with (
        patch.object(m, "QSettings", return_value=settings),
        patch.object(m.MediaWorker, "start", return_value=None),
        patch.object(m.AudioWorker, "start", return_value=None),
        patch.object(m.QSystemTrayIcon, "show", return_value=None),
        patch.object(m.Overlay, "_register_hotkeys", return_value=False),
        patch.object(m.Overlay, "_read_autostart_state", return_value=False),
        patch.object(m.Overlay, "_apply_click_through", return_value=False),
        patch.object(m.StartupUpdateCheck, "start") as network,
        patch.object(m.QDesktopServices, "openUrl") as browser,
        patch.object(m.QApplication, "clipboard") as clipboard,
    ):
        window = m.Overlay()
        try:
            for widget in (window, window.settings_panel, window.flyout):
                widget.setAttribute(m.Qt.WidgetAttribute.WA_DontShowOnScreen)
            window.worker.submit = Mock()
            window.audio_worker.submit = Mock()
            yield window
        finally:
            window._shutdown()
            settings.sync()
            network.assert_not_called()
            browser.assert_not_called()
            clipboard.assert_not_called()


def verify_shared_features(settings, number, release):
    """A fresh profile must enable both reporting and the right flyout path."""
    settings.setValue("online_lyrics", False)
    settings.setValue("auto_hide_fullscreen", False)
    win11 = release == 11
    with (
        build(number),
        patch.object(win_osd, "ShellSurface") as surface,
        patch.object(win_osd.WindowsOSD, "start") as native_start,
        patch.object(win_osd.WindowsOSD, "_shield", side_effect=AssertionError("shell guard")),
        overlay(settings) as window,
    ):
        flyout = window.flyout
        assert flyout.companion == win11 and flyout.native.can_replace != win11
        assert surface.call_count == int(not win11)
        actions = window.tray.contextMenu().actions()
        tray = window.tray_osd_action
        assert tray in actions and tray.isEnabled() and not tray.isChecked()
        assert window.tray_report_action in actions and window.tray_report_action.isEnabled()
        assert hasattr(window, "tray_flyout_now_action") == win11
        if win11:
            assert window.tray_flyout_now_action in actions
        for language, label in (
            ("en", "Show the RE:MediaOverlay flyout" if win11 else "Replace the Windows volume flyout"),
            ("ru", "Показывать панель RE:MediaOverlay" if win11 else "Заменять панель громкости Windows"),
        ):
            window.set_language(language)
            panel = window.settings_panel
            assert panel.osd_enabled.isEnabled() and panel.osd_on_change.isEnabled()
            assert tray.text() == panel.osd_enabled.text() == label
            assert panel.report_bug.text() == window.tray_report_action.text()

        tray.trigger()
        assert panel.osd_enabled.isChecked() and flyout.active
        assert native_start.call_count == int(not win11)
        window.audio_worker.submit.assert_any_call("master_watch", True)
        flyout._paint_opacity(0.0)
        flyout._fade_done()
        assert not panel.osd_on_change.isChecked()
        song = dict(available=True, app_id="demo", playing=True, title="PRIVATE")
        flyout.media(song)
        flyout.media(dict(song, title="PRIVATE 2"))
        assert not flyout.isVisible()
        panel.osd_on_change.setChecked(True)
        assert settings.value("osd_on_change", False, type=bool)
        flyout.media(dict(song, title="PRIVATE 3"))
        assert flyout.isVisible() and not window.isVisible()

        window.tray_report_action.trigger()
        dialog = window.report_dialog
        assert dialog.isVisible() and dialog.system.isChecked()
        dialog.description.setPlainText("Check the volume panel")
        dialog.review_button.click()
        body = dialog.preview_text.toPlainText()
        assert f"Windows: {release} (build {number})" in body
        assert "Windows flyout: On" in body and "PRIVATE" not in body
        assert dialog.report.body == body and not dialog.report.screenshot
        dialog.reject()
        tray.trigger()
        assert not flyout.active and not panel.osd_enabled.isChecked()
        window.audio_worker.submit.assert_called_with("master_watch", False)


def verify_profile(settings):
    settings.setValue("online_lyrics", False)
    settings.setValue("auto_hide_fullscreen", False)
    settings.setValue("windows_flyout", True)
    settings.setValue("osd_position", "bl")
    with (
        build(26100),
        patch.object(win_osd, "ShellSurface", side_effect=AssertionError("Explorer on Win11")),
        patch.object(win_osd.WindowsOSD, "_shield", side_effect=AssertionError("Win10 guard")),
    ):
        with overlay(settings) as window:
            panel = window.settings_panel
            tray = window.tray_osd_action
            assert window.osd_position == "br"
            assert not window.osd_enabled and not window.flyout.active
            assert panel.osd_enabled.isEnabled() and tray.isEnabled()

            # A one-off preview should watch volume only until the fade ends.
            window.tray_flyout_now_action.trigger()
            assert window.flyout.isVisible() and not window.isVisible()
            assert not window.osd_enabled and not window.flyout.active
            assert not settings.value("windows11_flyout", False, type=bool)
            window.audio_worker.submit.assert_called_with("master_watch", True)
            window.flyout._paint_opacity(0.0)
            window.flyout._fade_done()
            assert not window.flyout.isVisible() and not window.flyout.previewing
            window.audio_worker.submit.assert_called_with("master_watch", False)
            window.audio_worker.submit.reset_mock()

            panel.osd_enabled.setChecked(True)
            assert tray.isChecked() and window.flyout.active
            window.audio_worker.submit.assert_any_call("master_watch", True)
            assert settings.value("windows11_flyout", False, type=bool)
            tray.trigger()
            assert not panel.osd_enabled.isChecked() and not window.flyout.isVisible()
            assert not settings.value("windows11_flyout", True, type=bool)
            assert settings.value("windows_flyout", False, type=bool)
            window.audio_worker.submit.assert_called_with("master_watch", False)
            tray.trigger()
            assert panel.osd_enabled.isChecked() and window.flyout.active
            window.set_visual_option("osd_position", "tr")
            assert settings.value("windows11_osd_position") == "tr"
            assert settings.value("osd_position") == "bl"

        # Restart with the two preferences deliberately in opposite states.
        settings.setValue("windows_flyout", False)
        with overlay(settings) as window:
            flyout = window.flyout
            assert window.osd_enabled and flyout.active
            assert window.osd_position == "tr"
            window.set_visual_option("osd_position", "br")
            flyout.audio(35, False, False)
            assert not flyout.isVisible()
            flyout.audio(38, False, True)
            assert flyout.isVisible() and not window.isVisible()
            area = m.QApplication.primaryScreen().availableGeometry()
            assert area.contains(flyout.geometry())
            assert flyout.geometry().center().x() > area.center().x()
            assert flyout.geometry().center().y() > area.center().y()
            window.set_osd_enabled(False)
            flyout.audio(40, False, True)
            assert not flyout.isVisible()
            assert not settings.value("windows_flyout", True, type=bool)

    settings.setValue("windows11_flyout", True)
    settings.remove("osd_position")
    with (
        build(19045),
        patch.object(win_osd, "ShellSurface"),
        patch.object(win_osd.WindowsOSD, "start"),
        overlay(settings) as window,
    ):
        assert window.osd_position == "tl"
        window.set_visual_option("osd_position", "bl")
        assert settings.value("osd_position") == "bl"
        assert settings.value("windows11_osd_position") == "br"
        assert not window.osd_enabled and not window.flyout.active
        window.set_osd_enabled(True)
        assert settings.value("windows_flyout", False, type=bool)
        window.set_osd_enabled(False)
        assert settings.value("windows11_flyout", False, type=bool)


if __name__ == "__main__":
    app = m.QApplication([])
    verify_platforms()
    with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, LOCALAPPDATA=folder):
        ini = m.QSettings(str(Path(folder) / "profile.ini"), m.QSettings.Format.IniFormat)
        verify_profile(ini)
        for number, release in ((19045, 10), (26100, 11)):
            profile = m.QSettings(str(Path(folder) / f"win{release}.ini"), m.QSettings.Format.IniFormat)
            verify_shared_features(profile, number, release)
    print("OK: Windows 10 and 11, independent flyouts, tray, trigger settings, volume and reports")
