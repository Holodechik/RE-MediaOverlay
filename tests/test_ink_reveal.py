"""Offline checks for the live window reveal, edge motion and guard ownership."""

import math
import tempfile
from pathlib import Path
from unittest.mock import Mock, patch

import main as m
from flyout_guard import ShellSurface
from ink_margin import PAD, apply_ink, canvas, paint_fringe, wet_frame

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
w.position_timer.stop()
w.auto_hide_timer.stop()
w.idle_timer.stop()
w.worker.submit = Mock()
w.audio_worker.submit = Mock()


def static_edges(window):
    assert not w.ink_edges_active and window.ink_margin.isHidden()
    w._edge_time = 1.1
    w._step_edges()
    assert w._edge_time == 1.1
    frozen = window.grab().toImage()
    w._edge_time = 3.1
    assert window.grab().toImage() == frozen
    return frozen


def physical(rect, image):
    """Map both edges independently. QImage.copy expects physical pixels."""
    scale = image.devicePixelRatio()
    start = rect.topLeft() * scale
    end = (rect.bottomRight() + m.QPoint(1, 1)) * scale
    return m.QRect(start, end - m.QPoint(1, 1))


def idle_test(window):
    """Idle controls must be pixel-identical while the wet edge moves."""
    if window is w:
        boxes = [
            m.QRect(button.mapTo(w, m.QPoint()), button.size())
            for button in (
                w.play_btn,
                w.prev_btn,
                w.next_btn,
                w.project_btn,
                w.lyrics_btn,
                w.mini_btn,
                w.pin_btn,
                w.settings_btn,
                w.hide_btn,
                w.volume_mute_btn,
            )
            if button.isVisibleTo(w)
        ]
    else:
        boxes = [
            # Exclude click padding around the painted icons.
            window.actions[key]
            .adjusted(inset, inset, -inset, -inset)
            .translated(m.system_flyout.HALO_MARGIN, 0)
            for key, inset in (("previous", 6), ("toggle", 4), ("next", 6), ("open", 8))
        ]
    assert boxes
    before = window.grab().toImage()
    ratio = before.devicePixelRatio()
    for seconds in (6.5, 15, 60):
        w._edge_time = seconds
        after = window.grab().toImage()
        for rect in boxes:
            box = physical(rect, before)
            regions = (box,)
            if window is w and ratio > 1:
                # Exclude only the transparent corners of rounded hit boxes
                # where extra subpixels reveal the moving paper behind them.
                gap = round(2 * ratio)
                regions = (box.adjusted(gap, 0, -gap, 0), box.adjusted(0, gap, 0, -gap))
            for region in regions:
                assert before.copy(region) == after.copy(region), (rect, seconds)


def color_test(window):
    """Coverage may change alpha only, including in the extra canvas."""
    width = window.width() if window is w else window.panel_width
    height = window.height()
    image = m.QImage(width + 2 * PAD, height + 2 * PAD, m.QImage.Format.Format_ARGB32_Premultiplied)
    for color in ("#ff3570", "#00b788"):
        source = m.QColor(color)
        image.fill(source)
        with m.QPainter(image) as p:
            p.translate(PAD, PAD)
            apply_ink(p, w, window, width, height, 1.9)
        count = 0
        for y in range(-PAD, 18, 3):
            for x in range(0, width, 4):
                pixel = image.pixelColor(PAD + x, PAD + y)
                if pixel.alpha() > 160:
                    assert (
                        max(abs(a - b) for a, b in zip(pixel.getRgb()[:3], source.getRgb()[:3]))
                        <= 1
                    )
                    count += int(y < 0)
        assert count > 0


