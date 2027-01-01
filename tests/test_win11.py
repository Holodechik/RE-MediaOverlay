"""Check the Windows 11 flyout path on either Windows release, offscreen."""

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
    with build(19045), patch.object(win_osd.WindowsOSD, "start"), overlay(settings) as window:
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
    print("OK: Windows versions, independent flyout settings, tray, startup and volume")
