"""Regression checks for partial updates, background reuse and paused playback."""

import os
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtCore import QEvent, QObject
from PySide6.QtGui import QRegion

import main as m


class Damage(QObject):
    def __init__(self):
        super().__init__()
        self.region = QRegion()

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Paint:
            self.region |= event.region()
        return False

    def take(self):
        app.processEvents()
        region, self.region = self.region, QRegion()
        return region


def check_updates(w):
    w.resize(980, 440)
    w.show()
    w.position_timer.stop()
    w.auto_hide_timer.stop()
    w.idle_timer.stop()
    w.worker.submit = Mock()
    w.audio_worker.submit = Mock()
    song = {
        "available": True,
        "app_id": "Offline",
        "title": "A",
        "artist": "Test",
        "duration": 240.0,
        "playing": False,
        "can_seek": True,
        "can_previous": True,
        "can_next": True,
        "position": 120.0,
    }
    w.on_media_update(song)
    w._cover_timeout.stop()
    w.entrance.finish()
    w._finish_drawing()
    w._layout_debounce.stop()
    w._apply_responsive_layout(force=True)
    for _ in range(4):
        app.processEvents()
    damage = Damage()
    w.installEventFilter(damage)
    with patch.object(m, "make_transport_icon", wraps=m.make_transport_icon) as draw:
        for _ in range(10):
            w.on_media_update(song)
        assert not draw.called
        assert damage.take().isEmpty()
        w.on_media_update(dict(song, can_previous=False))
        assert not w.prev_btn.isEnabled() and draw.called
        draw.reset_mock()
        w.on_media_update(dict(song, playing=True))
        assert "pause" in [call.args[0] for call in draw.call_args_list]
    w.on_media_update(song)
    damage.take()
    w._position_anchor = 120.05
    w.update_position_display()
    moved = damage.take()
    assert moved.contains(w.rect().center())
    assert sum(r.width() * r.height() for r in moved) < w.width() * w.height() // 5
    w.progress.setValue(w.progress.maximum() // 4)
    backward = damage.take()
    assert backward.contains(m.QRect(w.width() // 4, 2, w.width() // 4, w.height() - 4))
    for pressed in (True, False):
        w.progress.setSliderDown(pressed)
        assert damage.take().contains(m.QPoint(3, w.height() // 2))

    # Unchanged pixels in the final background are valid for any playhead.
    snapshot = w.grab().toImage()
    saved = w._glass_layer
    assert saved is not None
    assert w.grab().toImage() == snapshot and w._glass_layer is saved
    w._is_resizing = True
    assert w.grab().toImage() == snapshot and w._glass_layer is None
    w._is_resizing = False
    w.grab()
    saved = w._glass_layer
    w._pool_colors = [m.QColor("#af3030"), m.QColor("#443cff")]
    w.grab()
    assert w._glass_layer is not saved
    saved = w._glass_layer
    w.background_opacity = 0.21
    assert w.grab().toImage() != snapshot and w._glass_layer is not saved
    w.hide()
    assert w._glass_layer is None
    with patch.object(w.audio_worker, "isRunning", return_value=True):
        w._last_audio_refresh = 0
        w.audio_worker.submit.reset_mock()
        w._refresh_app_volume_state()
        assert not w.audio_worker.submit.called
        w.show()
        assert w.audio_worker.submit.called


def check_art(w):
    image = m.QImage(127, 129, m.QImage.Format.Format_RGB32)
    image.fill(m.QColor("#fff"))
    with patch.object(w, "_art_id", wraps=w._art_id) as identify:
        fingerprint = w._cached_art_id(image)
        assert w._cached_art_id(m.QImage(image)) == fingerprint
        assert identify.call_count == 1
        image.fill(m.QColor("#ab0123"))
        assert w._cached_art_id(image) != fingerprint
        assert identify.call_count == 2
        for n in range(35):
            image.fill(m.QColor(n, n, n))
            w._cached_art_id(image)
        assert len(w._art_ids) <= 16


if __name__ == "__main__":
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = m.QApplication([])
    with tempfile.TemporaryDirectory() as root:
        settings = m.QSettings(str(Path(root) / "test.ini"), m.QSettings.Format.IniFormat)
        settings.setValue("online_lyrics", False)
        os.environ["LOCALAPPDATA"] = root
        m.QSettings = lambda *a: settings
        m.MediaWorker.start = m.AudioWorker.start = lambda self: None
        m.QSystemTrayIcon.show = lambda self: None
        m.Overlay._apply_click_through = m.Overlay._register_hotkeys = (
            m.Overlay._read_autostart_state
        ) = lambda self: False
        player = m.Overlay()
        try:
            check_updates(player)
            check_art(player)
        finally:
            player._shutdown()
            player.hide()
    print("Partial repaints, glass, cover IDs, transport and audio polling OK")