def bleed_test(window):
    width = window.width() if window is w else window.panel_width
    height = window.height()
    bleed = canvas(w, window, width, height)
    assert bleed.size() == m.QSize(width + PAD * 2, height + PAD * 2) * window.devicePixelRatioF()
    image = m.QImage(width + 2 * PAD, height + 2 * PAD, m.QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(m.Qt.GlobalColor.transparent)
    with m.QPainter(image) as p:
        paint_fringe(p, w, m.QRectF(PAD, PAD, width, height), w._edge_time, window)
    assert not image.pixelColor(PAD + 3, PAD + 3).alpha()
    assert all(not image.pixelColor(x, 0).alpha() for x in range(image.width()))
    assert any(image.pixelColor(x, PAD - 2).alpha() for x in range(PAD, width + PAD))


def quality_test(window):
    width = window.width() if window is w else window.panel_width
    results = {}
    for level in ("medium", "low", "high", "ultra", "medium"):
        w.set_visual_option("ink_quality", level)
        frames = wet_frame(w, window, width, window.height(), 1.7)
        assert frames is wet_frame(w, window, width, window.height(), 1.7)
        assert len(window.ink_margin.textures[0][1]) == (2 if level == "low" else 4)
        if level == "ultra":
            area, pressure, _ = window.ink_margin.bands[0]
            assert pressure.width() == area.width() * 3
            expected = min(3, math.ceil(window.devicePixelRatioF()))
        else:
            expected = 2 if level == "high" else 1
        assert frames[0][1].devicePixelRatio() == expected
        if level in results:
            assert results[level] == frames
        results[level] = frames
        color_test(window)
        bleed_test(window)
    assert results["medium"] != results["low"]
    w.set_visual_option("ink_quality", "unknown")
    assert w.ink_quality == "medium"


def return_test(panel):
    layer = panel.drop
    duration = layer.motion.duration()
    panel.close()
    assert layer.returning and not layer.sinking
    layer.motion.setCurrentTime(680)
    assert not layer.grab().isNull() and not layer.mask_image.isNull()
    w.move(w.pos() + m.QPoint(-16, 4))
    layer.motion.setCurrentTime(170)
    assert layer.origin.toPoint() == panel.landing_point()
    assert w.windowOpacity() == 1
    layer.motion.setCurrentTime(0)
    assert panel.isHidden() and layer.isHidden() and panel.windowOpacity() == 1
    assert w.impact.state() == m.QAbstractAnimation.State.Running
    w.impact.setCurrentTime(210)
    wave = w.grab().toImage()
    w.impact.setCurrentTime(w.impact.duration())
    assert wave != w.grab().toImage()
    # Double toggle during flight must finish at the intended endpoint.
    w.open_settings()
    layer.motion.setCurrentTime(240)
    splash = layer.grab().toImage()
    layer.drops, saved = [], layer.drops
    assert splash != layer.grab().toImage()
    layer.drops = saved
    panel.close()
    layer.motion.setCurrentTime(120)
    w.open_settings()
    layer.motion.setCurrentTime(duration)
    assert panel.isVisible() and not layer.kind and panel.windowOpacity() == 1
    for vanish_in_flight in (True, False):
        if not vanish_in_flight:
            w.open_settings()
            layer.motion.setCurrentTime(duration)
            w.hide()
        panel.close()
        layer.motion.setCurrentTime(305)
        if vanish_in_flight:
            assert not layer.sinking
            before = layer.point
            w.hide()
            layer.motion.setCurrentTime(300)
            assert (layer.point - before).manhattanLength() < 1
        assert layer.sinking
        layer.motion.setCurrentTime(0)
        assert panel.isHidden() and layer.isHidden() and not w.isVisible()
        assert w.impact.state() == m.QAbstractAnimation.State.Stopped
        w.show()

    # A second click during opening must not dismiss the panel.
    w.settings_btn.click()
    layer.motion.setCurrentTime(150)
    w.settings_btn.click()
    assert not layer.returning
    layer.motion.setCurrentTime(layer.motion.duration())
    panel.showMinimized()
    app.processEvents()
    w.settings_btn.click()
    assert not panel.isMinimized() and panel.isVisible()
    w.hide()
    panel.close()
    layer.motion.setCurrentTime(177)
    assert layer.sinking
    w.show()
    w.settings_btn.click()
    assert not layer.returning and not layer.sinking
    layer.motion.setCurrentTime(layer.motion.duration())
    assert panel.windowOpacity() == 1 and panel.isVisible()
    panel.hide()
    assert not w._settings_open


def monitor_fold_test(window):
    # A non-primary display can have negative coordinates. During the move
    # Qt may still have the primary screen recorded on the native window.
    previous = window.geometry()
    snap = window.options["snap_edges"]
    window.options["snap_edges"] = True
    window.resize(600, 265)
    try:
        for screen in app.screens():
            area = screen.availableGeometry()
            if area.width() < 660 or area.height() < 340:
                continue
            window.move(area.center() - window.rect().center())
            window._enter_mini()
            window._fold.setCurrentTime(round(window._fold.duration() * 0.4))
            frame = window.drop.grab().toImage()
            ratio = frame.devicePixelRatio()
            center = (window.drop.anchor.toPoint() - window.drop.pos()) * ratio
            assert frame.pixelColor(center).alpha() > 200
            # At the pearl stage the transformed player must not leave
            # single-pixel strips above the pearl or beside its shadow.
            y = center.y() - round(140 * ratio)
            assert all(frame.pixelColor(x, y).alpha() == 0 for x in range(frame.width()))
            x = center.x() - round(216 * ratio)
            assert all(frame.pixelColor(x, y).alpha() == 0 for y in range(frame.height()))
            window._fold.setCurrentTime(window._fold.duration())
            window._restore_idle()
            window._fold.setCurrentTime(0)
    finally:
        window.options["snap_edges"] = snap
        window.setGeometry(previous)


def batch_test(window):
    # A pending worker may finish after a quality change. Only publish the new frame.
    margin = window.ink_margin
    window.position_timer.start()
    margin.clear_frame()
    margin.prepare(100.0)
    ticket = margin._batch[0]
    margin.prepare(100.1)
    assert margin._batch[0] is ticket
    margin.clear_frame()
    assert ticket.is_set()
    margin.prepare(100.2)
    assert window._render_pool.waitForDone(4000)
    window.position_timer.stop()
    app.processEvents()
    assert margin._batch is None and margin.stamp[0] == 100.2
    margin.clear_frame()


def band_join_test():
    """Adjacent empty masks must erase every pixel, including fractional joins."""
    fmt = m.QImage.Format.Format_ARGB32_Premultiplied
    strip = m.QImage(80, 31, fmt)
    strip.fill(0)
    tiles = [(m.QPoint(0, y), strip) for y in (0, 31)]
    with patch("ink_margin.wet_frame", return_value=tiles):
        for scale in (1.25, 1.5, 1.75):
            image = m.QImage(m.QSize(80, 60) * scale, fmt)
            image.setDevicePixelRatio(scale)
            image.fill(m.Qt.GlobalColor.white)
            with m.QPainter(image) as p:
                p.setRenderHint(m.QPainter.RenderHint.Antialiasing)
                apply_ink(p, w, w, 80, 60, 0)
                assert p.testRenderHint(m.QPainter.RenderHint.Antialiasing)
            assert not any(image.constBits()), scale


def contact_test(window):
    """A drag must settle progressively, with one shared mask for both windows."""
    area = window.screen().availableGeometry()
    previous = window.geometry()
    margin = window.ink_margin
    snap = window.options["snap_edges"]
    window.options["snap_edges"] = True
    window.resize(570, 223)
    window.move(area.center() - window.rect().center())
    window._apply_responsive_layout(force=True)
    app.processEvents()
    window._edge_time = 2.0
    # Keep the clock and the noise fixed to measure only contact pressure.
    margin.clear_frame()

    def coverage():
        img = m.QImage(window.size(), m.QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(m.Qt.GlobalColor.white)
        with m.QPainter(img) as p:
            apply_ink(p, window, window, window.width(), window.height(), window._edge_time)
        return (
            sum(img.pixelColor(0, i).alpha() for i in range(window.height())),
            sum(img.pixelColor(i, 0).alpha() for i in range(window.width())),
        )

    def frame(t):
        clock.return_value = t
        before = margin.frames
        margin.prepare(window._edge_time)
        assert window._render_pool.waitForDone(4000)
        app.processEvents()
        assert margin.frames is before  # A worker cannot publish between the two paints.
        margin.prepare(window._edge_time)
        return coverage()

    try:
        window.position_timer.setInterval(60000)
        window.position_timer.start()
        with patch("ink_margin.monotonic", return_value=5) as clock:
            start = coverage()
            fibres = margin.textures[0][1]
            window.drag_origin = window.pos()
            window.move(area.topLeft())
            assert coverage() == start
            window.drag_origin = None  # The animation outlives the drag.
            middle = frame(5.18)
            end = frame(5.51)
            assert end == (window.height() * 255, window.width() * 255)
            assert all(lo < mid < hi for lo, mid, hi in zip(start, middle, end))
            assert margin.textures[0][1] is fibres
            window.drag_origin = window.pos()
            window.move(area.left(), area.top() + 85)
            partial = frame(5.84)
            assert partial[0] == end[0] and partial[1] < end[1]
            window.move(area.topLeft())
            assert frame(5.84) == partial  # A reversal starts at the displayed pressure.
            assert frame(6.36) == end
    finally:
        window.position_timer.stop()
        window.position_timer.setInterval(50)
        window.drag_origin = None
        window.options["snap_edges"] = snap
        margin.clear_frame()
        window.setGeometry(previous)


def edge_test(window):
    quality_test(window)
    assert w.ink_edges_active
    w._edge_time = 1.1
    before = window.grab().toImage()
    w._edge_time = 1.7
    after = window.grab().toImage()
    assert before != after
    central = window.rect().adjusted(100, 94, -100, -94)
    if not central.isValid():
        central = window.rect().adjusted(110, 0, -110, 0)
        central.setTop(window.height() // 2 - 4)
        central.setBottom(window.height() // 2 + 4)
    central = physical(central, before)
    assert before.copy(central) == after.copy(central)
    if window is w:
        cover = physical(w.cover.geometry().adjusted(1, 1, -1, -1), before)
        assert before.copy(cover) == after.copy(cover)
        if w.play_btn.isVisible():
            button = m.QRect(w.play_btn.mapTo(w, m.QPoint()), w.play_btn.size())
            button = physical(button, before)
            assert before.copy(button) == after.copy(button)
    else:
        art = physical(m.QRect(m.system_flyout.HALO_MARGIN + 74, 17, 92, 92), before)
        assert before.copy(art) == after.copy(art)
    assert window.ink_margin.testAttribute(m.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
    bleed_test(window)
    color_test(window)
    switch = w.settings_panel.ink_edges
    switch.click()
    assert window.ink_margin.canvas is None and not window.ink_margin.frames
    assert not settings.value("ink_edges", True, type=bool)
    rounded = static_edges(window)
    assert rounded != before
    switch.click()
    assert settings.value("ink_edges", False, type=bool)
    assert w.ink_edges_active


try:
    w.on_media_update(
        {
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
    )
    reveal = w.entrance
    for width, height in ((560, 196), (790, 267), (1200, 680)):
        w.hide()
        w.resize(width, height)
        w._show_overlay()
        assert reveal.isVisible() and reveal.geometry() == w.rect()
        assert reveal.testAttribute(m.Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        assert w.windowOpacity() == 0.0
        reveal.motion.setCurrentTime(205)
        early = w.grab().toImage()
        center = early.rect().center()
        assert early.pixelColor(center).alpha() > 220
        assert early.pixelColor(32, 30).alpha() == 0
        assert early.pixelColor(width - 50, 22).alpha() == 0
        reveal.motion.setCurrentTime(660)
        middle = w.grab().toImage()
        assert middle != early and middle.pixelColor(center).alpha() > 0
        w._show_overlay()
        assert reveal.motion.currentTime() == 660
        reveal.motion.setCurrentTime(reveal.motion.duration())
        assert not reveal.isVisible() and reveal.mask_image.isNull() and w.windowOpacity() == 1.0
        final = w.grab().toImage()
        assert final.pixelColor(32, 30).alpha() > 180
        assert middle.pixelColor(center).alpha() >= final.pixelColor(center).alpha()
    switch = w.settings_panel.ink_edges
    assert switch.isEnabled() and not switch.isChecked()
    assert not settings.contains("ink_edges")
    static_edges(w)
    switch.click()
    edge_test(w)
    idle_test(w)
    w.settings_panel.eco.click()
    assert switch.isChecked() and not switch.isEnabled()
    static_edges(w)
    w.settings_panel.eco.click()
    assert switch.isEnabled() and switch.isChecked() and w.ink_edges_active
    w.hide()
    w._show_overlay()
    reveal.motion.setCurrentTime(555)
    w._enter_mini()
    w._fold.setCurrentTime(w._fold.duration())
    assert reveal.isHidden()
    edge_test(w)
    f.preview()
    f.intro.setCurrentTime(f.intro.duration())
    f.fade.setCurrentTime(f.fade.duration())
    edge_test(f)
    idle_test(f)

    switch.click()
    static_edges(w)
    static_edges(f)

    # Verify a rapid skip while the last two backgrounds are still blending.
    def replace_background(color):
        w._backdrop = m.QPixmap(720, 400)
        w._backdrop.fill(m.QColor(color))
        return f.grab().toImage()

    before = f.grab().toImage()
    assert replace_background("#2bacc0") == before
    f.blend.setCurrentTime(320)
    halfway = f.grab().toImage()
    assert halfway != before
    assert replace_background("#df4261") == halfway
    f.blend.setCurrentTime(f.blend.duration())
    assert f.grab().toImage() != halfway and f._previous_bg is None
    f.hide()
    assert f._bg is None
    w._restore_idle()
    w._fold.setCurrentTime(0)
    # Each new surface is transparent outside the moving reveal from frame one.
    if not switch.isChecked():
        switch.click()
    # A small virtual screen may force the player flush against both sides.
    # Check the free corner here. Docked corners are covered in contact_test.
    snap = w.options["snap_edges"]
    w.options["snap_edges"] = False
    w.hide()
    w._show_overlay()
    for t in (220, 580, 825, 1130, 1360):
        reveal.motion.setCurrentTime(t)
        frame = w.grab().toImage()
        if reveal.t >= 0.225:
            assert (
                reveal.mask_image.size()
                == m.QSize(w.width() + 2 * PAD, w.height() + 2 * PAD) * w.devicePixelRatioF()
            )
        assert frame.pixelColor(0, 0).alpha() == 0
    reveal.finish()
    w.options["snap_edges"] = snap
    w.open_settings()
    layer = w.settings_panel.drop
    assert layer.kind == "settings" and w.windowOpacity() == 1
    assert layer.origin.toPoint() == w.settings_btn.mapToGlobal(w.settings_btn.rect().center())
    layer.motion.setCurrentTime(150)
    assert not layer.grab().isNull()
    layer.motion.setCurrentTime(layer.motion.duration())
    assert layer.kind is None and w.settings_panel.windowOpacity() == 1
    return_test(w.settings_panel)
    batch_test(w)
    band_join_test()
    contact_test(w)
    f.preview()
    f.fade.setCurrentTime(f.fade.duration())
    f.intro.setCurrentTime(f.intro.duration())
    f._animate(False)
    f.drop.motion.setCurrentTime(345)
    assert f.drop.kind == "close"
    f._present()
    f.drop.motion.setCurrentTime(0)
    assert f.isVisible() and f.alpha == 1.0 and f.windowOpacity() == 1 and not f.drop.kind
    f._animate(False)
    f.drop.motion.setCurrentTime(f.drop.motion.duration())
    assert f.isHidden()
    for compact in (False, True):
        if compact:
            w._enter_mini()
            w._fold.setCurrentTime(w._fold.duration())
        w._dismiss()
        w.drop.motion.setCurrentTime(400)
        assert w.drop.kind == "close"
        ball = w.drop.grab().toImage()
        pos = (w.drop.anchor.toPoint() - w.drop.pos()) * ball.devicePixelRatio()
        assert ball.pixelColor(pos).alpha() > 220
        assert ball.pixelColor(0, 0).alpha() == 0
        w._show_overlay()
        w.drop.motion.setCurrentTime(0)
        assert w.windowOpacity() == 1.0 and w.isVisible()
        w._dismiss()
        w.drop.motion.setCurrentTime(w.drop.motion.duration())
        assert w.isHidden() and w.drop.isHidden()
        w._show_overlay()
        reveal.finish()
    switch.click()
    monitor_fold_test(w)
    w.hide()
    w.options["eco"] = True
    w._show_overlay()
    assert reveal.isHidden()
    # Do not touch the live shell in the test suite.
    fake = Mock(owned=None)
    fake.locate.return_value = (12, 44)
    fake.region.return_value = 2
    ShellSurface.update(fake, True)
    fake.set_region.assert_not_called()
    fake.region.return_value = 0
    fake.create.return_value = 98
    ShellSurface.update(fake, True)
    fake.set_region.assert_called_once_with(44, 98, True)
    fake.region.return_value = 1
    ShellSurface.update(fake, False)
    fake.set_region.assert_called_with(44, None, True)
    assert fake.owned is None
    print(
        "OK: live entrance, three window sizes, fold interruption, opt-in ink edges, eco and shell restore"
    )
finally:
    w._shutdown()
    w.hide()
