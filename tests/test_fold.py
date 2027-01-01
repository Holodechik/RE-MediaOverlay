"""Exercise player transitions offline, including lyrics arriving during a fold."""

import tempfile
from pathlib import Path
from unittest.mock import patch

import main as m
from ink_margin import PAD, apply_ink, docked, paint_fringe

app = m.QApplication([])
tmp = tempfile.TemporaryDirectory()
settings = m.QSettings(str(Path(tmp.name).resolve() / "test.ini"), m.QSettings.Format.IniFormat)
m.os.environ["LOCALAPPDATA"] = tmp.name
m.QSettings = lambda *a: settings
m.MediaWorker.start = m.AudioWorker.start = lambda self: None
m.QSystemTrayIcon.show = lambda self: None
m.Overlay._apply_click_through = m.Overlay._register_hotkeys = m.Overlay._read_autostart_state = (
    lambda self: False
)
settings.setValue("online_lyrics", False)
w = m.Overlay()
w.setAttribute(m.Qt.WidgetAttribute.WA_DontShowOnScreen)
w.settings_panel.setAttribute(m.Qt.WidgetAttribute.WA_DontShowOnScreen)
w.show()
w.auto_hide_timer.stop()
w.move(320, 210)
w.resize(680, 210)
settings.setValue("online_lyrics", False)
w.set_visual_option("online_lyrics", False)

w.resize(681, 223)
area = w.screen().availableGeometry()
rows = [(2.0, "First lyric"), (8.0, "Another line"), (16.0, "Third line")]


def lyrics(on):
    if on:
        w.lyrics_enabled = True
        w._lyrics_open = True
        w._apply_lyrics(rows, "Test")
        w._update_lyrics_line(3.0, animated=False)
    else:
        w.set_lyrics_enabled(False)
    app.processEvents()
    if w._idle_geometry is None:
        w._apply_responsive_layout(force=True)
        app.processEvents()


def corner(size, right, bottom):
    return area.topLeft() + m.QPoint(
        area.width() - size.width() if right else 0, area.height() - size.height() if bottom else 0
    )


def verify_corner(right, bottom):
    assert w.pos() == corner(w.size(), right, bottom), (right, bottom, w.geometry(), area)


def check_contact():
    width, height = w.width(), w.height()
    for right, bottom in ((False, False), (False, True), (True, False), (True, True)):
        w.move(corner(w.size(), right, bottom))
        assert set(docked(w, w)) == {2 if right else 0, 3 if bottom else 1}
        x, y = width - 1 if right else 0, height - 1 if bottom else 0
        for stamp in (0.34, 3.8):
            img = m.QImage(
                width + 2 * PAD, height + 2 * PAD, m.QImage.Format.Format_ARGB32_Premultiplied
            )
            img.fill(0)
            with m.QPainter(img) as p:
                p.translate(PAD, PAD)
                p.fillRect(w.rect(), m.Qt.GlobalColor.white)
                apply_ink(p, w, w, width, height, stamp)
                paint_fringe(p, w, m.QRectF(w.rect()), stamp, w)
            for i in range(height):
                assert img.pixelColor(PAD + x, PAD + i).alpha() == 255
            for i in range(width):
                assert img.pixelColor(PAD + i, PAD + y).alpha() == 255
            # Free ends of the seal must feather into the external artwork,
            # never stop in a one-pixel step right at the window boundary.
            assert img.pixelColor(PAD + x, PAD + (-4 if bottom else height + 3)).alpha() > 0
            assert img.pixelColor(PAD + (-4 if right else width + 3), PAD + y).alpha() > 0
            raw = bytes(img.constBits())[3::4]
            stride = img.width()
            assert not any(
                raw[(PAD + width if right else 0) + i :: stride].strip(b"\0") for i in range(PAD)
            )
            start = stride * (PAD + height if bottom else 0)
            assert not any(raw[start : start + stride * PAD])
    w.set_visual_option("snap_edges", False)
    assert not docked(w, w)
    w.set_visual_option("snap_edges", True)
    w.move(area.center() - w.rect().center())
    assert not docked(w, w)


