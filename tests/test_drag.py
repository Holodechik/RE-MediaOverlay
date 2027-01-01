"""Headless checks for soft contact, first-paint ordering and alpha filtering."""

import itertools
import os
import tempfile
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent

import ink_margin as ink
import main as m


def check_feather():
    # A straight control edge used to jump from zero support to 135 in one
    # row. Across a flat field, pressure must now rise continuously.
    area = m.QRect(-ink.PAD, -ink.PAD, 712, 140)
    field = ink.distance_map(area, 560, 246, [(30, 7, 404, 25)], 50, 57, (), 3)
    samples = [field.pixel(600, (ink.PAD + y) * 3) & 255 for y in range(-19, 5)]
    assert samples == sorted(samples)
    assert max(b - a for a, b in itertools.pairwise(samples)) < 45
    assert len(set(samples)) >= 17
    for scale in (1, 2, 3):
        original = m.QImage(64, 64, m.QImage.Format.Format_ARGB32_Premultiplied)
        original.fill(0)
        with m.QPainter(original) as p:
            p.fillRect(32, 0, 32, 64, Qt.GlobalColor.black)
        softened = ink._soften_mask(original.copy(), scale)
        with patch.object(ink, "_native", None):
            portable = ink._soften_mask(original.copy(), scale)
        line = [softened.pixel(x, 35) >> 24 for x in range(64)]
        assert line[0] == 0 and line[-1] == 255 and line == sorted(line)
        assert 0 < line[31] < line[32] < 255
        assert max(abs((portable.pixel(x, 35) >> 24) - a) for x, a in enumerate(line)) <= 2


def check_drag(w):
    w.resize(570, 220)
    w.options["snap_edges"] = True
    w.show()
    w.entrance.finish()
    w.position_timer.stop()
    w.idle_timer.stop()
    w.auto_hide_timer.stop()
    w.options["ink_edges"] = True
    w.ink_quality = "medium"
    w.move(95, 155)
    w._apply_responsive_layout(force=True)
    app.processEvents()
    w.ink_margin.sync()
    w._step_edges()
    app.processEvents()
    for edge in (0, 400):
        positions = [w._magnet_axis(edge + d, 0, 400)[0] for d in range(-55, 56)]
        assert all(0 <= b - a <= 2 for a, b in itertools.pairwise(positions))
        assert positions[55] == edge
    offset = QPoint(275, 12)
    left = Qt.MouseButton.LeftButton
    none = Qt.MouseButton.NoButton

    def send(kind, raw):
        point = raw + offset
        event = QMouseEvent(
            kind,
            QPointF(point - w.pos()),
            QPointF(point),
            none if kind == QEvent.Type.MouseMove else left,
            none if kind == QEvent.Type.MouseButtonRelease else left,
            Qt.KeyboardModifier.NoModifier,
        )
        m.QApplication.sendEvent(w, event)

    send(QEvent.Type.MouseButtonPress, w.pos())
    with patch.object(w, "grab", wraps=w.grab) as grab:
        for i in range(85, 11, -1):
            send(QEvent.Type.MouseMove, QPoint(i, i))
            w._flush_drag()
        assert w.ink_margin.dragging and grab.call_count == 1
        assert w.ink_margin.pos() == w.pos() - QPoint(ink.PAD, ink.PAD)
        assert w.pos().x() > 0
        start = w.pos()
        send(QEvent.Type.MouseButtonRelease, QPoint(12, 12))
        assert w._dock_motion.state() == m.QAbstractAnimation.State.Running
        assert w.pos() == start
        w._dock_motion.setCurrentTime(90)
        assert 0 < w.x() < start.x()
        w._dock_motion.setCurrentTime(w._dock_motion.duration())
        assert w.pos() == QPoint(0, 0)
        assert not w.ink_margin.dragging and not w._drag_timer.isActive()
    w.set_visual_option("snap_edges", False)
    send(QEvent.Type.MouseButtonPress, w.pos())
    send(QEvent.Type.MouseMove, QPoint(10, 9))
    send(QEvent.Type.MouseButtonRelease, QPoint(12, 8))
    assert w.pos() == QPoint(12, 8)
    w.set_visual_option("ink_edges", False)


