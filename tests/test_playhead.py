"""Check the passive playhead in both windows with no media device or network."""

import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtTest import QTest

import main as m

app = m.QApplication([])
tmp = tempfile.TemporaryDirectory()
settings = m.QSettings(str(Path(tmp.name) / "test.ini"), m.QSettings.Format.IniFormat)
settings.setValue("online_lyrics", False)
m.os.environ["LOCALAPPDATA"] = tmp.name
m.QSettings = lambda *a: settings
m.MediaWorker.start = m.AudioWorker.start = lambda self: None
m.QSystemTrayIcon.show = lambda self: None
m.Overlay._apply_click_through = m.Overlay._register_hotkeys = m.Overlay._read_autostart_state = (
    lambda self: False
)
w = m.Overlay()
f = w.flyout
for window in (w, f, w.settings_panel):
    window.setAttribute(m.Qt.WidgetAttribute.WA_DontShowOnScreen)
w.show()
w.position_timer.stop()
w.auto_hide_timer.stop()
w.idle_timer.stop()
w.worker.submit = Mock()
w.audio_worker.submit = Mock()
song = {
    "available": True,
    "app_id": "Demo",
    "artist": "Test",
    "title": "A",
    "album": "",
    "duration": 120.0,
    "can_seek": True,
    "playing": False,
    "position": 12.0,
}
margin = m.system_flyout.HALO_MARGIN


def frames():
    return w.grab().toImage(), f.grab().toImage()


def at(pos):
    w._position_anchor = pos
    w.update_position_display()
    return frames()


def settle():
    app.processEvents()
    w._art_pool.waitForDone(4000)
    app.processEvents()
    w._finish_drawing()
    app.processEvents()


try:
    w.on_media_update(song)
    art = m.QImage(144, 144, m.QImage.Format.Format_RGB32)
    art.fill(m.QColor("#216cc8"))
    w._receive_cover(w._track_signature[:4], art)
    settle()
    w._enter_mini()
    w._fold.setCurrentTime(w._fold.duration())
    f.level = 65
    f.preview()
    f.fade.setCurrentTime(f.fade.duration())
    f.intro.setCurrentTime(f.intro.duration())
    settle()
    assert w.width() == 320
    a, b = at(0.0)
    c, d = at(12.0)
    e, g = at(33.0)
    cover = w.cover.geometry().adjusted(2, 2, -2, -2)
    box = m.QRect(margin + 77, 20, 86, 86)
    assert a.copy(cover) == c.copy(cover) == e.copy(cover)
    assert b.copy(box) == d.copy(box) == g.copy(box)
    # The beam remains visible outside even while it crosses the artwork.
    assert a.pixelColor(32, 5) != c.pixelColor(32, 5)
    assert b.pixelColor(margin + 114, 6) != g.pixelColor(margin + 114, 6)
    w._apply_lyrics([(1.0, "First"), (80.0, "Second")], "Test")
    w._update_lyrics_line(33.0, animated=False)
    w._refresh_mini()
    settle()
    assert w.width() == 378
    a, b = at(60.0)
    same = frames()
    assert (a, b) == same
    with patch.object(m.time, "monotonic", return_value=700.0):
        w.update_position_display()
        assert (a, b) == frames()
    # Advancing the clock moves both views, and stopping it freezes the glint.
    with patch.object(m.time, "monotonic", return_value=100.0):
        w._toggle_playback()
    with patch.object(m.time, "monotonic", return_value=101.2):
        w.update_position_display()
        assert abs(w._playhead_position - 61.2) < 0.001
        c, d = frames()
        assert a != c and b != d
        w._toggle_playback()
        freeze = frames()
    with patch.object(m.time, "monotonic", return_value=103.0):
        w.update_position_display()
        assert frames() == freeze
    w.on_media_update({**song, "position": 0.0, "duration": 0.0})
    assert w.current_duration == 120.0 and abs(w.current_position() - 61.2) < 0.001
    w.worker.submit.reset_mock()
    spot = m.QPoint(round(w.width() * 0.51), 8)
    assert not w._can_scrub_at(spot)
    QTest.mouseClick(w, m.Qt.MouseButton.LeftButton, pos=spot)
    assert not w.progress.isSliderDown()
    assert w.current_position() == w._playhead_position
    assert not w.worker.submit.called
    QTest.mouseDClick(w, m.Qt.MouseButton.LeftButton, pos=spot)
    w._fold.setCurrentTime(0)
    assert w._idle_geometry is None
    w.on_media_update({**song, "title": "Stream", "duration": 0.0, "position": 0.0})
    assert w.current_duration == 0 and w.progress.value() == 0
    print("OK: shared clock, pause/resume, opaque covers, lyrics, clicks and unknown duration")
finally:
    w._shutdown()
    w.hide()
