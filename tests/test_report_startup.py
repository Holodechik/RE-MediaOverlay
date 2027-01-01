"""Exercise the actual application lock and crash/exit path with isolated child processes."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile


def launch(folder, step):
    env = dict(os.environ, LOCALAPPDATA=str(folder), QT_QPA_PLATFORM="offscreen",
               PYTHONPATH=str(Path(__file__).resolve().parents[1] / "src"),
               RMP_YANDEX_TOKEN="", RMP_VK_TOKEN="")
    result = subprocess.run([sys.executable, str(Path(__file__).resolve()), str(folder), step],
                            env=env, timeout=20)
    expected = 37 if step == "interrupt" else 0
    assert result.returncode == expected, (step, result.returncode)


def child(folder, step):
    import main as m
    from unittest.mock import Mock

    check_update = Mock()
    m.StartupUpdateCheck = Mock(return_value=check_update)
    profile = m.QSettings(str(folder / "settings.ini"), m.QSettings.Format.IniFormat)
    profile.setValue("online_lyrics", False)
    profile.setValue("auto_hide_fullscreen", False)
    profile.setValue("eco", True)
    m.QSettings = lambda *a: profile
    m.QStandardPaths.writableLocation = lambda kind: str(folder / "instance")
    m.MediaWorker.start = m.AudioWorker.start = lambda self: None
    m.QSystemTrayIcon.show = lambda self: None
    m.Overlay._register_hotkeys = m.Overlay._apply_click_through = lambda self: False
    m.Overlay._read_autostart_state = lambda self: False
    sys.argv = [sys.argv[0]] if step == "clean" else [sys.argv[0], "--startup"]
    original = m.Overlay.__init__

    def init(self, *args):
        original(self, *args)

        def check():
            try:
                assert step != "duplicate"
                if step == "interrupt":
                    assert self.report_dialog is None
                    self.record_event("backdrop_error")
                    # A second process must leave this session intact.
                    launch(folder, "duplicate")
                    assert self.journal.path.exists()
                    os._exit(37)
                check_update.start.assert_called_once_with()
                if step == "recover":
                    dialog = self.report_dialog
                    assert dialog and dialog.isVisible() and dialog.previous
                    dialog.prepare_button.click()
                    dialog.review_button.click()
                    assert "Background rendering failed" in dialog.report.body
                    dialog.reject()
                else:
                    assert self.report_dialog is None
                m.QApplication.quit()
            except BaseException:
                import traceback
                traceback.print_exc()
                os._exit(38)

        m.QTimer.singleShot(200 if step == "interrupt" else 1700, check)

    m.Overlay.__init__ = init
    code = m.main()
    if step == "duplicate":
        m.StartupUpdateCheck.assert_not_called()
    else:
        check_update.stop.assert_called_once_with()
        assert not (m._log_dir() / "report-session.bin").exists()
    return code


if __name__ == "__main__":
    if len(sys.argv) == 3:
        sys.exit(child(Path(sys.argv[1]), sys.argv[2]))
    with tempfile.TemporaryDirectory() as tmp:
        for step in ("interrupt", "recover", "clean"):
            launch(Path(tmp), step)
    print("OK: active session, duplicate process, forced exit, one prompt, clean restart")