def check_continuity(w):
    # A worker may already be ahead of the visible ink when the pointer goes down.
    margin = w.ink_margin
    w.options.update(ink_edges=True, draw_brush=True)
    w.background_style = "brush"
    w._backdrop = m.QPixmap(512, 288)
    w._backdrop.fill(m.QColor("#255284"))
    target = w._backdrop.toImage()
    target.fill(m.QColor("#d35985"))
    w._set_backdrop([target])
    w._drawing.setCurrentTime(w._drawing.duration() // 3)
    margin.sync()
    app.processEvents()
    w.position_timer.start(10000)
    try:
        shown = margin.stamp[0]
        w._edge_time += 0.04
        margin.prepare(w._edge_time)
        margin.begin_drag()
        assert w._drawing.state() == m.QAbstractAnimation.State.Paused
        at = w._drawing.currentTime()
        stroke = w._paint_progress
        w._edge_time += 5.0
        margin.prepare(w._edge_time)
        app.processEvents()
        assert w._drawing.currentTime() == at and w._paint_progress == stroke
        assert margin.phase(w._edge_time) == shown
        assert w.flyout.ink_margin.phase(w._edge_time) == w._edge_time
        margin.end_drag()
        assert w._drawing.state() == m.QAbstractAnimation.State.Running
        assert w._drawing.currentTime() == at and w._paint_progress == stroke
        assert abs(margin.phase(w._edge_time + 0.02) - shown - 0.02) < 1e-8
        w._drawing.pause()
        margin.begin_drag()
        margin.end_drag()
        assert w._drawing.state() == m.QAbstractAnimation.State.Paused
    finally:
        w.position_timer.stop()
        w._finish_drawing()
        w.set_visual_option("ink_edges", False)


def mask_image(w):
    image = m.QImage(
        w.width() + ink.PAD * 2, w.height() + ink.PAD * 2,
        m.QImage.Format.Format_ARGB32_Premultiplied,
    )
    image.fill(Qt.GlobalColor.white)
    with m.QPainter(image) as p:
        p.translate(ink.PAD, ink.PAD)
        ink.apply_ink(p, w, w, w.width(), w.height(), w._edge_time)
    return image


def check_resize(w):
    # Exercise expansion, reversal and a new gesture before the old grain lands.
    margin = w.ink_margin
    w.resize(591, 239)
    w.move(36, 44)
    w.options["ink_edges"] = True
    w.ink_quality = "ultra"
    w._apply_responsive_layout(force=True)
    margin.sync()
    app.processEvents()
    w.position_timer.start(10000)
    try:
        for sizes in (((640, 296), (769, 363), (579, 207)), ((873, 441), (651, 271))):
            w.begin_interactive_resize()
            assert margin.resizing and margin.dragging and not w.windowOpacity()
            previous = margin.frames
            m.QApplication.sendEvent(w, QEvent(QEvent.Type.UngrabMouse))
            for width, height in sizes:
                w.resize(width, height)
                assert abs(w.cover.geometry().center().x() - w.rect().center().x()) <= 1
                assert w.cover.geometry().bottom() < w.track_info_widget.mapTo(w, QPoint()).y()
                w._step_edges()
                app.processEvents()
                assert margin.resizing and margin.frames is previous
                assert margin._batch is None
                assert margin.geometry() == w.geometry().adjusted(
                    -ink.PAD, -ink.PAD, ink.PAD, ink.PAD
                )
                assert margin._drag_frame.size() == w.size() * w.devicePixelRatioF()
                # The full centre, including all joins of the stretched image,
                # must have uninterrupted coverage on a single native surface.
                frame = margin.grab().toImage()
                inset = round((ink.PAD + ink.DEPTH + 1) * frame.devicePixelRatio())
                core = frame.copy(frame.rect().adjusted(inset, inset, -inset, -inset))
                assert not core.isNull() and 0 not in bytes(core.constBits())[3::4]
            frozen = mask_image(w)
            phase = margin.stamp[0]
            w._edge_time += 3
            w.end_interactive_resize()
            assert margin.resizing and margin._batch is not None
            assert margin._batch[2][0] == phase
            w._edge_time += 0.5
        assert w._render_pool.waitForDone(10000)
        app.processEvents()
        assert not margin.resizing and not margin.dragging and w.windowOpacity()
        assert margin.shape[:2] == (w.width(), w.height())
        assert margin.layout_key == margin._spec()
        assert margin.stamp[0] == phase
        resumed = mask_image(w)
        # Compare at logical DPI. A higher-resolution mask may round the
        # individual samples differently at fractional screen scales.
        if w.devicePixelRatioF() == 1:
            assert resumed == frozen
        assert margin._resize_blend is not None
        w._edge_time += 0.4
        margin.prepare(w._edge_time)
        assert w._render_pool.waitForDone(10000)
        app.processEvents()
        margin._present_ready(margin._spec())
        assert margin._resize_blend is None and margin.stamp[0] > phase
    finally:
        w.position_timer.stop()
        w.set_visual_option("ink_edges", False)


def check_launch(w):
    w.hide()
    for _ in range(3):
        w._show_overlay()
        reveal = w.entrance
        assert reveal.motion.state() == m.QAbstractAnimation.State.Paused
        assert w.windowOpacity() == 0 and reveal.t == 0
        assert w.grab().toImage().pixelColor(24, 21).alpha() == 0
        app.processEvents()
        app.processEvents()
        assert reveal.motion.state() == m.QAbstractAnimation.State.Running
        assert w.windowOpacity() == 1
        reveal.motion.setCurrentTime(reveal.motion.duration())
        w._dismiss()
        w.drop.motion.setCurrentTime(w.drop.motion.duration())
        assert w.isHidden() and w.windowOpacity() == 0
    w._show_overlay()
    w.entrance.finish()
    w.open_settings()
    layer = w.settings_panel.drop
    fixed = layer.geometry()
    for ms in (120, 230, 375, 431, 517, 685):
        layer.motion.setCurrentTime(ms)
        assert layer.geometry() == fixed
    layer.motion.setCurrentTime(layer.motion.duration())
    panel = w.settings_panel
    for pinned in (True, False, True):
        # The overlay recreates its native handle when its flags change.
        with patch.object(w, "_register_hotkeys"):
            w.set_pinned(pinned)
        app.processEvents()
        assert panel.isVisible() and not panel.isModal()
        assert panel.windowHandle().transientParent() == w.windowHandle()
        assert bool(panel.windowHandle().flags() & Qt.WindowType.WindowStaysOnTopHint) == pinned


if __name__ == "__main__":
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = m.QApplication([])
    check_feather()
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
            check_drag(player)
            check_continuity(player)
            check_resize(player)
            check_launch(player)
        finally:
            player._shutdown()
            player.hide()
    print("OK: smooth magnet, bounded capture, feathering, first frame and single splash surface")