def check_drag():
    # Keep both native test windows off screen. Let the margin run its normal
    # move path, as if the player were on the desktop.
    margin = w.ink_margin
    margin.setAttribute(m.Qt.WidgetAttribute.WA_DontShowOnScreen)
    with patch.object(w, "testAttribute", return_value=False):
        margin.sync()
        margin.begin_drag()
        assert w.windowOpacity() == 0 and margin._drag_frame is not None
        for offset in (85, 32, 0, 58, 125):
            w.move(area.topLeft() + m.QPoint(offset, 149))
            w._step_edges()
            assert margin.pos() == w.pos() - m.QPoint(PAD, PAD)
            image = margin.grab().toImage()
            dpr = image.devicePixelRatio()
            box = m.QRect(m.QPoint(PAD, PAD) * dpr, w.size() * dpr)
            # The cached layer now holds controls only. Compare the combined
            # drag surface with an independent, ordinary full player render.
            with patch.object(margin, "_drag_frame", None):
                expected = w.grab().toImage()
            actual = image.copy(box)
            assert actual.size() == expected.size()
            if actual != expected:
                # Drawing the glow and a glyph on transparency rounds their
                # premultiplied colours separately. Keep the actual ink strict.
                controls = margin._drag_frame.toImage()
                front = bytes(controls.constBits())
                a, b = bytes(actual.constBits()), bytes(expected.constBits())
                delta = [abs(x - y) for x, y in zip(a, b, strict=True)]
                assert max(delta[3::4]) <= 2
                assert sum(delta) / len(delta) < 0.1
                assert all(d <= (6 if front[i | 3] else 3) for i, d in enumerate(delta)), offset
        margin.end_drag()
        assert w.windowOpacity() == 1 and margin._drag_frame is None
        assert not margin.grab().toImage().pixelColor(image.rect().center()).alpha()
        margin.begin_drag()
        w.set_visual_option("ink_edges", False)
        assert w.windowOpacity() == 1 and margin.isHidden() and margin._drag_frame is None
    w.set_visual_option("ink_edges", True)


def restore():
    w._restore_idle()
    w._fold.setCurrentTime(1)
    final_cover = w.cover.geometry()
    w._fold.setCurrentTime(0)
    app.processEvents()
    assert w._idle_geometry is None and not w._folding
    assert w.cover.geometry() == final_cover, (w.cover.geometry(), final_cover)


def check_fold(right, bottom, with_text):
    w.move(corner(w.size(), right, bottom))
    start = w.geometry()
    before = w.grab().toImage()
    w._enter_mini()
    assert w._folding and w.drop.kind == "fold"
    assert w.drop.frame.toImage() == before
    duration = w._fold.duration()
    geometries = set()
    for part in (0, 0.12, 0.31, 0.43, 0.50, 0.65, 0.85, 0.96, 1):
        w._fold.setCurrentTime(round(duration * part))
        verify_corner(right, bottom)
        geometries.add(w.geometry().getRect())
        if part == 0.31:
            frame = w.drop.grab()
            assert not w.drop.mask_image.isNull() and w.drop.strokes
            assert frame.toImage() == w.drop.grab().toImage()
        if part == 0.50:
            image = w.drop.grab().toImage()
            center = w.drop.anchor.toPoint() - w.drop.pos()
            assert image.pixelColor(center).alpha() > 220
            assert not image.pixelColor(center.x() - 48, center.y()).alpha()
        assert not w.grab().isNull()
    assert len(geometries) == 2
    assert w.windowOpacity() == 1.0 and not w.drop.isVisible()
    assert w.mini_lyrics.isVisible() == with_text
    assert not w.mini_lyrics.before
    assert w.size() == (m.QSize(378, 116) if with_text else m.QSize(320, 76))
    restore()
    assert w.geometry() == start


