"""Compare the separately painted ink fringe and panel to a single pass.

Run with QT_SCALE_FACTOR=1.25 or 1.75 to exercise fractional physical sizes.
"""

import os
import tempfile
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock, patch

from PySide6.QtCore import QPoint, QRectF, QSignalBlocker, QSize, Qt
from PySide6.QtGui import QRegion

import ink_margin as ink
import main as m
from ink_margin import PAD
from system_flyout import HALO_MARGIN


def image(width, height):
    result = m.QImage(QSize(width, height) * ratio, m.QImage.Format.Format_ARGB32_Premultiplied)
    result.fill(Qt.GlobalColor.transparent)
    result.setDevicePixelRatio(ratio)
    return result


def compare(host, *, masked=True, track=True, seeking=False, transparency=0):
    player = host is w
    w.options["player_transparency"] = w.options["mini_transparency"] = transparency
    w._has_track = track
    with QSignalBlocker(w.progress):
        w.progress.setValue(round(0.417 * w.progress.maximum()))
        w.progress.setSliderDown(seeking)
    width = host.width() if player else host.panel_width
    height = host.height()
    inside = QSize(width, height) * ratio
    area = QRectF(PAD, PAD, width, height)
    frame = image(width + 2 * PAD, height + 2 * PAD)
    expected = image(width + 2 * PAD, height + 2 * PAD)
    with nullcontext() if masked else patch.object(ink, "apply_ink"):
        center = image(host.width(), host.height())
        with m.QPainter(center) as p:
            host.render(p, QPoint(), QRegion(), m.QWidget.RenderFlag.DrawWindowBackground)
        border = image(width + 2 * PAD, height + 2 * PAD)
        with m.QPainter(border) as p:
            p.setOpacity(1 - transparency / 100)
            ink.paint_fringe(p, w, area, w._edge_time, host)
        with m.QPainter(frame) as p:
            p.drawImage(PAD if player else PAD - HALO_MARGIN, PAD, center)
            p.drawImage(0, 0, border)
        with m.QPainter(expected) as p:
            p.translate(PAD, PAD)
            p.drawPixmap(-PAD, -PAD, ink.canvas(w, host, width, height))
            p.setRenderHint(m.QPainter.RenderHint.Antialiasing)
            if player:
                w._paint_elapsed(p, width, height, w.compact_bar.isVisibleTo(w), bleed=PAD)
            else:
                w.paint_playhead(p, width, height, shade=True, bleed=PAD)
            ink.apply_ink(p, w, host, width, height, w._edge_time)
            if transparency:
                p.setCompositionMode(m.QPainter.CompositionMode.CompositionMode_DestinationIn)
                alpha = round(255 * (100 - transparency) / 100)
                p.fillRect(-PAD, -PAD, width + 2 * PAD, height + 2 * PAD, m.QColor(0, 0, 0, alpha))

    start = round(PAD * ratio)
    end_x, end_y = start + inside.width(), start + inside.height()

    # Ignore control glyphs in the corners. The reflected surface must be
    # identical on the two sides. Clipped mask interpolation can round by 3.
    def check(x, y):
        actual = frame.pixel(x, y)
        ideal = expected.pixel(x, y)
        if actual != ideal:
            delta = max(abs((actual >> k & 255) - (ideal >> k & 255)) for k in (0, 8, 16, 24))
            assert delta <= (3 if masked else 0), (host.size(), ratio, x, y, delta)

    for x in (start, end_x):
        for y in range(start + 8, end_y - 8):
            if not masked and not track:
                assert frame.pixel(x - 1, y) == frame.pixel(x, y)
            check(x - 1, y)
            check(x, y)
    for y in (start, end_y):
        for x in range(start + 8, end_x - 8):
            if not masked and not track:
                assert frame.pixel(x, y - 1) == frame.pixel(x, y)
            check(x, y - 1)
            check(x, y)


def verify(host):
    compare(host, masked=False, track=False)
    compare(host, track=False)
    compare(host, masked=False)
    compare(host)
    if host is w:
        compare(host, transparency=38, seeking=True)
        compare(host, transparency=72, track=False)


def run():
    w.show()
    w.options.update(ink_edges=True, eco=False, snap_edges=False)
    w.ink_quality = os.getenv("INK_TEST_QUALITY", "ultra")
    w._edge_time = 2.3
    w.current_duration = 100
    w._backdrop = m.QPixmap(720, 400)
    w._backdrop.fill(m.QColor("#ee1133"))
    with m.QPainter(w._backdrop) as p:
        for i in range(0, 720, 3):
            p.fillRect(i, 0, 1, 400, m.QColor("#99aa21"))
        for i in range(0, 400, 3):
            p.fillRect(0, i, 720, 1, m.QColor("#aa01ff"))
    w._panel_color = m.QColor("#ecd023")
    w._accent_color = m.QColor("#ec22c2")
    w.entrance.finish()
    for delta in range(4):
        w.resize(560 + delta, 240 + delta)
        w._layout_debounce.stop()
        w._apply_responsive_layout(force=True)
        verify(w)
    w._enter_mini()
    w._fold.setCurrentTime(w._fold.duration())
    verify(w)
    f = w.flyout
    f.preview()
    f.fade.setCurrentTime(f.fade.duration())
    f.intro.setCurrentTime(f.intro.duration())
    verify(f)
    print("All 34 ink seam checks OK", ratio, w.ink_quality)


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
        w = m.Overlay()
        for window in (w, w.flyout, w.settings_panel):
            window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen)
        ratio = w.devicePixelRatioF()
        w.position_timer.stop()
        w.auto_hide_timer.stop()
        w.idle_timer.stop()
        w.worker.submit = Mock()
        w.audio_worker.submit = Mock()
        try:
            run()
        finally:
            w._shutdown()
            w.hide()