try:
    w.position_timer.stop()
    w.idle_timer.stop()
    w.on_media_update(
        {
            "available": True,
            "app_id": "offline",
            "title": "Folding a long title " * 4,
            "artist": "Artist",
            "duration": 60.0,
            "position": 3.0,
            "playing": False,
        }
    )
    for enabled in (True, False):
        lyrics(enabled)
        for right, bottom in ((False, False), (False, True), (True, False), (True, True)):
            check_fold(right, bottom, enabled)
    print("All four corners, one switch at the drop, stable source frame OK")
    # Fold without lyrics, receive them mid-animation and change size twice.
    w._enter_mini()
    w._fold.setCurrentTime(130)
    lyrics(True)
    w._fold.setCurrentTime(w._fold.duration())
    app.processEvents()
    assert w.size() == m.QSize(378, 116)
    verify_corner(True, True)
    lyrics(False)
    verify_corner(True, True)
    lyrics(True)
    verify_corner(True, True)
    restore()
    verify_corner(True, True)
    # A user move while compact defines a new corner, including on restart.
    w._enter_mini()
    w._fold.setCurrentTime(w._fold.duration())
    w.move(corner(w.size(), False, True))
    w._save_position()
    assert settings.value("position") == corner(w._idle_geometry.size(), False, True)
    restore()
    verify_corner(False, True)
    w._enter_mini()
    w._fold.setCurrentTime(135)
    restore()
    verify_corner(False, True)
    w.options["snap_edges"] = False
    w.move(corner(w.size(), True, True))
    origin = w.pos()
    cover = w.cover.mapToGlobal(w.cover.rect().center())
    w._enter_mini()
    w._fold.setCurrentTime(w._fold.duration())
    assert (cover - w.cover.mapToGlobal(w.cover.rect().center())).manhattanLength() <= 1
    restore()
    assert w.pos() == origin
    w.options["snap_edges"] = True
    print("Late lyrics, changed mini size, dragging, reversal, snap disabled OK")
    # Hover and reverse the volume slider without sending a command to Windows.
    w._on_audio_state({"available": True, "muted": False, "value": 65})
    speaker = w.volume_mute_btn.mapTo(w, m.QPoint())
    line_box = w.lyrics_label.geometry()
    ink_layout = w.ink_margin._spec()
    w._expand_volume()
    before = 0.0
    for percent in (10, 25, 50, 70, 100):
        w._volume_motion.setCurrentTime(round(w._volume_motion.duration() * percent / 100))
        assert w._volume_fraction > before
        before = w._volume_fraction
        assert speaker == w.volume_mute_btn.mapTo(w, m.QPoint())
        assert w.lyrics_label.geometry() == line_box
        assert w.ink_margin._spec() == ink_layout
        assert not w.grab().isNull()
    w._animate_volume(False)
    w._volume_motion.setCurrentTime(135)
    midway = w.volume_widget.geometry()
    w._expand_volume()
    assert w.volume_widget.geometry() == midway
    w._volume_motion.setCurrentTime(210)
    assert w.volume_widget.height() > midway.height()
    w._animate_volume(False)
    w._volume_motion.setCurrentTime(0)
    assert w.volume_popup.isHidden()
    w._expand_volume()
    w._volume_motion.setCurrentTime(120)
    w._enter_mini()
    assert w.volume_popup.isHidden() and w._volume_fraction == 0.0
    w._fold.setCurrentTime(w._fold.duration())
    restore()
    print("Volume motion, stationary speaker, stable text, reversal and mini interruption OK")
    w.set_visual_option("ink_edges", True)
    for quality in m.INK_QUALITIES:
        w.set_visual_option("ink_quality", quality)
        check_contact()
        if quality in ("high", "ultra"):
            check_drag()
        w._enter_mini()
        w._fold.setCurrentTime(w._fold.duration())
        check_contact()
        if quality in ("high", "ultra"):
            check_drag()
        restore()
    print("Sealed edges at four corners in full and mini, all qualities OK")
finally:
    w._shutdown()
    w.hide()
